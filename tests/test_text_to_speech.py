from contextlib import redirect_stdout
from io import BytesIO
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
import wave

import numpy as np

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
            patch.object(tts, "_wake_sound", None),
            patch.object(tts, "_timer_sound", None),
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

    def test_wake_chime_wav_is_short_mono_pcm_without_clicks(self):
        raw_wav = tts._build_wake_chime_wav()
        with wave.open(BytesIO(raw_wav), "rb") as wav_file:
            self.assertEqual(wav_file.getnchannels(), 1)
            self.assertEqual(wav_file.getsampwidth(), 2)
            self.assertEqual(wav_file.getframerate(), tts._WAKE_CHIME_RATE)
            duration = wav_file.getnframes() / wav_file.getframerate()
            self.assertGreaterEqual(duration, 0.08)
            self.assertLessEqual(duration, 0.15)
            samples = np.frombuffer(wav_file.readframes(wav_file.getnframes()), dtype="<i2")

        self.assertGreater(int(np.max(np.abs(samples))), 1000)
        self.assertEqual(int(samples[0]), 0)
        self.assertEqual(int(samples[-1]), 0)

    def test_play_wake_sound_reuses_cached_sound_and_sets_volume(self):
        tts.pygame.mixer.get_init.return_value = (44100, -16, 2)
        sound = Mock()
        captured_wavs = []

        def build_sound(source):
            self.assertIsInstance(source, BytesIO)
            captured_wavs.append(source.read())
            return sound

        tts.pygame.mixer.Sound.side_effect = build_sound

        self.assertTrue(tts.play_wake_sound())
        self.assertTrue(tts.play_wake_sound())

        self.assertEqual(tts.pygame.mixer.Sound.call_count, 1)
        self.assertEqual(len(captured_wavs), 1)
        with wave.open(BytesIO(captured_wavs[0]), "rb") as wav_file:
            self.assertGreater(wav_file.getnframes(), 0)
        self.assertEqual(sound.set_volume.call_count, 2)
        sound.set_volume.assert_called_with(tts.WAKE_SOUND_VOLUME)
        self.assertEqual(sound.play.call_count, 2)
        tts.pygame.mixer.music.play.assert_not_called()

    def test_play_wake_sound_skips_when_disabled_zero_volume_or_mixer_closed(self):
        self.assertFalse(tts.play_wake_sound())
        tts.pygame.mixer.init.assert_not_called()
        tts.pygame.mixer.Sound.assert_not_called()

        tts.pygame.mixer.get_init.return_value = (44100, -16, 2)
        with patch.object(tts, "WAKE_SOUND_ENABLED", False):
            self.assertFalse(tts.play_wake_sound())
        with patch.object(tts, "WAKE_SOUND_VOLUME", 0.0):
            self.assertFalse(tts.play_wake_sound())
        tts.pygame.mixer.Sound.assert_not_called()

    def test_play_wake_sound_rejects_invalid_volume_without_raising(self):
        tts.pygame.mixer.get_init.return_value = (44100, -16, 2)
        for bad_volume in (-0.1, 1.5, float("nan"), float("inf"), True):
            with self.subTest(bad_volume=bad_volume):
                output = StringIO()
                with (
                    patch.object(tts, "WAKE_SOUND_VOLUME", bad_volume),
                    redirect_stdout(output),
                ):
                    self.assertFalse(tts.play_wake_sound())
                self.assertIn("signal sonore", output.getvalue())
        tts.pygame.mixer.Sound.assert_not_called()

    def test_play_wake_sound_error_is_non_fatal_and_resets_cache(self):
        tts.pygame.mixer.get_init.return_value = (44100, -16, 2)
        failing_sound = Mock()
        failing_sound.play.side_effect = tts.pygame.error("channel busy")
        working_sound = Mock()
        tts.pygame.mixer.Sound.side_effect = [failing_sound, working_sound]

        output = StringIO()
        with redirect_stdout(output):
            self.assertFalse(tts.play_wake_sound())
        self.assertIn("channel busy", output.getvalue())
        self.assertIsNone(tts._wake_sound)

        self.assertTrue(tts.play_wake_sound())
        working_sound.play.assert_called_once_with()

    def test_close_resets_cached_wake_sound(self):
        tts.pygame.mixer.get_init.return_value = (44100, -16, 2)
        tts.pygame.mixer.Sound.return_value = Mock()
        self.assertTrue(tts.play_wake_sound())
        self.assertIsNotNone(tts._wake_sound)

        tts.close()
        self.assertIsNone(tts._wake_sound)
        tts.pygame.mixer.quit.assert_called_once()

    def test_reinitialize_resets_wake_sound_and_restarts_mixer_without_reloading_voice(self):
        tts.pygame.mixer.get_init.return_value = (44100, -16, 2)
        tts.pygame.mixer.Sound.return_value = Mock()
        self.assertTrue(tts.play_wake_sound())
        self.assertIsNotNone(tts._wake_sound)

        events = []
        tts.pygame.mixer.quit.side_effect = lambda: events.append("quit")
        tts.pygame.mixer.init.side_effect = lambda: events.append("init")

        tts.reinitialize()
        self.assertEqual(events, ["quit", "init"])
        self.assertIsNone(tts._wake_sound)
        tts.PiperVoice.load.assert_not_called()

        events.clear()
        tts.pygame.mixer.quit.side_effect = tts.pygame.error("stale device")
        tts.reinitialize()
        self.assertEqual(events, ["init"])

    def test_speak_reinitializes_mixer_once_on_transient_playback_error(self):
        tts.pygame.mixer.get_init.return_value = (44100, -16, 2)
        tts._wake_sound = Mock()
        loaded_payloads = []

        def load(source, format_hint):
            self.assertEqual(format_hint, "wav")
            loaded_payloads.append(source.read())

        tts.pygame.mixer.music.load.side_effect = load
        tts.pygame.mixer.music.play.side_effect = [tts.pygame.error("device lost"), None]

        output = StringIO()
        with redirect_stdout(output):
            self.assertTrue(tts.speak("Bonjour"))

        self.assertIn("tentative de réinitialisation", output.getvalue())
        self.voice.synthesize_wav.assert_called_once()
        tts.pygame.mixer.quit.assert_called_once()
        tts.pygame.mixer.init.assert_called_once()
        self.assertIsNone(tts._wake_sound)
        self.assertEqual(tts.pygame.mixer.music.play.call_count, 2)
        self.assertEqual(len(loaded_payloads), 2)
        self.assertGreater(len(loaded_payloads[0]), 0)
        self.assertEqual(loaded_payloads[0], loaded_payloads[1])

    def test_speak_fails_cleanly_when_playback_still_fails_after_reinitialize(self):
        tts.pygame.mixer.get_init.return_value = (44100, -16, 2)
        tts.pygame.mixer.music.play.side_effect = tts.pygame.error("no output")

        output = StringIO()
        with redirect_stdout(output):
            self.assertFalse(tts.speak("Bonjour"))

        self.voice.synthesize_wav.assert_called_once()
        tts.pygame.mixer.quit.assert_called_once()
        tts.pygame.mixer.init.assert_called_once()
        self.assertEqual(tts.pygame.mixer.music.play.call_count, 2)
        self.assertIn("Erreur TTS locale", output.getvalue())

    def test_speak_fails_cleanly_when_reinitialize_fails(self):
        tts.pygame.mixer.get_init.return_value = (44100, -16, 2)
        tts.pygame.mixer.music.play.side_effect = tts.pygame.error("device lost")
        tts.pygame.mixer.init.side_effect = tts.pygame.error("no audio device")

        output = StringIO()
        with redirect_stdout(output):
            self.assertFalse(tts.speak("Bonjour"))

        self.voice.synthesize_wav.assert_called_once()
        tts.pygame.mixer.quit.assert_called_once()
        tts.pygame.mixer.init.assert_called_once()
        self.assertEqual(tts.pygame.mixer.music.play.call_count, 1)
        self.assertIn("no audio device", output.getvalue())

    def test_speak_skips_reinitialize_when_stop_event_is_set(self):
        import threading

        tts.pygame.mixer.get_init.return_value = (44100, -16, 2)
        stop_event = threading.Event()

        def fail_and_stop():
            stop_event.set()
            raise tts.pygame.error("interrupted")

        tts.pygame.mixer.music.play.side_effect = fail_and_stop
        self.assertTrue(tts.speak("Bonjour", stop_event=stop_event))
        tts.pygame.mixer.quit.assert_not_called()
        tts.pygame.mixer.init.assert_not_called()

    def test_timer_chime_wav_is_valid_anti_click_and_cached(self):
        payload = tts._build_timer_chime_wav()
        with wave.open(BytesIO(payload), "rb") as wav:
            self.assertEqual(wav.getnchannels(), 1)
            self.assertEqual(wav.getsampwidth(), 2)
            self.assertEqual(wav.getframerate(), tts._WAKE_CHIME_RATE)
            samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
        self.assertGreater(len(samples), int(0.35 * tts._WAKE_CHIME_RATE))
        self.assertEqual(int(samples[0]), 0)
        self.assertEqual(int(samples[-1]), 0)

        tts.pygame.mixer.get_init.return_value = (44100, -16, 2)
        channel = Mock()
        channel.get_busy.side_effect = [True, False, False]
        sound = Mock()
        sound.play.return_value = channel
        tts.pygame.mixer.Sound.return_value = sound

        self.assertTrue(tts.play_timer_sound())
        self.assertTrue(tts.play_timer_sound())
        tts.pygame.mixer.Sound.assert_called_once()
        sound.set_volume.assert_called_with(tts.TIMER_SOUND_VOLUME)
        self.assertEqual(sound.play.call_count, 2)

        tts.close()
        self.assertIsNone(tts._timer_sound)

    def test_play_timer_sound_handles_stop_event_and_non_fatal_errors(self):
        import threading

        tts.pygame.mixer.get_init.return_value = (44100, -16, 2)
        stop_event = threading.Event()
        channel = Mock()

        def busy_then_stop():
            stop_event.set()
            return True

        channel.get_busy.side_effect = busy_then_stop
        sound = Mock()
        sound.play.return_value = channel
        tts.pygame.mixer.Sound.return_value = sound

        self.assertFalse(tts.play_timer_sound(stop_event=stop_event))
        channel.stop.assert_called_once_with()

        failing = Mock()
        failing.play.side_effect = tts.pygame.error("audio busy")
        tts._timer_sound = None
        tts.pygame.mixer.Sound.return_value = failing
        output = StringIO()
        with redirect_stdout(output):
            self.assertFalse(tts.play_timer_sound())
        self.assertIn("audio busy", output.getvalue())
        self.assertIsNone(tts._timer_sound)

    def test_iter_complete_sentences_preserves_abbreviations_and_decimals(self):
        text = "M. Dupont mesure 1.75 m. Voici le résultat ! Et ensuite ?\nNouvelle ligne."
        sentences, rest = tts.iter_complete_sentences(text)
        self.assertEqual(
            sentences,
            [
                "M. Dupont mesure 1.75 m.",
                "Voici le résultat !",
                "Et ensuite ?",
            ],
        )
        self.assertEqual(rest, "Nouvelle ligne.")

        sentences, rest = tts.iter_complete_sentences("Dr. Martin arrive")
        self.assertEqual(sentences, [])
        self.assertEqual(rest, "Dr. Martin arrive")

    def test_streaming_speaker_synthesizes_and_plays_multiple_sentences(self):
        spoken_texts = []
        loaded_wavs = []

        def synth(text, output):
            spoken_texts.append(text)
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(22050)
            output.writeframes(b"\0\0" * 2205)

        def load(source, format_hint):
            self.assertIsInstance(source, BytesIO)
            self.assertEqual(format_hint, "wav")
            loaded_wavs.append(source.read())

        self.voice.synthesize_wav.side_effect = synth
        tts.pygame.mixer.music.load.side_effect = load
        tts.pygame.mixer.get_init.side_effect = [None, (44100, -16, 2), (44100, -16, 2)]

        speaker = tts.StreamingSpeaker()
        speaker.push("   ")
        speaker.push("...")
        speaker.push("Première phrase.")
        speaker.push("Deuxième phrase.")
        self.assertTrue(speaker.finish())
        self.assertEqual(spoken_texts, ["Première phrase.", "Deuxième phrase."])
        self.assertEqual(len(loaded_wavs), 2)
        tts.pygame.mixer.init.assert_called_once()
        tts.pygame.mixer.music.stop.assert_called()
        tts.pygame.mixer.music.unload.assert_called()

    def test_streaming_speaker_recovers_from_playback_error(self):
        tts.pygame.mixer.get_init.return_value = (44100, -16, 2)
        tts.pygame.mixer.music.play.side_effect = [tts.pygame.error("device lost"), None]

        speaker = tts.StreamingSpeaker()
        speaker.push("Bonjour.")
        output = StringIO()
        with redirect_stdout(output):
            self.assertTrue(speaker.finish())
        self.assertIn("tentative de réinitialisation", output.getvalue())
        self.assertEqual(tts.pygame.mixer.music.play.call_count, 2)

    def test_streaming_speaker_reports_synthesis_error_and_stops(self):
        tts.pygame.mixer.get_init.return_value = (44100, -16, 2)
        self.voice.synthesize_wav.side_effect = RuntimeError("piper crash")

        speaker = tts.StreamingSpeaker()
        speaker.push("Bonjour.")
        speaker.push("Suite.")
        output = StringIO()
        with redirect_stdout(output):
            self.assertFalse(speaker.finish())
        self.assertIn("piper crash", output.getvalue())
        tts.pygame.mixer.music.play.assert_not_called()

    def test_streaming_speaker_respects_stop_event_and_abort(self):
        import threading

        stop_event = threading.Event()
        tts.pygame.mixer.get_init.return_value = (44100, -16, 2)

        def busy_then_stop():
            stop_event.set()
            return True

        tts.pygame.mixer.music.get_busy.side_effect = busy_then_stop
        speaker = tts.StreamingSpeaker(stop_event=stop_event)
        speaker.push("Première phrase.")
        speaker.push("Deuxième phrase.")
        self.assertTrue(speaker.finish())

        speaker2 = tts.StreamingSpeaker()
        speaker2.push("En cours.")
        speaker2.abort()
        self.assertTrue(speaker2.finish())
