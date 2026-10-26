import asyncio
import os
import tempfile
import uuid

import edge_tts
import pygame


# ============================================================
# CONFIGURATION
# ============================================================

VOICE = "fr-FR-HenriNeural"

# Vitesse de parole
RATE = "+5%"

# Voix légèrement plus grave
PITCH = "-3Hz"

# Volume
VOLUME = "+0%"


# ============================================================
# GÉNÉRATION AUDIO
# ============================================================

async def generate_audio(text: str, filename: str):

    communicate = edge_tts.Communicate(
        text,
        VOICE,
        rate=RATE,
        pitch=PITCH,
        volume=VOLUME
    )

    await communicate.save(filename)


# ============================================================
# FAIRE PARLER JARVIS
# ============================================================

def speak(text: str) -> bool:

    print("🔊 JARVIS parle...")

    # Nom unique à chaque réponse
    filename = os.path.join(
        tempfile.gettempdir(),
        f"jarvis_{uuid.uuid4().hex}.mp3"
    )

    succeeded = False

    try:
        if pygame.mixer.get_init() is None:
            pygame.mixer.init()

        # Génération de la voix
        asyncio.run(
            generate_audio(text, filename)
        )

        # Lecture
        pygame.mixer.music.load(filename)
        pygame.mixer.music.play()

        # Attendre la fin
        while pygame.mixer.music.get_busy():
            pygame.time.Clock().tick(20)

        succeeded = True
    except Exception as e:
        print(f"❌ Erreur TTS : {e}")

    finally:
        if pygame.mixer.get_init() is not None:
            try:
                pygame.mixer.music.stop()
                pygame.mixer.music.unload()
            except pygame.error as error:
                print(f"❌ Erreur de nettoyage audio : {error}")

        # Supprimer le fichier temporaire
        try:
            os.remove(filename)
        except OSError:
            pass

    print("🔊 JARVIS a terminé.")
    return succeeded
