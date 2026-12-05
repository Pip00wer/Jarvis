from collections import defaultdict, deque
from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import MagicMock, patch

import numpy as np

from jarvis import config
from jarvis.voice import wake_word


class WakeWordGateTests(TestCase):
    def setUp(self):
        self.gate = wake_word.WakeWordGate()
        wake_word._wake_word_gate.reset()

    def test_brief_score_peak_does_not_trigger(self):
        self.assertFalse(self.gate.update(0.0, 0.8))
        self.assertFalse(self.gate.update(0.0, 0.1))
        self.assertTrue(self.gate.armed)

    def test_either_model_can_trigger_the_shared_gate(self):
        for selected in wake_word.MODEL_NAMES:
            with self.subTest(model=selected):
                wake_word._wake_word_gate.reset()
                model = MagicMock()
                model.predict.return_value = {
                    name: 0.8 if name == selected else 0.0
                    for name in wake_word.MODEL_NAMES
                }
                model.prediction_buffer = {
                    name: [score] for name, score in model.predict.return_value.items()
                }
                self.assertTrue(wake_word._detect(model, np.zeros(1280, dtype=np.int16)))
                self.assertFalse(wake_word._detect(model, np.zeros(1280, dtype=np.int16)))

    def test_both_models_must_be_quiet_before_rearming(self):
        model = MagicMock()
        audio = np.zeros(1280, dtype=np.int16)

        def scores(first, second):
            model.predict.return_value = dict(zip(wake_word.MODEL_NAMES, (first, second)))
            model.prediction_buffer = {
                name: [score] for name, score in model.predict.return_value.items()
            }

        scores(0.8, 0.8)
        self.assertTrue(wake_word._detect(model, audio))
        scores(0.0, 0.8)
        for _ in range(wake_word.RELEASE_FRAMES + 1):
            self.assertFalse(wake_word._detect(model, audio))
        self.assertFalse(wake_word._wake_word_gate.armed)
        scores(0.0, 0.0)
        for _ in range(wake_word.RELEASE_FRAMES):
            self.assertFalse(wake_word._detect(model, audio))
        self.assertTrue(wake_word._wake_word_gate.armed)
        scores(0.0, 0.8)
        self.assertTrue(wake_word._detect(model, audio))

    def test_loading_requires_both_models_and_passes_both_paths(self):
        with (
            patch.object(wake_word, "_model", None),
            patch("openwakeword.model.Model") as loader,
            redirect_stdout(StringIO()),
        ):
            self.assertIs(wake_word._get_model(), loader.return_value)
            self.assertIs(wake_word._get_model(), loader.return_value)
            loader.assert_called_once_with(
                wakeword_model_paths=[str(path) for path in wake_word.WAKEWORD_PATHS],
            )

    def test_missing_second_model_fails_before_loading(self):
        with (
            patch.object(wake_word, "_model", None),
            patch.object(wake_word, "WAKEWORD_PATHS", (
                wake_word.WAKEWORD_PATHS[0],
                wake_word.BASE_DIR / "ww_models" / "missing-test-model.onnx",
            )),
            patch("openwakeword.model.Model") as loader,
            self.assertRaises(FileNotFoundError),
        ):
            wake_word._get_model()
        loader.assert_not_called()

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
                {name: wake_word.DETECTION_PATIENCE for name in wake_word.MODEL_NAMES},
            )
            self.assertEqual(
                threshold,
                {name: wake_word.THRESHOLD for name in wake_word.MODEL_NAMES},
            )
            score = next(scores)
            name = wake_word.MODEL_NAMES[0]
            model_scores = model.prediction_buffer[name]
            model_scores.append(score)
            recent_scores = list(model_scores)[-patience[name]:]
            if len(recent_scores) == patience[name] and all(
                value >= threshold[name]
                for value in recent_scores
            ):
                prediction_score = score
            else:
                prediction_score = 0.0
            other_name = wake_word.MODEL_NAMES[1]
            model.prediction_buffer[other_name].append(0.0)
            return {name: prediction_score, other_name: 0.0}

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

    def test_parse_wake_word_gain_defaults_to_unity_and_accepts_valid_overrides(self):
        self.assertEqual(config.DEFAULT_WAKE_WORD_GAIN, 1.0)
        self.assertEqual(config.parse_wake_word_gain(None), 1.0)
        self.assertEqual(config.parse_wake_word_gain("   "), 1.0)
        self.assertEqual(config.parse_wake_word_gain("2.5"), 2.5)
        self.assertEqual(config.parse_wake_word_gain("2,5"), 2.5)
        for raw in ("0", "0.5", "8.1", "abc", "nan", "inf"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                config.parse_wake_word_gain(raw)
        with patch.dict("os.environ", {"JARVIS_WAKE_WORD_GAIN": "2.5"}):
            self.assertEqual(config.get_wake_word_gain(), 2.5)
            self.assertEqual(config.WAKE_WORD_GAIN, 2.5)
        with patch.dict("os.environ", {"JARVIS_WAKE_WORD_GAIN": "abc"}):
            with self.assertRaises(ValueError):
                _ = config.WAKE_WORD_GAIN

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

    def test_consume_last_capture_ms_tracks_and_resets(self):
        wake_word.consume_last_capture_ms()
        with wake_word._capture_lock:
            wake_word._last_capture_ms = 1234.5
        self.assertEqual(wake_word.consume_last_capture_ms(), 1234.5)
        self.assertIsNone(wake_word.consume_last_capture_ms())
