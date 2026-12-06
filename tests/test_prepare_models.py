from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from jarvis import prepare_models as setup
from jarvis.config import require_files


class PrepareModelsTests(TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.model = self.root / "models" / "piper" / "fr_FR-siwis-medium.onnx"
        self.config = self.model.with_suffix(".onnx.json")
        self.whisper = self.root / "models" / "whisper-small"
        self.parakeet = self.root / "models" / "parakeet-tdt-0.6b-v3"
        self.cache = self.root / "cache"
        self.cache.mkdir()
        for name in setup.WHISPER_FILES:
            (self.cache / name).write_bytes(b"cached")
        self.parakeet_cache = self.root / "parakeet-cache"
        self.parakeet_cache.mkdir()
        for name in setup.PARAKEET_FILES:
            (self.parakeet_cache / name).write_bytes(b"onnx-parakeet")

        patches = (
            patch.object(setup, "MODELS_DIR", self.root / "models"),
            patch.object(setup, "PIPER_MODEL", self.model),
            patch.object(setup, "PIPER_CONFIG", self.config),
            patch.object(setup, "WHISPER_MODEL", self.whisper),
            patch.object(setup, "PARAKEET_MODEL", self.parakeet),
            patch.object(setup, "download_model", return_value=str(self.cache)),
            patch.object(setup, "snapshot_download", return_value=str(self.parakeet_cache)),
            patch.object(setup, "download_voice", side_effect=self.download_voice),
            patch("piper.PiperVoice.load"),
        )
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)

    def download_voice(self, _voice, folder):
        (folder / self.model.name).write_bytes(b"onnx")
        (folder / self.config.name).write_bytes(b"json")

    def test_prepares_models_and_reuses_them_on_next_run(self):
        setup.prepare_models(stt_backend="whisper")
        setup.prepare_models(stt_backend="whisper")
        setup.download_voice.assert_called_once()
        setup.download_model.assert_called_once_with("small")
        require_files((self.model, self.config))
        require_files(self.whisper / name for name in setup.WHISPER_FILES)
        self.assertEqual((self.whisper / "model.bin").read_bytes(), b"cached")

    def test_download_failure_does_not_publish_partial_piper_model(self):
        def fail(_voice, folder):
            (folder / self.model.name).write_bytes(b"partial")
            raise OSError("network interrupted")

        setup.download_voice.side_effect = fail
        with self.assertRaisesRegex(OSError, "network interrupted"):
            setup.prepare_models()
        self.assertFalse(self.model.exists())
        self.assertEqual(list((self.root / "models").iterdir()), [])

    def test_missing_tokenizer_is_repaired_by_explicit_preparation(self):
        setup.prepare_models(stt_backend="whisper")
        (self.whisper / "tokenizer.json").unlink()
        setup.prepare_models(stt_backend="whisper")
        self.assertEqual((self.whisper / "tokenizer.json").read_bytes(), b"cached")
        self.assertEqual(setup.download_model.call_count, 2)

    def test_missing_cached_file_is_not_accepted(self):
        (self.cache / "tokenizer.json").unlink()
        with self.assertRaisesRegex(FileNotFoundError, "tokenizer.json"):
            setup.prepare_models(stt_backend="whisper")
        self.assertFalse(self.whisper.exists())

    def test_empty_model_is_rejected(self):
        empty = self.root / "empty.onnx"
        empty.touch()
        with self.assertRaisesRegex(FileNotFoundError, "prepare_models"):
            require_files((empty,))

    def test_prepares_parakeet_models_and_reuses_them_on_next_run(self):
        setup.prepare_models()
        setup.prepare_models()
        setup.download_model.assert_not_called()
        setup.snapshot_download.assert_called_once_with(
            repo_id=setup.PARAKEET_REPO_ID,
            allow_patterns=list(setup.PARAKEET_FILES),
        )
        require_files(self.parakeet / name for name in setup.PARAKEET_FILES)

    def test_missing_parakeet_vocab_is_not_accepted(self):
        (self.parakeet_cache / "vocab.txt").unlink()
        with self.assertRaisesRegex(FileNotFoundError, "vocab.txt"):
            setup.prepare_models(stt_backend="parakeet")
        self.assertFalse(self.parakeet.exists())
