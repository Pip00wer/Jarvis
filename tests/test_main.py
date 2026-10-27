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

    def test_tool_loop_is_bounded_and_unexecuted_calls_are_recorded(self):
        main_module.stt.audio_transcription.side_effect = ["ouvre test", "exit"]
        self.client.chat.return_value = self.tool_response()
        snapshots = []

        def chat(**kwargs):
            snapshots.append(list(kwargs["messages"]))
            return self.tool_response()

        self.client.chat.side_effect = chat
        with (
            patch.object(main_module, "MAX_TOOL_ROUNDS", 2),
            patch.dict(main_module.available_functions, {"open_application": Mock()}) as tools,
        ):
            self.assertEqual(main_module.main(), 0)
            self.assertEqual(tools["open_application"].call_count, 2)
        self.assertEqual(len(snapshots), 3)
        self.assertTrue(any(
            "limite" in call.args[0] for call in main_module.tts.speak.call_args_list
        ))

    def test_transport_failure_after_action_preserves_trace_without_repeating_action(self):
        main_module.stt.audio_transcription.side_effect = ["ouvre test", "bonjour", "exit"]
        snapshots = []

        def chat(**kwargs):
            snapshots.append(list(kwargs["messages"]))
            if len(snapshots) == 1:
                return self.tool_response()
            if len(snapshots) == 2:
                raise ConnectionError("stopped after action")
            return self.response()

        self.client.chat.side_effect = chat
        with patch.dict(
            main_module.available_functions, {"open_application": Mock(return_value=True)},
        ) as tools:
            self.assertEqual(main_module.main(), 0)
            tools["open_application"].assert_called_once_with(app_name="test")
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
