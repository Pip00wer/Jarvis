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
COMMAND_PRE_BUFFER_SECONDS = 0.4
COMMAND_PAUSE_SECONDS = 3
POST_WAKE_SETTLE_SECONDS = 0.14
POST_WAKE_PAUSE_DROP_FRAMES = 3
COMMAND_SHORT_SILENCE_SECONDS = 0.8
COMMAND_LONG_SILENCE_SECONDS = 1.0
COMMAND_LONG_SPEECH_SECONDS = 2.0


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
    settle_frames = int(round(POST_WAKE_SETTLE_SECONDS * RATE / stt.CHUNK))
    short_silence_frames = max(1, int(round(COMMAND_SHORT_SILENCE_SECONDS * RATE / stt.CHUNK)))
    long_silence_frames = max(
        short_silence_frames,
        int(round(COMMAND_LONG_SILENCE_SECONDS * RATE / stt.CHUNK)),
    )
    long_speech_frames = int(round(COMMAND_LONG_SPEECH_SECONDS * RATE / stt.CHUNK))
    pre_buffer = deque(maxlen=pre_frames)
    pre_frames_kept: list[NDArray[np.int16]] = []
    model_frames = []
    frames = []
    detected = False
    wake_at: float | None = None
    after_wake = 0
    idle_silence_frames = 0
    post_wake_speech_streak = 0
    command_started = False
    stop_reason = "inconnu"
    tracker = va.SilenceTracker()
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
                    pre_frames_kept = list(pre_buffer)
                    stt.preload()
                    tts.play_wake_sound()
                    if on_wake is not None:
                        on_wake()
                    print("Wake word détecté, poursuivez votre demande.")
                continue

            frames.append(audio)
            after_wake += 1
            speech_detected = va.is_speech(audio.tobytes(), RATE)
            if after_wake <= settle_frames:
                if speech_detected:
                    idle_silence_frames = 0
                else:
                    idle_silence_frames += 1
            elif not command_started:
                if speech_detected:
                    post_wake_speech_streak += 1
                    idle_silence_frames = 0
                    if post_wake_speech_streak >= va.START_SPEECH_FRAMES:
                        command_started = True
                        tracker.speech_frames = post_wake_speech_streak
                        tracker.speech_streak = post_wake_speech_streak
                        tracker.silence_frames = 0
                else:
                    post_wake_speech_streak = 0
                    idle_silence_frames += 1
            else:
                tracker.update(speech_detected)
            if not command_started and idle_silence_frames >= POST_WAKE_PAUSE_DROP_FRAMES:
                pre_frames_kept.clear()
            if len(pre_frames_kept) + len(frames) >= stt.MAX_RECORDING_FRAMES:
                stop_reason = "max"
                print("Durée maximale d'enregistrement atteinte.")
                break
            if command_started:
                target_silence_frames = (
                    long_silence_frames
                    if tracker.speech_frames > long_speech_frames
                    else short_silence_frames
                )
                if tracker.silence_frames >= target_silence_frames:
                    stop_reason = (
                        "silence_long"
                        if tracker.speech_frames > long_speech_frames
                        else "silence_court"
                    )
                    break
            elif after_wake >= grace_frames and idle_silence_frames >= short_silence_frames:
                stop_reason = "grace"
                break
    if wake_at is not None:
        duration_ms = round(max(0.0, (time.perf_counter() - wake_at) * 1000.0), 1)
        with _capture_lock:
            _last_capture_ms = duration_ms
        post_wake_audio_s = after_wake * stt.CHUNK / RATE
        speech_s = tracker.speech_frames * stt.CHUNK / RATE
        print(
            f"Capture post-réveil : {post_wake_audio_s:.2f}s audio "
            f"(mur {duration_ms / 1000.0:.2f}s, parole={speech_s:.2f}s, "
            f"arrêt={stop_reason})"
        )
    captured = pre_frames_kept + frames
    return np.concatenate(captured).reshape(-1).astype(np.float32) / 32768.0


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