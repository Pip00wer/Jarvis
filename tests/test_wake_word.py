from collections import defaultdict, deque
from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from jarvis.voice import wake_word


class SequenceModel:
    def __init__(self, scores):
        self.scores = iter(scores)
        self.prediction_buffer = defaultdict(lambda: deque(maxlen=30))
        self.predict_calls = 0

    def predict(self, audio, patience, threshold):
        self.predict_calls += 1
        model_name = wake_word.MODEL_NAME
        score = next(self.scores)
        buffer = self.prediction_buffer[model_name]
        buffer.append(score)

        required_frames = patience[model_name]
        minimum_score = threshold[model_name]
        if sum(
            value >= minimum_score
            for value in list(buffer)[-required_frames:]
        ) < required_frames:
            return {model_name: 0.0}

        return {model_name: score}


class WakeWordTests(TestCase):
    def setUp(self):
        wake_word._wake_word_armed = True
        wake_word._low_score_frames = 0

    def run_detection(self, scores):
        model = SequenceModel(scores)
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
            patch.object(wake_word, "model", model),
            patch.object(wake_word.sd, "InputStream", side_effect=input_stream),
            patch.object(wake_word.sd, "sleep", side_effect=sleep),
        ):
            wake_word.wait_for_wake_word()

        return model.predict_calls

    def test_brief_high_score_does_not_trigger(self):
        calls = self.run_detection([0.8, 0.1, 0.1, 0.1, 0.7, 0.8])

        self.assertEqual(calls, 6)
        self.assertFalse(wake_word._wake_word_armed)

    def test_held_high_score_requires_low_scores_before_rearming(self):
        first_call_count = self.run_detection([0.7, 0.8])
        self.assertEqual(first_call_count, 2)
        self.assertFalse(wake_word._wake_word_armed)

        second_call_count = self.run_detection(
            [0.9] * 8 + [0.2] * wake_word.RELEASE_FRAMES + [0.7, 0.8]
        )

        self.assertEqual(
            second_call_count,
            8 + wake_word.RELEASE_FRAMES + 2,
        )
        self.assertFalse(wake_word._wake_word_armed)
