from pathlib import Path

import numpy as np
from numpy.typing import NDArray
import sounddevice as sd


# ============================================================
# CONFIGURATION
# ============================================================

RATE = 16000
CHUNK = 1280  # 80 ms à 16 kHz
INPUT_GAIN = 2.5

THRESHOLD = 0.5
DETECTION_PATIENCE = 2
RELEASE_THRESHOLD = 0.3
RELEASE_FRAMES = 5


# ============================================================
# CHEMIN DU MODÈLE
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[1]

WAKEWORD_PATH = (
    BASE_DIR
    / "ww_models"
    / "Salut_Jarvisse_20260601_005854.onnx"
)
MODEL_NAME = WAKEWORD_PATH.stem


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


def to_pcm16(audio: NDArray[np.float32], gain: float) -> NDArray[np.int16]:
    if not np.isfinite(audio).all() or not np.isfinite(gain) or not 1 <= gain <= 8:
        raise ValueError("Audio non fini ou gain hors de l'intervalle [1, 8].")
    return (np.clip(audio * gain, -1.0, 1.0) * 32767).astype(np.int16)


def _get_model():
    global _model

    if _model is None:
        if not WAKEWORD_PATH.exists():
            raise FileNotFoundError(
                f"Modèle wake word introuvable : {WAKEWORD_PATH}"
            )

        from openwakeword.model import Model

        _model = Model(wakeword_model_paths=[str(WAKEWORD_PATH)])
        print("Modèle wake word chargé !")

    return _model


# ============================================================
# ATTENDRE LE WAKE WORD
# ============================================================

def wait_for_wake_word():

    detected = False
    callback_error = None
    wake_word_model = _get_model()

    print()
    print('🎙️ En attente de "Salut Jarvis"...')

    def callback(indata, _frames, _time_info, status):

        nonlocal detected
        nonlocal callback_error

        if detected or callback_error is not None:
            return

        if status:
            print(status)

        try:
            audio = to_pcm16(indata[:, 0], INPUT_GAIN)
            prediction = wake_word_model.predict(
                audio,
                patience={MODEL_NAME: DETECTION_PATIENCE},
                threshold={MODEL_NAME: THRESHOLD},
            )
            # patience masque les scores faibles dans prediction; le buffer garde le score brut.
            raw_score = wake_word_model.prediction_buffer[MODEL_NAME][-1]

            if _wake_word_gate.update(prediction[MODEL_NAME], raw_score):
                print()
                print("================================")
                print("⚡ SALUT JARVIS DÉTECTÉ !")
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