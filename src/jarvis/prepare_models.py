import argparse
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from faster_whisper.utils import download_model
from huggingface_hub import snapshot_download
from piper.download_voices import download_voice

from jarvis.config import (
    MODELS_DIR, PARAKEET_FILES, PARAKEET_MODEL, PARAKEET_REPO_ID,
    PIPER_CONFIG, PIPER_MODEL, PIPER_VOICE,
    WHISPER_FILES, WHISPER_MODEL, get_stt_backend, parse_stt_backend,
    require_files,
)


def _prepare_piper() -> None:
    if all(path.is_file() and path.stat().st_size for path in (PIPER_MODEL, PIPER_CONFIG)):
        return

    from piper import PiperVoice

    with TemporaryDirectory(prefix="piper-", dir=MODELS_DIR) as temporary:
        staging = Path(temporary)
        download_voice(PIPER_VOICE, staging)
        model = staging / PIPER_MODEL.name
        config = staging / PIPER_CONFIG.name
        require_files((model, config))
        PiperVoice.load(model, config_path=config)
        PIPER_MODEL.parent.mkdir(parents=True, exist_ok=True)
        model.replace(PIPER_MODEL)
        config.replace(PIPER_CONFIG)


def _prepare_whisper() -> None:
    if not all((WHISPER_MODEL / name).is_file()
               and (WHISPER_MODEL / name).stat().st_size for name in WHISPER_FILES):
        cached = Path(download_model("small"))
        require_files(cached / name for name in WHISPER_FILES)
        WHISPER_MODEL.mkdir(parents=True, exist_ok=True)
        for name in WHISPER_FILES:
            shutil.copyfile(cached / name, WHISPER_MODEL / name)
        preprocessor = cached / "preprocessor_config.json"
        if preprocessor.is_file():
            shutil.copyfile(preprocessor, WHISPER_MODEL / preprocessor.name)
    require_files(WHISPER_MODEL / name for name in WHISPER_FILES)


def _prepare_parakeet() -> None:
    if not all((PARAKEET_MODEL / name).is_file()
               and (PARAKEET_MODEL / name).stat().st_size for name in PARAKEET_FILES):
        cached = Path(
            snapshot_download(
                repo_id=PARAKEET_REPO_ID,
                allow_patterns=list(PARAKEET_FILES),
            )
        )
        require_files(cached / name for name in PARAKEET_FILES)
        PARAKEET_MODEL.mkdir(parents=True, exist_ok=True)
        for name in PARAKEET_FILES:
            shutil.copyfile(cached / name, PARAKEET_MODEL / name)
    require_files(PARAKEET_MODEL / name for name in PARAKEET_FILES)


def prepare_models(stt_backend: str | None = None) -> None:
    choice = get_stt_backend() if stt_backend is None else stt_backend.strip().lower()
    backends = ("whisper", "parakeet") if choice == "all" else (parse_stt_backend(choice),)

    print(f"Préparation explicite des modèles (Internet autorisé) : {MODELS_DIR}")
    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    _prepare_piper()
    if "whisper" in backends:
        _prepare_whisper()
    if "parakeet" in backends:
        _prepare_parakeet()

    require_files((PIPER_MODEL, PIPER_CONFIG))
    print("Modèles prêts. Aucun téléchargement ne sera effectué par Jarvis.")


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Prépare les modèles locaux de Jarvis.")
    parser.add_argument(
        "--stt",
        choices=("whisper", "parakeet", "all"),
        default=None,
        help="Backend STT à préparer (par défaut : JARVIS_STT_BACKEND ou whisper).",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args()
    prepare_models(stt_backend=args.stt)
