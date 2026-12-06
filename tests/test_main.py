from contextlib import closing
from types import SimpleNamespace
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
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
            patch.object(main_module.wake_word, "record_command",
                         side_effect=lambda: main_module.stt.record_audio()),
            patch.object(main_module.tts, "speak", return_value=True),
            patch.object(main_module.tts, "close"),
            patch.object(main_module.stt, "record_audio", return_value="audio"),
            patch.object(main_module.stt, "audio_transcription", return_value="exit"),
            patch.object(main_module.fast_path, "match_fast_path", return_value=None),
        )
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)

    def response(self, text="Bonjour !"):
        return SimpleNamespace(
            message=SimpleNamespace(content=text, tool_calls=[])
        )

    def test_combined_capture_does_not_speak_over_the_command(self):
        events = []
        def capture():
            events.append("wake")
            return main_module.stt.record_audio()
        main_module.wake_word.record_command.side_effect = capture
        main_module.tts.speak.side_effect = (
            lambda text: events.append(("speak", text)) or True
        )
        main_module.stt.record_audio.side_effect = (
            lambda **_kwargs: events.append("record") or "audio"
        )
        main_module.stt.audio_transcription.side_effect = ["Bonjour", "exit"]
        self.client.chat.return_value = self.response()

        self.assertEqual(main_module.main(), 0)

        self.assertEqual(
            [event for event in events if event in ("wake", "record")],
            ["wake", "record", "wake", "record"],
        )
        self.assertNotIn(("speak", "Je vous écoute."), events)
        self.client.chat.assert_called_once()
        self.client.__exit__.assert_called_once()
        main_module.tts.close.assert_called_once()

    def test_empty_transcription_does_not_call_ollama(self):
        main_module.stt.audio_transcription.side_effect = ["", "exit"]
        self.assertEqual(main_module.main(), 0)
        self.client.chat.assert_not_called()
        spoken = [call.args[0] for call in main_module.tts.speak.call_args_list]
        self.assertIn("Je n'ai pas entendu de commande.", spoken)

    def test_wake_word_alone_does_not_call_model_or_tools(self):
        main_module.stt.audio_transcription.side_effect = ["Salut Jarvis !", "Salut Jarvis, exit"]
        self.assertEqual(main_module.main(), 0)
        self.client.chat.assert_not_called()
        spoken = [call.args[0] for call in main_module.tts.speak.call_args_list]
        self.assertIn("Je n'ai pas entendu de commande.", spoken)

    def test_strip_wake_word_handles_whisper_phonetic_variants(self):
        self.assertEqual(
            main_module._strip_wake_word("J'ai revis. Quelle heure est-il?"),
            "Quelle heure est-il?",
        )
        self.assertEqual(
            main_module._strip_wake_word("Gervais, quelle heure est-il ?"),
            "quelle heure est-il ?",
        )
        self.assertEqual(
            main_module._strip_wake_word("Gervais m'a appelé"),
            "Gervais m'a appelé",
        )
        self.assertEqual(
            main_module._strip_wake_word("Salut Jarvis. Salut Jarvis. Mets un minuteur de 10 secondes."),
            "Mets un minuteur de 10 secondes.",
        )
        self.assertEqual(
            main_module._strip_wake_word("Jarvis. Jarvis. Ouvre Gemini."),
            "Ouvre Gemini.",
        )
        self.assertEqual(
            main_module._strip_wake_word("Salut Jarvi. Prends une note, achetez du café."),
            "Prends une note, achetez du café.",
        )
        self.assertEqual(
            main_module._strip_wake_word("Charvis? Charvis. Charvis? Quelle heure est-il?"),
            "Quelle heure est-il?",
        )
        self.assertEqual(
            main_module._strip_wake_word("Janvie, tu peux ouvrir Google Chrome?"),
            "tu peux ouvrir Google Chrome?",
        )
        self.assertEqual(
            main_module._strip_wake_word("Salut Charlie? Tu peux remettre la musique?"),
            "Tu peux remettre la musique?",
        )
        self.assertEqual(
            main_module._strip_wake_word("Service? Tu peux augmenter le son de Python?"),
            "Tu peux augmenter le son de Python?",
        )
        self.assertEqual(
            main_module._strip_wake_word("Jarly, prends une note, acheter du café."),
            "prends une note, acheter du café.",
        )
        self.assertEqual(
            main_module._strip_wake_word("Jan V exit."),
            "exit.",
        )

    def test_combined_capture_is_not_followed_by_another_microphone_capture(self):
        main_module.wake_word.record_command.side_effect = ["full audio", "exit audio"]
        main_module.stt.audio_transcription.side_effect = [
            "Salut Jarvis, explique les étoiles.", "Salut Jarvis, exit",
        ]
        self.client.chat.return_value = self.response()
        self.assertEqual(main_module.main(), 0)
        main_module.stt.record_audio.assert_not_called()
        main_module.stt.audio_transcription.assert_any_call("full audio")
        self.assertIn(
            {"role": "user", "content": "explique les étoiles."},
            self.client.chat.call_args.kwargs["messages"],
        )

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

        self.assertEqual(main_module.wake_word.record_command.call_count, 2)
        self.assertEqual(main_module.stt.record_audio.call_count, 3)
        self.assertEqual(
            [call.args[0] for call in main_module.tts.speak.call_args_list].count(
                "Je vous écoute."
            ),
            0,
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

        self.assertEqual(main_module.wake_word.record_command.call_count, 2)
        spoken = [call.args[0] for call in main_module.tts.speak.call_args_list]
        self.assertNotIn("Je n'ai pas entendu de commande.", spoken)

    def test_empty_follow_up_transcription_returns_to_wake_word_quietly(self):
        main_module.stt.audio_transcription.side_effect = ["Bonjour", "", "exit"]
        self.client.chat.return_value = self.response("Puis-je vous aider ?")

        self.assertEqual(main_module.main(), 0)

        self.assertEqual(main_module.wake_word.record_command.call_count, 2)
        spoken = [call.args[0] for call in main_module.tts.speak.call_args_list]
        self.assertNotIn("Je n'ai pas entendu de commande.", spoken)

    def test_exit_during_follow_up_stops_without_wake_word(self):
        main_module.stt.audio_transcription.side_effect = ["Bonjour", "exit"]
        self.client.chat.return_value = self.response("Puis-je vous aider ?")

        self.assertEqual(main_module.main(), 0)

        main_module.wake_word.record_command.assert_called_once()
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
        main_module.tts.speak.return_value = False
        self.assertEqual(main_module.main(), 1)
        main_module.wake_word.record_command.assert_not_called()
        main_module.stt.record_audio.assert_not_called()
        self.client.chat.assert_not_called()

    def test_missing_model_stops_before_welcome(self):
        main_module._prepare.side_effect = FileNotFoundError("missing model")
        self.assertEqual(main_module.main(), 1)
        main_module.tts.speak.assert_not_called()
        main_module.tts.close.assert_called_once()

    def test_keyboard_interrupt_cleans_up_audio(self):
        main_module.wake_word.record_command.side_effect = KeyboardInterrupt
        self.assertEqual(main_module.main(), 0)
        main_module.tts.close.assert_called_once()

    def test_main_cancels_whisper_idle_timer_on_exit(self):
        timer = Mock()
        with patch.object(main_module.stt, "_unload_timer", timer):
            self.assertEqual(main_module.main(), 0)
            self.assertIsNone(main_module.stt._unload_timer)
        timer.cancel.assert_called_once()

    def test_microphone_or_wake_word_failure_returns_error(self):
        for error in (
            main_module.sd.PortAudioError("microphone absent"),
            main_module.wake_word.WakeWordError("inference failed"),
        ):
            with self.subTest(error=type(error).__name__):
                main_module.wake_word.record_command.side_effect = error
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
            self.assertEqual(kwargs["options"], {
                "num_ctx": 8192, "num_predict": 512, "temperature": 0, "seed": 42,
            })
            self.assertFalse(kwargs["think"])
            self.assertEqual(kwargs["keep_alive"], 60)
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

    def test_large_history_drops_whole_turn_including_tool_trace(self):
        main_module.stt.audio_transcription.side_effect = [
            "quelle heure", "bonjour", "exit",
        ]
        snapshots = []

        def chat(**kwargs):
            snapshots.append(list(kwargs["messages"]))
            if len(snapshots) == 1:
                return self.time_response()
            return self.response()

        self.client.chat.side_effect = chat
        with patch.dict(main_module.available_functions, {
            "get_current_time": Mock(return_value="Il est midi. " * 1000),
        }) as tools:
            self.assertEqual(main_module.main(), 0)
            tools["get_current_time"].assert_called_once_with()
        # Le résultat trop grand n'est pas envoyé au modèle et n'est pas rejoué.
        self.assertEqual(len(snapshots), 2)
        self.assertEqual(snapshots[1], [
            {"role": "system", "content": main_module.SYSTEM_PROMPT},
            {"role": "user", "content": "bonjour"},
        ])
        self.assertTrue(any(
            "contexte" in call.args[0] for call in main_module.tts.speak.call_args_list
        ))

    def test_oversized_request_is_reported_without_model_call(self):
        main_module.stt.audio_transcription.side_effect = ["é" * 6000, "exit"]
        self.assertEqual(main_module.main(), 0)
        self.client.chat.assert_not_called()
        self.assertTrue(any(
            "contexte" in call.args[0] for call in main_module.tts.speak.call_args_list
        ))

    def test_size_trimming_preserves_pending_question_and_reply(self):
        main_module.stt.audio_transcription.side_effect = [
            "une ancienne conversation", "Ajoute une tâche : appeler Lucie.",
            "demain", "exit",
        ]
        snapshots = []

        def chat(**kwargs):
            snapshots.append(list(kwargs["messages"]))
            if len(snapshots) == 1:
                return self.response("Une longue explication. " * 450)
            if len(snapshots) == 2:
                return self.response("Pour quel jour ?")
            return self.response("D'accord.")

        self.client.chat.side_effect = chat
        self.assertEqual(main_module.main(), 0)
        self.assertEqual(
            [message["content"] for message in snapshots[-1]
             if isinstance(message, dict) and message.get("role") == "user"],
            ["Ajoute une tâche : appeler Lucie.", "demain"],
        )
        self.assertTrue(any(
            getattr(message, "content", None) == "Pour quel jour ?"
            for message in snapshots[-1]
        ))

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
        self.assertEqual(main_module.wake_word.record_command.call_count, 2)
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
        self.assertTrue(any(
            text.startswith("Ouverture de « Test » annulée : confirmation absente ou refusée.")
            for text in spoken
        ))
        self.assertEqual(main_module.wake_word.record_command.call_count, 2)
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
        main_module.wake_word.record_command.assert_called_once()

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


class HistoryBudgetTests(TestCase):
    def test_utf8_and_tool_arguments_are_included_in_size(self):
        import ollama

        plain = main_module._history_size([{"role": "user", "content": "e" * 10}])
        accented = main_module._history_size([{"role": "user", "content": "é" * 10}])
        self.assertGreater(accented, plain)
        call = ollama.Message(role="assistant", tool_calls=[
            ollama.Message.ToolCall(function=ollama.Message.ToolCall.Function(
                name="add_note", arguments={"content": "é" * 100},
            )),
        ])
        self.assertGreater(main_module._history_size([call]), 120)

    def test_exact_budget_is_accepted_and_one_less_is_rejected_without_mutation(self):
        messages = [
            {"role": "system", "content": main_module.SYSTEM_PROMPT},
            {"role": "user", "content": "Bonjour."},
        ]
        context = (
            main_module.SYSTEM_TOOLS_TOKEN_BUDGET + main_module.MAX_RESPONSE_TOKENS
            + main_module._history_size(messages[1:])
        )
        with patch.object(main_module, "OLLAMA_CONTEXT_TOKENS", context):
            self.assertEqual(main_module._trim_history(messages, 1), 0)
        original = list(messages)
        with patch.object(main_module, "OLLAMA_CONTEXT_TOKENS", context - 1):
            with self.assertRaises(main_module.ContextBudgetError):
                main_module._trim_history(messages, 1)
        self.assertEqual(messages, original)

    def test_whole_tool_exchange_is_removed_with_its_user_request(self):
        import ollama

        messages = [
            {"role": "system", "content": main_module.SYSTEM_PROMPT},
            {"role": "user", "content": "Quelle heure ?"},
            ollama.Message(role="assistant", tool_calls=[
                ollama.Message.ToolCall(function=ollama.Message.ToolCall.Function(
                    name="get_current_time", arguments={},
                )),
            ]),
            {"role": "tool", "name": "get_current_time", "content": "Il est midi."},
            {"role": "assistant", "content": "Il est midi."},
            {"role": "user", "content": "Bonjour."},
        ]
        with patch.object(main_module, "MAX_HISTORY_TURNS", 1):
            self.assertEqual(main_module._trim_history(messages, 5), 4)
        self.assertEqual([message["role"] for message in messages], ["system", "user"])

    def test_pending_question_cannot_be_removed_to_fit_reply(self):
        messages = [
            {"role": "system", "content": main_module.SYSTEM_PROMPT},
            {"role": "user", "content": "Ajoute une tâche : appeler Lucie."},
            {"role": "assistant", "content": "Pour quel jour ?"},
            {"role": "user", "content": "demain"},
        ]
        original = list(messages)
        with patch.object(main_module, "MAX_HISTORY_TURNS", 1):
            with self.assertRaises(main_module.ContextBudgetError):
                main_module._trim_history(messages, 1)
        self.assertEqual(messages, original)

    def test_oversized_consultation_uses_exact_results_with_warning(self):
        client = Mock()
        results = ["Un résultat de consultation. " * 400]
        answer = main_module._present_consultation(client, "Lis mes notes.", results)
        client.chat.assert_not_called()
        self.assertEqual(
            answer,
            "Je n'ai pas pu reformuler la consultation. Voici les résultats exacts : " + results[0],
        )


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
                patch.object(main_module.stt, "record_audio", return_value="audio") as record,
                patch.object(main_module.stt, "audio_transcription", return_value=text),
            ):
                self.assertEqual(main_module._confirm_application("Test"), accepted)
                record.assert_called_once_with(
                    silence_duration=main_module.stt.CONFIRM_SILENCE_DURATION,
                )
                say.assert_called_once_with(
                    "Voulez-vous ouvrir Test ?"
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
    def test_strip_only_leading_wake_word_and_preserve_note_body(self):
        for prefix in (
            "Salut Jarvis, ", " SALUT JARVIS ! ", "Salut, Jarvisse. ",
            "Salut Jervis! ", "Salut Jarvie! ",
            "Jarvis, ", "JARVIS ! ", "Jarvisse. ", "Jervis! ", "Jarvie, ",
        ):
            with self.subTest(prefix=prefix):
                self.assertEqual(
                    main_module._strip_wake_word(prefix + "Note que Salut Jarvis est une phrase."),
                    "Note que Salut Jarvis est une phrase.",
                )
        self.assertEqual(main_module._strip_wake_word("Salut Jarvis."), "")
        self.assertEqual(main_module._strip_wake_word("Jarvis."), "")
        self.assertEqual(main_module._strip_wake_word("Jarvison."), "Jarvison.")
        self.assertEqual(main_module._strip_wake_word("Explique Salut Jarvis."), "Explique Salut Jarvis.")
        self.assertEqual(main_module._strip_wake_word("Salut Jarvison."), "Salut Jarvison.")

    def test_explicit_note_commands_preserve_transcribed_text(self):
        for prefix in (
            "Prends une note : ", "Note que ", "Ajoute une note, ",
            "Enregistre une note. ", "Crée une note: ",
        ):
            with self.subTest(prefix=prefix):
                self.assertEqual(
                    main_module._note_content(prefix + "Café demain ?", "copie déformée"),
                    "Café demain ?",
                )

    def test_rejects_malformed_arguments_and_unknown_tools(self):
        for name, arguments in (
            ("unknown", {}), ("open_application", None),
            ("open_application", ["Test"]), ("open_application", {1: "Test"}),
            ("open_application", {}), ("open_application", {"app_name": ""}),
            ("open_application", {"app_name": "  "}),
            ("open_application", {"app_name": True}),
            ("open_application", {"app_name": "Test", "confirm": True}),
            ("get_current_time", {"extra": 1}),
            ("manage_notes", {}),
            ("manage_notes", {"action": "unknown"}),
            ("manage_notes", {"action": "add", "content": " "}),
            ("manage_notes", {"action": "add", "content": False}),
            ("manage_notes", {"action": "add", "content": "a" * 1001}),
            ("manage_notes", {"action": "add", "content": "test", "path": r"C:\test.db"}),
            ("manage_notes", {"action": "recent", "limit": 100}),
            ("manage_notes", {"action": "recent", "content": "interdit"}),
            ("manage_notes", {"action": "search", "query": None}),
            ("manage_notes", {"action": "search", "query": ""}),
            ("manage_notes", {"action": "search", "query": "a" * 201}),
            ("manage_notes", {"action": "delete", "selector": True}),
            ("manage_notes", {"action": "delete", "selector": "1", "confirm": True}),
            ("manage_tasks", {}),
            ("manage_tasks", {"action": "unknown"}),
            ("manage_tasks", {"action": "add", "content": "test", "due_date": True}),
            ("manage_tasks", {"action": "add", "content": "", "due_date": "demain"}),
            ("manage_tasks", {"action": "add", "content": "test", "due_date": "bientôt"}),
            ("manage_tasks", {"action": "delete", "selector": 1}),
            ("manage_tasks", {"action": "delete", "selector": "1", "confirmed": True}),
            ("manage_tasks", {"action": "complete", "selector": True}),
            ("manage_tasks", {"action": "complete", "selector": ""}),
            ("manage_tasks", {"action": "complete", "selector": "1", "confirmed": True}),
            ("manage_tasks", {"action": "completed", "offset": True}),
            ("manage_tasks", {"action": "completed", "offset": -1}),
            ("manage_tasks", {"action": "completed", "extra": 1}),
            ("manage_tasks", {"action": "today", "date": "demain"}),
            ("manage_tasks", {"action": "today", "offset": 5}),
            ("manage_tasks", {"action": "list", "offset": True}),
            ("manage_tasks", {"action": "list", "offset": -1}),
            ("manage_tasks", {"action": "for_date"}),
            ("manage_tasks", {"action": "for_date", "due_date": True}),
            ("manage_tasks", {"action": "for_date", "due_date": "bientôt"}),
            ("manage_tasks", {"action": "for_date", "due_date": "demain", "offset": True}),
            ("manage_tasks", {"action": "for_date", "due_date": "demain", "extra": 1}),
        ):
            with self.subTest(name=name, arguments=arguments):
                self.assertIsNotNone(main_module._validate_tool_call(name, arguments))

    def test_accepts_only_expected_arguments(self):
        self.assertIsNone(main_module._validate_tool_call("open_application", {"app_name": "Test"}))
        self.assertIsNone(main_module._validate_tool_call("get_current_time", {}))
        self.assertIsNone(main_module._validate_tool_call("manage_notes", {"action": "add", "content": "a" * 1000}))
        self.assertIsNone(main_module._validate_tool_call("manage_notes", {"action": "recent"}))
        self.assertIsNone(main_module._validate_tool_call("manage_notes", {"action": "recent", "content": "", "query": "", "selector": ""}))
        self.assertIsNone(main_module._validate_tool_call("manage_notes", {"action": "search", "query": "a" * 200}))
        self.assertIsNone(main_module._validate_tool_call("manage_notes", {"action": "delete", "selector": "1"}))
        self.assertIsNone(main_module._validate_tool_call("manage_tasks", {
            "action": "add", "content": "appeler Lucie", "due_date": "demain",
        }))
        self.assertIsNone(main_module._validate_tool_call("manage_tasks", {"action": "today"}))
        self.assertIsNone(main_module._validate_tool_call("manage_tasks", {"action": "list"}))
        self.assertIsNone(main_module._validate_tool_call("manage_tasks", {"action": "list", "offset": 5}))
        self.assertIsNone(main_module._validate_tool_call("manage_tasks", {"action": "for_date", "due_date": "demain"}))
        self.assertIsNone(main_module._validate_tool_call(
            "manage_tasks", {"action": "for_date", "due_date": "lundi", "offset": 5},
        ))
        self.assertIsNone(main_module._validate_tool_call("manage_tasks", {"action": "delete", "selector": "Lucie"}))
        self.assertIsNone(main_module._validate_tool_call("manage_tasks", {"action": "complete", "selector": "Lucie"}))
        self.assertIsNone(main_module._validate_tool_call("manage_tasks", {"action": "completed"}))
        self.assertIsNone(main_module._validate_tool_call("manage_tasks", {"action": "completed", "offset": 5}))


class ActionReplyTests(TestCase):
    def test_only_known_successes_are_shortened_without_another_model_call(self):
        cases = (
            ("manage_notes", {"action": "add"}, "Note 8 enregistrée : acheter du café ?", "Note enregistrée."),
            ("manage_notes", {"action": "add"}, "Note 8 enregistrée : première ligne\nseconde ligne", "Note enregistrée."),
            ("manage_tasks", {"action": "add"}, "Tâche 8 prévue le 19/11/2026 : acheter un cadeau à Paul",
             "Tâche prévue le 19/11/2026."),
            ("manage_tasks", {"action": "complete"}, "Tâche 8 terminée : acheter un cadeau à Paul", "Tâche terminée."),
            ("manage_notes", {"action": "delete"}, "Note 8 supprimée.", "Note supprimée."),
            ("manage_tasks", {"action": "delete"}, "Tâche 8 supprimée.", "Tâche supprimée."),
            ("control_playback", {"action": "pause"},
             "Commande pause envoyée au lecteur multimédia.", "Commande pause envoyée."),
            ("control_playback", {"action": "next"},
             "Commande morceau suivant envoyée au lecteur multimédia.", "Commande morceau suivant envoyée."),
        )
        for name, arguments, result, expected in cases:
            with self.subTest(tool=name, result=result):
                self.assertEqual(main_module._action_reply(name, arguments, result), expected)
                self.assertLessEqual(len(expected), 45)

    def test_application_volume_successes_keep_target_and_mute_warning(self):
        for action, sessions, expected in (
            ("change", "Session 1 : Volume à 30 %. Session 2 : Volume à 10 %.",
             "Volume de chrome.exe réglé."),
            ("scale", "Session 1 : Volume à 30 %. Le son est coupé. Session 2 : Volume à 10 %.",
             "Volume de chrome.exe réglé. Le son reste coupé sur certaines sessions."),
            ("mute", "Session 1 : Son coupé. Session 2 : Son coupé.",
             "Son coupé pour chrome.exe."),
            ("unmute", "Session 1 : Son rétabli. Session 2 : Son rétabli.",
             "Son rétabli pour chrome.exe."),
        ):
            with self.subTest(action=action):
                self.assertEqual(main_module._action_reply(
                    "control_app_volume", {"action": action},
                    "chrome.exe, 2 session(s). " + sessions,
                ), expected)

    def test_errors_refusals_ambiguities_and_unrecognized_results_stay_exact(self):
        cases = (
            ("manage_tasks", {"action": "complete"}, "Tâche 8 déjà terminée : appeler Lucie. Aucune modification."),
            ("manage_tasks", {"action": "complete"}, "Plusieurs tâches correspondent. Quel numéro veux-tu terminer ?"),
            ("manage_tasks", {"action": "complete"}, "Aucune tâche à faire correspondante ; aucune modification."),
            ("manage_tasks", {"action": "delete"}, "Suppression de la tâche 8 annulée."),
            ("manage_tasks", {"action": "delete"}, "Tâche modifiée ou déjà supprimée ; aucune suppression effectuée par cette demande."),
            ("control_playback", {"action": "pause"}, "Erreur pendant l'exécution : accès refusé"),
            ("control_app_volume", {"action": "change"}, "Nom ambigu : chrome.exe, chromium.exe. Aucun réglage effectué."),
            ("control_app_volume", {"action": "change"}, "Aucune session audio disponible. Aucun réglage effectué."),
            ("control_app_volume", {"action": "change"}, "Erreur pendant l'exécution : des sessions ont pu être modifiées."),
            ("control_app_volume", {"action": "change"}, "chrome.exe, 2 session(s). Session 1 : Volume à 30 %."),
            ("manage_notes", {"action": "add"}, "Résultat inconnu."),
            ("manage_notes", {"action": "add"}, "Erreur : Note 8 enregistrée : test"),
        )
        for name, arguments, result in cases:
            with self.subTest(tool=name, result=result):
                self.assertEqual(main_module._action_reply(name, arguments, result), result)

    def test_consultations_and_already_short_volume_results_are_not_shortened(self):
        for name, arguments, result in (
            ("control_volume", {"action": "get"}, "Volume à 30 %. Le son est coupé."),
            ("control_volume", {"action": "change"}, "Volume à 20 %."),
            ("control_app_volume", {"action": "get"},
             "chrome.exe, 2 session(s). Session 1 : Volume à 30 %. Session 2 : Volume à 10 %."),
            ("manage_tasks", {"action": "for_date"}, "Tâches du 19/11/2026 :\nTâche 8 : acheter un cadeau à Paul"),
            ("manage_tasks", {"action": "completed"}, "Tâche 8 terminée : acheter un cadeau à Paul"),
            ("open_application", {}, "Ouverture de « Spotify » annulée : confirmation absente ou refusée."),
        ):
            with self.subTest(tool=name):
                self.assertEqual(main_module._action_reply(name, arguments, result), result)


class NotesOrchestrationTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "notes.sqlite3"
        self.client = MagicMock()
        self.client.__enter__.return_value = self.client
        for patcher in (
            patch.object(main_module, "_prepare", return_value=self.client),
            patch.object(main_module.wake_word, "record_command",
                         side_effect=lambda: main_module.stt.record_audio()),
            patch.object(main_module.tts, "speak", return_value=True),
            patch.object(main_module.tts, "close"),
            patch.object(main_module.stt, "record_audio", return_value="audio"),
            patch.object(main_module.stt, "audio_transcription",
                         side_effect=["Prends une note : café ?", "exit"]),
            patch.object(main_module.notes, "NOTES_DB_PATH", self.path),
            patch.object(main_module.fast_path, "match_fast_path", return_value=None),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def tool_call(self, name, arguments):
        return SimpleNamespace(function=SimpleNamespace(name=name, arguments=arguments))

    def respond_with_tools(self, *calls):
        self.client.chat.return_value = SimpleNamespace(
            message=SimpleNamespace(content="", tool_calls=list(calls)),
        )

    def test_add_is_persistent_and_acknowledged_briefly_without_confirmation_or_follow_up(self):
        self.respond_with_tools(self.tool_call("manage_notes", {"action": "add", "content": "café ?"}))
        self.assertEqual(main_module.main(), 0)
        self.client.chat.assert_called_once()
        main_module.tts.speak.assert_any_call("Note enregistrée.")
        self.assertIn("café ?", main_module.notes.get_recent_notes())
        self.assertEqual(main_module.stt.record_audio.call_count, 2)
        self.assertEqual(main_module.wake_word.record_command.call_count, 2)
        tool_names = {function.__name__ for function in self.client.chat.call_args.kwargs["tools"]}
        self.assertEqual(tool_names, {
            "open_application", "get_current_time", "manage_notes", "manage_tasks",
            "control_volume", "control_playback", "control_app_volume", "manage_timer",
        })
        tool_result = next(
            message["content"] for message in self.client.chat.call_args.kwargs["messages"]
            if isinstance(message, dict) and message.get("name") == "manage_notes"
        )
        self.assertEqual(tool_result, "Note 1 enregistrée : café ?")

    def test_completion_runs_once_without_confirmation_or_reformulation(self):
        main_module.notes.add_task("appeler Lucie", "demain")
        main_module.stt.audio_transcription.side_effect = ["J'ai appelé Lucie.", "exit"]
        self.respond_with_tools(
            self.tool_call("manage_tasks", {"action": "complete", "selector": "Lucie"}),
            self.tool_call("manage_tasks", {"action": "complete", "selector": "Lucie"}),
        )
        self.assertEqual(main_module.main(), 0)
        self.client.chat.assert_called_once()
        self.assertEqual(main_module.stt.record_audio.call_count, 2)
        main_module.tts.speak.assert_any_call(
            "Tâche terminée. Erreur : action déjà traitée ; non répétée."
        )
        self.assertNotIn("Lucie", main_module.notes.get_tasks())
        self.assertIn("Lucie", main_module.notes.get_completed_tasks())

    def test_media_acknowledgements_are_brief_but_console_and_tool_results_stay_complete(self):
        main_module.stt.audio_transcription.side_effect = [
            "Baisse Chrome et mets la musique en pause.", "exit",
        ]
        volume = "chrome.exe, 2 session(s). Session 1 : Volume à 30 %. Session 2 : Volume à 10 %."
        playback = "Commande pause envoyée au lecteur multimédia."
        self.respond_with_tools(
            self.tool_call("control_app_volume", {"app_name": "Chrome", "action": "change", "value": -10}),
            self.tool_call("control_playback", {"action": "pause"}),
        )
        with (
            patch.dict(main_module.available_functions, {
                "control_app_volume": Mock(return_value=volume),
                "control_playback": Mock(return_value=playback),
            }),
            patch("builtins.print") as output,
        ):
            self.assertEqual(main_module.main(), 0)
        main_module.tts.speak.assert_any_call(
            "Volume de chrome.exe réglé. Commande pause envoyée."
        )
        output.assert_any_call(f"Résultat de control_app_volume : {volume}")
        output.assert_any_call(f"Résultat de control_playback : {playback}")
        messages = self.client.chat.call_args.kwargs["messages"]
        details = [
            message["content"] for message in messages
            if isinstance(message, dict) and message.get("role") == "tool"
        ]
        self.assertEqual(details, [volume, playback])
        self.client.chat.assert_called_once()

    def test_spoken_date_is_written_and_consulted_without_llm_date_conversion(self):
        main_module.stt.audio_transcription.side_effect = [
            "Ajoute une tâche pour le trois novembre : appeler Lucie.", "exit",
        ]
        self.respond_with_tools(self.tool_call("manage_tasks", {
            "action": "add", "content": "appeler Lucie", "due_date": "3 novembre",
        }))
        self.assertEqual(main_module.main(), 0)
        self.assertIn("appeler Lucie", main_module.notes.get_tasks_for_date("le trois novembre"))

    def test_truncated_dates_or_invented_dates_are_not_executed(self):
        for action in ("add", "for_date"):
            for source, proposed in (("vendredi prochain", "vendredi"),
                                     ("le 3 novembre 2027", "3 novembre"),
                                     ("le trois novembre", "2026-11-03")):
                with self.subTest(action=action, source=source):
                    request = (
                        f"Ajoute une tâche pour {source} : appeler Lucie."
                        if action == "add" else f"Qu'ai-je à faire {source} ?"
                    )
                    main_module.stt.audio_transcription.side_effect = [request, "exit"]
                    arguments = {"action": action, "due_date": proposed}
                    if action == "add":
                        arguments["content"] = "appeler Lucie"
                    self.respond_with_tools(self.tool_call("manage_tasks", arguments))
                    with patch.dict(main_module.available_functions, {"manage_tasks": Mock()}) as tools:
                        self.assertEqual(main_module.main(), 0)
                        tools["manage_tasks"].assert_not_called()

    def test_completion_ambiguity_opens_follow_up_and_accepts_explicit_number(self):
        main_module.notes.add_task("appeler Lucie", "demain")
        main_module.notes.add_task("écrire à Lucie", "demain")
        main_module.stt.audio_transcription.side_effect = ["J'ai appelé Lucie.", "1", "exit"]
        self.client.chat.side_effect = [
            SimpleNamespace(message=SimpleNamespace(content="", tool_calls=[
                self.tool_call("manage_tasks", {"action": "complete", "selector": selector}),
            ])) for selector in ("Lucie", "1")
        ]
        self.assertEqual(main_module.main(), 0)
        self.assertEqual(self.client.chat.call_count, 2)
        self.assertEqual(main_module.wake_word.record_command.call_count, 2)
        self.assertIn("appeler Lucie", main_module.notes.get_completed_tasks())
        self.assertIn("écrire à Lucie", main_module.notes.get_tasks())

    def test_completion_rejects_invented_selector_and_grouped_request(self):
        for request, selector in (("J'ai appelé Lucie.", "1"),
                                  ("Termine toutes mes tâches Lucie.", "Lucie")):
            with self.subTest(request=request):
                main_module.stt.audio_transcription.side_effect = [request, "exit"]
                self.respond_with_tools(self.tool_call("manage_tasks", {"action": "complete", "selector": selector}))
                with patch.dict(main_module.available_functions, {"manage_tasks": Mock()}) as tools:
                    self.assertEqual(main_module.main(), 0)
                    tools["manage_tasks"].assert_not_called()

    def test_completed_consultation_uses_natural_presentation_without_actions(self):
        main_module.notes.add_task("appeler Lucie", "demain")
        main_module.notes.complete_task("1")
        main_module.stt.audio_transcription.side_effect = ["Qu'ai-je terminé ?", "exit"]
        with patch.object(main_module, "_present_consultation",
                          return_value="Tu as terminé : appeler Lucie.") as present:
            self.respond_with_tools(self.tool_call("manage_tasks", {"action": "completed"}))
            self.assertEqual(main_module.main(), 0)
        present.assert_called_once()
        self.assertIn("terminée le", present.call_args.args[2][0])

    def test_chained_note_does_not_store_the_wake_word(self):
        main_module.stt.audio_transcription.side_effect = [
            "Salut Jarvis, prends une note : café ?", "Salut Jarvis, exit",
        ]
        self.respond_with_tools(self.tool_call("manage_notes", {"action": "add", "content": "texte déformé"}))
        self.assertEqual(main_module.main(), 0)
        main_module.tts.speak.assert_any_call("Note enregistrée.")
        self.assertNotIn("Salut Jarvis", main_module.notes.get_recent_notes())

    def test_task_creation_uses_transcribed_date_and_today_list_is_real(self):
        main_module.stt.audio_transcription.side_effect = [
            "Ajoute une tâche pour aujourd'hui : appeler Lucie", "exit",
        ]
        self.respond_with_tools(self.tool_call("manage_tasks", {
            "action": "add", "content": "appeler Lucie", "due_date": "aujourd'hui",
        }))
        self.assertEqual(main_module.main(), 0)
        self.assertIn("appeler Lucie", main_module.notes.get_today_tasks())
        self.client.chat.assert_called_once()

    def test_date_consultation_is_presented_without_follow_up_from_summary(self):
        main_module.notes.add_task("appeler Lucie ?", "demain")
        main_module.notes.add_task("autre jour", "après-demain")
        main_module.stt.audio_transcription.side_effect = [
            "Qu'est-ce que j'ai à faire demain ?", "exit",
        ]
        self.client.chat.side_effect = [
            SimpleNamespace(message=SimpleNamespace(content="", tool_calls=[
                self.tool_call("manage_tasks", {"action": "for_date", "due_date": "demain"}),
            ])),
            SimpleNamespace(
                done_reason="stop",
                message=SimpleNamespace(content="Demain, tu dois appeler Lucie ?", tool_calls=[]),
            ),
        ]
        self.assertEqual(main_module.main(), 0)
        self.assertEqual(self.client.chat.call_count, 2)
        spoken = [call.args[0] for call in main_module.tts.speak.call_args_list]
        self.assertTrue(any("appeler Lucie ?" in text and "autre jour" not in text for text in spoken))
        self.assertEqual(main_module.wake_word.record_command.call_count, 2)

    def test_task_day_period_can_be_literal_or_normalized_by_model(self):
        for expression, proposed in (
            ("ce matin", "ce matin"), ("cet après-midi", "aujourd'hui"),
            ("cette après midi", "cette après midi"), ("ce soir", "ce soir"),
        ):
            with self.subTest(expression=expression):
                main_module.stt.audio_transcription.side_effect = [
                    f"Ajoute une tâche pour {expression} : appeler Lucie", "exit",
                ]
                self.respond_with_tools(self.tool_call("manage_tasks", {
                    "action": "add", "content": "appeler Lucie", "due_date": proposed,
                }))
                self.assertEqual(main_module.main(), 0)
                self.assertIn("appeler Lucie", main_module.notes.get_today_tasks())

    def test_deletion_confirmation_is_natural_and_preserves_strict_agreement(self):
        with (
            patch.object(main_module, "_say") as say,
            patch.object(main_module.stt, "audio_transcription", return_value="oui"),
        ):
            self.assertTrue(main_module._confirm_deletion("Note 1 : café"))
        say.assert_called_once_with(
            "Note 1 : café. Voulez-vous supprimer définitivement cet élément ?"
        )

    def test_task_cannot_invent_date_or_content(self):
        for content, due in (("appeler Lucie", "demain"), ("autre action", "aujourd'hui")):
            with self.subTest(content=content, due=due):
                main_module.stt.audio_transcription.side_effect = [
                    "Ajoute une tâche pour aujourd'hui : appeler Lucie", "exit",
                ]
                self.respond_with_tools(self.tool_call("manage_tasks", {
                    "action": "add", "content": content, "due_date": due,
                }))
                self.assertEqual(main_module.main(), 0)
                self.assertFalse(self.path.exists())

    def test_missing_task_date_can_be_given_in_follow_up_without_wake_word(self):
        main_module.stt.audio_transcription.side_effect = [
            "Ajoute une tâche : appeler Lucie", "demain", "exit",
        ]
        self.client.chat.side_effect = [
            SimpleNamespace(message=SimpleNamespace(content="Pour quel jour ?", tool_calls=None)),
            SimpleNamespace(message=SimpleNamespace(
                content="", tool_calls=[self.tool_call("manage_tasks", {
                    "action": "add", "content": "appeler Lucie", "due_date": "demain",
                })],
            )),
        ]
        self.assertEqual(main_module.main(), 0)
        self.assertIn("appeler Lucie", main_module.notes.get_tasks())
        self.assertEqual(main_module.wake_word.record_command.call_count, 2)

    def test_bulk_delete_is_refused_even_when_model_proposes_single_id(self):
        main_module.notes.add_note("à garder")
        main_module.stt.audio_transcription.side_effect = ["supprime toutes mes notes", "exit"]
        self.respond_with_tools(self.tool_call("manage_notes", {"action": "delete", "selector": "1"}))
        self.assertEqual(main_module.main(), 0)
        self.assertIn("à garder", main_module.notes.get_recent_notes())
        self.assertEqual(main_module.stt.record_audio.call_count, 2)

    def test_task_addition_is_deduplicated_in_same_request(self):
        main_module.stt.audio_transcription.side_effect = [
            "Ajoute une tâche pour demain : appeler Lucie", "exit",
        ]
        self.respond_with_tools(*[
            self.tool_call("manage_tasks", {"action": "add", "content": "appeler Lucie", "due_date": "demain"})
            for _ in range(2)
        ])
        self.assertEqual(main_module.main(), 0)
        with closing(sqlite3.connect(self.path)) as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM tasks").fetchone()[0], 1)

    def test_delete_confirmation_silence_error_or_exit_preserves_note(self):
        main_module.notes.add_note("à garder")
        for error in (None, OSError("micro indisponible")):
            with self.subTest(error=error):
                main_module.stt.record_audio.side_effect = ["audio", error, "audio"]
                main_module.stt.audio_transcription.side_effect = ["supprime la note 1", "exit"]
                self.respond_with_tools(self.tool_call("manage_notes", {"action": "delete", "selector": "1"}))
                self.assertEqual(main_module.main(), 0)
                self.assertIn("à garder", main_module.notes.get_recent_notes())
        main_module.stt.record_audio.side_effect = None
        main_module.stt.audio_transcription.side_effect = ["supprime la note 1", "exit"]
        self.assertEqual(main_module.main(), 0)
        self.assertIn("à garder", main_module.notes.get_recent_notes())

    def test_tts_failure_during_deletion_confirmation_stops_without_deletion(self):
        main_module.notes.add_note("à garder")
        main_module.stt.audio_transcription.side_effect = ["supprime la note 1"]
        self.respond_with_tools(self.tool_call("manage_notes", {"action": "delete", "selector": "1"}))
        main_module.tts.speak.side_effect = [True, False]
        self.assertEqual(main_module.main(), 1)
        self.assertIn("à garder", main_module.notes.get_recent_notes())

    def test_delete_uses_voice_confirmation_without_wake_word_and_blocks_retries(self):
        main_module.notes.add_note("note à supprimer")
        main_module.stt.audio_transcription.side_effect = ["supprime la note 1", "Oui.", "exit"]
        self.respond_with_tools(
            self.tool_call("manage_notes", {"action": "delete", "selector": "1"}),
            self.tool_call("manage_notes", {"action": "delete", "selector": "note à supprimer"}),
        )
        self.assertEqual(main_module.main(), 0)
        self.assertIn("aucune note", main_module.notes.get_recent_notes())
        spoken = [call.args[0] for call in main_module.tts.speak.call_args_list]
        self.assertEqual(sum("supprimer définitivement" in text for text in spoken), 1)
        self.assertEqual(main_module.wake_word.record_command.call_count, 2)
        self.assertTrue(any("non répétée" in text for text in spoken))

    def test_delete_refusal_or_silence_preserves_note_and_never_asks_twice(self):
        main_module.notes.add_note("à garder")
        for answer in ("non", "oui mais pas maintenant"):
            with self.subTest(answer=answer):
                main_module.stt.audio_transcription.side_effect = ["supprime la note 1", answer, "exit"]
                self.respond_with_tools(self.tool_call("manage_notes", {"action": "delete", "selector": "1"}))
                self.assertEqual(main_module.main(), 0)
                self.assertIn("à garder", main_module.notes.get_recent_notes())

    def test_duplicate_add_in_same_request_only_writes_once(self):
        main_module.stt.audio_transcription.side_effect = ["Prends une note : café", "exit"]
        self.respond_with_tools(
            self.tool_call("manage_notes", {"action": "add", "content": "café"}),
            self.tool_call("manage_notes", {"action": "add", "content": "  café  "}),
        )
        self.assertEqual(main_module.main(), 0)
        with closing(sqlite3.connect(self.path)) as connection:
            count = connection.execute("SELECT count(*) FROM notes").fetchone()[0]
        self.assertEqual(count, 1)
        spoken = [call.args[0] for call in main_module.tts.speak.call_args_list]
        self.assertTrue(any("non répétée" in text for text in spoken))

    def test_identical_note_can_be_added_again_in_a_new_request(self):
        main_module.stt.audio_transcription.side_effect = [
            "Prends une note : café", "Prends une note : café", "exit",
        ]
        self.respond_with_tools(self.tool_call("manage_notes", {"action": "add", "content": "café"}))
        self.assertEqual(main_module.main(), 0)
        result = main_module.notes.get_recent_notes()
        self.assertIn("Note 1,", result)
        self.assertIn("Note 2,", result)
        self.assertEqual(self.client.chat.call_count, 2)
    def test_model_cannot_rewrite_content_after_explicit_note_prefix(self):
        self.respond_with_tools(self.tool_call("manage_notes", {"action": "add", "content": "du çáf"}))
        self.assertEqual(main_module.main(), 0)
        self.assertIn("café ?", main_module.notes.get_recent_notes())
        self.assertNotIn("çáf", main_module.notes.get_recent_notes())

    def test_unrecognized_phrasing_requires_content_present_in_transcription(self):
        main_module.stt.audio_transcription.side_effect = [
            "Peux-tu garder ceci dans mes notes : acheter du café", "exit",
        ]
        self.respond_with_tools(self.tool_call("manage_notes", {"action": "add", "content": "acheter du café"}))
        self.assertEqual(main_module.main(), 0)
        self.assertIn("acheter du café", main_module.notes.get_recent_notes())

    def test_invented_content_is_rejected_for_unrecognized_phrasing(self):
        main_module.stt.audio_transcription.side_effect = [
            "Garde ceci dans mes notes : café", "exit",
        ]
        self.respond_with_tools(self.tool_call("manage_notes", {"action": "add", "content": "acheter une voiture"}))
        self.assertEqual(main_module.main(), 0)
        self.assertFalse(self.path.exists())
        spoken = [call.args[0] for call in main_module.tts.speak.call_args_list]
        self.assertTrue(any("Aucune note enregistrée" in text for text in spoken))

    def test_source_text_above_limit_cannot_be_saved_as_shorter_model_summary(self):
        main_module.stt.audio_transcription.side_effect = [
            "Prends une note : " + "a" * 1001, "exit",
        ]
        self.respond_with_tools(self.tool_call("manage_notes", {"action": "add", "content": "a"}))
        self.assertEqual(main_module.main(), 0)
        self.assertFalse(self.path.exists())

    def test_read_and_search_use_real_storage_then_isolated_presentation(self):
        main_module.notes.add_note("Penser au café ?")
        main_module.stt.audio_transcription.side_effect = ["Lis mes notes", "Cherche café", "exit"]
        self.client.chat.side_effect = [
            SimpleNamespace(message=SimpleNamespace(content="", tool_calls=[
                self.tool_call("manage_notes", {"action": "recent"}),
            ])),
            SimpleNamespace(
                done_reason="stop",
                message=SimpleNamespace(content="Tu as noté : Penser au café ?", tool_calls=[]),
            ),
            SimpleNamespace(message=SimpleNamespace(content="", tool_calls=[
                self.tool_call("manage_notes", {"action": "search", "query": "café"}),
            ])),
            SimpleNamespace(
                done_reason="stop",
                message=SimpleNamespace(content="J'ai trouvé ta note : Penser au café ?", tool_calls=[]),
            ),
        ]
        self.assertEqual(main_module.main(), 0)
        self.assertEqual(self.client.chat.call_count, 4)
        spoken = [call.args[0] for call in main_module.tts.speak.call_args_list]
        self.assertEqual(sum("Penser au café ?" in text for text in spoken), 2)
        self.assertEqual(main_module.wake_word.record_command.call_count, 3)
        for index in (1, 3):
            kwargs = self.client.chat.call_args_list[index].kwargs
            self.assertNotIn("tools", kwargs)
            self.assertEqual(kwargs["keep_alive"], 60)
            self.assertEqual(len(kwargs["messages"]), 2)
            self.assertIn("Penser au café ?", kwargs["messages"][1]["content"])

    def test_consultation_failure_or_invalid_summary_reads_original_with_explicit_warning(self):
        main_module.notes.add_note("à conserver")
        for invalid in (
            ConnectionError("Ollama indisponible"),
            SimpleNamespace(done_reason="stop", message=SimpleNamespace(content="", tool_calls=[])),
            SimpleNamespace(done_reason="length", message=SimpleNamespace(content="texte tronqué", tool_calls=[])),
            SimpleNamespace(done_reason="stop", message=SimpleNamespace(content="", tool_calls=[
                self.tool_call("manage_notes", {"action": "delete", "selector": "1"}),
            ])),
        ):
            with self.subTest(invalid=invalid):
                self.client.chat.reset_mock()
                main_module.stt.audio_transcription.side_effect = ["lis mes notes", "exit"]
                self.client.chat.side_effect = [
                    SimpleNamespace(message=SimpleNamespace(content="", tool_calls=[
                        self.tool_call("manage_notes", {"action": "recent"}),
                    ])),
                    invalid,
                ]
                self.assertEqual(main_module.main(), 0)
                self.assertEqual(self.client.chat.call_count, 2)
                spoken = main_module.tts.speak.call_args_list[-2].args[0]
                self.assertIn("Je n'ai pas pu reformuler", spoken)
                self.assertIn("à conserver", spoken)
                self.assertIn("à conserver", main_module.notes.get_recent_notes())

    def test_read_error_and_invalid_arguments_are_not_rewritten(self):
        for arguments in ({"action": "recent", "extra": True}, {"action": "recent"}):
            with self.subTest(arguments=arguments):
                self.client.chat.reset_mock()
                self.path.write_bytes(b"corrupted SQLite")
                main_module.stt.audio_transcription.side_effect = ["lis mes notes", "exit"]
                self.respond_with_tools(self.tool_call("manage_notes", arguments))
                self.assertEqual(main_module.main(), 0)
                self.client.chat.assert_called_once()
                self.assertIn("Erreur", main_module.tts.speak.call_args_list[-2].args[0])

    def test_mixed_action_and_read_are_not_rewritten(self):
        self.respond_with_tools(
            self.tool_call("manage_notes", {"action": "add", "content": "café ?"}),
            self.tool_call("manage_notes", {"action": "recent"}),
        )
        self.assertEqual(main_module.main(), 0)
        self.client.chat.assert_called_once()
        self.assertIn("Note enregistrée.", main_module.tts.speak.call_args_list[-2].args[0])

    def test_presentation_keeps_date_scope_when_model_omits_single_date(self):
        self.client.chat.return_value = SimpleNamespace(
            done_reason="stop",
            message=SimpleNamespace(content="Tu n'as aucune tâche lundi.", tool_calls=[]),
        )
        answer = main_module._present_consultation(
            self.client, "Et lundi ?", ["Tâches du 02/11/2026 :\nAucune tâche sur cette page."],
        )
        self.assertEqual(answer, "Pour le 02/11/2026 : Tu n'as aucune tâche lundi.")

    def test_dated_presentation_rejects_invented_today_and_overdue_even_with_correct_date(self):
        result = "Tâches du 19/11/2026 :\nTâche 8, prévue le 19/11/2026 : acheter un cadeau à Paul"
        for answer in (
            "Aujourd'hui, le 19/11/2026, achète un cadeau à Paul.",
            "Pour le 19/11/2026, achète un cadeau à Paul. Aucune tâche n'est en retard.",
            "Demain, le 19/11/2026, achète un cadeau à Paul.",
            "Aujourd’hui, achète un cadeau à Paul.",
        ):
            with self.subTest(answer=answer):
                self.client.chat.return_value = SimpleNamespace(
                    done_reason="stop",
                    message=SimpleNamespace(content=answer, tool_calls=[]),
                )
                presented = main_module._present_consultation(
                    self.client, "Que dois-je faire le 19 novembre ?", [result],
                )
                self.assertEqual(presented,
                                 "Je n'ai pas pu reformuler la consultation. Voici les résultats exacts : " + result)

    def test_dated_presentation_accepts_absolute_scope_without_invented_groups(self):
        expected = "Pour le 19/11/2026, tu dois acheter un cadeau à Paul."
        self.client.chat.return_value = SimpleNamespace(
            done_reason="stop", message=SimpleNamespace(content=expected, tool_calls=[]),
        )
        self.assertEqual(main_module._present_consultation(
            self.client, "Le 19 novembre ?", [
                "Tâches du 19/11/2026 :\nTâche 8, prévue le 19/11/2026 : acheter un cadeau à Paul",
            ],
        ), expected)

    def test_presentation_rejects_missing_dates_when_multiple_due_days_cannot_be_anchored(self):
        self.client.chat.return_value = SimpleNamespace(
            done_reason="stop",
            message=SimpleNamespace(content="Tu dois appeler Lucie et acheter du pain.", tool_calls=[]),
        )
        answer = main_module._present_consultation(self.client, "Mes tâches ?", [
            "Tâche 1, prévue le 28/10/2026 : appeler Lucie\n"
            "Tâche 2, prévue le 29/10/2026 : acheter du pain",
        ])
        self.assertIn("Je n'ai pas pu reformuler", answer)
        self.assertIn("28/10/2026", answer)
        self.assertIn("29/10/2026", answer)

    def test_invalid_note_arguments_are_reported_without_accessing_storage(self):
        self.respond_with_tools(self.tool_call("manage_notes", {"action": "add", "content": ""}))
        self.assertEqual(main_module.main(), 0)
        self.assertFalse(self.path.exists())
        self.client.chat.assert_called_once()
        main_module.tts.speak.assert_any_call("Erreur : content doit être un texte non vide.")

    def test_database_error_is_spoken_and_never_reported_as_saved(self):
        self.path.write_bytes(b"corrupted SQLite")
        self.respond_with_tools(self.tool_call("manage_notes", {"action": "add", "content": "café"}))
        self.assertEqual(main_module.main(), 0)
        self.client.chat.assert_called_once()
        spoken = [call.args[0] for call in main_module.tts.speak.call_args_list]
        self.assertTrue(any("Erreur pendant l'exécution" in text for text in spoken))
        self.assertFalse(any("enregistrée" in text for text in spoken))

    def test_general_conversation_does_not_create_database(self):
        self.client.chat.return_value = SimpleNamespace(
            message=SimpleNamespace(content="Bonjour.", tool_calls=[]),
        )
        self.assertEqual(main_module.main(), 0)
        self.assertFalse(self.path.exists())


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
            "http://127.0.0.1:11434/api/show", json={"model": main_module.OLLAMA_MODEL},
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

    def test_invalid_wake_word_gain_env_fails_before_audio_or_network(self):
        with patch.dict("os.environ", {"JARVIS_WAKE_WORD_GAIN": "invalide"}):
            with self.assertRaisesRegex(ValueError, "JARVIS_WAKE_WORD_GAIN"):
                main_module._prepare()
        main_module.require_files.assert_not_called()
        main_module.httpx.post.assert_not_called()
        main_module.sd.check_input_settings.assert_not_called()
        main_module.tts.initialize.assert_not_called()

    def test_comparison_model_uses_the_same_local_metadata_checks(self):
        main_module._check_local_model("candidate:local")
        main_module.httpx.post.assert_called_once_with(
            "http://127.0.0.1:11434/api/show", json={"model": "candidate:local"},
            timeout=60, trust_env=False, follow_redirects=False,
        )
        main_module.tts.initialize.assert_not_called()
        main_module.sd.check_input_settings.assert_not_called()


class MainTimerTests(TestCase):
    def setUp(self):
        self.client = MagicMock()
        self.client.__enter__.return_value = self.client
        self.addCleanup(main_module.timers.clear_all)
        patches = (
            patch.object(main_module, "_prepare", return_value=self.client),
            patch.object(main_module.tts, "speak", return_value=True),
            patch.object(main_module.tts, "play_timer_sound", return_value=True),
            patch.object(main_module.tts, "close"),
            patch.object(main_module.stt, "unload"),
            patch.object(main_module.stt, "record_audio", return_value="audio"),
            patch.object(main_module.stt, "audio_transcription", return_value="exit"),
            patch.object(main_module.fast_path, "match_fast_path", return_value=None),
        )
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)

    def tool_call(self, name, arguments):
        return SimpleNamespace(function=SimpleNamespace(name=name, arguments=arguments))

    def respond_with_tools(self, *calls):
        return SimpleNamespace(
            message=SimpleNamespace(content="", tool_calls=list(calls)),
        )

    def test_validate_manage_timer_rejects_invalid_arguments(self):
        invalid_calls = (
            {},
            {"action": "start"},
            {"action": "start", "duration_seconds": 0},
            {"action": "start", "duration_seconds": 60, "extra": 1},
            {"action": "status", "duration_seconds": 60},
            {"action": "cancel_all", "label": "pâtes"},
            {"action": "pause"},
        )
        for args in invalid_calls:
            with self.subTest(args=args):
                error = main_module._validate_tool_call("manage_timer", args)
                self.assertIsNotNone(error)
                self.assertIn("Erreur", error)

        self.assertIsNone(
            main_module._validate_tool_call(
                "manage_timer", {"action": "start", "duration_seconds": 120, "label": "pâtes"},
            )
        )

    def test_duplicate_timer_start_runs_once_and_clears_on_exit(self):
        started_handles = []

        class FakeHandle:
            def __init__(self, interval, callback, args=()):
                self.interval = interval
                self.callback = callback
                self.args = args
                self.daemon = False
                self.cancelled = False

            def start(self):
                started_handles.append(self)

            def cancel(self):
                self.cancelled = True

        manager = main_module.timers.TimerManager(timer_factory=FakeHandle)
        record_calls = []

        def fake_record_command(**kwargs):
            record_calls.append(kwargs)
            return "audio"

        main_module.stt.audio_transcription.side_effect = [
            "Mets un minuteur de 5 minutes pour les pâtes", "exit",
        ]
        self.client.chat.return_value = self.respond_with_tools(
            self.tool_call("manage_timer", {"action": "start", "duration_seconds": 300, "label": "pâtes"}),
            self.tool_call("manage_timer", {"action": "start", "duration_seconds": 300, "label": "pâtes"}),
        )

        with (
            patch.object(main_module.timers, "_manager", manager),
            patch.object(main_module.timers, "due_event", manager.due_event),
            patch.object(main_module.wake_word, "record_command", side_effect=fake_record_command),
        ):
            self.assertEqual(main_module.main(), 0)

        self.assertEqual(len(started_handles), 1)
        self.assertTrue(started_handles[0].cancelled)
        self.assertEqual(record_calls[0], {})
        self.assertEqual(record_calls[1], {"alert_event": manager.due_event})
        spoken = [call.args[0] for call in main_module.tts.speak.call_args_list]
        self.assertIn(
            "Minuteur pâtes lancé pour 5 minutes. Erreur : minuteur déjà traité pendant cette demande ; non répété.",
            spoken,
        )

    def test_expired_timer_wakes_idle_loop_and_announces_without_no_command_error(self):
        started_handles = []

        class FakeHandle:
            def __init__(self, interval, callback, args=()):
                self.callback = callback
                self.args = args
                self.daemon = False
                self.cancelled = False

            def start(self):
                started_handles.append(self)

            def cancel(self):
                self.cancelled = True

            def fire(self):
                if not self.cancelled:
                    self.callback(*self.args)

        manager = main_module.timers.TimerManager(timer_factory=FakeHandle)
        step = 0

        def fake_record_command(**kwargs):
            nonlocal step
            step += 1
            if step == 1:
                return "start audio"
            if step == 2:
                self.assertIs(kwargs.get("alert_event"), manager.due_event)
                started_handles[0].fire()
                return None
            return "exit audio"

        main_module.stt.audio_transcription.side_effect = [
            "Mets un minuteur de 10 secondes", "exit",
        ]
        self.client.chat.return_value = self.respond_with_tools(
            self.tool_call("manage_timer", {"action": "start", "duration_seconds": 10}),
        )

        with (
            patch.object(main_module.timers, "_manager", manager),
            patch.object(main_module.timers, "due_event", manager.due_event),
            patch.object(main_module.wake_word, "record_command", side_effect=fake_record_command),
        ):
            self.assertEqual(main_module.main(), 0)

        main_module.tts.play_timer_sound.assert_called_once_with()
        spoken = [call.args[0] for call in main_module.tts.speak.call_args_list]
        self.assertIn("Minuteur lancé pour 10 secondes.", spoken)
        self.assertIn("Le minuteur de 10 secondes est terminé.", spoken)
        self.assertNotIn("Je n'ai pas entendu de commande.", spoken)

    def test_ambiguous_timer_cancel_opens_follow_up_without_wake_word(self):
        class FakeHandle:
            def __init__(self, interval, callback, args=()):
                self.daemon = False

            def start(self):
                pass

            def cancel(self):
                pass

        manager = main_module.timers.TimerManager(timer_factory=FakeHandle)
        manager.start(120, "thé vert")
        manager.start(240, "thé noir")

        main_module.stt.audio_transcription.side_effect = ["Annule le minuteur thé", "1", "exit"]
        self.client.chat.side_effect = [
            self.respond_with_tools(self.tool_call("manage_timer", {"action": "cancel", "label": "thé"})),
            self.respond_with_tools(self.tool_call("manage_timer", {"action": "cancel", "label": "1"})),
        ]

        with (
            patch.object(main_module.timers, "_manager", manager),
            patch.object(main_module.timers, "due_event", manager.due_event),
            patch.object(main_module.wake_word, "record_command", return_value="audio") as wake,
        ):
            self.assertEqual(main_module.main(), 0)

        # 1er tour wake word + follow-up sans wake word ("1") + tour "exit".
        self.assertEqual(wake.call_count, 2)
        main_module.stt.record_audio.assert_called_once_with()
        spoken = [call.args[0] for call in main_module.tts.speak.call_args_list]
        self.assertTrue(any("Lequel voulez-vous annuler ?" in text for text in spoken))
        self.assertIn("Minuteur thé vert annulé.", spoken)

    def test_metrics_recorded_for_fast_path_and_llm_turns(self):
        main_module.metrics.turn_metrics.clear()
        main_module.stt.audio_transcription.side_effect = [
            "Quelle heure est-il ?",
            "Explique-moi le ciel bleu",
            "exit",
        ]
        self.client.chat.return_value = SimpleNamespace(
            message=SimpleNamespace(content="Par diffusion de Rayleigh.", tool_calls=[]),
            prompt_eval_count=2240,
            eval_count=18,
        )
        with (
            patch.object(main_module.wake_word, "record_command", return_value="audio"),
            patch.object(main_module.fast_path, "match_fast_path", side_effect=[
                ("get_current_time", {}),
                None,
            ]),
            patch.object(main_module.time, "get_current_time", return_value="14 heures 30"),
            patch.object(main_module.wake_word, "consume_last_capture_ms", side_effect=[1400.0, 2100.0, 900.0]),
        ):
            self.assertEqual(main_module.main(), 0)

        entries = main_module.metrics.turn_metrics.recent()
        self.assertEqual([entry.route for entry in entries], ["fast_path", "llm", "exit"])
        self.assertEqual(entries[0].capture_ms, 1400.0)
        self.assertEqual(entries[0].llm_ms, 0.0)
        self.assertEqual(entries[0].prompt_eval_count, 0)
        self.assertEqual(entries[0].eval_count, 0)
        self.assertEqual(entries[1].capture_ms, 2100.0)
        self.assertEqual(entries[1].prompt_eval_count, 2240)
        self.assertEqual(entries[1].eval_count, 18)
        self.assertEqual(entries[2].route, "exit")

    def test_streaming_chat_pushes_sentences_as_chunks_arrive(self):
        main_module.metrics.turn_metrics.clear()
        main_module.stt.audio_transcription.side_effect = [
            "Explique-moi le ciel",
            "exit",
        ]
        chunks = [
            SimpleNamespace(message=SimpleNamespace(content="Le ciel est ", tool_calls=None)),
            SimpleNamespace(message=SimpleNamespace(content="bleu. ", tool_calls=None)),
            SimpleNamespace(message=SimpleNamespace(content="C'est joli ?", tool_calls=None)),
            SimpleNamespace(
                message=SimpleNamespace(content="", tool_calls=None),
                prompt_eval_count=1200,
                eval_count=25,
            ),
        ]
        self.client.chat.return_value = iter(chunks)

        pushed: list[str] = []
        speaker = Mock()
        speaker.push.side_effect = pushed.append
        speaker.finish.return_value = True

        with (
            patch.object(main_module.wake_word, "record_command", return_value="audio"),
            patch.object(main_module.fast_path, "match_fast_path", return_value=None),
            patch.object(main_module.tts, "StreamingSpeaker", return_value=speaker),
            patch.object(main_module.stt, "record_audio", return_value="audio") as follow_up,
        ):
            self.assertEqual(main_module.main(), 0)

        self.assertTrue(self.client.chat.call_args.kwargs.get("stream"))
        self.assertEqual(pushed, ["Le ciel est bleu.", "C'est joli ?"])
        speaker.finish.assert_called_once_with()
        follow_up.assert_called_once_with()
        entries = main_module.metrics.turn_metrics.recent()
        self.assertEqual([entry.route for entry in entries], ["llm", "exit"])
        self.assertEqual(entries[0].prompt_eval_count, 1200)
        self.assertEqual(entries[0].eval_count, 25)

    def test_streaming_chat_with_tool_call_does_not_stream_tts(self):
        main_module.stt.audio_transcription.side_effect = [
            "Quelle heure est-il ?",
            "exit",
        ]
        tool_call = main_module.ollama.Message.ToolCall(
            function=main_module.ollama.Message.ToolCall.Function(
                name="get_current_time",
                arguments={},
            ),
        )
        first_stream = iter([
            SimpleNamespace(
                message=SimpleNamespace(content="", tool_calls=[tool_call]),
                prompt_eval_count=100,
                eval_count=10,
            ),
        ])
        second_stream = iter([
            SimpleNamespace(message=SimpleNamespace(content="Il est 15 heures. ", tool_calls=None)),
            SimpleNamespace(
                message=SimpleNamespace(content="Bonne journée.", tool_calls=None),
                prompt_eval_count=120,
                eval_count=12,
            ),
        ])
        self.client.chat.side_effect = [first_stream, second_stream]

        pushed: list[str] = []
        speaker_tool = Mock()
        speaker_answer = Mock()
        speaker_answer.push.side_effect = pushed.append
        speaker_answer.finish.return_value = True

        with (
            patch.object(main_module.wake_word, "record_command", return_value="audio"),
            patch.object(main_module.fast_path, "match_fast_path", return_value=None),
            patch.dict(
                main_module.available_functions,
                {"get_current_time": Mock(return_value="15:00")},
            ),
            patch.object(
                main_module.tts,
                "StreamingSpeaker",
                side_effect=[speaker_tool, speaker_answer],
            ),
        ):
            self.assertEqual(main_module.main(), 0)

        speaker_tool.push.assert_not_called()
        speaker_tool.finish.assert_not_called()
        self.assertEqual(pushed, ["Il est 15 heures.", "Bonne journée."])
        speaker_answer.finish.assert_called_once_with()

    def test_streaming_chat_empty_falls_back_to_error_message(self):
        main_module.stt.audio_transcription.side_effect = ["Bonjour", "exit"]
        self.client.chat.return_value = iter([
            SimpleNamespace(message=SimpleNamespace(content="   ", tool_calls=None)),
        ])
        speaker = Mock()
        with (
            patch.object(main_module.wake_word, "record_command", return_value="audio"),
            patch.object(main_module.fast_path, "match_fast_path", return_value=None),
            patch.object(main_module.tts, "StreamingSpeaker", return_value=speaker),
        ):
            self.assertEqual(main_module.main(), 0)

        speaker.abort.assert_called_once_with()
        spoken = [call.args[0] for call in main_module.tts.speak.call_args_list]
        self.assertTrue(any("aucune réponse exploitable" in text for text in spoken))

    def test_streaming_chat_tts_failure_raises_error(self):
        main_module.stt.audio_transcription.side_effect = ["Bonjour"]
        self.client.chat.return_value = iter([
            SimpleNamespace(message=SimpleNamespace(content="Première phrase. ", tool_calls=None)),
        ])
        speaker = Mock()
        speaker.finish.return_value = False
        with (
            patch.object(main_module.wake_word, "record_command", return_value="audio"),
            patch.object(main_module.fast_path, "match_fast_path", return_value=None),
            patch.object(main_module.tts, "StreamingSpeaker", return_value=speaker),
        ):
            self.assertEqual(main_module.main(), 1)
