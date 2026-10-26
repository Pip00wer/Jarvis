from pathlib import Path

import numpy as np
import sounddevice as sd
from openwakeword.model import Model


# ============================================================
# CONFIGURATION
# ============================================================

RATE = 16000
CHUNK = 1280  # 80 ms à 16 kHz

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

_wake_word_armed = True
_low_score_frames = 0


# ============================================================
# CHARGEMENT DU MODÈLE
# ============================================================

if not WAKEWORD_PATH.exists():
    raise FileNotFoundError(
        f"Modèle wake word introuvable : {WAKEWORD_PATH}"
    )

model = Model(
    wakeword_model_paths=[str(WAKEWORD_PATH)]
)

print("Modèle wake word chargé !")


# ============================================================
# ATTENDRE LE WAKE WORD
# ============================================================

def wait_for_wake_word():

    detected = False

    print()
    print('🎙️ En attente de "Salut Jarvis"...')

    def callback(indata, frames, time_info, status):

        nonlocal detected
        global _wake_word_armed, _low_score_frames

        if detected:
            return

        if status:
            print(status)

        # Conversion float32 -> int16
        audio = (
            indata[:, 0] * 32767
        ).astype(np.int16)

        prediction = model.predict(
            audio,
            patience={MODEL_NAME: DETECTION_PATIENCE},
            threshold={MODEL_NAME: THRESHOLD},
        )
        # patience masque les scores faibles dans prediction; le buffer garde le score brut.
        raw_score = model.prediction_buffer[MODEL_NAME][-1]

        if not _wake_word_armed:
            if raw_score <= RELEASE_THRESHOLD:
                _low_score_frames += 1

                if _low_score_frames >= RELEASE_FRAMES:
                    _wake_word_armed = True
                    _low_score_frames = 0
            else:
                _low_score_frames = 0

            return

        if prediction[MODEL_NAME] >= THRESHOLD:
            print()
            print("================================")
            print("⚡ SALUT JARVIS DÉTECTÉ !")
            print("================================")
            print()

            detected = True
            _wake_word_armed = False
            _low_score_frames = 0

    with sd.InputStream(
        samplerate=RATE,
        channels=1,
        dtype="float32",
        blocksize=CHUNK,
        callback=callback
    ):

        while not detected:
            sd.sleep(100)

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