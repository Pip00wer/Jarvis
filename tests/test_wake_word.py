from collections import defaultdict, deque
from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from jarvis.voice import wake_word


class WakeWordGateTests(TestCase):
    def setUp(self):
        self.gate = wake_word.WakeWordGate()
        wake_word._wake_word_gate.reset()

    def test_brief_score_peak_does_not_trigger(self):
        self.assertFalse(self.gate.update(0.0, 0.8))
        self.assertFalse(self.gate.update(0.0, 0.1))
        self.assertTrue(self.gate.armed)

    def test_held_high_score_triggers_only_once(self):
        self.assertTrue(self.gate.update(0.8, 0.8))

        for _ in range(8):
            self.assertFalse(self.gate.update(0.8, 0.8))

        self.assertFalse(self.gate.armed)

    def test_low_scores_rearm_gate_for_a_new_detection(self):
        self.assertTrue(self.gate.update(0.8, 0.8))

        for _ in range(wake_word.RELEASE_FRAMES - 1):
            self.assertFalse(self.gate.update(0.0, 0.2))
            self.assertFalse(self.gate.armed)

        self.assertFalse(self.gate.update(0.0, 0.2))
        self.assertTrue(self.gate.armed)

        self.assertFalse(self.gate.update(0.0, 0.8))
        self.assertTrue(self.gate.update(0.8, 0.8))

    def test_wait_uses_model_patience_and_detects(self):
        wake_word._wake_word_gate.reset()
        scores = iter([0.8, 0.1, 0.7, 0.8])
        model = type("FakeModel", (), {})()
        model.prediction_buffer = defaultdict(lambda: deque(maxlen=30))

        def predict(audio, patience, threshold):
            self.assertEqual(
                patience,
                {wake_word.MODEL_NAME: wake_word.DETECTION_PATIENCE},
            )
            self.assertEqual(
                threshold,
                {wake_word.MODEL_NAME: wake_word.THRESHOLD},
            )
            score = next(scores)
            model_scores = model.prediction_buffer[wake_word.MODEL_NAME]
            model_scores.append(score)
            recent_scores = list(model_scores)[-patience[wake_word.MODEL_NAME]:]
            if len(recent_scores) == patience[wake_word.MODEL_NAME] and all(
                value >= threshold[wake_word.MODEL_NAME]
                for value in recent_scores
            ):
                prediction_score = score
            else:
                prediction_score = 0.0
            return {wake_word.MODEL_NAME: prediction_score}

        model.predict = predict
        stream = {}

        class FakeInputStream:
            def __init__(self, callback):
                self.callback = callback

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return False

        def input_stream(**kwargs):
            stream["input"] = FakeInputStream(kwargs["callback"])
            return stream["input"]

        def sleep(_):
            audio = np.zeros((wake_word.CHUNK, 1), dtype=np.float32)
            stream["input"].callback(audio, wake_word.CHUNK, None, None)

        with (
            redirect_stdout(StringIO()),
            patch.object(wake_word, "_get_model", return_value=model),
            patch.object(wake_word.sd, "InputStream", side_effect=input_stream),
            patch.object(wake_word.sd, "sleep", side_effect=sleep) as sleep_mock,
        ):
            wake_word.wait_for_wake_word()

        self.assertFalse(wake_word._wake_word_gate.armed)
        self.assertEqual(sleep_mock.call_count, 4)

    def test_high_score_interrupts_release_sequence(self):
        self.assertTrue(self.gate.update(0.8, 0.8))
        for _ in range(wake_word.RELEASE_FRAMES - 1):
            self.assertFalse(self.gate.update(0.0, 0.2))
        self.assertFalse(self.gate.update(0.8, 0.8))
        self.assertEqual(self.gate.low_score_frames, 0)
        for _ in range(wake_word.RELEASE_FRAMES - 1):
            self.assertFalse(self.gate.update(0.0, 0.2))
            self.assertFalse(self.gate.armed)
        self.assertFalse(self.gate.update(0.0, 0.2))
        self.assertTrue(self.gate.armed)

    def test_model_error_in_audio_callback_is_propagated(self):
        wake_word._wake_word_gate.reset()
        model = type("FailingModel", (), {})()
        model.prediction_buffer = defaultdict(lambda: deque(maxlen=30))

        def predict(*args, **kwargs):
            raise RuntimeError("inference failed")

        model.predict = predict
        stream = {}

        class FakeInputStream:
            def __init__(self, callback):
                self.callback = callback

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return False

        def input_stream(**kwargs):
            stream["input"] = FakeInputStream(kwargs["callback"])
            return stream["input"]

        def sleep(_):
            audio = np.zeros((wake_word.CHUNK, 1), dtype=np.float32)
            stream["input"].callback(audio, wake_word.CHUNK, None, None)

        with (
            redirect_stdout(StringIO()),
            patch.object(wake_word, "_get_model", return_value=model),
            patch.object(wake_word.sd, "InputStream", side_effect=input_stream),
            patch.object(wake_word.sd, "sleep", side_effect=sleep),
            self.assertRaises(wake_word.WakeWordError),
        ):
            wake_word.wait_for_wake_word()
