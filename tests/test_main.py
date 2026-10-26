import importlib
import sys
from types import ModuleType, SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch


def load_main_module():
    stt = ModuleType("jarvis.voice.speech_to_text")
    stt.record_audio = Mock()
    stt.audio_transcription = Mock()

    tts = ModuleType("jarvis.voice.text_to_speech")
    tts.speak = Mock()

    wake_word = ModuleType("jarvis.voice.wake_word")
    wake_word.wait_for_wake_word = Mock()

    tools = ModuleType("jarvis.tools")
    tools.application = SimpleNamespace(open_application=Mock())
    tools.time = SimpleNamespace(get_current_time=Mock())
    tools.shutdown = SimpleNamespace(is_exit_command=Mock())

    ollama = ModuleType("ollama")
    ollama.chat = Mock()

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
