from contextlib import redirect_stdout
from io import BytesIO
from io import StringIO
import os
import socket
from time import perf_counter
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch
import wave

import numpy as np
from scipy.signal import resample_poly

from jarvis.voice import speech_to_text as stt
from jarvis.voice import text_to_speech as tts
from jarvis.voice import wake_word


@skipUnless(
    os.environ.get("JARVIS_TEST_LOCAL_MODELS") == "1",
    "Activer JARVIS_TEST_LOCAL_MODELS=1 après préparation des modèles.",
)
class LocalModelsTests(TestCase):
    def synthesize(self, text):
        audio = BytesIO()
        with wave.open(audio, "wb") as output:
            tts._get_voice().synthesize_wav(text, output)
        with wave.open(BytesIO(audio.getvalue())) as wav:
            rate = wav.getframerate()
            pcm = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
        samples = pcm.astype(np.float32) / 32768.0
        return resample_poly(samples, stt.RATE, rate).astype(np.float32)

    def test_real_models_work_with_network_connections_forbidden(self):
        phrase = "Bonjour. Ma voix fonctionne sur cet ordinateur sans Internet."
        with (
            patch("socket.socket.connect", side_effect=AssertionError("Réseau interdit")),
            patch("socket.create_connection", side_effect=AssertionError("Réseau interdit")),
        ):
            start = perf_counter()
            voice = tts._get_voice()
            loaded = perf_counter()
            audio = BytesIO()
            with wave.open(audio, "wb") as output:
                voice.synthesize_wav(phrase, output)
            synthesized = perf_counter()
            with wave.open(BytesIO(audio.getvalue())) as wav:
                self.assertEqual(wav.getnchannels(), 1)
                self.assertEqual(wav.getsampwidth(), 2)
                rate = wav.getframerate()
                pcm = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
            samples = pcm.astype(np.float32) / 32768.0
            samples = resample_poly(samples, stt.RATE, rate).astype(np.float32)
            self.assertGreater(samples.size, 0)
            self.assertGreater(np.max(np.abs(samples)), 0.01)
            text = stt.audio_transcription(samples)
            self.assertIn("bonjour", text.lower())
            self.assertIn("internet", text.lower())
            model = wake_word._get_model()
            result = model.predict(np.zeros(wake_word.CHUNK, dtype=np.int16))
            self.assertIn(wake_word.MODEL_NAME, result)
            print(
                f"Modèles réels hors réseau : chargement Piper {loaded - start:.2f}s, "
                f"synthèse {synthesized - loaded:.2f}s ; transcription : {text}"
            )

    def test_real_playback_with_virtual_audio_output(self):
        tts.close()
        with (
            patch.dict(os.environ, {"SDL_AUDIODRIVER": "dummy"}),
            patch("socket.socket.connect", side_effect=AssertionError("Réseau interdit")),
            patch("socket.create_connection", side_effect=AssertionError("Réseau interdit")),
        ):
            try:
                self.assertTrue(tts.speak("Jarvis est prêt."))
            finally:
                tts.close()

    def test_confirmation_with_real_french_transcription_without_network(self):
        from jarvis import main

        with (
            patch("socket.socket.connect", side_effect=AssertionError("Réseau interdit")),
            patch("socket.create_connection", side_effect=AssertionError("Réseau interdit")),
            patch.object(main, "_say"),
        ):
            for text, accepted in (("Oui.", True), ("Non.", False)):
                with self.subTest(text=text):
                    audio = self.synthesize(text)
                    with patch.object(main.stt, "record_audio", return_value=audio):
                        self.assertEqual(main._confirm_application("Test"), accepted)

    @skipUnless(
        os.environ.get("JARVIS_TEST_OLLAMA") == "1",
        "Activer aussi JARVIS_TEST_OLLAMA=1 avec Ollama local disponible.",
    )
    def test_orchestrator_with_real_models_and_loopback_only(self):
        from jarvis import main

        connect = socket.socket.connect
        resolve = socket.getaddrinfo
        connections = []

        def local_connect(sock, address):
            self.assertEqual(address[0], "127.0.0.1", "Connexion non locale interdite")
            connections.append(address)
            return connect(sock, address)

        def local_resolve(host, *args, **kwargs):
            self.assertEqual(host, "127.0.0.1", "Résolution non locale interdite")
            return resolve(host, *args, **kwargs)

        output = StringIO()
        open_application = Mock(side_effect=AssertionError("Lancement interdit dans ce test"))
        tts.close()
        with (
            patch.dict(os.environ, {"SDL_AUDIODRIVER": "dummy"}),
            patch("socket.socket.connect", new=local_connect),
            patch("socket.getaddrinfo", new=local_resolve),
            patch.object(main.sd, "check_input_settings"),
            patch.object(main.wake_word, "wait_for_wake_word",
                         side_effect=[None, KeyboardInterrupt]),
            patch.object(main.stt, "record_audio") as capture,
            patch.dict(main.available_functions, {
                "open_application": open_application,
            }),
            redirect_stdout(output),
        ):
            capture.return_value = self.synthesize("Dis simplement bonjour.")
            self.assertEqual(main.main(), 0, output.getvalue())
        capture.assert_called_once_with()
        open_application.assert_not_called()
        self.assertIn("JARVIS :", output.getvalue())
        self.assertGreaterEqual(len(connections), 2)
        print("Orchestrateur réel validé : STT, Ollama en loopback et TTS ; audio virtuel.")
