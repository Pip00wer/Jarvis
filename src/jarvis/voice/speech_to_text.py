from collections import deque
import gc
from pathlib import Path
import threading
import time

import numpy as np
from numpy.typing import NDArray
import sounddevice as sd
from . import voice_activity as va
from jarvis.config import (
    PARAKEET_FILES, PARAKEET_MODEL, WHISPER_FILES, WHISPER_IDLE_SECONDS,
    WHISPER_MODEL, get_stt_backend, parse_stt_backend, require_files,
)


RATE = 16000
CHUNK = 320  # 20 ms

# Temps de silence avant d'arrêter
SILENCE_DURATION = 0.9
SILENCE_FRAMES = int(round(SILENCE_DURATION / 0.02))
CONFIRM_SILENCE_DURATION = 0.6

# Audio conservé AVANT la détection de parole
PRE_BUFFER_DURATION = 0.5
PRE_BUFFER_FRAMES = int(PRE_BUFFER_DURATION / 0.02)

# Nombre de frames consécutives nécessaires
# pour confirmer que quelqu'un parle
START_SPEECH_FRAMES = va.START_SPEECH_FRAMES

MAX_WAIT_FOR_SPEECH = 10.0
MAX_WAIT_FOR_SPEECH_FRAMES = int(MAX_WAIT_FOR_SPEECH / 0.02)
MAX_RECORDING_DURATION = 20.0
MAX_RECORDING_FRAMES = int(MAX_RECORDING_DURATION / 0.02)

model = None
_model_backend: str | None = None
_lock = threading.RLock()
_unload_timer: threading.Timer | None = None
_last_used = 0.0


class AudioCaptureError(RuntimeError):
    pass


def required_model_files(backend: str | None = None) -> tuple[Path, ...]:
    """Retourne les fichiers requis sur disque pour le backend STT demandé."""
    active = get_stt_backend() if backend is None else parse_stt_backend(backend)
    if active == "parakeet":
        return tuple(PARAKEET_MODEL / name for name in PARAKEET_FILES)
    return tuple(WHISPER_MODEL / name for name in WHISPER_FILES)


def get_status() -> dict[str, Any]:
    """Retourne l'état courant du moteur STT sans charger de modèle."""
    with _lock:
        return {
            "backend": get_stt_backend(),
            "loaded": model is not None,
            "loaded_backend": _model_backend,
        }


def _get_model():
    global model, _model_backend

    with _lock:
        backend = get_stt_backend()
        if model is not None and _model_backend is not None and _model_backend != backend:
            unload()

        if model is None:
            if backend == "parakeet":
                import onnx_asr

                require_files(required_model_files("parakeet"))
                model = onnx_asr.load_model(
                    "nemo-parakeet-tdt-0.6b-v3",
                    str(PARAKEET_MODEL),
                    quantization="int8",
                    providers=["CPUExecutionProvider"],
                )
                _model_backend = "parakeet"
                print("Modèle Parakeet chargé")
            else:
                from faster_whisper import WhisperModel

                require_files(required_model_files("whisper"))
                model = WhisperModel(
                    str(WHISPER_MODEL),
                    device="cpu",
                    compute_type="int8",
                    local_files_only=True,
                )
                _model_backend = "whisper"
                print("Modèle chargé")

        _schedule_unload()
        return model


def _schedule_unload() -> None:
    global _unload_timer, _last_used

    _last_used = time.monotonic()
    if _unload_timer is not None:
        _unload_timer.cancel()
    _unload_timer = threading.Timer(WHISPER_IDLE_SECONDS, _unload_if_idle)
    _unload_timer.daemon = True
    _unload_timer.start()


def _unload_if_idle() -> None:
    # Un timer déjà déclenché ne peut pas être annulé : on revérifie sous verrou.
    with _lock:
        if time.monotonic() - _last_used >= WHISPER_IDLE_SECONDS:
            unload()


def unload() -> None:
    """Libère le modèle STT ; le verrou évite de le retirer pendant une transcription."""
    global model, _model_backend, _unload_timer

    with _lock:
        if _unload_timer is not None:
            _unload_timer.cancel()
            _unload_timer = None
        if model is not None:
            label = "Parakeet" if _model_backend == "parakeet" else "Whisper"
            model = None
            _model_backend = None
            gc.collect()
            print(f"Modèle {label} déchargé (inactivité)")


def preload() -> None:
    """Recharge Whisper en arrière-plan ; une erreur réapparaîtra à la transcription."""
    if _lock.acquire(blocking=False):
        try:
            if model is not None:
                _schedule_unload()
                return
        finally:
            _lock.release()

    def load() -> None:
        try:
            _get_model()
        except (OSError, RuntimeError, ValueError, ImportError):
            pass

    threading.Thread(target=load, daemon=True).start()


def record_audio(
    stop_event: threading.Event | None = None,
    silence_duration: float | None = None,
) -> NDArray[np.float32] | None:
    if silence_duration is not None and (
        isinstance(silence_duration, bool)
        or not isinstance(silence_duration, (int, float))
        or not np.isfinite(silence_duration)
        or silence_duration <= 0
    ):
        raise ValueError("silence_duration doit être un nombre strictement positif.")
    if stop_event is not None and stop_event.is_set():
        return None
    target_silence_frames = (
        SILENCE_FRAMES
        if silence_duration is None
        else max(1, int(round(silence_duration / (CHUNK / RATE))))
    )
    frames = []
    pre_buffer = deque(maxlen=PRE_BUFFER_FRAMES)
    recording = False
    speech_frames = 0
    tracker = va.SilenceTracker()
    wait_frames = 0
    recording_frames = 0

    print("Listening...")

    with sd.InputStream(
        samplerate=RATE,
        channels=1,
        dtype="int16",
        blocksize=CHUNK
    ) as stream:

        while True:
            if stop_event is not None and stop_event.is_set():
                return None
            audio, overflowed = stream.read(CHUNK)
            if stop_event is not None and stop_event.is_set():
                return None

            if overflowed:
                raise AudioCaptureError(
                    "Le tampon audio a débordé ; la capture est incomplète."
                )

            # Copie du buffer audio
            audio = audio.copy()

            frame = audio.tobytes()

            speech_detected = va.is_speech(
                frame,
                RATE
            )

            # ==================================
            # ATTENTE DE PAROLE
            # ==================================

            if not recording:
                wait_frames += 1

                # Toujours conserver les dernières
                # 500 ms d'audio
                pre_buffer.append(audio)

                if speech_detected:

                    speech_frames += 1

                else:

                    speech_frames = 0

                # Parole confirmée
                if speech_frames >= START_SPEECH_FRAMES:

                    print("Recording started.")

                    recording = True

                    # IMPORTANT :
                    # récupérer tout le pré-buffer
                    frames.extend(
                        list(pre_buffer)
                    )
                    recording_frames = len(frames)

                    # Le compteur de silence repart de zéro
                    tracker = va.SilenceTracker()
                    tracker.speech_frames = speech_frames
                    tracker.speech_streak = speech_frames
                elif wait_frames >= MAX_WAIT_FOR_SPEECH_FRAMES:
                    print("Aucune parole détectée avant le délai maximal.")
                    return None

            # ==================================
            # ENREGISTREMENT
            # ==================================
            else:
                frames.append(audio)
                recording_frames += 1
                if tracker.update(speech_detected) >= target_silence_frames:
                    print(
                        "Silence detected, "
                        "stopping recording."
                    )
                    break

                if recording_frames >= MAX_RECORDING_FRAMES:
                    print("Durée maximale d'enregistrement atteinte.")
                    break

    # ==================================
    # AUDIO EN MÉMOIRE
    # ==================================

    if not frames:

        print("Aucun audio enregistré.")

        return None

    audio_data = np.concatenate(frames).reshape(-1).astype(np.float32) / 32768.0

    print(
        f"Durée : "
        f"{len(audio_data) / RATE:.2f}s"
    )

    return audio_data


def audio_transcription(audio: NDArray[np.float32]) -> str:
    with _lock:
        backend = get_stt_backend()
        loaded = _get_model()
        if backend == "parakeet":
            result = loaded.recognize(audio, sample_rate=RATE)
            text = result if isinstance(result, str) else " ".join(str(item) for item in result)
        else:
            segments = loaded.transcribe(
                audio,
                beam_size=5,
                language="fr",
                initial_prompt="Jarvis. Salut Jarvis.",
            )[0]
            text = "".join(segment.text for segment in segments)

        # Le délai d'inactivité repart de la fin de la transcription.
        _schedule_unload()

    return text.strip()


if __name__ == "__main__":

    audio = record_audio()

    if audio is not None:

        text = audio_transcription(audio)

        print(f"Vous : {text}")
