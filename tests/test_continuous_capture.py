from contextlib import ExitStack, redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import Mock, patch

import numpy as np

from jarvis.voice import speech_to_text as stt
from jarvis.voice import wake_word


class FakeStream:
    def __init__(self, blocks):
        self.blocks = iter(blocks)
        self.closed = False
        self.read_count = 0

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.closed = True

    def read(self, size):
        self.read_count += 1
        block = next(self.blocks)
        if isinstance(block, BaseException):
            raise block
        return np.full((size, 1), block, dtype=np.int16), False


class ContinuousCaptureTests(TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(redirect_stdout(StringIO()))
        self.model = Mock()
        self.stack.enter_context(patch.object(wake_word, "_get_model", return_value=self.model))
        self.detect = self.stack.enter_context(patch.object(wake_word, "_detect"))
        self.speech = self.stack.enter_context(patch.object(wake_word.va, "is_speech",
                                                         return_value=False))
        self.capture = self.stack.enter_context(patch.object(wake_word.sd, "InputStream"))
        self.preload = self.stack.enter_context(patch.object(wake_word.stt, "preload"))
        self.play_wake_sound = self.stack.enter_context(
            patch.object(wake_word.tts, "play_wake_sound", return_value=True)
        )
        self.detect.side_effect = [False, False, True]

    def stream(self, blocks):
        stream = FakeStream(blocks)
        self.capture.return_value = stream
        return stream

    def test_one_stream_preserves_pre_buffer_when_command_is_chained(self):
        stream = self.stream(range(1, 75))
        self.speech.side_effect = [True] * 20 + [False] * 42
        result = wake_word.record_command()
        self.assertEqual(stream.read_count, 72)  # 12 pré-réveil + 20 parole + 40 silence court.
        self.capture.assert_called_once_with(
            samplerate=16000, channels=1, dtype="int16", blocksize=320,
        )
        expected = np.repeat(np.arange(1, 73, dtype=np.float32), stt.CHUNK) / 32768
        np.testing.assert_array_equal(result, expected)
        self.assertEqual(result.dtype, np.float32)
        self.assertTrue(stream.closed)
        self.assertEqual(self.detect.call_count, 3)
        self.preload.assert_called_once()
        self.play_wake_sound.assert_called_once()

    def test_pause_after_wake_word_drops_pre_buffer(self):
        stream = self.stream(range(1, 85))
        self.speech.side_effect = [False] * 10 + [True] * 20 + [False] * 42
        result = wake_word.record_command()
        self.assertEqual(stream.read_count, 82)  # 12 pré-réveil + 10 pause + 20 parole + 40 silence.
        expected = np.repeat(np.arange(13, 83, dtype=np.float32), stt.CHUNK) / 32768
        np.testing.assert_array_equal(result, expected)
        self.assertTrue(stream.closed)

    def test_pre_buffer_is_bounded_even_when_waiting_for_wake_word(self):
        self.detect.side_effect = [False] * 49 + [True]
        self.speech.side_effect = [True] * 20 + [False] * 42
        stream = self.stream(range(1, 270))
        result = wake_word.record_command()
        expected = np.repeat(np.arange(181, 261, dtype=np.float32), stt.CHUNK) / 32768
        np.testing.assert_array_equal(result, expected)
        self.assertTrue(stream.closed)

    def test_short_pause_after_wake_word_does_not_end_before_command(self):
        stream = self.stream([1] * 12 + [0] * 100 + [2] * 100 + [0] * 75)
        self.speech.side_effect = [False] * 100 + [True] * 100 + [False] * 75
        result = wake_word.record_command()
        self.assertEqual(stream.read_count, 252)
        self.assertEqual(result.size, 240 * stt.CHUNK)
        np.testing.assert_array_equal(result[100 * stt.CHUNK:200 * stt.CHUNK], 2 / 32768)

    def test_chained_command_stops_on_short_silence_before_grace_window(self):
        stream = self.stream([1] * 12 + [2] * 40 + [0] * 75)
        self.speech.side_effect = [True] * 40 + [False] * 75
        result = wake_word.record_command()
        # 12 pré-réveil + 40 parole enchaînée + 40 silence court (0,8 s) < 12 + 150 grâce.
        self.assertEqual(stream.read_count, 92)
        self.assertEqual(result.size, 92 * stt.CHUNK)
        np.testing.assert_array_equal(result[12 * stt.CHUNK:52 * stt.CHUNK], 2 / 32768)
        self.assertTrue(stream.closed)

    def test_settle_window_ignores_wake_chime_bleed_and_preserves_pause_grace(self):
        stream = self.stream([1] * 12 + [1] * 7 + [0] * 100 + [2] * 30 + [0] * 60)
        self.speech.side_effect = [True] * 7 + [False] * 100 + [True] * 30 + [False] * 60
        result = wake_word.record_command()
        self.assertEqual(stream.read_count, 189)
        np.testing.assert_array_equal(result[107 * stt.CHUNK:137 * stt.CHUNK], 2 / 32768)
        self.assertTrue(stream.closed)

    def test_long_dictation_uses_longer_trailing_silence_threshold(self):
        stream = self.stream(
            [1] * 12 + [0] * 7 + [2] * 105 + [0] * 42 + [3] * 20 + [0] * 70
        )
        self.speech.side_effect = (
            [False] * 7 + [True] * 105 + [False] * 42 + [True] * 20 + [False] * 70
        )
        result = wake_word.record_command()
        self.assertEqual(stream.read_count, 236)
        np.testing.assert_array_equal(result[154 * stt.CHUNK:174 * stt.CHUNK], 3 / 32768)
        self.assertTrue(stream.closed)

    def test_single_frame_noise_spike_does_not_reset_trailing_silence(self):
        stream = self.stream([1] * 12 + [0] * 7 + [2] * 20 + [0] * 20 + [9] * 1 + [0] * 50)
        self.speech.side_effect = (
            [False] * 7 + [True] * 20 + [False] * 20 + [True] * 1 + [False] * 50
        )
        result = wake_word.record_command()
        self.assertEqual(stream.read_count, 80)
        self.assertEqual(result.size, 68 * stt.CHUNK)
        self.assertTrue(stream.closed)

    def test_silence_after_wake_word_finishes_after_grace_not_indefinitely(self):
        stream = self.stream([1] * 12 + [0] * 150)
        wake_word.record_command()
        self.assertEqual(stream.read_count, 162)
        self.assertTrue(stream.closed)

    def test_continuous_speech_is_limited_including_pre_buffer(self):
        stream = self.stream([1] * 20)
        self.speech.return_value = True
        with patch.object(stt, "MAX_RECORDING_FRAMES", 20):
            result = wake_word.record_command()
        self.assertEqual(result.size, stt.CHUNK * 20)
        self.assertTrue(stream.closed)

    def test_input_gain_only_affects_detection_not_transcription(self):
        self.detect.side_effect = [True]
        self.stream([4096] * 154)
        with patch.object(wake_word, "INPUT_GAIN", 2.5):
            result = wake_word.record_command()
        pcm = self.detect.call_args.args[1]
        np.testing.assert_array_equal(pcm, int(4096 * 2.5 * 32767 / 32768))
        np.testing.assert_array_equal(result, 0.125)

    def test_overflow_before_or_after_trigger_rejects_partial_audio(self):
        for read_number in (1, 15):
            with self.subTest(read_number=read_number):
                self.detect.side_effect = None
                self.detect.return_value = True
                stream = self.stream([1] * 200)
                original_read = stream.read

                def read(size):
                    audio, _ = original_read(size)
                    return audio, stream.read_count == read_number

                stream.read = read
                with self.assertRaises(stt.AudioCaptureError):
                    wake_word.record_command()
                self.assertTrue(stream.closed)

    def test_interrupt_or_inference_failure_closes_stream(self):
        stream = self.stream([KeyboardInterrupt()])
        with self.assertRaises(KeyboardInterrupt):
            wake_word.record_command()
        self.assertTrue(stream.closed)
        stream = self.stream([1] * 4)
        self.detect.side_effect = RuntimeError("inference failed")
        with self.assertRaisesRegex(wake_word.WakeWordError, "inference failed"):
            wake_word.record_command()
        self.assertTrue(stream.closed)
        self.preload.assert_not_called()
        self.play_wake_sound.assert_not_called()

    def test_wake_sound_failure_does_not_interrupt_capture(self):
        self.play_wake_sound.return_value = False
        stream = self.stream(range(1, 163))
        result = wake_word.record_command()
        self.assertEqual(stream.read_count, 162)
        self.assertEqual(result.size, 150 * stt.CHUNK)
        self.assertTrue(stream.closed)
        self.play_wake_sound.assert_called_once()

    def test_alert_event_stops_idle_wait_but_does_not_abort_active_command(self):
        import threading

        alert = threading.Event()
        self.detect.side_effect = [False, False, False]
        stream = self.stream([1, 2, 3, 4, 5, 6, 7, 8])
        original_read = stream.read

        def read_then_alert(size):
            if stream.read_count == 2:
                alert.set()
            return original_read(size)

        stream.read = read_then_alert
        self.assertIsNone(wake_word.record_command(alert_event=alert))
        self.assertTrue(stream.closed)
        self.assertEqual(stream.read_count, 3)

        # Une alerte déclenchée après la détection ne coupe pas la demande en cours.
        alert.clear()
        self.detect.side_effect = [True]
        stream2 = self.stream([1] * 160)
        original_read2 = stream2.read

        def read_after_wake(size):
            if stream2.read_count == 6:
                alert.set()
            return original_read2(size)

        stream2.read = read_after_wake
        result = wake_word.record_command(alert_event=alert)
        self.assertIsNotNone(result)
        self.assertEqual(stream2.read_count, 154)
        self.assertTrue(stream2.closed)
