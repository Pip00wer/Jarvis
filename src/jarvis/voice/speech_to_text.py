import os
from collections import deque

import numpy as np
import sounddevice as sd
from scipy.io.wavfile import write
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

MAX_WAIT_FOR_SPEECH = 10.0
MAX_WAIT_FOR_SPEECH_FRAMES = int(MAX_WAIT_FOR_SPEECH / 0.02)
MAX_RECORDING_DURATION = 20.0
MAX_RECORDING_FRAMES = int(MAX_RECORDING_DURATION / 0.02)

model = None


class AudioCaptureError(RuntimeError):
    pass


def _get_model():
    global model

    if model is None:
        from faster_whisper import WhisperModel

        model = WhisperModel(
            "small",
            device="cpu",
            compute_type="int8"
        )
        print("Modèle chargé")

    return model


def record_audio(filename: str) -> str | None:
    frames = []
    pre_buffer = deque(maxlen=PRE_BUFFER_FRAMES)
    recording = False
    speech_frames = 0
    silence_frames = 0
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
            audio, overflowed = stream.read(CHUNK)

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
                    silence_frames = 0
                elif wait_frames >= MAX_WAIT_FOR_SPEECH_FRAMES:
                    print("Aucune parole détectée avant le délai maximal.")
                    return None

            # ==================================
            # ENREGISTREMENT
            # ==================================
            else:
                frames.append(audio)
                recording_frames += 1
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

                if recording_frames >= MAX_RECORDING_FRAMES:
                    print("Durée maximale d'enregistrement atteinte.")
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


def audio_transcription(filename: str) -> str:
    segments = _get_model().transcribe(
        filename,
        beam_size=5,
        language="fr"
    )[0]

    text = ""

    for segment in segments:

        text += segment.text

    return text.strip()


if __name__ == "__main__":

    audio = record_audio("test")

    if audio:

        text = audio_transcription(audio)

        print(f"Vous : {text}")