from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch

import httpx

from jarvis import main as main_module


class MainWakeWordTests(TestCase):
    def setUp(self):
        self.client = MagicMock()
        self.client.__enter__.return_value = self.client
        patches = (
            patch.object(main_module, "_prepare", return_value=self.client),
            patch.object(main_module.wake_word, "wait_for_wake_word"),
            patch.object(main_module.tts, "speak", return_value=True),
            patch.object(main_module.tts, "close"),
            patch.object(main_module.stt, "record_audio", return_value="audio"),
            patch.object(main_module.stt, "audio_transcription", return_value="exit"),
        )
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)

    def response(self, text="Bonjour !"):
        return SimpleNamespace(
            message=SimpleNamespace(content=text, tool_calls=[])
        )

    def test_waits_for_wake_word_before_each_recording(self):
        events = []
        main_module.wake_word.wait_for_wake_word.side_effect = (
            lambda: events.append("wake")
        )
        main_module.tts.speak.side_effect = (
            lambda text: events.append(("speak", text)) or True
        )
        main_module.stt.record_audio.side_effect = (
            lambda: events.append("record") or "audio"
        )
        main_module.stt.audio_transcription.side_effect = ["Bonjour", "exit"]
        self.client.chat.return_value = self.response()

        self.assertEqual(main_module.main(), 0)

        self.assertEqual(
            [event for event in events if event in ("wake", "record")],
            ["wake", "record", "wake", "record"],
        )
        for index, event in enumerate(events):
            if event == "record":
                self.assertEqual(events[index - 1], ("speak", "Je vous écoute."))
        self.client.chat.assert_called_once()
        self.client.__exit__.assert_called_once()
        main_module.tts.close.assert_called_once()

    def test_empty_transcription_does_not_call_ollama(self):
        main_module.stt.audio_transcription.side_effect = ["", "exit"]
        self.assertEqual(main_module.main(), 0)
        self.client.chat.assert_not_called()

    def test_empty_model_response_is_reported_without_passing_none_to_tts(self):
        for answer in (None, "", " \n "):
            with self.subTest(answer=answer):
                main_module.stt.audio_transcription.side_effect = ["bonjour", "exit"]
                self.client.chat.return_value = self.response(answer)
                self.assertEqual(main_module.main(), 0)
                self.assertTrue(all(
                    isinstance(call.args[0], str) and call.args[0].strip()
                    for call in main_module.tts.speak.call_args_list
                ))
                main_module.tts.speak.assert_any_call(
                    "Le modèle n'a renvoyé aucune réponse exploitable. Vous pouvez reformuler."
                )

    def test_no_audio_skips_transcription(self):
        main_module.stt.record_audio.side_effect = [None, "audio"]
        self.assertEqual(main_module.main(), 0)
        main_module.stt.audio_transcription.assert_called_once()
        self.client.chat.assert_not_called()

    def test_question_opens_one_follow_up_without_wake_word(self):
        main_module.stt.audio_transcription.side_effect = ["Ouvre Steam", "Rien", "exit"]
        self.client.chat.side_effect = [
            self.response("Que voulez-vous faire ? "),
            self.response("Très bien."),
        ]

        self.assertEqual(main_module.main(), 0)

        self.assertEqual(main_module.wake_word.wait_for_wake_word.call_count, 2)
        self.assertEqual(main_module.stt.record_audio.call_count, 3)
        self.assertEqual(
            [call.args[0] for call in main_module.tts.speak.call_args_list].count(
                "Je vous écoute."
            ),
            2,
        )
        self.assertIn(
            {"role": "user", "content": "Rien"},
            self.client.chat.call_args.kwargs["messages"],
        )

    def test_silent_follow_up_returns_to_wake_word_quietly(self):
        main_module.stt.record_audio.side_effect = ["audio", None, "audio"]
        main_module.stt.audio_transcription.side_effect = ["Bonjour", "exit"]
        self.client.chat.return_value = self.response("Puis-je vous aider ?")

        self.assertEqual(main_module.main(), 0)

        self.assertEqual(main_module.wake_word.wait_for_wake_word.call_count, 2)
        spoken = [call.args[0] for call in main_module.tts.speak.call_args_list]
        self.assertNotIn("Je n'ai pas entendu de commande.", spoken)

    def test_exit_during_follow_up_stops_without_wake_word(self):
        main_module.stt.audio_transcription.side_effect = ["Bonjour", "exit"]
        self.client.chat.return_value = self.response("Puis-je vous aider ?")

        self.assertEqual(main_module.main(), 0)

        main_module.wake_word.wait_for_wake_word.assert_called_once()
        main_module.tts.speak.assert_called_with("À bientôt !")

    def test_transport_errors_discard_failed_turn_and_continue(self):
        for error in (
            main_module.ollama.RequestError("invalid request"),
            main_module.ollama.ResponseError("missing model"),
            ConnectionError("Ollama stopped"),
            httpx.ReadTimeout("too slow"),
        ):
            with self.subTest(error=type(error).__name__):
                main_module.stt.audio_transcription.side_effect = [
                    "première demande", "deuxième demande", "exit",
                ]
                snapshots = []

                def chat(**kwargs):
                    snapshots.append(list(kwargs["messages"]))
                    if len(snapshots) == 1:
                        raise error
                    return self.response()

                self.client.chat.side_effect = chat
                self.assertEqual(main_module.main(), 0)
                self.assertEqual(
                    [message["content"] for message in snapshots[1]
                     if isinstance(message, dict) and message.get("role") == "user"],
                    ["deuxième demande"],
                )

    def test_tts_failure_stops_before_opening_microphone(self):
        for results, expected_wakes in (([False], 0), ([True, False], 1)):
            with self.subTest(results=results):
                main_module.tts.speak.side_effect = results
                main_module.wake_word.wait_for_wake_word.reset_mock()
                self.assertEqual(main_module.main(), 1)
                self.assertEqual(
                    main_module.wake_word.wait_for_wake_word.call_count,
                    expected_wakes,
                )
                main_module.stt.record_audio.assert_not_called()
                self.client.chat.assert_not_called()

    def test_missing_model_stops_before_welcome(self):
        main_module._prepare.side_effect = FileNotFoundError("missing model")
        self.assertEqual(main_module.main(), 1)
        main_module.tts.speak.assert_not_called()
        main_module.tts.close.assert_called_once()

    def test_keyboard_interrupt_cleans_up_audio(self):
        main_module.wake_word.wait_for_wake_word.side_effect = KeyboardInterrupt
        self.assertEqual(main_module.main(), 0)
        main_module.tts.close.assert_called_once()

    def test_microphone_or_wake_word_failure_returns_error(self):
        for error in (
            main_module.sd.PortAudioError("microphone absent"),
            main_module.wake_word.WakeWordError("inference failed"),
        ):
            with self.subTest(error=type(error).__name__):
                main_module.wake_word.wait_for_wake_word.side_effect = error
                self.assertEqual(main_module.main(), 1)
                main_module.stt.record_audio.assert_not_called()

    def test_capture_error_retries_without_transcription(self):
        main_module.stt.record_audio.side_effect = [
            main_module.stt.AudioCaptureError("overflow"), "audio",
        ]
        self.assertEqual(main_module.main(), 0)
        main_module.stt.audio_transcription.assert_called_once()
        self.client.chat.assert_not_called()

    def test_transcription_error_retries_without_calling_model(self):
        main_module.stt.audio_transcription.side_effect = [
            RuntimeError("recognition failed"), "exit",
        ]
        self.assertEqual(main_module.main(), 0)
        self.client.chat.assert_not_called()

    def tool_response(self):
        return SimpleNamespace(
            message=SimpleNamespace(
                content="",
                tool_calls=[SimpleNamespace(
                    function=SimpleNamespace(name="open_application", arguments={"app_name": "test"})
                )],
            )
        )

    def time_response(self):
        response = self.tool_response()
        response.message.tool_calls[0].function = SimpleNamespace(
            name="get_current_time", arguments={},
        )
        return response

    def test_tool_loop_is_bounded_and_unexecuted_calls_are_recorded(self):
        main_module.stt.audio_transcription.side_effect = ["quelle heure", "exit"]
        snapshots = []

        def chat(**kwargs):
            snapshots.append(list(kwargs["messages"]))
            return self.time_response()

        self.client.chat.side_effect = chat
        with (
            patch.object(main_module, "MAX_TOOL_ROUNDS", 2),
            patch.dict(main_module.available_functions, {"get_current_time": Mock()}) as tools,
        ):
            self.assertEqual(main_module.main(), 0)
            self.assertEqual(tools["get_current_time"].call_count, 2)
        self.assertEqual(len(snapshots), 3)
        self.assertTrue(any(
            "limite" in call.args[0] for call in main_module.tts.speak.call_args_list
        ))

    def test_transport_failure_after_action_preserves_trace_without_repeating_action(self):
        main_module.stt.audio_transcription.side_effect = ["quelle heure", "bonjour", "exit"]
        snapshots = []

        def chat(**kwargs):
            snapshots.append(list(kwargs["messages"]))
            if len(snapshots) == 1:
                return self.time_response()
            if len(snapshots) == 2:
                raise ConnectionError("stopped after action")
            return self.response()

        self.client.chat.side_effect = chat
        with patch.dict(
            main_module.available_functions, {"get_current_time": Mock(return_value=True)},
        ) as tools:
            self.assertEqual(main_module.main(), 0)
            tools["get_current_time"].assert_called_once_with()
        trace = snapshots[2]
        self.assertTrue(any(
            isinstance(message, dict) and message.get("role") == "tool"
            and message["content"] == "True" for message in trace
        ))
        self.assertTrue(any(
            isinstance(message, dict) and "peut-être" in message.get("content", "")
            for message in trace
        ))

    def test_history_is_trimmed_at_turn_boundaries_and_retains_system_prompt(self):
        main_module.stt.audio_transcription.side_effect = ["un", "deux", "trois", "exit"]
        snapshots = []

        def chat(**kwargs):
            snapshots.append(list(kwargs["messages"]))
            self.assertEqual(kwargs["options"], {"num_predict": 512})
            return self.response()

        self.client.chat.side_effect = chat
        with patch.object(main_module, "MAX_HISTORY_TURNS", 2):
            self.assertEqual(main_module.main(), 0)
        self.assertEqual(snapshots[2][0]["role"], "system")
        self.assertEqual(
            [message["content"] for message in snapshots[2]
             if isinstance(message, dict) and message.get("role") == "user"],
            ["deux", "trois"],
        )

    def test_application_confirmation_is_between_resolution_and_launch_without_wake_word(self):
        events = []
        main_module.stt.audio_transcription.side_effect = ["ouvre test", "Oui !", "exit"]
        self.client.chat.side_effect = [self.tool_response(), self.response("Application lancée.")]
        candidate = main_module.application.Application(
            name="Test Editor", shortcut=r"C:\Menu\Test Editor.lnk",
            target=r"C:\Editor\editor.exe", arguments="", working_directory="",
        )
        main_module.tts.speak.side_effect = lambda text: events.append(("speak", text)) or True
        with (
            patch.object(main_module.application, "find_application",
                         side_effect=lambda name: events.append(("resolve", name)) or candidate),
            patch.object(main_module.application.os, "startfile",
                         side_effect=lambda path: events.append(("launch", path))) as launch,
        ):
            self.assertEqual(main_module.main(), 0)
        launch.assert_called_once_with(candidate.shortcut)
        confirmation = next(index for index, event in enumerate(events)
                            if event[0] == "speak" and "Voulez-vous" in event[1])
        self.assertEqual(events[confirmation - 1], ("resolve", "test"))
        self.assertEqual(events[confirmation + 1], ("launch", candidate.shortcut))
        self.assertEqual(events[confirmation + 2], ("speak", "Application « Test Editor » lancée."))
        self.client.chat.assert_called_once()
        self.assertEqual(main_module.wake_word.wait_for_wake_word.call_count, 2)
        self.assertEqual(main_module.stt.record_audio.call_count, 3)

    def test_refused_confirmation_is_spoken_verbatim_and_never_repeated(self):
        main_module.stt.audio_transcription.side_effect = ["ouvre test", "non", "exit"]
        request = self.tool_response()
        request.message.tool_calls.append(SimpleNamespace(
            function=SimpleNamespace(name="open_application", arguments={"app_name": " TEST "}),
        ))
        self.client.chat.return_value = request
        candidate = main_module.application.Application(
            "Test", r"C:\Test.lnk", r"C:\Test.exe", "", "",
        )
        with (
            patch.object(main_module.application, "find_application", return_value=candidate),
            patch.object(main_module.application.os, "startfile") as launch,
        ):
            self.assertEqual(main_module.main(), 0)
        launch.assert_not_called()
        self.client.chat.assert_called_once()
        spoken = [call.args[0] for call in main_module.tts.speak.call_args_list]
        self.assertEqual(sum("Voulez-vous" in text for text in spoken), 1)
        self.assertIn(
            "Ouverture de « Test » annulée : confirmation absente ou refusée.", spoken,
        )
        self.assertEqual(main_module.wake_word.wait_for_wake_word.call_count, 2)
        messages = self.client.chat.call_args.kwargs["messages"]
        self.assertTrue(any(
            isinstance(message, dict) and "non répétée" in message.get("content", "")
            for message in messages
        ))

    def test_new_request_requires_fresh_confirmation(self):
        main_module.stt.audio_transcription.side_effect = [
            "ouvre test", "oui", "ouvre test", "non", "exit",
        ]
        self.client.chat.side_effect = [self.tool_response(), self.tool_response()]
        candidate = main_module.application.Application(
            "Test", r"C:\Test.lnk", r"C:\Test.exe", "", "",
        )
        with (
            patch.object(main_module.application, "find_application", return_value=candidate),
            patch.object(main_module.application.os, "startfile") as launch,
        ):
            self.assertEqual(main_module.main(), 0)
        launch.assert_called_once_with(candidate.shortcut)
        self.assertEqual(sum("Voulez-vous" in call.args[0]
                             for call in main_module.tts.speak.call_args_list), 2)

    def test_ambiguous_application_asks_and_listens_without_wake_word(self):
        main_module.stt.audio_transcription.side_effect = ["ouvre test", "exit"]
        question = "Nom ambigu : A, B. Aucune ouverture effectuée. Laquelle voulez-vous ouvrir ?"
        self.client.chat.return_value = self.tool_response()
        with (
            patch.object(main_module.application, "find_application",
                         side_effect=main_module.application.ApplicationLookupError(question)),
            patch.object(main_module.application.os, "startfile") as launch,
        ):
            self.assertEqual(main_module.main(), 0)
        launch.assert_not_called()
        spoken = [call.args[0] for call in main_module.tts.speak.call_args_list]
        self.assertFalse(any("Voulez-vous" in text for text in spoken))
        self.assertIn(question, spoken)
        self.client.chat.assert_called_once()
        main_module.wake_word.wait_for_wake_word.assert_called_once()

    def test_time_tool_needs_no_confirmation(self):
        main_module.stt.audio_transcription.side_effect = ["quelle heure", "exit"]
        response = self.tool_response()
        response.message.tool_calls[0].function = SimpleNamespace(
            name="get_current_time", arguments={},
        )
        self.client.chat.side_effect = [response, self.response("Il est midi.")]
        with patch.dict(main_module.available_functions,
                        {"get_current_time": Mock(return_value="12:00")}) as tools:
            self.assertEqual(main_module.main(), 0)
            tools["get_current_time"].assert_called_once_with()
        self.assertEqual(main_module.stt.record_audio.call_count, 2)
        self.assertFalse(any("Voulez-vous" in call.args[0]
                             for call in main_module.tts.speak.call_args_list))

    def test_invalid_or_unregistered_tool_never_executes(self):
        for name, arguments in (
            ("open_application", {"app_name": "Test", "confirmed": True}),
            ("open_application", {"app_name": 5}),
            ("get_current_time", {"command": "anything"}),
            ("future_tool", {}),
        ):
            with self.subTest(name=name, arguments=arguments):
                main_module.stt.audio_transcription.side_effect = ["bonjour", "exit"]
                response = self.tool_response()
                response.message.tool_calls[0].function = SimpleNamespace(name=name, arguments=arguments)
                self.client.chat.side_effect = [response, self.response("Refusé.")]
                with patch.dict(main_module.available_functions, {
                    name: Mock(),
                }) as tools:
                    self.assertEqual(main_module.main(), 0)
                    tools[name].assert_not_called()


class ConfirmationTests(TestCase):
    def test_only_standalone_yes_authorizes(self):
        for text, accepted in (
            ("oui", True), (" Oui ! ", True), ("OUI.", True),
            ("non", False), ("oui mais non", False), ("pas oui", False),
            ("peut-être", False), ("d'accord", False), ("", False),
        ):
            with (
                self.subTest(text=text),
                patch.object(main_module, "_say") as say,
                patch.object(main_module.stt, "record_audio", return_value="audio"),
                patch.object(main_module.stt, "audio_transcription", return_value=text),
            ):
                self.assertEqual(main_module._confirm_application("Test"), accepted)
                say.assert_called_once_with(
                    "Voulez-vous ouvrir l'application Test ? Répondez oui ou non."
                )

    def test_absence_of_speech_cancels_without_transcription(self):
        with (
            patch.object(main_module, "_say"),
            patch.object(main_module.stt, "record_audio", return_value=None),
            patch.object(main_module.stt, "audio_transcription") as transcribe,
        ):
            self.assertFalse(main_module._confirm_application("Test"))
        transcribe.assert_not_called()

    def test_capture_and_transcription_errors_cancel(self):
        for error in (
            main_module.stt.AudioCaptureError("overflow"),
            main_module.sd.PortAudioError("absent"),
            RuntimeError("recognition failed"),
        ):
            with (
                self.subTest(error=type(error).__name__),
                patch.object(main_module, "_say"),
                patch.object(main_module.stt, "record_audio", side_effect=error),
            ):
                self.assertFalse(main_module._confirm_application("Test"))
        with (
            patch.object(main_module, "_say"),
            patch.object(main_module.stt, "record_audio", return_value="audio"),
            patch.object(main_module.stt, "audio_transcription", side_effect=RuntimeError("STT")),
        ):
            self.assertFalse(main_module._confirm_application("Test"))

    def test_tts_failure_does_not_listen_or_authorize(self):
        with (
            patch.object(main_module, "_say", side_effect=main_module.tts.TextToSpeechError("TTS")),
            patch.object(main_module.stt, "record_audio") as record,
            self.assertRaises(main_module.tts.TextToSpeechError),
        ):
            main_module._confirm_application("Test")
        record.assert_not_called()

    def test_exit_during_confirmation_interrupts_without_authorizing(self):
        with (
            patch.object(main_module, "_say"),
            patch.object(main_module.stt, "record_audio", return_value="audio"),
            patch.object(main_module.stt, "audio_transcription", return_value="arrête-toi"),
            self.assertRaises(KeyboardInterrupt),
        ):
            main_module._confirm_application("Test")


class ToolValidationTests(TestCase):
    def test_rejects_malformed_arguments_and_unknown_tools(self):
        for name, arguments in (
            ("unknown", {}), ("open_application", None),
            ("open_application", ["Test"]), ("open_application", {1: "Test"}),
            ("open_application", {}), ("open_application", {"app_name": ""}),
            ("open_application", {"app_name": "  "}),
            ("open_application", {"app_name": True}),
            ("open_application", {"app_name": "Test", "confirm": True}),
            ("get_current_time", {"extra": 1}),
        ):
            with self.subTest(name=name, arguments=arguments):
                self.assertIsNotNone(main_module._validate_tool_call(name, arguments))

    def test_accepts_only_expected_arguments(self):
        self.assertIsNone(main_module._validate_tool_call("open_application", {"app_name": "Test"}))
        self.assertIsNone(main_module._validate_tool_call("get_current_time", {}))


class StartupTests(TestCase):
    def setUp(self):
        patches = (
            patch.object(main_module, "require_files"),
            patch.object(main_module.sd, "check_input_settings"),
            patch.object(main_module.httpx, "post"),
            patch.object(main_module.ollama, "Client"),
            patch.object(main_module.wake_word, "_get_model"),
            patch.object(main_module.stt, "_get_model"),
            patch.object(main_module.tts, "initialize"),
        )
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = main_module.ollama.Client.return_value
        main_module.httpx.post.return_value.json.return_value = {"details": {"format": "gguf"}}

    def test_uses_loopback_without_proxy_or_redirects(self):
        self.assertIs(main_module._prepare(), self.client)
        main_module.ollama.Client.assert_called_once_with(
            host="http://127.0.0.1:11434", timeout=60,
            trust_env=False, follow_redirects=False,
        )
        main_module.httpx.post.assert_called_once_with(
            "http://127.0.0.1:11434/api/show", json={"model": "llama3.2:latest"},
            timeout=60, trust_env=False, follow_redirects=False,
        )
        main_module.wake_word._get_model.assert_called_once()
        main_module.stt._get_model.assert_called_once()
        main_module.tts.initialize.assert_called_once()

    def test_rejects_remote_or_unrecognized_model(self):
        for metadata in (
            {"details": {"format": "gguf"}, "remote_host": "https://example.com"},
            {"details": {"format": "gguf"}, "remote_model": "cloud"},
            {"details": {"format": "unknown"}},
            {},
        ):
            with self.subTest(metadata=metadata):
                main_module.httpx.post.return_value.json.return_value = metadata
                with self.assertRaisesRegex(RuntimeError, "local"):
                    main_module._prepare()
                main_module.tts.initialize.assert_not_called()

    def test_missing_files_prevent_any_network_or_audio_access(self):
        main_module.require_files.side_effect = FileNotFoundError("missing")
        with self.assertRaises(FileNotFoundError):
            main_module._prepare()
        main_module.httpx.post.assert_not_called()
        main_module.sd.check_input_settings.assert_not_called()
        main_module.tts.initialize.assert_not_called()
