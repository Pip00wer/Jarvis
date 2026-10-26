import os
from collections import deque

import numpy as np
import sounddevice as sd
from scipy.io.wavfile import write
from faster_whisper import WhisperModel
from . import voice_activity as va


RATE = 16000
CHUNK = 320  # 20 ms

# Temps de silence avant d'arrêter
SILENCE_DURATION = 1.5
SILENCE_FRAMES = int(SILENCE_DURATION / 0.02)

# Audio conservé AVANT la détection de parole
PRE_BUFFER_DURATION = 0.5
PRE_BUFFER_FRAMES = int(PRE_BUFFER_DURATION / 0.02)

# Nombre de frames consécutives nécessaires
# pour confirmer que quelqu'un parle
START_SPEECH_FRAMES = 3


model = WhisperModel(
    "small",
    device="cpu",
    compute_type="int8"
)

print("Modèle chargé")


def record_audio(filename):

    frames = []

    pre_buffer = deque(
        maxlen=PRE_BUFFER_FRAMES
    )

    recording = False

    speech_frames = 0
    silence_frames = 0

    print("Listening...")

    with sd.InputStream(
        samplerate=RATE,
        channels=1,
        dtype="int16",
        blocksize=CHUNK
    ) as stream:

        while True:

            audio, overflowed = stream.read(CHUNK)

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

                    # Le compteur de silence repart de zéro
                    silence_frames = 0

            # ==================================
            # ENREGISTREMENT
            # ==================================

            else:

                frames.append(audio)

                if speech_detected:

                    silence_frames = 0

                else:

                    silence_frames += 1

                    if silence_frames >= SILENCE_FRAMES:

                        print(
                            "Silence detected, "
                            "stopping recording."
                        )

                        break

    # ==================================
    # SAUVEGARDE
    # ==================================

    if not frames:

        print("Aucun audio enregistré.")

        return None

    audio_data = np.concatenate(frames)

    os.makedirs(
        "voice",
        exist_ok=True
    )

    filepath = os.path.join(
        "voice",
        filename + ".wav"
    )

    write(
        filepath,
        RATE,
        audio_data
    )

    print(
        f"Audio enregistré : {filepath}"
    )

    print(
        f"Durée : "
        f"{len(audio_data) / RATE:.2f}s"
    )

    return filepath


def audio_transcription(filename):

    segments, info = model.transcribe(
        filename,
        beam_size=5,
        language="fr"
    )

    text = ""

    for segment in segments:

        text += segment.text

    return text.strip()


if __name__ == "__main__":

    audio = record_audio("test")

    if audio:

        text = audio_transcription(audio)

        print(f"Vous : {text}")