from collections import deque
from collections.abc import Callable
from pathlib import Path
import threading
import time

import numpy as np
from numpy.typing import NDArray
import sounddevice as sd

from jarvis.config import WAKE_WORD_GAIN
from . import speech_to_text as stt
from . import text_to_speech as tts
from . import voice_activity as va

# ============================================================
# CONFIGURATION
# ============================================================

RATE = 16000
CHUNK = 1280  # 80 ms à 16 kHz
INPUT_GAIN = WAKE_WORD_GAIN

THRESHOLD = 0.5
DETECTION_PATIENCE = 2
RELEASE_THRESHOLD = 0.3
RELEASE_FRAMES = 5
COMMAND_PRE_BUFFER_SECONDS = 3
COMMAND_PAUSE_SECONDS = 3


# ============================================================
# CHEMIN DU MODÈLE
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[1]

WAKEWORD_PATHS = (
    BASE_DIR / "ww_models" / "Salut_Jarvisse_20260601_005854.onnx",
    BASE_DIR / "ww_models" / "jarvisse_rung3_quarter_20260916_004416.onnx",
)
MODEL_NAMES = tuple(path.stem for path in WAKEWORD_PATHS)


class WakeWordGate:
    def __init__(self):
        self.armed = True
        self.low_score_frames = 0

    def reset(self):
        self.armed = True
        self.low_score_frames = 0

    def update(self, prediction_score: float, raw_score: float) -> bool:
        if not self.armed:
            if raw_score <= RELEASE_THRESHOLD:
                self.low_score_frames += 1

                if self.low_score_frames >= RELEASE_FRAMES:
                    self.armed = True
                    self.low_score_frames = 0
            else:
                self.low_score_frames = 0

            return False

        if prediction_score >= THRESHOLD:
            self.armed = False
            self.low_score_frames = 0
            return True

        return False


class WakeWordError(RuntimeError):
    pass


_wake_word_gate = WakeWordGate()
_model = None
_last_capture_ms: float | None = None
_capture_lock = threading.Lock()


def consume_last_capture_ms() -> float | None:
    """Retourne la durée de capture post-réveil (ms) du dernier tour et la réinitialise."""
    global _last_capture_ms
    with _capture_lock:
        value = _last_capture_ms
        _last_capture_ms = None
        return value


def to_pcm16(audio: NDArray[np.float32], gain: float) -> NDArray[np.int16]:
    if not np.isfinite(audio).all() or not np.isfinite(gain) or not 1 <= gain <= 8:
        raise ValueError("Audio non fini ou gain hors de l'intervalle [1, 8].")
    return (np.clip(audio * gain, -1.0, 1.0) * 32767).astype(np.int16)


def _get_model():
    global _model

    if _model is None:
        for path in WAKEWORD_PATHS:
            if not path.is_file() or path.stat().st_size == 0:
                raise FileNotFoundError(
                    f"Modèle wake word absent ou vide : {path}"
                )

        from openwakeword.model import Model

        _model = Model(wakeword_model_paths=[str(path) for path in WAKEWORD_PATHS])
        print("Modèles wake word chargés : Salut Jarvis et Jarvis !")

    return _model


def prediction_scores(model, audio: NDArray[np.int16]) -> tuple[float, float]:
    prediction = model.predict(
        audio, patience={name: DETECTION_PATIENCE for name in MODEL_NAMES},
        threshold={name: THRESHOLD for name in MODEL_NAMES},
    )
    return (
        max(float(prediction[name]) for name in MODEL_NAMES),
        max(float(model.prediction_buffer[name][-1]) for name in MODEL_NAMES),
    )


def _detect(model, audio: NDArray[np.int16]) -> bool:
    return _wake_word_gate.update(*prediction_scores(model, audio))


def record_command(
    stop_event: threading.Event | None = None,
    pause_event: threading.Event | None = None,
    on_wake: Callable[[], None] | None = None,
    alert_event: threading.Event | None = None,
) -> NDArray[np.float32] | None:
    """Attend le wake word puis capture sa suite sans interrompre le flux micro."""
    if stop_event is not None and stop_event.is_set():
        return None
    if pause_event is not None and pause_event.is_set():
        return None
    if alert_event is not None and alert_event.is_set():
        return None
    model = _get_model()
    pre_frames = int(COMMAND_PRE_BUFFER_SECONDS * RATE / stt.CHUNK)
    grace_frames = int(COMMAND_PAUSE_SECONDS * RATE / stt.CHUNK)
    pre_buffer = deque(maxlen=pre_frames)
    model_frames = []
    frames = []
    detected = False
    wake_at: float | None = None
    after_wake = silence_frames = 0
    print('\n🎙️ En attente de "Jarvis" ou "Salut Jarvis" suivi de votre demande...')
    with sd.InputStream(
        samplerate=RATE, channels=1, dtype="int16", blocksize=stt.CHUNK,
    ) as stream:
        while True:
            if stop_event is not None and stop_event.is_set():
                return None
            if not detected and pause_event is not None and pause_event.is_set():
                return None
            if not detected and alert_event is not None and alert_event.is_set():
                return None
            audio, overflowed = stream.read(stt.CHUNK)
            if stop_event is not None and stop_event.is_set():
                return None
            if not detected and pause_event is not None and pause_event.is_set():
                return None
            if not detected and alert_event is not None and alert_event.is_set():
                return None
            if overflowed:
                raise stt.AudioCaptureError(
                    "Le tampon audio a débordé ; la demande est incomplète."
                )
            audio = audio.copy()
            if not detected:
                pre_buffer.append(audio)
                model_frames.append(audio)
                if len(model_frames) * stt.CHUNK < CHUNK:
                    continue
                samples = np.concatenate(model_frames).reshape(-1).astype(np.float32) / 32768.0
                model_frames.clear()
                try:
                    detected = _detect(model, to_pcm16(samples, INPUT_GAIN))
                except (ValueError, RuntimeError, KeyError) as error:
                    raise WakeWordError(f"Erreur de détection : {error}") from error
                if detected:
                    wake_at = time.perf_counter()
                    frames.extend(pre_buffer)
                    stt.preload()
                    tts.play_wake_sound()
                    if on_wake is not None:
                        on_wake()
                    print("Wake word détecté, poursuivez votre demande.")
                continue

            frames.append(audio)
            after_wake += 1
            if va.is_speech(audio.tobytes(), RATE):
                silence_frames = 0
            else:
                silence_frames += 1
            if len(frames) >= stt.MAX_RECORDING_FRAMES:
                print("Durée maximale d'enregistrement atteinte.")
                break
            if after_wake >= grace_frames and silence_frames >= stt.SILENCE_FRAMES:
                break
    if wake_at is not None:
        duration_ms = round(max(0.0, (time.perf_counter() - wake_at) * 1000.0), 1)
        with _capture_lock:
            _last_capture_ms = duration_ms
    return np.concatenate(frames).reshape(-1).astype(np.float32) / 32768.0


# ============================================================
# ATTENDRE LE WAKE WORD
# ============================================================

def wait_for_wake_word():

    detected = False
    callback_error = None
    wake_word_model = _get_model()

    print()
    print('🎙️ En attente de "Jarvis" ou "Salut Jarvis"...')

    def callback(indata, _frames, _time_info, status):

        nonlocal detected
        nonlocal callback_error

        if detected or callback_error is not None:
            return

        if status:
            print(status)

        try:
            audio = to_pcm16(indata[:, 0], INPUT_GAIN)
            if _detect(wake_word_model, audio):
                print()
                print("================================")
                print("⚡ JARVIS DÉTECTÉ !")
                print("================================")
                print()

                detected = True
        except Exception as error:
            callback_error = error

    with sd.InputStream(
        samplerate=RATE,
        channels=1,
        dtype="float32",
        blocksize=CHUNK,
        callback=callback
    ):

        while not detected:
            sd.sleep(100)
            if callback_error is not None:
                raise WakeWordError(
                    f"Erreur pendant la détection du wake word : {callback_error}"
                ) from callback_error

    return True


# ============================================================
# TEST DIRECT
# ============================================================

if __name__ == "__main__":

    while True:

        wait_for_wake_word()

        print("🚀 JARVIS ACTIVÉ !")
        print("Le cerveau peut maintenant prendre la main.")

        # Pour le moment, on retourne en veille.
        print("💤 Retour en veille...")