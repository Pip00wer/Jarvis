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
START_SPEECH_FRAMES = 3
SPEECH_RESUME_FRAMES = 2


class SilenceTracker:
    """Suit les trames de parole et de silence en ignorant les clics isolés de 20 ms."""

    def __init__(self, resume_frames: int = SPEECH_RESUME_FRAMES) -> None:
        if resume_frames < 1:
            raise ValueError("resume_frames doit être >= 1.")
        self.resume_frames = resume_frames
        self.silence_frames = 0
        self.speech_streak = 0
        self.speech_frames = 0

    def update(self, is_speech_frame: bool) -> int:
        if is_speech_frame:
            self.speech_streak += 1
            if self.silence_frames == 0:
                self.speech_frames += 1
            elif self.speech_streak >= self.resume_frames:
                self.silence_frames = 0
                self.speech_frames += self.speech_streak
        else:
            self.speech_streak = 0
            self.silence_frames += 1
        return self.silence_frames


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