import importlib
import sys
from types import ModuleType, SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch


def load_main_module():
    stt = ModuleType("jarvis.voice.speech_to_text")
    stt.record_audio = Mock()
    stt.audio_transcription = Mock()
    stt.AudioCaptureError = type("AudioCaptureError", (RuntimeError,), {})

    tts = ModuleType("jarvis.voice.text_to_speech")
    tts.speak = Mock()

    wake_word = ModuleType("jarvis.voice.wake_word")
    wake_word.wait_for_wake_word = Mock()
    wake_word.WakeWordError = type("WakeWordError", (RuntimeError,), {})

    tools = ModuleType("jarvis.tools")
    tools.application = SimpleNamespace(open_application=Mock())
    tools.time = SimpleNamespace(get_current_time=Mock())
    tools.shutdown = SimpleNamespace(is_exit_command=Mock())

    ollama = ModuleType("ollama")
    ollama.chat = Mock()
    ollama.RequestError = type("RequestError", (Exception,), {})
    ollama.ResponseError = type("ResponseError", (Exception,), {})

    sys.modules.pop("jarvis.main", None)
    with patch.dict(
        sys.modules,
        {
            "ollama": ollama,
            "jarvis.tools": tools,
            "jarvis.voice.speech_to_text": stt,
            "jarvis.voice.text_to_speech": tts,
            "jarvis.voice.wake_word": wake_word,
        },
    ):
        module = importlib.import_module("jarvis.main")

    return module


main_module = load_main_module()


class MainWakeWordTests(TestCase):
    def setUp(self):
        main_module.wake_word.wait_for_wake_word.reset_mock(
            return_value=True,
            side_effect=True,
        )
        main_module.tts.speak.reset_mock(return_value=True, side_effect=True)
        main_module.stt.record_audio.reset_mock(
            return_value=True,
            side_effect=True,
        )
        main_module.stt.audio_transcription.reset_mock(
            return_value=True,
            side_effect=True,
        )
        main_module.shutdown.is_exit_command.reset_mock(
            return_value=True,
            side_effect=True,
        )
        main_module.ollama.chat.reset_mock(return_value=True, side_effect=True)

    def test_waits_for_wake_word_before_each_recording(self):
        events = []
        main_module.wake_word.wait_for_wake_word.side_effect = (
            lambda: events.append("wake")
        )
        main_module.tts.speak.side_effect = (
            lambda text: events.append(("speak", text))
        )
        main_module.stt.record_audio.side_effect = (
            lambda filename: events.append("record") or "audio.wav"
        )
        main_module.stt.audio_transcription.side_effect = [
            "Bonjour",
            "exit",
        ]
        main_module.shutdown.is_exit_command.side_effect = (
            lambda text: text == "exit"
        )
        main_module.ollama.chat.return_value = SimpleNamespace(
            message=SimpleNamespace(content="Bonjour !", tool_calls=[])
        )

        main_module.main()

        self.assertEqual(
            main_module.wake_word.wait_for_wake_word.call_count,
            2,
        )
        self.assertEqual(
            [event for event in events if event in ("wake", "record")],
            ["wake", "record", "wake", "record"],
        )
        for index, event in enumerate(events):
            if event == "record":
                self.assertEqual(events[index - 1], ("speak", "Je vous écoute."))
        self.assertEqual(main_module.ollama.chat.call_count, 1)

    def test_empty_transcription_does_not_call_ollama(self):
                main_module.wake_word.wait_for_wake_word.side_effect = [None, None]
                main_module.stt.record_audio.return_value = "audio.wav"
                main_module.stt.audio_transcription.side_effect = ["", "exit"]
                main_module.shutdown.is_exit_command.side_effect = (
                    lambda text: text == "exit"
                )

                main_module.main()

                self.assertEqual(main_module.ollama.chat.call_count, 0)

    def test_no_audio_skips_transcription(self):
                main_module.wake_word.wait_for_wake_word.side_effect = [None, None]
                main_module.stt.record_audio.side_effect = [None, "audio.wav"]
                main_module.stt.audio_transcription.return_value = "exit"
                main_module.shutdown.is_exit_command.side_effect = (
                    lambda text: text == "exit"
                )

                main_module.main()

                self.assertEqual(main_module.stt.audio_transcription.call_count, 1)
                self.assertEqual(main_module.ollama.chat.call_count, 0)

    def test_ollama_error_discards_failed_turn_and_continues(self):
                transcripts = iter(["première demande", "deuxième demande", "exit"])
                main_module.wake_word.wait_for_wake_word.side_effect = [None, None, None]
                main_module.stt.record_audio.side_effect = [
                    "first.wav",
                    "second.wav",
                    "exit.wav",
                ]
                main_module.stt.audio_transcription.side_effect = lambda _: next(transcripts)
                main_module.shutdown.is_exit_command.side_effect = (
                    lambda text: text == "exit"
                )
                response = SimpleNamespace(
                    message=SimpleNamespace(content="Réponse", tool_calls=[])
                )
                snapshots = []

                def chat(**kwargs):
                    snapshots.append(
                        [dict(message) if isinstance(message, dict) else message
                         for message in kwargs["messages"]]
                    )
                    if len(snapshots) == 1:
                        raise main_module.ollama.RequestError("offline")
                    return response

                main_module.ollama.chat.side_effect = chat

                main_module.main()

                self.assertEqual(len(snapshots), 2)
                self.assertEqual(
                    [message.get("content") for message in snapshots[1]
                     if isinstance(message, dict) and message.get("role") == "user"],
                    ["deuxième demande"],
                )
