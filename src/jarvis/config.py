import math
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
PARAKEET_REPO_ID = "istupakov/parakeet-tdt-0.6b-v3-onnx"
PARAKEET_MODEL = MODELS_DIR / "parakeet-tdt-0.6b-v3"
PARAKEET_FILES = (
    "config.json",
    "encoder-model.int8.onnx",
    "decoder_joint-model.int8.onnx",
    "nemo128.onnx",
    "vocab.txt",
)
DEFAULT_STT_BACKEND = "parakeet"
SUPPORTED_STT_BACKENDS = ("whisper", "parakeet")

OLLAMA_HOST = "http://127.0.0.1:11434"
OLLAMA_MODEL = "qwen3:8b"
OLLAMA_CONTEXT_TOKENS = 8192
OLLAMA_KEEP_ALIVE_SECONDS = 60
WHISPER_IDLE_SECONDS = 60
DEFAULT_WAKE_WORD_GAIN = 1.0
LOCAL_API_HOST = "127.0.0.1"
DEFAULT_LOCAL_API_PORT = 8765


def parse_wake_word_gain(raw: str | None, default: float = DEFAULT_WAKE_WORD_GAIN) -> float:
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw.strip().replace(",", "."))
    except ValueError as error:
        raise ValueError(
            f"JARVIS_WAKE_WORD_GAIN invalide ({raw!r}) : attendu un nombre entre 1 et 8."
        ) from error
    if not math.isfinite(value) or not 1.0 <= value <= 8.0:
        raise ValueError(
            f"JARVIS_WAKE_WORD_GAIN hors plage ({raw!r}) : attendu un nombre entre 1 et 8."
        )
    return value


def get_wake_word_gain() -> float:
    return parse_wake_word_gain(os.environ.get("JARVIS_WAKE_WORD_GAIN"))


def parse_stt_backend(raw: str | None, default: str = DEFAULT_STT_BACKEND) -> str:
    """Valide le backend STT demandé (whisper par défaut, ou parakeet)."""
    if raw is None or not raw.strip():
        return default
    value = raw.strip().lower()
    if value not in SUPPORTED_STT_BACKENDS:
        supported = ", ".join(SUPPORTED_STT_BACKENDS)
        raise ValueError(
            f"JARVIS_STT_BACKEND invalide ({raw!r}) : attendu parmi {supported}."
        )
    return value


def get_stt_backend() -> str:
    return parse_stt_backend(os.environ.get("JARVIS_STT_BACKEND"))


def parse_local_api_port(raw: str | None, default: int = DEFAULT_LOCAL_API_PORT) -> int | None:
    """Valide le port de l'API locale (entier 0 ou 1024..65535, ou off/none)."""
    if raw is None or not raw.strip():
        return default
    cleaned = raw.strip().lower()
    if cleaned in {"off", "none", "disabled"}:
        return None
    try:
        port = int(cleaned)
    except ValueError as error:
        raise ValueError(
            f"JARVIS_API_PORT invalide ({raw!r}) : attendu un port (1024..65535, 0) ou 'off'."
        ) from error
    if port != 0 and not 1024 <= port <= 65535:
        raise ValueError(
            f"JARVIS_API_PORT hors plage ({raw!r}) : attendu entre 1024 et 65535 (ou 0 / 'off')."
        )
    return port


def get_local_api_port() -> int | None:
    return parse_local_api_port(os.environ.get("JARVIS_API_PORT"))


def __getattr__(name: str):
    if name == "WAKE_WORD_GAIN":
        return get_wake_word_gain()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


WAKE_SOUND_ENABLED = True
WAKE_SOUND_VOLUME = 0.28
TIMER_SOUND_VOLUME = 0.40
# Prompt système et 8 schémas : ~2 238 tokens Qwen mesurés, marge comprise.
SYSTEM_TOOLS_TOKEN_BUDGET = 2560
MAX_HISTORY_TURNS = 8
MAX_TOOL_ROUNDS = 5
MAX_RESPONSE_TOKENS = 512
METRICS_MAX_ENTRIES = 200


def require_files(paths: Iterable[Path]) -> None:
    missing = [str(path) for path in paths if not path.is_file() or path.stat().st_size == 0]
    if missing:
        raise FileNotFoundError(
            "Modèles locaux absents ou vides : " + ", ".join(missing)
            + ". Préparez-les avec : uv run python -m jarvis.prepare_models"
        )
