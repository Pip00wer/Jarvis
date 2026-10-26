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

# Après une détection, on ignore le wake word
# pendant quelques secondes.
COOLDOWN = 3.0


# ============================================================
# CHEMIN DU MODÈLE
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[1]

WAKEWORD_PATH = (
    BASE_DIR
    / "ww_models"
    / "Salut_Jarvisse_20260601_005854.onnx"
)


# ============================================================
# CHARGEMENT DU MODÈLE
# ============================================================

if not WAKEWORD_PATH.exists():
    raise FileNotFoundError(
        f"Modèle wake word introuvable : {WAKEWORD_PATH}"
    )

model = Model(
    wakeword_models=[str(WAKEWORD_PATH)],
    inference_framework="onnx"
)

print("Modèle wake word chargé !")


# ============================================================
# ATTENDRE LE WAKE WORD
# ============================================================

def wait_for_wake_word():

    detected = False
    cooldown_remaining = 0

    print()
    print('🎙️ En attente de "Salut Jarvis"...')

    def callback(indata, frames, time_info, status):

        nonlocal detected
        nonlocal cooldown_remaining

        if status:
            print(status)

        # Si on vient de détecter le wake word,
        # on ignore les prochaines fenêtres.
        if cooldown_remaining > 0:
            cooldown_remaining -= 1
            return

        # Conversion float32 -> int16
        audio = (
            indata[:, 0] * 32767
        ).astype(np.int16)

        prediction = model.predict(audio)

        for name, score in prediction.items():

            if score >= THRESHOLD:

                print()
                print("================================")
                print("⚡ SALUT JARVIS DÉTECTÉ !")
                print("================================")
                print()

                detected = True

                # Environ 3 secondes de blocage
                cooldown_remaining = int(
                    COOLDOWN * RATE / CHUNK
                )

                return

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