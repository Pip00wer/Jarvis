from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

import numpy as np

from jarvis.voice import speech_to_text as stt


class FakeInputStream:
    def __init__(self, reads):
        self.reads = iter(reads)
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.closed = True
        return False

    def read(self, _):
        return next(self.reads)


class SpeechToTextTests(TestCase):
    def audio_frame(self):
        return np.full((stt.CHUNK, 1), 16384, dtype=np.int16)

    def test_returns_none_when_no_speech_is_detected_before_timeout(self):
        stream = FakeInputStream([(self.audio_frame(), False) for _ in range(3)])
        with (
            patch.object(stt.sd, "InputStream", return_value=stream),
            patch.object(stt.va, "is_speech", return_value=False),
            patch.object(stt, "MAX_WAIT_FOR_SPEECH_FRAMES", 3),
        ):
            result = stt.record_audio()
        self.assertIsNone(result)
        self.assertTrue(stream.closed)

    def test_overflow_raises_a_capture_error_and_closes_stream(self):
        stream = FakeInputStream([(self.audio_frame(), True)])
        with (
            patch.object(stt.sd, "InputStream", return_value=stream),
            self.assertRaises(stt.AudioCaptureError),
        ):
            stt.record_audio()
        self.assertTrue(stream.closed)

    def test_stops_at_maximum_duration_and_returns_normalized_mono_in_memory(self):
        stream = FakeInputStream([(self.audio_frame(), False) for _ in range(5)])
        with (
            patch.object(stt.sd, "InputStream", return_value=stream),
            patch.object(stt.va, "is_speech", return_value=True),
            patch.object(stt, "MAX_RECORDING_FRAMES", 5),
        ):
            result = stt.record_audio()
        self.assertIsNotNone(result)
        self.assertEqual(result.shape, (stt.CHUNK * 5,))
        self.assertEqual(result.dtype, np.float32)
        np.testing.assert_array_equal(result, 0.5)
        self.assertTrue(stream.closed)

    def test_stops_after_silence(self):
        stream = FakeInputStream([(self.audio_frame(), False) for _ in range(5)])
        with (
            patch.object(stt.sd, "InputStream", return_value=stream),
            patch.object(stt.va, "is_speech", side_effect=[True] * 3 + [False] * 2),
            patch.object(stt, "SILENCE_FRAMES", 2),
        ):
            result = stt.record_audio()
        self.assertEqual(result.shape, (stt.CHUNK * 5,))
        self.assertTrue(stream.closed)

    def test_loader_uses_local_path_and_offline_flag_and_is_cached(self):
        with (
            patch.object(stt, "model", None),
            patch.object(stt, "require_files"),
            patch("faster_whisper.WhisperModel") as loader,
        ):
            self.assertIs(stt._get_model(), loader.return_value)
            self.assertIs(stt._get_model(), loader.return_value)
        loader.assert_called_once_with(
            str(stt.WHISPER_MODEL), device="cpu", compute_type="int8",
            local_files_only=True,
        )

    def test_missing_tokenizer_fails_before_whisper_can_download_one(self):
        with TemporaryDirectory() as temporary:
            folder = Path(temporary)
            for name in stt.WHISPER_FILES:
                if name != "tokenizer.json":
                    (folder / name).write_bytes(b"test")
            with (
                patch.object(stt, "model", None),
                patch.object(stt, "WHISPER_MODEL", folder),
                patch("faster_whisper.WhisperModel") as loader,
                self.assertRaisesRegex(FileNotFoundError, "tokenizer.json"),
            ):
                stt._get_model()
            loader.assert_not_called()

    def test_transcription_receives_array_and_consumes_segments(self):
        model = Mock()
        model.transcribe.return_value = (
            iter([SimpleNamespace(text=" Bonjour"), SimpleNamespace(text=" Jarvis ")]),
            None,
        )
        audio = np.zeros(16000, dtype=np.float32)
        with patch.object(stt, "_get_model", return_value=model):
            self.assertEqual(stt.audio_transcription(audio), "Bonjour Jarvis")
        model.transcribe.assert_called_once_with(audio, beam_size=5, language="fr")
