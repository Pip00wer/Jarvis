from io import BytesIO
import wave

from piper import PiperVoice
import pygame

from jarvis.config import PIPER_CONFIG, PIPER_MODEL, require_files
from jarvis.voice import INFERENCE_ERRORS


_voice: PiperVoice | None = None


class TextToSpeechError(RuntimeError):
    pass


def _get_voice() -> PiperVoice:
    global _voice

    if _voice is None:
        require_files((PIPER_MODEL, PIPER_CONFIG))
        _voice = PiperVoice.load(PIPER_MODEL, config_path=PIPER_CONFIG, use_cuda=False)

    return _voice


def initialize() -> None:
    _get_voice()
    if pygame.mixer.get_init() is None:
        pygame.mixer.init()


def close() -> None:
    if pygame.mixer.get_init() is not None:
        pygame.mixer.quit()


def speak(text: str) -> bool:
    if not text.strip():
        print("Erreur TTS : texte vide.")
        return False

    succeeded = False
    with BytesIO() as audio:
        try:
            initialize()
            voice = _get_voice()
            with wave.open(audio, "wb") as wav_file:
                # Un en-tête valide évite de masquer une erreur d'inférence à la fermeture.
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(voice.config.sample_rate)
                voice.synthesize_wav(text, wav_file)
            audio.seek(0)
            with wave.open(audio, "rb") as wav_file:
                if wav_file.getnframes() == 0:
                    raise TextToSpeechError("La synthèse n'a produit aucun échantillon audio.")
            audio.seek(0)
            pygame.mixer.music.load(audio, "wav")
            pygame.mixer.music.play()
            clock = pygame.time.Clock()
            while pygame.mixer.music.get_busy():
                clock.tick(20)
            succeeded = True
        except (OSError, ValueError, KeyError, RuntimeError, wave.Error,
                pygame.error, *INFERENCE_ERRORS) as error:
            print(f"Erreur TTS locale : {error}")
        finally:
            if pygame.mixer.get_init() is not None:
                try:
                    pygame.mixer.music.stop()
                    pygame.mixer.music.unload()
                except pygame.error as error:
                    print(f"Erreur de nettoyage audio : {error}")
                    succeeded = False

    return succeeded
