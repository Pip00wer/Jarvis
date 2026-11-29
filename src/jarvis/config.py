import os
from collections.abc import Iterable
from pathlib import Path


_LOCAL_DATA = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
NOTES_DB_PATH = _LOCAL_DATA / "Jarvis" / "notes.sqlite3"
MODELS_DIR = Path(
    os.environ.get("JARVIS_MODELS_DIR", _LOCAL_DATA / "Jarvis" / "models")
).expanduser().resolve()

PIPER_VOICE = "fr_FR-siwis-medium"
PIPER_MODEL = MODELS_DIR / "piper" / f"{PIPER_VOICE}.onnx"
PIPER_CONFIG = PIPER_MODEL.with_suffix(".onnx.json")
WHISPER_MODEL = MODELS_DIR / "whisper-small"
WHISPER_FILES = ("model.bin", "config.json", "tokenizer.json", "vocabulary.txt")

OLLAMA_HOST = "http://127.0.0.1:11434"
OLLAMA_MODEL = "qwen3:8b"
OLLAMA_CONTEXT_TOKENS = 8192
OLLAMA_KEEP_ALIVE_SECONDS = 60
WHISPER_IDLE_SECONDS = 60
WAKE_SOUND_ENABLED = True
WAKE_SOUND_VOLUME = 0.28
# Prompt système et schémas : environ 3 600 tokens Qwen, marge comprise.
SYSTEM_TOOLS_TOKEN_BUDGET = 4096
MAX_HISTORY_TURNS = 20
MAX_TOOL_ROUNDS = 5
MAX_RESPONSE_TOKENS = 512


def require_files(paths: Iterable[Path]) -> None:
    missing = [str(path) for path in paths if not path.is_file() or path.stat().st_size == 0]
    if missing:
        raise FileNotFoundError(
            "Modèles locaux absents ou vides : " + ", ".join(missing)
            + ". Préparez-les avec : uv run python -m jarvis.prepare_models"
        )
