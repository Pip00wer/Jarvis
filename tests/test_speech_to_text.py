import os
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from jarvis.voice import speech_to_text as stt


class FakeInputStream:
    def __init__(self, reads):
        self.reads = iter(reads)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def read(self, _):
        return next(self.reads)


class SpeechToTextTests(TestCase):
    def audio_frame(self):
        return np.zeros((stt.CHUNK, 1), dtype=np.int16)

    def test_returns_none_when_no_speech_is_detected_before_timeout(self):
        reads = [(self.audio_frame(), False) for _ in range(3)]

        with (
            patch.object(stt.sd, "InputStream", return_value=FakeInputStream(reads)),
            patch.object(stt.va, "is_speech", return_value=False),
            patch.object(stt, "MAX_WAIT_FOR_SPEECH_FRAMES", 3),
        ):
            result = stt.record_audio("test")

        self.assertIsNone(result)

    def test_overflow_raises_a_capture_error(self):
        reads = [(self.audio_frame(), True)]

        with patch.object(
            stt.sd,
            "InputStream",
            return_value=FakeInputStream(reads),
        ), self.assertRaises(stt.AudioCaptureError):
            stt.record_audio("test")

    def test_stops_and_saves_when_maximum_recording_duration_is_reached(self):
        reads = [(self.audio_frame(), False) for _ in range(5)]
        written = {}

        def write_audio(path, rate, audio):
            written.update(path=path, rate=rate, audio=audio)

        with (
            patch.object(stt.sd, "InputStream", return_value=FakeInputStream(reads)),
            patch.object(stt.va, "is_speech", return_value=True),
            patch.object(stt, "MAX_RECORDING_FRAMES", 5),
            patch.object(stt.os, "makedirs"),
            patch.object(stt, "write", side_effect=write_audio),
        ):
            result = stt.record_audio("test")

        self.assertEqual(result, os.path.join("voice", "test.wav"))
        self.assertEqual(len(written["audio"]), stt.CHUNK * 5)
