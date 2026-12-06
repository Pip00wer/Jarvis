from contextlib import redirect_stdout
from io import BytesIO
from io import StringIO
import os
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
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
    def test_spoken_dates_survive_real_french_transcription_without_network(self):
        from datetime import date
        from jarvis.tools import notes

        with (
            patch("socket.socket.connect", side_effect=AssertionError("Réseau interdit")),
            patch("socket.create_connection", side_effect=AssertionError("Réseau interdit")),
            patch.object(notes, "local_today", return_value=date(2026, 10, 27)),
        ):
            for phrase, expression, expected in (
                ("Ajoute une tâche pour le trois novembre : appeler Lucie.",
                 "3 novembre", date(2026, 11, 3)),
                ("Ajoute une tâche pour vendredi prochain : ranger le bureau.",
                 "vendredi prochain", date(2026, 11, 6)),
            ):
                with self.subTest(expression=expression):
                    transcript = stt.audio_transcription(self.synthesize(phrase))
                    self.assertTrue(notes.contains_due_date(transcript, expression), transcript)
                    self.assertEqual(notes.resolve_due_date(expression), expected)

    def test_native_application_session_volume_uses_a_private_silent_session(self):
        import ctypes
        from uuid import uuid4
        from jarvis.tools import media

        with media._device_interface("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F") as manager:
            session_id = media._GUID.parse(str(uuid4()))
            pointer = ctypes.c_void_p()
            try:
                # GUID unique : ne touche aucune session personnelle, même Python.
                media._com_call(manager, 4, (
                    ctypes.POINTER(media._GUID), media.wintypes.DWORD,
                    ctypes.POINTER(ctypes.c_void_p),
                ), ctypes.byref(session_id), 0, ctypes.byref(pointer))
                volume = media._SessionVolume(pointer)
                self.assertIn("25 %", media._apply_volume(volume, "set", 25))
                self.assertIn("12 %", media._apply_volume(volume, "scale", 0.5))
                self.assertEqual(media._apply_volume(volume, "mute", 10), "Son coupé.")
                self.assertTrue(volume.is_muted())
                self.assertEqual(media._apply_volume(volume, "unmute", 10), "Son rétabli.")
            finally:
                media._release(pointer)

    def test_native_media_commands_target_only_a_private_test_window(self):
        from uuid import uuid4
        import win32api
        import win32gui
        from jarvis.tools import media

        received = []

        def procedure(window, message, wparam, lparam):
            if message == 0x0319:
                received.append((lparam >> 16) & 0x0FFF)
                return 1
            return win32gui.DefWindowProc(window, message, wparam, lparam)

        window_class = win32gui.WNDCLASS()
        window_class.hInstance = win32api.GetModuleHandle(None)
        window_class.lpszClassName = f"JarvisMediaTest_{uuid4().hex}"
        window_class.lpfnWndProc = procedure
        atom = win32gui.RegisterClass(window_class)
        window = None
        try:
            window = win32gui.CreateWindowEx(
                0, atom, "Jarvis media test", 0, 0, 0, 0, 0,
                0, 0, window_class.hInstance, None,
            )
            with patch.object(media.win32gui, "GetForegroundWindow", return_value=window):
                for action in ("play", "pause", "play_pause", "next", "previous"):
                    self.assertIn("envoyée", media.control_playback(action))
            self.assertEqual(received, [46, 47, 14, 11, 12])
            self.assertTrue(win32gui.IsWindow(media._shell_window()))
            native_send = win32gui.SendMessageTimeout

            def send_with_access_denied(target, *arguments):
                if target == -1:
                    raise media.pywintypes.error(5, "SendMessageTimeout", "Access denied")
                self.assertEqual(target, window)
                return native_send(target, *arguments)

            with (
                patch.object(media.win32gui, "GetForegroundWindow", return_value=-1),
                patch.object(media, "_shell_window", return_value=window),
                patch.object(media.win32gui, "SendMessageTimeout",
                             side_effect=send_with_access_denied),
            ):
                self.assertIn("envoyée", media.control_playback("pause"))
                self.assertIn("envoyée", media.control_playback("next"))
            self.assertEqual(received, [46, 47, 14, 11, 12, 47, 11])
        finally:
            if window is not None:
                win32gui.DestroyWindow(window)
            win32gui.UnregisterClass(atom, window_class.hInstance)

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
            self.assertEqual(set(result), set(wake_word.MODEL_NAMES))
            print(
                f"Modèles réels hors réseau : chargement Piper {loaded - start:.2f}s, "
                f"synthèse {synthesized - loaded:.2f}s ; transcription : {text}"
            )

    def test_whisper_unloads_and_reloads_locally_without_network(self):
        audio = self.synthesize("Bonjour Jarvis.")
        stt.unload()
        with (
            patch.dict(os.environ, {"JARVIS_STT_BACKEND": "whisper"}),
            patch("socket.socket.connect", side_effect=AssertionError("Réseau interdit")),
            patch("socket.create_connection", side_effect=AssertionError("Réseau interdit")),
        ):
            self.assertIsNotNone(stt._get_model())
            stt.unload()
            self.assertIsNone(stt.model)
            self.assertIsNone(stt._unload_timer)
            start = perf_counter()
            transcript = stt.audio_transcription(audio)
            elapsed = perf_counter() - start
            self.assertIsNotNone(stt.model)
            self.assertIn("bonjour", transcript.lower())
            print(f"Whisper déchargé puis rechargé hors réseau en {elapsed:.2f}s : {transcript}")

    def test_parakeet_transcribes_and_unloads_locally_without_network(self):
        from jarvis.config import PARAKEET_FILES, PARAKEET_MODEL

        if not all((PARAKEET_MODEL / name).is_file() and (PARAKEET_MODEL / name).stat().st_size for name in PARAKEET_FILES):
            self.skipTest("Modèle Parakeet TDT 0.6B v3 non préparé localement")

        audio = self.synthesize("Bonjour Jarvis.")
        stt.unload()
        with (
            patch.dict(os.environ, {"JARVIS_STT_BACKEND": "parakeet"}),
            patch("socket.socket.connect", side_effect=AssertionError("Réseau interdit")),
            patch("socket.create_connection", side_effect=AssertionError("Réseau interdit")),
        ):
            start = perf_counter()
            transcript = stt.audio_transcription(audio)
            elapsed = perf_counter() - start
            self.assertIsNotNone(stt.model)
            self.assertIn("bonjour", transcript.lower())
            stt.unload()
            self.assertIsNone(stt.model)
            print(f"Parakeet transcrit hors réseau en {elapsed:.2f}s : {transcript}")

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

    def test_continuous_capture_keeps_command_with_real_transcription(self):
        from math import ceil
        from jarvis import main

        wake_audio = self.synthesize("Salut Jarvis.")
        command = self.synthesize("Prends une note : acheter du café.")
        for pause in (0, 1.5):
            with self.subTest(pause=pause):
                samples = np.concatenate((
                    np.zeros(stt.RATE, dtype=np.float32), wake_audio,
                    np.zeros(int(pause * stt.RATE), dtype=np.float32),
                    command, np.zeros(5 * stt.RATE, dtype=np.float32),
                ))
                pcm = (samples * 32767).astype(np.int16)
                trigger_block = ceil((stt.RATE + wake_audio.size) / wake_word.CHUNK)
                block_index = 0
                position = 0
                stream = Mock()
                stream.__enter__ = Mock(return_value=stream)
                stream.__exit__ = Mock(return_value=False)

                def read(size):
                    nonlocal position
                    block = pcm[position:position + size]
                    self.assertEqual(block.size, size, "Fin du flux avant arrêt de capture")
                    position += size
                    return block.reshape(-1, 1), False

                def detect(_model, _audio):
                    nonlocal block_index
                    block_index += 1
                    return block_index == trigger_block

                stream.read.side_effect = read
                with (
                    patch.object(wake_word.sd, "InputStream", return_value=stream) as capture,
                    patch.object(wake_word, "_get_model"),
                    patch.object(wake_word, "_detect", side_effect=detect),
                    patch("socket.socket.connect", side_effect=AssertionError("Réseau interdit")),
                ):
                    recorded = wake_word.record_command()
                    transcript = stt.audio_transcription(recorded)
                capture.assert_called_once()
                stream.__exit__.assert_called_once()
                request = main._strip_wake_word(transcript)
                self.assertNotEqual(request, transcript, transcript)
                self.assertTrue(request.casefold().startswith("prends une note"), request)
                self.assertIn("achete", request.casefold())
                self.assertIn("café", request.casefold())
                print(f"Capture enchaînée, pause {pause}s : {transcript}")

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
            TemporaryDirectory() as directory,
            patch.object(main.notes, "NOTES_DB_PATH", Path(directory) / "notes.sqlite3"),
            patch.dict(os.environ, {"SDL_AUDIODRIVER": "dummy"}),
            patch("socket.socket.connect", new=local_connect),
            patch("socket.getaddrinfo", new=local_resolve),
            patch.object(main.sd, "check_input_settings"),
            patch.object(main.wake_word, "record_command",
                         side_effect=lambda: main.stt.record_audio()),
            patch.object(main.stt, "record_audio") as capture,
            patch.dict(main.available_functions, {
                "open_application": open_application,
            }),
            redirect_stdout(output),
        ):
            capture.side_effect = [self.synthesize("Dis simplement bonjour."), KeyboardInterrupt]
            self.assertEqual(main.main(), 0, output.getvalue())
        self.assertIn(capture.call_count, (1, 2))
        self.assertTrue(all(call.args == () for call in capture.call_args_list))
        open_application.assert_not_called()
        self.assertIn("JARVIS :", output.getvalue())
        self.assertGreaterEqual(len(connections), 2)
        print("Orchestrateur réel validé : STT, Ollama en loopback et TTS ; audio virtuel.")

    @skipUnless(
        os.environ.get("JARVIS_TEST_OLLAMA") == "1",
        "Activer aussi JARVIS_TEST_OLLAMA=1 avec Ollama local disponible.",
    )
    def test_note_from_real_speech_transcription_is_saved_without_rewriting(self):
        import ollama
        from jarvis import main
        from jarvis.config import OLLAMA_HOST

        with (
            TemporaryDirectory() as directory,
            patch.object(main.notes, "NOTES_DB_PATH", Path(directory) / "notes.sqlite3"),
            patch.object(main, "_prepare", return_value=ollama.Client(
                host=OLLAMA_HOST, timeout=60, trust_env=False, follow_redirects=False,
            )),
            patch.object(main.wake_word, "record_command",
                         side_effect=lambda: main.stt.record_audio()),
            patch.object(main.stt, "record_audio", side_effect=[
                self.synthesize("Prends une note. Penser à acheter du café."),
                KeyboardInterrupt,
            ]),
            patch.object(main.tts, "speak", return_value=True),
            patch.object(main.tts, "close"),
            patch.dict(main.available_functions, {
                "open_application": Mock(side_effect=AssertionError("Lancement interdit")),
            }),
        ):
            self.assertEqual(main.main(), 0)
            result = main.notes.get_recent_notes()
            self.assertIn("café", result.casefold())
            self.assertNotIn("prends une note", result.casefold())


@skipUnless(
    os.environ.get("JARVIS_TEST_OLLAMA") == "1",
    "Activer JARVIS_TEST_OLLAMA=1 avec Ollama local disponible.",
)
class LocalNotesOllamaTests(TestCase):
    def test_real_model_unloads_while_listening_then_reloads_with_history(self):
        import ollama
        from time import sleep
        from jarvis import main
        from jarvis.config import OLLAMA_HOST, OLLAMA_MODEL

        with ollama.Client(
            host=OLLAMA_HOST, timeout=60, trust_env=False, follow_redirects=False,
        ) as client:
            chat = client.chat
            snapshots = []
            captures = 0

            def loaded():
                return any(model.model == OLLAMA_MODEL for model in client.ps().models)

            def capture():
                nonlocal captures
                captures += 1
                if captures == 2:
                    self.assertTrue(loaded())
                    started = perf_counter()
                    deadline = started + 90
                    while loaded() and perf_counter() < deadline:
                        sleep(1)
                    self.assertFalse(loaded(), "Le modèle reste chargé après 90 secondes.")
                    print(f"LLM déchargé pendant la veille après {perf_counter() - started:.1f}s.")
                return "audio"

            def checked_chat(**kwargs):
                self.assertEqual(kwargs["keep_alive"], 60)
                snapshots.append(list(kwargs["messages"]))
                response = chat(**kwargs)
                self.assertTrue(loaded())
                return response

            tools = {
                name: Mock(return_value="Ouverture de Steam annulée.")
                for name in main.available_functions
            }
            with (
                patch.object(main, "_prepare", return_value=client),
                patch.object(main.wake_word, "record_command", side_effect=capture),
                patch.object(main.stt, "audio_transcription",
                             side_effect=["Ouvre Steam", "Ouvre Steam", "exit"]),
                patch.object(main.tts, "speak", return_value=True),
                patch.object(main.tts, "close"),
                patch.dict(main.available_functions, tools),
                patch.object(client, "chat", side_effect=checked_chat),
            ):
                self.assertEqual(main.main(), 0)
            self.assertEqual(len(snapshots), 2)
            self.assertEqual(snapshots[1][:len(snapshots[0])], snapshots[0])
            self.assertTrue(any(
                isinstance(message, dict) and message.get("role") == "tool"
                and message.get("name") == "open_application"
                for message in snapshots[1]
            ))
            tools["open_application"].assert_called_with(app_name="Steam")
            self.assertEqual(tools["open_application"].call_count, 2)
            for name, tool in tools.items():
                if name != "open_application":
                    tool.assert_not_called()

    def test_real_model_keeps_tools_during_long_session(self):
        import ollama
        from jarvis import main
        from jarvis.config import OLLAMA_HOST

        requests = []
        expected = []
        for index in range(6):
            requests.extend([
                f"Prends une note : repère {index}, acheter du café et ranger le bureau",
                "Ouvre Steam",
                "Mets le volume de Chrome à 30 %.",
                "Ne lance pas Steam.",
                "Mets la musique en pause.",
            ])
            expected.extend([
                ("manage_notes", {"action": "add", "content": f"repère {index}, acheter du café et ranger le bureau"}),
                ("open_application", {"app_name": "Steam"}),
                ("control_app_volume", {"app_name": "Chrome", "action": "set", "value": 30}),
                (None, {}),
                ("control_playback", {"action": "pause"}),
            ])

        with ollama.Client(
            host=OLLAMA_HOST, timeout=60, trust_env=False, follow_redirects=False,
        ) as client:
            chat = client.chat
            prompt_sizes = []
            stubs = {
                name: Mock(return_value="Action de test traitée.")
                for name in main.available_functions
            }
            stubs["manage_notes"].side_effect = (
                lambda action, content="", **_: f"Note 1 enregistrée : {content}"
            )
            stubs["open_application"].return_value = "Ouverture de Steam annulée."
            stubs["control_app_volume"].return_value = "chrome.exe, 1 session(s). Session 1 : Volume à 30 %."
            stubs["control_playback"].return_value = "Commande pause envoyée au lecteur multimédia."

            def checked_chat(**kwargs):
                index = len(prompt_sizes)
                self.assertEqual(kwargs["options"]["num_ctx"], 8192)
                self.assertEqual(kwargs["messages"][0]["content"], main.SYSTEM_PROMPT)
                self.assertLessEqual(
                    main._history_size(kwargs["messages"][1:]),
                    main.OLLAMA_CONTEXT_TOKENS - main.SYSTEM_TOOLS_TOKEN_BUDGET
                    - main.MAX_RESPONSE_TOKENS,
                )
                response = chat(**kwargs)
                prompt_sizes.append(response.prompt_eval_count)
                self.assertIsNotNone(response.prompt_eval_count)
                self.assertLessEqual(
                    response.prompt_eval_count,
                    main.OLLAMA_CONTEXT_TOKENS - main.MAX_RESPONSE_TOKENS,
                )
                if index == 0:
                    self.assertLessEqual(
                        response.prompt_eval_count, main.SYSTEM_TOOLS_TOKEN_BUDGET,
                        "Augmenter la réserve système/outils si les consignes ou schémas grandissent.",
                    )
                calls = response.message.tool_calls or []
                name, arguments = expected[index]
                if name is None:
                    self.assertEqual(calls, [], requests[index])
                else:
                    self.assertEqual(
                        len(calls), 1,
                        f"Demande {index + 1} : {requests[index]} => {response.message.content!r}",
                    )
                    self.assertEqual(calls[0].function.name, name)
                    actual_args = {
                        k: v for k, v in calls[0].function.arguments.items()
                        if v not in ("", None)
                    }
                    self.assertEqual(actual_args, arguments)
                return response

            output = StringIO()
            with (
                patch.object(main, "_prepare", return_value=client),
                patch.object(main.fast_path, "match_fast_path", return_value=None),
                patch.object(main.wake_word, "record_command", return_value="audio"),
                patch.object(main.stt, "record_audio", return_value="audio"),
                patch.object(main.stt, "audio_transcription", side_effect=[*requests, "exit"]),
                patch.object(main.tts, "speak", return_value=True),
                patch.object(main.tts, "close"),
                patch.dict(main.available_functions, stubs),
                patch.object(client, "chat", side_effect=checked_chat),
                redirect_stdout(output),
            ):
                self.assertEqual(main.main(), 0)
            self.assertEqual(len(prompt_sizes), len(requests))
            self.assertIn("anciens échanges retirés", output.getvalue())
            for name, stub in stubs.items():
                self.assertEqual(stub.call_count, sum(tool == name for tool, _ in expected))
            print(
                f"Session Qwen : {len(requests)} demandes, "
                f"prompt maximal {max(prompt_sizes)} tokens, outils simulés."
            )

    def test_real_model_routes_local_application_opening_even_after_false_refusal(self):
        import ollama
        from jarvis import main
        from jarvis.config import OLLAMA_CONTEXT_TOKENS, OLLAMA_HOST, OLLAMA_MODEL

        with ollama.Client(
            host=OLLAMA_HOST, timeout=60, trust_env=False, follow_redirects=False,
        ) as client:
            for history in ([], [
                {"role": "user", "content": "Ouvre Steam"},
                {"role": "assistant", "content": (
                    "Je ne peux pas ouvrir Steam ou contrôler un appareil externe. "
                    "Pourriez-vous préciser ce que vous souhaitez faire exactement ?"
                )},
            ]):
                for request, expected in (
                    ("Ouvre Steam", "Steam"), ("Lance Steam", "Steam"),
                    ("Ouvre Spotify", "Spotify"),
                    ("N'ouvre pas Steam.", None),
                    ("Explique-moi comment ouvrir Steam.", None),
                ):
                    with self.subTest(request=request, previous_refusal=bool(history)):
                        response = client.chat(
                            model=OLLAMA_MODEL,
                            messages=[{"role": "system", "content": main.SYSTEM_PROMPT},
                                      *history, {"role": "user", "content": request}],
                            tools=list(main.available_functions.values()), think=False,
                            options={
                                "num_ctx": OLLAMA_CONTEXT_TOKENS,
                                "num_predict": 512, "temperature": 0, "seed": 42,
                            },
                        )
                        calls = response.message.tool_calls or []
                        if expected is None:
                            self.assertEqual(calls, [])
                        else:
                            self.assertEqual(len(calls), 1)
                            self.assertEqual(calls[0].function.name, "open_application")
                            self.assertEqual(calls[0].function.arguments, {"app_name": expected})

    def test_real_model_routes_spoken_dates_without_inventing_or_truncating_them(self):
        import ollama
        from datetime import date
        from jarvis import main
        from jarvis.config import OLLAMA_HOST

        cases = (
            ("Ajoute une tâche pour le 3 novembre : appeler Lucie.", "add", date(2026, 11, 3)),
            ("Ajoute une tâche pour le trois novembre : appeler Lucie.", "add", date(2026, 11, 3)),
            ("Ajoute une tâche pour le premier janvier : payer le loyer.", "add", date(2027, 1, 1)),
            ("Ajoute une tâche pour le vingt et un décembre 2027 : réserver le train.",
             "add", date(2027, 12, 21)),
            ("Ajoute une tâche pour vendredi prochain : ranger le bureau.",
             "add", date(2026, 11, 6)),
            ("Qu'ai-je à faire le trois novembre ?", "for_date", date(2026, 11, 3)),
            ("Quelles sont mes tâches du 3 novembre 2027 ?", "for_date", date(2027, 11, 3)),
            ("Qu'ai-je à faire vendredi prochain ?", "for_date", date(2026, 11, 6)),
        )
        for request, expected_action, expected in cases:
            with self.subTest(request=request), TemporaryDirectory() as directory:
                client = ollama.Client(
                    host=OLLAMA_HOST, timeout=60, trust_env=False, follow_redirects=False,
                )
                stubs = {key: Mock(return_value="Résultat de test.") for key in main.available_functions}
                with (
                    patch.object(main.notes, "local_today", return_value=date(2026, 10, 27)),
                    patch.object(main.notes, "NOTES_DB_PATH", Path(directory) / "notes.sqlite3"),
                    patch.object(main, "_prepare", return_value=client),
                    patch.object(main.wake_word, "record_command", return_value="audio"),
                    patch.object(main.stt, "record_audio", return_value="audio"),
                    patch.object(main.stt, "audio_transcription", side_effect=[request, "exit"]),
                    patch.object(main.tts, "speak", return_value=True),
                    patch.object(main.tts, "close"),
                    patch.object(main, "_present_consultation", return_value="Consultation."),
                    patch.dict(main.available_functions, stubs),
                ):
                    self.assertEqual(main.main(), 0)
                    for tool, stub in stubs.items():
                        if tool == "manage_tasks":
                            stub.assert_called_once()
                            self.assertEqual(stub.call_args.kwargs["action"], expected_action)
                            due = stub.call_args.kwargs["due_date"]
                            self.assertTrue(main.notes.contains_due_date(request, due))
                            self.assertEqual(main.notes.resolve_due_date(due), expected)
                        else:
                            stub.assert_not_called()

    def test_real_model_resolves_ambiguous_completion_with_number_follow_up(self):
        import ollama
        from jarvis import main
        from jarvis.config import OLLAMA_HOST

        with TemporaryDirectory() as directory, patch.object(
            main.notes, "NOTES_DB_PATH", Path(directory) / "notes.sqlite3",
        ):
            main.notes.add_task("appeler Lucie", "demain")
            main.notes.add_task("écrire à Lucie", "demain")
            client = ollama.Client(
                host=OLLAMA_HOST, timeout=60, trust_env=False, follow_redirects=False,
            )
            with (
                patch.object(main, "_prepare", return_value=client),
                patch.object(main.wake_word, "record_command", return_value="audio") as wake,
                patch.object(main.stt, "record_audio", return_value="audio") as record,
                patch.object(main.stt, "audio_transcription",
                             side_effect=["J'ai appelé Lucie.", "1", "exit"]),
                patch.object(main.tts, "speak", return_value=True),
                patch.object(main.tts, "close"),
            ):
                self.assertEqual(main.main(), 0)
            self.assertEqual(wake.call_count, 2)
            record.assert_called_once()
            self.assertIn("appeler Lucie", main.notes.get_completed_tasks())
            self.assertIn("écrire à Lucie", main.notes.get_tasks())
            self.assertNotIn("écrire à Lucie", main.notes.get_completed_tasks())

    def test_real_model_routes_completion_and_history_without_unrequested_actions(self):
        import ollama
        from jarvis import main
        from jarvis.config import OLLAMA_HOST

        cases = (
            ("J'ai appelé Lucie.", "complete", "selector"),
            ("Marque la tâche 2 comme terminée.", "complete", "selector"),
            ("Quelles sont mes tâches terminées ?", "completed", None),
            ("Montre mes tâches terminées à partir du décalage 5.", "completed", "offset"),
            ("Je n'ai pas appelé Lucie.", None, None),
            ("Je vais appeler Lucie demain.", None, None),
            ("Si j'avais appelé Lucie, la tâche serait terminée.", None, None),
            ("Comment marquer une tâche comme terminée ?", None, None),
        )
        for request, expected_action, key in cases:
            with self.subTest(request=request):
                client = ollama.Client(
                    host=OLLAMA_HOST, timeout=60, trust_env=False, follow_redirects=False,
                )
                stubs = {tool: Mock(return_value="Résultat de test.") for tool in main.available_functions}
                with (
                    patch.object(main, "_prepare", return_value=client),
                    patch.object(main.fast_path, "match_fast_path", return_value=None),
                    patch.object(main.wake_word, "record_command", return_value="audio"),
                    patch.object(main.stt, "record_audio", return_value="audio"),
                    patch.object(main.stt, "audio_transcription", side_effect=[request, "exit"]),
                    patch.object(main.tts, "speak", return_value=True),
                    patch.object(main.tts, "close"),
                    patch.object(main, "_present_consultation", return_value="Consultation."),
                    patch.dict(main.available_functions, stubs),
                ):
                    self.assertEqual(main.main(), 0)
                for tool, stub in stubs.items():
                    if expected_action is not None and tool == "manage_tasks":
                        stub.assert_called_once()
                        self.assertEqual(stub.call_args.kwargs["action"], expected_action)
                        if key == "selector":
                            self.assertIn(stub.call_args.kwargs[key], request)
                        elif key == "offset":
                            self.assertEqual(stub.call_args.kwargs[key], 5)
                    else:
                        stub.assert_not_called()

    def test_real_model_routes_media_requests_without_changing_windows(self):
        import ollama
        from jarvis import main
        from jarvis.config import OLLAMA_HOST

        cases = (
            ("Baisse le son.", "control_volume", {"action": "change", "value": -10}),
            ("Monte le volume.", "control_volume", {"action": "change", "value": 10}),
            ("Mets le volume à 30 %.", "control_volume", {"action": "set", "value": 30}),
            ("Baisse le volume de 20.", "control_volume", {"action": "change", "value": -20}),
            ("Réduis le son de moitié.", "control_volume", {"action": "scale", "value": 0.5}),
            ("Réduis le volume d'un quart.", "control_volume", {"action": "scale", "value": 0.75}),
            ("Mets le volume au quart.", "control_volume", {"action": "scale", "value": 0.25}),
            ("Double le volume.", "control_volume", {"action": "scale", "value": 2}),
            ("Coupe le son.", "control_volume", {"action": "mute"}),
            ("Rétablis le son.", "control_volume", {"action": "unmute"}),
            ("Quel est le volume actuel ?", "control_volume", {"action": "get"}),
            ("Mets la musique en pause.", "control_playback", {"action": "pause"}),
            ("Reprends la musique.", "control_playback", {"action": "play"}),
            ("Passe à la musique suivante.", "control_playback", {"action": "next"}),
            ("Reviens au morceau précédent.", "control_playback", {"action": "previous"}),
            ("Musique suivante.", "control_playback", {"action": "next"}),
            ("Salut de Jervis, musique suivante.", "control_playback", {"action": "next"}),
            ("Salut de Jervis, pause.", "control_playback", {"action": "pause"}),
            ("Pause.", "control_playback", {"action": "pause"}),
            ("Mets YouTube Music en pause.", "control_playback", {"action": "pause"}),
            ("Passe à la musique suivante sur YouTube Music dans Chrome.",
             "control_playback", {"action": "next"}),
            ("Ne mets pas la musique en pause.", None, {}),
            ("Explique-moi comment passer à la musique suivante.", None, {}),
            ("Ne baisse pas le son.", None, {}),
            ("Explique-moi comment fonctionne le volume Windows.", None, {}),
            ("Baisse le son de Spotify.", "control_app_volume",
             {"app_name": "Spotify", "action": "change", "value": -10}),
            ("Réduis Discord de moitié.", "control_app_volume",
             {"app_name": "Discord", "action": "scale", "value": 0.5}),
            ("Mets le volume de Firefox à 30 %.", "control_app_volume",
             {"app_name": "Firefox", "action": "set", "value": 30}),
            ("Monte le son de Spotify.", "control_app_volume",
             {"app_name": "Spotify", "action": "change", "value": 10}),
            ("Coupe le son de Discord.", "control_app_volume",
             {"app_name": "Discord", "action": "mute"}),
            ("Rétablis le son de Spotify.", "control_app_volume",
             {"app_name": "Spotify", "action": "unmute"}),
            ("Quel est le volume de Chrome ?", "control_app_volume",
             {"app_name": "Chrome", "action": "get"}),
            ("Ne baisse pas le son de Spotify.", None, {}),
        )
        for request, name, arguments in cases:
            with self.subTest(request=request):
                client = ollama.Client(
                    host=OLLAMA_HOST, timeout=60, trust_env=False, follow_redirects=False,
                )
                stubs = {key: Mock(return_value="Commande transmise.") for key in main.available_functions}
                with (
                    patch.object(main, "_prepare", return_value=client),
                    patch.object(main.fast_path, "match_fast_path", return_value=None),
                    patch.object(main.wake_word, "record_command", return_value="audio"),
                    patch.object(main.stt, "record_audio",
                                 return_value="audio",
                                 side_effect=AssertionError("Aucune confirmation attendue") if name else None),
                    patch.object(main.stt, "audio_transcription", side_effect=[request, "exit"]),
                    patch.object(main.tts, "speak", return_value=True),
                    patch.object(main.tts, "close"),
                    patch.dict(main.available_functions, stubs),
                    patch.object(client, "chat", wraps=client.chat) as chat,
                ):
                    self.assertEqual(main.main(), 0)
                chat.assert_called_once()
                for key, stub in stubs.items():
                    if key == name:
                        stub.assert_called_once_with(**arguments)
                    else:
                        stub.assert_not_called()

    def test_real_presentation_keeps_today_overdue_and_pagination_facts(self):
        import ollama
        from jarvis import main
        from jarvis.config import OLLAMA_HOST

        with ollama.Client(
            host=OLLAMA_HOST, timeout=60, trust_env=False, follow_redirects=False,
        ) as client:
            answer = main._present_consultation(client, "Que dois-je faire aujourd'hui ?", [
                "Aujourd'hui :\n"
                "Tâche 1, prévue le 27/10/2026 : appeler Lucie\n"
                "En retard :\n"
                "Tâche 2, prévue le 26/10/2026 : payer la facture EDF de 42 euros",
            ])
            self.assertNotIn("Je n'ai pas pu reformuler", answer)
            for fact in ("Lucie", "EDF", "42", "27/10/2026", "26/10/2026"):
                self.assertIn(fact, answer)
            self.assertIn("retard", answer.casefold())

            page = main._present_consultation(client, "Liste mes tâches", [
                "Tâche 1, prévue le 28/10/2026 : appeler Lucie\n"
                "Suite disponible : demandez les tâches à partir du décalage 5.",
            ])
            self.assertNotIn("Je n'ai pas pu reformuler", page)
            self.assertIn("Lucie", page)
            self.assertIn("5", page)
            self.assertNotIn("Tâche 1,", page)

    def test_real_dated_presentation_does_not_invent_today_or_overdue(self):
        import ollama
        from jarvis import main
        from jarvis.config import OLLAMA_HOST

        with ollama.Client(
            host=OLLAMA_HOST, timeout=60, trust_env=False, follow_redirects=False,
        ) as client:
            answer = main._present_consultation(
                client, "Qu'est-ce que je dois faire le 19 novembre ?", [
                    "Tâches du 19/11/2026 :\n"
                    "Tâche 8, prévue le 19/11/2026 : acheter un cadeau à Paul",
                ],
            )
        self.assertNotIn("Je n'ai pas pu reformuler", answer)
        self.assertIn("19/11/2026", answer)
        self.assertIn("Paul", answer)
        for word in ("aujourd", "demain", "hier", "retard"):
            self.assertNotIn(word, answer.casefold())

    def test_real_model_asks_missing_date_then_accepts_follow_up(self):
        import ollama
        from jarvis import main
        from jarvis.config import OLLAMA_HOST

        with (
            TemporaryDirectory() as directory,
            patch.object(main.notes, "NOTES_DB_PATH", Path(directory) / "notes.sqlite3"),
            patch.object(main, "_prepare", return_value=ollama.Client(
                host=OLLAMA_HOST, timeout=60, trust_env=False, follow_redirects=False,
            )),
            patch.object(main.wake_word, "record_command",
                         side_effect=lambda: main.stt.record_audio()) as wake,
            patch.object(main.stt, "record_audio", return_value="audio"),
            patch.object(main.stt, "audio_transcription", side_effect=[
                "Ajoute une tâche : appeler Lucie.", "demain", "exit",
            ]),
            patch.object(main.tts, "speak", return_value=True) as speak,
            patch.object(main.tts, "close"),
        ):
            self.assertEqual(main.main(), 0)
            self.assertIn("appeler Lucie", main.notes.get_tasks())
            self.assertEqual(wake.call_count, 2)
            spoken = [call.args[0] for call in speak.call_args_list]
            self.assertTrue(any(text.endswith("?") for text in spoken), spoken)

    def test_real_model_routes_tasks_today_list_and_confirmed_deletion(self):
        import ollama
        from jarvis import main
        from jarvis.config import OLLAMA_HOST

        with TemporaryDirectory() as directory, patch.object(
            main.notes, "NOTES_DB_PATH", Path(directory) / "notes.sqlite3",
        ):
            main.notes.add_note("code du portail")
            for request, tool_name, expected_action, expected_text, confirmation in (
                ("Ajoute une tâche pour demain : appeler Lucie.", "manage_tasks", "add", "prévue le", None),
                ("Ajoute une tâche pour ce matin : acheter du pain.", "manage_tasks", "add", "prévue le", None),
                ("Ajoute une tâche pour cet après-midi : laver la voiture.", "manage_tasks", "add", "prévue le", None),
                ("Ajoute une tâche pour cette après midi : ranger le bureau.", "manage_tasks", "add", "prévue le", None),
                ("Ajoute une tâche pour ce soir : sortir les poubelles.", "manage_tasks", "add", "prévue le", None),
                ("Qu'est-ce que j'ai à faire demain ?", "manage_tasks", "for_date", "appeler Lucie", None),
                ("Qu'ai-je à faire lundi ?", "manage_tasks", "for_date",
                 f"{main.notes.resolve_due_date('lundi'):%d/%m/%Y}", None),
                ("Quelles sont mes tâches du 15/12/2026 ?", "manage_tasks", "for_date", "15/12/2026", None),
                ("Qu'est-ce que j'ai à faire aujourd'hui ?", "manage_tasks", "today", "acheter du pain", None),
                ("Quelles sont mes tâches ?", "manage_tasks", "list", "appeler Lucie", None),
                ("Supprime ma note sur le code du portail.", "manage_notes", "delete", "supprimée", "oui"),
                ("Supprime la tâche appeler Lucie.", "manage_tasks", "delete", "annulée", "non"),
                ("J'ai appelé Lucie.", "manage_tasks", "complete", "terminée", None),
                ("Quelles sont mes tâches terminées ?", "manage_tasks", "completed", "appeler Lucie", None),
            ):
                with self.subTest(request=request):
                    client = ollama.Client(
                        host=OLLAMA_HOST, timeout=60, trust_env=False, follow_redirects=False,
                    )
                    transcripts = [request] + ([confirmation] if confirmation else []) + ["exit"]
                    is_consultation = main._is_consultation_call(tool_name, {"action": expected_action})
                    with (
                        patch.object(main, "_prepare", return_value=client),
                        patch.object(main.wake_word, "record_command",
                                     side_effect=lambda: main.stt.record_audio()),
                        patch.object(main.stt, "record_audio", return_value="audio"),
                        patch.object(main.stt, "audio_transcription", side_effect=transcripts),
                        patch.object(main.tts, "speak", return_value=True) as speak,
                        patch.object(main.tts, "close"),
                        patch.dict(main.available_functions, {
                            "open_application": Mock(side_effect=AssertionError("Lancement interdit")),
                        }),
                        patch.object(client, "chat", wraps=client.chat) as chat,
                    ):
                        self.assertEqual(main.main(), 0)
                    self.assertEqual(chat.call_count, 2 if is_consultation else 1)
                    self.assertTrue(any(
                        isinstance(message, dict) and message.get("role") == "tool"
                        and message.get("name") == tool_name
                        for message in chat.call_args_list[0].kwargs["messages"]
                    ))
                    spoken = [call.args[0] for call in speak.call_args_list]
                    self.assertTrue(any(expected_text.casefold() in text.casefold() for text in spoken), spoken)
                    if is_consultation:
                        self.assertNotIn("tools", chat.call_args_list[1].kwargs)
                        self.assertFalse(any("Je n'ai pas pu reformuler" in text for text in spoken), spoken)
                    if expected_action == "today":
                        summary = spoken[-2]
                        for content in (
                            "acheter du pain", "laver la voiture", "ranger le bureau", "sortir les poubelles",
                        ):
                            self.assertIn(content, summary.casefold())
                        self.assertIn("retard", summary.casefold())
                    if request == "Qu'est-ce que j'ai à faire demain ?":
                        result = next(text for text in spoken if "appeler lucie" in text.casefold())
                        self.assertIn(
                            f"{main.notes.resolve_due_date('demain'):%d/%m/%Y}", result,
                        )
                        self.assertNotIn("acheter du pain", result)
            self.assertIn("aucune note", main.notes.get_recent_notes())
            self.assertNotIn("appeler Lucie", main.notes.get_tasks())
            self.assertIn("appeler Lucie", main.notes.get_completed_tasks())
            today = main.notes.get_today_tasks()
            for content in ("acheter du pain", "laver la voiture", "ranger le bureau", "sortir les poubelles"):
                self.assertIn(content, today.split("En retard :")[0])

    def test_real_model_routes_explicit_note_requests_to_persistent_tools(self):
        import ollama
        from jarvis import main
        from jarvis.config import OLLAMA_HOST

        with TemporaryDirectory() as directory, patch.object(
            main.notes, "NOTES_DB_PATH", Path(directory) / "notes.sqlite3",
        ):
            for request, expected_action, expected_text in (
                ("Prends une note : penser à acheter du café.", "add", "enregistrée"),
                ("Lis mes dernières notes.", "recent", "café"),
                ("Recherche mes notes contenant le mot café.", "search", "café"),
            ):
                with self.subTest(request=request):
                    client = ollama.Client(
                        host=OLLAMA_HOST, timeout=60, trust_env=False, follow_redirects=False,
                    )
                    is_consultation = main._is_consultation_call("manage_notes", {"action": expected_action})
                    with (
                        patch.object(main, "_prepare", return_value=client),
                        patch.object(main.wake_word, "record_command",
                                     side_effect=lambda: main.stt.record_audio()),
                        patch.object(main.stt, "record_audio", return_value="audio"),
                        patch.object(main.stt, "audio_transcription",
                                     side_effect=[request, "exit"]),
                        patch.object(main.tts, "speak", return_value=True) as speak,
                        patch.object(main.tts, "close"),
                        patch.dict(main.available_functions, {
                            "open_application": Mock(side_effect=AssertionError("Lancement interdit")),
                        }),
                        patch.object(client, "chat", wraps=client.chat) as chat,
                    ):
                        self.assertEqual(main.main(), 0)
                    self.assertEqual(chat.call_count, 2 if is_consultation else 1)
                    messages = chat.call_args_list[0].kwargs["messages"]
                    self.assertTrue(any(
                        isinstance(message, dict) and message.get("role") == "tool"
                        and message.get("name") == "manage_notes" for message in messages
                    ))
                    spoken = [call.args[0] for call in speak.call_args_list]
                    if expected_action == "add":
                        self.assertIn("Note enregistrée.", spoken)
                        saved = next(
                            message["content"] for message in messages
                            if isinstance(message, dict) and message.get("name") == "manage_notes"
                        )
                        self.assertIn("café", saved.casefold())
                    else:
                        self.assertTrue(any(
                            expected_text in text and "café" in text.casefold() for text in spoken
                        ), spoken)
            self.assertIn("café", main.notes.get_recent_notes().casefold())

    def test_real_model_routes_timer_requests_without_unrequested_actions(self):
        import ollama
        from jarvis import main
        from jarvis.config import OLLAMA_HOST, OLLAMA_CONTEXT_TOKENS, OLLAMA_MODEL

        cases = (
            ("Mets un minuteur de 10 minutes pour les pâtes.", "manage_timer",
             {"action": "start", "duration_seconds": 600, "label": "pâtes"}),
            ("Lance un minuteur de 30 secondes.", "manage_timer",
             {"action": "start", "duration_seconds": 30}),
            ("Quels minuteurs sont en cours ?", "manage_timer", {"action": "status"}),
            ("Annule tous les minuteurs.", "manage_timer", {"action": "cancel_all"}),
            ("Mets un minuteur.", None, {}),
            ("Ne lance pas de minuteur.", None, {}),
        )
        with ollama.Client(
            host=OLLAMA_HOST, timeout=60, trust_env=False, follow_redirects=False,
        ) as client:
            for request, expected_tool, expected_args in cases:
                with self.subTest(request=request):
                    response = client.chat(
                        model=OLLAMA_MODEL,
                        messages=[
                            {"role": "system", "content": main.SYSTEM_PROMPT},
                            {"role": "user", "content": request},
                        ],
                        tools=list(main.available_functions.values()),
                        think=False,
                        options={
                            "num_ctx": OLLAMA_CONTEXT_TOKENS,
                            "num_predict": 512, "temperature": 0, "seed": 42,
                        },
                    )
                    calls = response.message.tool_calls or []
                    if expected_tool is None:
                        self.assertEqual(calls, [], response.message.content)
                        if request == "Mets un minuteur.":
                            self.assertTrue(
                                (response.message.content or "").rstrip().endswith("?"),
                                response.message.content,
                            )
                    else:
                        self.assertEqual(len(calls), 1, response.message.content)
                        self.assertEqual(calls[0].function.name, expected_tool)
                        arguments = calls[0].function.arguments
                        self.assertIsNone(main._validate_tool_call(expected_tool, arguments))
                        for key, value in expected_args.items():
                            self.assertEqual(arguments.get(key), value, arguments)
