from contextlib import redirect_stdout
from io import BytesIO
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
import wave

from jarvis.voice import text_to_speech as tts


class TextToSpeechTests(TestCase):
    def setUp(self):
        self.voice = Mock()
        self.voice.config.sample_rate = 22050

        def synthesize(_text, output):
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(22050)
            output.writeframes(b"\0\0" * 2205)

        self.voice.synthesize_wav.side_effect = synthesize
        patches = (
            patch.object(tts, "_voice", None),
            patch.object(tts, "require_files"),
            patch.object(tts.PiperVoice, "load", return_value=self.voice),
            patch.object(tts.pygame, "mixer"),
        )
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        tts.pygame.mixer.get_init.return_value = None
        tts.pygame.mixer.music.get_busy.return_value = False

    def test_generates_wav_in_memory_and_reuses_voice(self):
        data = []

        def load(source, format_hint):
            self.assertIsInstance(source, BytesIO)
            self.assertEqual(format_hint, "wav")
            data.append(source.read())

        tts.pygame.mixer.music.load.side_effect = load
        self.assertTrue(tts.speak("Bonjour"))
        self.assertTrue(tts.speak("À bientôt"))
        tts.PiperVoice.load.assert_called_once_with(
            tts.PIPER_MODEL, config_path=tts.PIPER_CONFIG, use_cuda=False,
        )
        for audio in data:
            with wave.open(BytesIO(audio)) as wav:
                self.assertEqual(wav.getframerate(), 22050)
                self.assertEqual(wav.getnframes(), 2205)
        self.assertEqual(tts.pygame.mixer.music.play.call_count, 2)

    def test_mixer_initialization_is_lazy(self):
        tts.pygame.mixer.init.assert_not_called()
        self.assertTrue(tts.speak("Bonjour"))
        tts.pygame.mixer.init.assert_called_once()

    def test_synthesis_error_stops_and_unloads_playback(self):
        tts.pygame.mixer.get_init.return_value = (44100, -16, 2)
        self.voice.synthesize_wav.side_effect = RuntimeError("synthesis failed")
        output = StringIO()
        with redirect_stdout(output):
            self.assertFalse(tts.speak("Bonjour"))
        self.assertIn("synthesis failed", output.getvalue())
        tts.pygame.mixer.music.play.assert_not_called()
        tts.pygame.mixer.music.stop.assert_called_once()
        tts.pygame.mixer.music.unload.assert_called_once()

    def test_playback_error_is_reported_as_failure(self):
        tts.pygame.mixer.music.play.side_effect = tts.pygame.error("no output")
        self.assertFalse(tts.speak("Bonjour"))

    def test_cleanup_error_is_not_reported_as_success(self):
        tts.pygame.mixer.get_init.return_value = (44100, -16, 2)
        tts.pygame.mixer.music.unload.side_effect = tts.pygame.error("unload failed")
        self.assertFalse(tts.speak("Bonjour"))

    def test_empty_text_does_not_initialize_audio(self):
        self.assertFalse(tts.speak(" \n "))
        tts.PiperVoice.load.assert_not_called()
        tts.pygame.mixer.init.assert_not_called()

    def test_wav_without_samples_is_not_reported_as_success(self):
        self.voice.synthesize_wav.side_effect = None
        self.assertFalse(tts.speak("..."))
        tts.pygame.mixer.music.play.assert_not_called()

    def test_missing_voice_never_invokes_loader(self):
        from jarvis.config import require_files

        with (
            TemporaryDirectory() as temporary,
            patch.object(tts, "PIPER_MODEL", Path(temporary) / "missing.onnx"),
            patch.object(tts, "require_files", side_effect=require_files),
        ):
            self.assertFalse(tts.speak("Bonjour"))
        tts.PiperVoice.load.assert_not_called()

    def test_inference_error_is_reported(self):
        self.voice.synthesize_wav.side_effect = tts.INFERENCE_ERRORS[1]("bad model")
        self.assertFalse(tts.speak("Bonjour"))

    def test_close_releases_mixer(self):
        tts.pygame.mixer.get_init.return_value = (44100, -16, 2)
        tts.close()
        tts.pygame.mixer.quit.assert_called_once()
