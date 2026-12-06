import os
import threading
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

import numpy as np

from jarvis import config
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

    def test_record_audio_respects_custom_silence_duration_and_rejects_invalid_values(self):
        stream = FakeInputStream([(self.audio_frame(), False) for _ in range(50)])
        with (
            patch.object(stt.sd, "InputStream", return_value=stream),
            patch.object(stt.va, "is_speech", side_effect=[True] * 3 + [False] * 47),
        ):
            result = stt.record_audio(silence_duration=stt.CONFIRM_SILENCE_DURATION)
        self.assertIsNotNone(result)
        self.assertEqual(result.shape, (stt.CHUNK * 33,))
        self.assertTrue(stream.closed)
        for invalid in (0, -0.5, True, float("nan"), float("inf")):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                stt.record_audio(silence_duration=invalid)

    def test_silence_tracker_ignores_single_frame_spike_but_resumes_on_sustained_speech(self):
        stream = FakeInputStream([(self.audio_frame(), False) for _ in range(20)])
        with (
            patch.object(stt.sd, "InputStream", return_value=stream),
            patch.object(
                stt.va,
                "is_speech",
                side_effect=[True] * 3 + [False] * 2 + [True] + [False] * 2 + [True] * 10,
            ),
            patch.object(stt, "SILENCE_FRAMES", 4),
        ):
            result = stt.record_audio()
        # 3 démarrage + 2 silence + 1 clic isolé + 2 silence = arrêt à 8 trames.
        self.assertEqual(result.shape, (stt.CHUNK * 8,))
        self.assertTrue(stream.closed)

        tracker = stt.va.SilenceTracker()
        self.assertEqual(tracker.update(False), 1)
        self.assertEqual(tracker.update(False), 2)
        self.assertEqual(tracker.update(True), 2)
        self.assertEqual(tracker.update(True), 0)
        self.assertEqual(tracker.speech_frames, 2)

    def test_loader_uses_local_path_and_offline_flag_and_is_cached(self):
        with (
            patch.dict(os.environ, {"JARVIS_STT_BACKEND": "whisper"}),
            patch.object(stt, "model", None),
            patch.object(stt, "_model_backend", None),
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
                patch.dict(os.environ, {"JARVIS_STT_BACKEND": "whisper"}),
                patch.object(stt, "model", None),
                patch.object(stt, "_model_backend", None),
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
        with (
            patch.dict(os.environ, {"JARVIS_STT_BACKEND": "whisper"}),
            patch.object(stt, "_get_model", return_value=model),
        ):
            self.assertEqual(stt.audio_transcription(audio), "Bonjour Jarvis")
        model.transcribe.assert_called_once_with(
            audio,
            beam_size=5,
            language="fr",
            initial_prompt="Jarvis. Salut Jarvis.",
        )

    def tearDown(self):
        if stt._unload_timer is not None:
            stt._unload_timer.cancel()
            stt._unload_timer = None

    def test_unload_releases_model_and_next_call_reloads_it(self):
        with (
            patch.dict(os.environ, {"JARVIS_STT_BACKEND": "whisper"}),
            patch.object(stt, "model", Mock()),
            patch.object(stt, "_model_backend", "whisper"),
            patch.object(stt, "require_files"),
            patch("faster_whisper.WhisperModel") as loader,
        ):
            stt.unload()
            self.assertIsNone(stt.model)
            self.assertIs(stt._get_model(), loader.return_value)
            loader.assert_called_once()

    def test_idle_check_keeps_model_used_recently(self):
        model = Mock()
        with patch.object(stt, "model", model):
            stt._schedule_unload()
            stt._unload_if_idle()
            self.assertIs(stt.model, model)
            with patch.object(stt, "_last_used", stt._last_used - stt.WHISPER_IDLE_SECONDS):
                stt._unload_if_idle()
            self.assertIsNone(stt.model)

    def test_unload_waits_for_running_transcription(self):
        started, finish = threading.Event(), threading.Event()
        model = Mock()

        def slow_segments():
            started.set()
            finish.wait(2)
            yield SimpleNamespace(text="ok")

        model.transcribe.return_value = (slow_segments(), None)
        with (
            patch.dict(os.environ, {"JARVIS_STT_BACKEND": "whisper"}),
            patch.object(stt, "model", model),
            patch.object(stt, "_model_backend", "whisper"),
        ):
            worker = threading.Thread(
                target=lambda: stt.audio_transcription(np.zeros(1, dtype=np.float32))
            )
            worker.start()
            started.wait(2)
            unloader = threading.Thread(target=stt.unload)
            unloader.start()
            unloader.join(0.2)
            self.assertTrue(unloader.is_alive())
            self.assertIs(stt.model, model)
            finish.set()
            worker.join(2)
            unloader.join(2)
            self.assertIsNone(stt.model)

    def test_preload_skips_thread_when_model_already_loaded(self):
        with (
            patch.object(stt, "model", Mock()),
            patch.object(stt.threading, "Timer") as timer_cls,
            patch.object(stt.threading, "Thread") as thread_cls,
        ):
            stt.preload()
            thread_cls.assert_not_called()
            timer_cls.assert_called_once()

    def test_preload_starts_daemon_thread_when_model_unloaded(self):
        loaded = threading.Event()
        with (
            patch.object(stt, "model", None),
            patch.object(stt, "_get_model", side_effect=loaded.set) as get_model,
        ):
            stt.preload()
            self.assertTrue(loaded.wait(2))
            get_model.assert_called_once()

    def test_parse_stt_backend_accepts_whisper_parakeet_and_rejects_unknown(self):
        self.assertEqual(config.parse_stt_backend(None), "parakeet")
        self.assertEqual(config.parse_stt_backend("  "), "parakeet")
        self.assertEqual(config.parse_stt_backend("Whisper"), "whisper")
        self.assertEqual(config.parse_stt_backend("Parakeet"), "parakeet")
        with self.assertRaises(ValueError):
            config.parse_stt_backend("inconnu")

    def test_required_model_files_follows_active_backend(self):
        with patch.dict(os.environ, {"JARVIS_STT_BACKEND": "parakeet"}):
            files = stt.required_model_files()
        self.assertEqual(
            files,
            tuple(stt.PARAKEET_MODEL / name for name in stt.PARAKEET_FILES),
        )

    def test_parakeet_loader_uses_local_onnx_path_and_transcribes_audio(self):
        fake_model = Mock()
        fake_model.recognize.return_value = "  Quelle heure est-il ?  "
        audio = np.zeros(16000, dtype=np.float32)

        with (
            patch.dict(os.environ, {"JARVIS_STT_BACKEND": "parakeet"}),
            patch.object(stt, "model", None),
            patch.object(stt, "_model_backend", None),
            patch.object(stt, "require_files") as req,
            patch("onnx_asr.load_model", return_value=fake_model) as loader,
        ):
            self.assertEqual(stt.audio_transcription(audio), "Quelle heure est-il ?")
            req.assert_called_once_with(stt.required_model_files("parakeet"))
            loader.assert_called_once_with(
                "nemo-parakeet-tdt-0.6b-v3",
                str(stt.PARAKEET_MODEL),
                quantization="int8",
                providers=["CPUExecutionProvider"],
            )
            fake_model.recognize.assert_called_once_with(audio, sample_rate=stt.RATE)
            stt.unload()
            self.assertIsNone(stt.model)
            self.assertIsNone(stt._model_backend)

    def test_parakeet_missing_file_fails_before_loading_onnx_asr(self):
        with TemporaryDirectory() as temporary:
            folder = Path(temporary)
            for name in stt.PARAKEET_FILES:
                if name != "vocab.txt":
                    (folder / name).write_bytes(b"onnx")
            with (
                patch.dict(os.environ, {"JARVIS_STT_BACKEND": "parakeet"}),
                patch.object(stt, "model", None),
                patch.object(stt, "_model_backend", None),
                patch.object(stt, "PARAKEET_MODEL", folder),
                patch("onnx_asr.load_model") as loader,
                self.assertRaisesRegex(FileNotFoundError, "vocab.txt"),
            ):
                stt._get_model()
            loader.assert_not_called()

    def test_get_status_reports_loaded_state_without_loading_model(self):
        with (
            patch.dict(os.environ, {"JARVIS_STT_BACKEND": "parakeet"}),
            patch.object(stt, "model", None),
            patch.object(stt, "_model_backend", None),
        ):
            self.assertEqual(
                stt.get_status(),
                {"backend": "parakeet", "loaded": False, "loaded_backend": None},
            )

        with (
            patch.dict(os.environ, {"JARVIS_STT_BACKEND": "whisper"}),
            patch.object(stt, "model", object()),
            patch.object(stt, "_model_backend", "whisper"),
        ):
            self.assertEqual(
                stt.get_status(),
                {"backend": "whisper", "loaded": True, "loaded_backend": "whisper"},
            )
