from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import patch

from jarvis.voice import text_to_speech as tts


class TextToSpeechTests(TestCase):
    def test_mixer_is_initialized_only_when_speaking(self):
        def fail_run(coroutine):
            coroutine.close()
            raise RuntimeError("offline")

        with (
            patch.object(tts.pygame.mixer, "get_init", return_value=None),
            patch.object(tts.pygame.mixer, "init") as mixer_init,
            patch.object(tts.asyncio, "run", side_effect=fail_run),
            patch.object(tts.os, "remove"),
            redirect_stdout(StringIO()),
        ):
            result = tts.speak("Bonjour")

        mixer_init.assert_called_once_with()
        self.assertFalse(result)
