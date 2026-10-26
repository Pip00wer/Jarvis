import math
import struct
import webrtcvad


# =========================
# Configuration
# =========================

RATE = 16000
CHUNK = 320  # 20 ms

# WebRTC VAD
vad = webrtcvad.Vad()
vad.set_mode(1)

# Seuil de volume
RMS_THRESHOLD = 50


# =========================
# Calcul du volume
# =========================

def get_rms(frame: bytes) -> float:
    """
    Calcule le niveau RMS d'une frame audio.
    """

    count = len(frame) // 2

    if count == 0:
        return 0

    samples = struct.unpack(
        f"{count}h",
        frame
    )

    sum_squares = 0

    for sample in samples:
        normalized = sample / 32768.0
        sum_squares += normalized * normalized

    rms = math.sqrt(
        sum_squares / count
    )

    return rms * 1000


# =========================
# Détection de parole
# =========================

def is_speech(
    frame: bytes,
    sample_rate: int = RATE
) -> bool:

    # Niveau sonore
    rms = get_rms(frame)

    # Si le son est trop faible,
    # on considère directement que c'est du silence.
    if rms < RMS_THRESHOLD:
        return False

    # Vérification WebRTC
    return vad.is_speech(
        frame,
        sample_rate
    )