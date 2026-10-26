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
# INITIALISATION
# ============================================================

pygame.mixer.init()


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

def speak(text: str):

    print("🔊 JARVIS parle...")

    # Nom unique à chaque réponse
    filename = os.path.join(
        tempfile.gettempdir(),
        f"jarvis_{uuid.uuid4().hex}.mp3"
    )

    try:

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

    except Exception as e:

        print(f"❌ Erreur TTS : {e}")

    finally:

        # Libérer complètement le fichier
        pygame.mixer.music.stop()
        pygame.mixer.music.unload()

        # Supprimer le fichier temporaire
        try:
            os.remove(filename)
        except OSError:
            pass

    print("🔊 JARVIS a terminé.")
