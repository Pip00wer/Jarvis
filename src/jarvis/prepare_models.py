import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from faster_whisper.utils import download_model
from piper.download_voices import download_voice

from jarvis.config import (
    MODELS_DIR, PIPER_CONFIG, PIPER_MODEL, PIPER_VOICE,
    WHISPER_FILES, WHISPER_MODEL, require_files,
)


def prepare_models() -> None:
    print(f"Préparation explicite des modèles (Internet autorisé) : {MODELS_DIR}")
    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    if not all(path.is_file() and path.stat().st_size
               for path in (PIPER_MODEL, PIPER_CONFIG)):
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

    require_files((PIPER_MODEL, PIPER_CONFIG))
    require_files(WHISPER_MODEL / name for name in WHISPER_FILES)
    print("Modèles prêts. Aucun téléchargement ne sera effectué par Jarvis.")


if __name__ == "__main__":
    prepare_models()
