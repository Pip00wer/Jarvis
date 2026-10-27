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
            np.testing.assert_array_equal(
                audio, np.full(wake_word.CHUNK, int(0.125 * wake_word.INPUT_GAIN * 32767),
                               dtype=np.int16),
            )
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
            audio = np.full((wake_word.CHUNK, 1), 0.125, dtype=np.float32)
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

    def test_gain_amplifies_without_modifying_input(self):
        samples = np.array([0, 0.125, -0.125], dtype=np.float32)
        original = samples.copy()
        pcm = wake_word.to_pcm16(samples, 2)
        np.testing.assert_array_equal(pcm, [0, 8191, -8191])
        np.testing.assert_array_equal(samples, original)
        self.assertEqual(pcm.dtype, np.int16)

    def test_gain_clips_instead_of_wrapping_or_changing_sign(self):
        samples = np.array([0.75, -0.75, 1, -1], dtype=np.float32)
        np.testing.assert_array_equal(
            wake_word.to_pcm16(samples, 2), [32767, -32767, 32767, -32767],
        )

    def test_fractional_gain_amplifies_and_clips_safely(self):
        samples = np.array([0.125, -0.125, 0.5, -0.5], dtype=np.float32)
        np.testing.assert_array_equal(
            wake_word.to_pcm16(samples, 2.5), [10239, -10239, 32767, -32767],
        )

    def test_unity_gain_preserves_previous_conversion_for_normal_audio(self):
        samples = np.array([0, 0.1, -0.4, 0.99], dtype=np.float32)
        np.testing.assert_array_equal(
            wake_word.to_pcm16(samples, 1), (samples * 32767).astype(np.int16),
        )

    def test_non_finite_samples_and_invalid_gains_are_rejected(self):
        for value in (float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                wake_word.to_pcm16(np.array([value], dtype=np.float32), 2)
        for gain in (0, 9, float("nan")):
            with self.assertRaises(ValueError):
                wake_word.to_pcm16(np.zeros(4, dtype=np.float32), gain)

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
