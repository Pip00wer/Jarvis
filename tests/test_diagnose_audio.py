from contextlib import redirect_stdout
from io import StringIO
import math
from unittest import TestCase
from unittest.mock import MagicMock, patch

import numpy as np

from jarvis import diagnose_audio as diagnostic


class AudioDiagnosticTests(TestCase):
    def test_levels_use_dbfs_and_measure_clipping(self):
        levels = diagnostic.audio_levels(np.array([0.5, -0.5], dtype=np.float32))
        self.assertAlmostEqual(levels.rms_dbfs, -6.0206, places=4)
        self.assertEqual(levels.rms_dbfs, levels.peak_dbfs)
        self.assertEqual(levels.clipped_percent, 0)
        clipped = diagnostic.audio_levels(np.array([0, 1, -2, 0], dtype=np.float32))
        self.assertEqual(clipped.clipped_percent, 50)

    def test_silence_is_negative_infinity_not_a_fake_level(self):
        levels = diagnostic.audio_levels(np.zeros(1280, dtype=np.float32))
        self.assertEqual(levels.rms_dbfs, -math.inf)
        self.assertEqual(levels.peak_dbfs, -math.inf)

    def test_invalid_audio_is_rejected(self):
        for audio in ([], [math.nan], [math.inf]):
            with self.subTest(audio=audio), self.assertRaises(ValueError):
                diagnostic.audio_levels(np.array(audio, dtype=np.float32))

    def test_invalid_settings_do_not_open_microphone(self):
        with patch.object(diagnostic.sd, "InputStream") as stream:
            for duration, gain in ((0, 1), (301, 1), (math.nan, 1), (1, 0), (1, 9), (1, math.inf)):
                with self.subTest(duration=duration, gain=gain), self.assertRaises(ValueError):
                    diagnostic.diagnose(duration, None, gain)
            stream.assert_not_called()

    def test_diagnostic_uses_selected_device_scores_and_safe_gain_then_closes(self):
        clock = [0.0]
        model = MagicMock()
        model.prediction_buffer = {
            name: [0.8] for name in diagnostic.wake_word.MODEL_NAMES
        }
        model.predict.return_value = {
            name: 0.8 for name in diagnostic.wake_word.MODEL_NAMES
        }
        stream = MagicMock()
        stream.__enter__.return_value = stream

        def read(size):
            clock[0] += 1
            return np.full((size, 1), 0.75, dtype=np.float32), False

        stream.read.side_effect = read
        output = StringIO()
        with (
            patch.object(diagnostic, "monotonic", side_effect=lambda: clock[0]),
            patch.object(diagnostic.sd, "query_devices", return_value={"name": "Test mic"}),
            patch.object(diagnostic.sd, "InputStream", return_value=stream) as capture,
            patch.object(diagnostic.wake_word, "_get_model", return_value=model),
            patch.object(diagnostic.voice_activity, "is_speech", return_value=True) as is_speech,
            redirect_stdout(output),
        ):
            diagnostic.diagnose(3, 23, 2)
        self.assertEqual(stream.read.call_count, 3)
        capture.assert_called_once_with(
            device=23, samplerate=16000, channels=1, dtype="float32", blocksize=1280,
        )
        pcm = model.predict.call_args.args[0]
        self.assertEqual(pcm.dtype, np.int16)
        self.assertTrue(np.all(pcm == 32767))
        vad_pcm = np.frombuffer(is_speech.call_args.args[0], dtype=np.int16)
        self.assertTrue(np.all(vad_pcm == int(0.75 * 32767)))
        self.assertIn("100.00%", output.getvalue())
        self.assertIn("1 réveil(s)", output.getvalue())
        stream.__exit__.assert_called_once()

    def test_overflow_is_reported_and_not_used_for_prediction(self):
        clock = [0.0]
        stream = MagicMock()
        stream.__enter__.return_value = stream

        def read(size):
            clock[0] += 1
            return np.zeros((size, 1), dtype=np.float32), True

        stream.read.side_effect = read
        model = MagicMock()
        output = StringIO()
        with (
            patch.object(diagnostic, "monotonic", side_effect=lambda: clock[0]),
            patch.object(diagnostic.sd, "query_devices", return_value={"name": "Test"}),
            patch.object(diagnostic.sd, "InputStream", return_value=stream),
            patch.object(diagnostic.wake_word, "_get_model", return_value=model),
            redirect_stdout(output),
        ):
            diagnostic.diagnose(1, None, 1)
        model.predict.assert_not_called()
        self.assertIn("1 débordement(s)", output.getvalue())

    def test_listing_devices_does_not_capture_audio(self):
        with (
            patch("sys.argv", ["diagnose_audio", "--list-devices"]),
            patch.object(diagnostic.sd, "query_devices", return_value="Test mic"),
            patch.object(diagnostic.sd, "InputStream") as stream,
            redirect_stdout(StringIO()),
        ):
            self.assertEqual(diagnostic.main(), 0)
        stream.assert_not_called()
