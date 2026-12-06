from io import BytesIO
import math
import queue
import re
import threading
import wave

import numpy as np
from piper import PiperVoice
import pygame

from jarvis.config import (
    PIPER_CONFIG,
    PIPER_MODEL,
    TIMER_SOUND_VOLUME,
    WAKE_SOUND_ENABLED,
    WAKE_SOUND_VOLUME,
    require_files,
)
from jarvis.voice import INFERENCE_ERRORS


_voice: PiperVoice | None = None
_voice_lock = threading.Lock()
_wake_sound: pygame.mixer.Sound | None = None
_timer_sound: pygame.mixer.Sound | None = None
_WAKE_CHIME_RATE = 22050
_ABBREVIATION_RE = re.compile(
    r"(?:\b(?:M|Mme|Mlle|Dr|Prof|St|Ste|etc|ex|cf|vol|env|approx)|(?:^|\s)[A-ZÀ-ÖØ-Þ])\.$"
)
_SENTENCE_END_RE = re.compile(r"(?:[.!?…]+\s+|\n+)")


class TextToSpeechError(RuntimeError):
    pass


def _render_tone(
    frequency: float,
    duration_seconds: float,
    fade_in_seconds: float,
    fade_out_seconds: float,
    sample_rate: int = _WAKE_CHIME_RATE,
) -> np.ndarray:
    count = int(round(duration_seconds * sample_rate))
    times = np.arange(count, dtype=np.float64) / sample_rate
    wave_samples = np.sin(2.0 * np.pi * frequency * times)
    envelope = np.ones(count, dtype=np.float64)

    fade_in = min(int(round(fade_in_seconds * sample_rate)), count)
    if fade_in > 0:
        envelope[:fade_in] *= 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, fade_in, endpoint=False)))

    fade_out = min(int(round(fade_out_seconds * sample_rate)), count)
    if fade_out > 0:
        envelope[-fade_out:] *= 0.5 * (1.0 + np.cos(np.linspace(0.0, np.pi, fade_out, endpoint=True)))

    return wave_samples * envelope


def _build_wake_chime_wav() -> bytes:
    """Synthétise en mémoire un court carillon doux à deux notes sans clic audio."""
    first = _render_tone(587.33, 0.050, 0.008, 0.014)
    second = _render_tone(880.0, 0.060, 0.008, 0.032)
    samples = np.concatenate((first, second))
    pcm = np.clip(samples * 0.75 * 32767, -32768, 32767).astype("<i2")

    with BytesIO() as buffer:
        with wave.open(buffer, "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(_WAKE_CHIME_RATE)
            wav_file.writeframes(pcm.tobytes())
        return buffer.getvalue()


def _build_timer_chime_wav() -> bytes:
    """Synthétise en mémoire un carillon de fin de minuteur à trois notes sans clic audio."""
    gap = np.zeros(int(round(0.045 * _WAKE_CHIME_RATE)), dtype=np.float64)
    first = _render_tone(659.25, 0.090, 0.008, 0.024)
    second = _render_tone(880.0, 0.090, 0.008, 0.024)
    third = _render_tone(1046.50, 0.160, 0.008, 0.055)
    samples = np.concatenate((first, gap, second, gap, third))
    pcm = np.clip(samples * 0.78 * 32767, -32768, 32767).astype("<i2")

    with BytesIO() as buffer:
        with wave.open(buffer, "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(_WAKE_CHIME_RATE)
            wav_file.writeframes(pcm.tobytes())
        return buffer.getvalue()


def _get_wake_sound() -> pygame.mixer.Sound:
    global _wake_sound

    if _wake_sound is None:
        with BytesIO(_build_wake_chime_wav()) as audio:
            _wake_sound = pygame.mixer.Sound(audio)

    return _wake_sound


def _get_timer_sound() -> pygame.mixer.Sound:
    global _timer_sound

    if _timer_sound is None:
        with BytesIO(_build_timer_chime_wav()) as audio:
            _timer_sound = pygame.mixer.Sound(audio)

    return _timer_sound


def play_wake_sound() -> bool:
    """Joue un bref signal sonore non bloquant au réveil ; tout échec reste non fatal."""
    global _wake_sound

    if not WAKE_SOUND_ENABLED:
        return False

    volume = WAKE_SOUND_VOLUME
    if isinstance(volume, bool) or not isinstance(volume, (int, float)) or not math.isfinite(volume):
        print("Erreur signal sonore de réveil : volume configuré invalide.")
        return False
    if not 0.0 <= volume <= 1.0:
        print("Erreur signal sonore de réveil : le volume doit être compris entre 0 et 1.")
        return False
    if volume == 0.0 or pygame.mixer.get_init() is None:
        return False

    try:
        sound = _get_wake_sound()
        sound.set_volume(float(volume))
        sound.play()
        return True
    except (OSError, ValueError, RuntimeError, wave.Error, pygame.error) as error:
        _wake_sound = None
        print(f"Erreur signal sonore de réveil : {error}")
        return False


def play_timer_sound(stop_event: threading.Event | None = None) -> bool:
    """Joue le carillon de fin de minuteur avant l'annonce vocale ; tout échec reste non fatal."""
    global _timer_sound

    if stop_event is not None and stop_event.is_set():
        return False

    volume = TIMER_SOUND_VOLUME
    if isinstance(volume, bool) or not isinstance(volume, (int, float)) or not math.isfinite(volume):
        print("Erreur signal sonore de minuteur : volume configuré invalide.")
        return False
    if not 0.0 <= volume <= 1.0:
        print("Erreur signal sonore de minuteur : le volume doit être compris entre 0 et 1.")
        return False
    if volume == 0.0 or pygame.mixer.get_init() is None:
        return False

    try:
        sound = _get_timer_sound()
        sound.set_volume(float(volume))
        channel = sound.play()
        if channel is not None:
            clock = pygame.time.Clock()
            while channel.get_busy():
                if stop_event is not None and stop_event.is_set():
                    channel.stop()
                    return False
                clock.tick(20)
        return True
    except (OSError, ValueError, RuntimeError, wave.Error, pygame.error) as error:
        _timer_sound = None
        print(f"Erreur signal sonore de minuteur : {error}")
        return False


def _get_voice() -> PiperVoice:
    global _voice

    with _voice_lock:
        if _voice is None:
            require_files((PIPER_MODEL, PIPER_CONFIG))
            _voice = PiperVoice.load(PIPER_MODEL, config_path=PIPER_CONFIG, use_cuda=False)
        return _voice


def initialize() -> None:
    _get_voice()
    if pygame.mixer.get_init() is None:
        pygame.mixer.init()


def close() -> None:
    global _wake_sound, _timer_sound
    _wake_sound = None
    _timer_sound = None
    if pygame.mixer.get_init() is not None:
        pygame.mixer.quit()


def reinitialize() -> None:
    """Réinitialise la sortie audio pygame sur le périphérique actif (sans recharger Piper)."""
    try:
        close()
    except pygame.error:
        pass
    pygame.mixer.init()


def _play_wav(audio: BytesIO, stop_event: threading.Event | None) -> None:
    audio.seek(0)
    pygame.mixer.music.load(audio, "wav")
    pygame.mixer.music.play()
    clock = pygame.time.Clock()
    while pygame.mixer.music.get_busy():
        if stop_event is not None and stop_event.is_set():
            break
        clock.tick(20)


def _synthesize_to_wav(text: str) -> BytesIO:
    """Synthétise un texte en flux WAV en mémoire (l'appelant doit fermer le BytesIO)."""
    audio = BytesIO()
    try:
        with _voice_lock:
            voice = _get_voice() if _voice is None else _voice
            with wave.open(audio, "wb") as wav_file:
                # Un en-tête valide évite de masquer une erreur d'inférence à la fermeture.
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(voice.config.sample_rate)
                voice.synthesize_wav(text, wav_file)
        audio.seek(0)
        with wave.open(audio, "rb") as wav_file:
            if wav_file.getnframes() == 0:
                raise TextToSpeechError("La synthèse n'a produit aucun échantillon audio.")
        audio.seek(0)
        return audio
    except BaseException:
        audio.close()
        raise


def _play_audio_with_recovery(
    audio: BytesIO, stop_event: threading.Event | None
) -> None:
    try:
        _play_wav(audio, stop_event)
    except pygame.error as playback_error:
        if stop_event is not None and stop_event.is_set():
            return
        print(
            f"Sortie audio interrompue ({playback_error}) ; "
            "tentative de réinitialisation..."
        )
        reinitialize()
        if stop_event is not None and stop_event.is_set():
            return
        _play_wav(audio, stop_event)


def iter_complete_sentences(buffer: str) -> tuple[list[str], str]:
    """Extrait les phrases complètes d'un tampon textuel et retourne (phrases, reste)."""
    sentences: list[str] = []
    start = 0
    for match in _SENTENCE_END_RE.finditer(buffer):
        end = match.end()
        candidate = buffer[start:end].strip()
        if not candidate:
            start = end
            continue
        if match.group().startswith(".") and _ABBREVIATION_RE.search(candidate):
            continue
        sentences.append(candidate)
        start = end
    return sentences, buffer[start:]


class StreamingSpeaker:
    """Pipeline asynchrone en mémoire : synthétise la phrase N+1 pendant la lecture de N."""

    def __init__(self, stop_event: threading.Event | None = None) -> None:
        self._external_stop = stop_event
        self._abort_event = threading.Event()
        self._sentence_queue: queue.Queue[str | None] = queue.Queue()
        self._audio_queue: queue.Queue[BytesIO | None] = queue.Queue(maxsize=2)
        self._synth_thread: threading.Thread | None = None
        self._play_thread: threading.Thread | None = None
        self._started = False
        self._finished = False
        self._error: Exception | None = None
        self._error_lock = threading.Lock()

    def _should_stop(self) -> bool:
        return self._abort_event.is_set() or (
            self._external_stop is not None and self._external_stop.is_set()
        )

    def _record_error(self, error: Exception, prefix: str) -> None:
        with self._error_lock:
            if self._error is None:
                self._error = error
                print(f"{prefix} : {error}")
        self._abort_event.set()

    def start(self) -> None:
        if self._started or self._finished:
            return
        initialize()
        self._started = True
        self._synth_thread = threading.Thread(
            target=self._synth_worker, name="jarvis-tts-synth", daemon=True,
        )
        self._play_thread = threading.Thread(
            target=self._play_worker, name="jarvis-tts-play", daemon=True,
        )
        self._synth_thread.start()
        self._play_thread.start()

    def push(self, text: str) -> None:
        clean = text.strip()
        if not clean or not any(ch.isalnum() for ch in clean):
            return
        if self._finished or self._should_stop() or self._error is not None:
            return
        if not self._started:
            try:
                self.start()
            except (OSError, ValueError, KeyError, RuntimeError, wave.Error,
                    pygame.error, *INFERENCE_ERRORS) as error:
                self._record_error(error, "Erreur TTS locale")
                return
        self._sentence_queue.put(clean)

    def _put_audio_sentinel(self) -> None:
        while True:
            try:
                self._audio_queue.put(None, timeout=0.05)
                return
            except queue.Full:
                if self._should_stop():
                    self._drain_audio_queue()
                    try:
                        self._audio_queue.put_nowait(None)
                    except queue.Full:
                        pass
                    return

    def _drain_audio_queue(self) -> None:
        while True:
            try:
                item = self._audio_queue.get_nowait()
            except queue.Empty:
                break
            if item is not None:
                item.close()

    def _drain_sentence_queue(self) -> None:
        while True:
            try:
                self._sentence_queue.get_nowait()
            except queue.Empty:
                break

    def _synth_worker(self) -> None:
        try:
            while True:
                if self._should_stop():
                    self._drain_sentence_queue()
                    break
                try:
                    sentence = self._sentence_queue.get(timeout=0.05)
                except queue.Empty:
                    continue
                if sentence is None:
                    break
                try:
                    audio = _synthesize_to_wav(sentence)
                except (OSError, ValueError, KeyError, RuntimeError, wave.Error,
                        *INFERENCE_ERRORS) as error:
                    self._record_error(error, "Erreur TTS locale")
                    break
                while True:
                    if self._should_stop():
                        audio.close()
                        self._drain_sentence_queue()
                        return
                    try:
                        self._audio_queue.put(audio, timeout=0.05)
                        break
                    except queue.Full:
                        continue
        finally:
            self._put_audio_sentinel()

    def _play_worker(self) -> None:
        cleanup_failed = False
        try:
            while True:
                item = self._audio_queue.get()
                if item is None:
                    break
                try:
                    if self._should_stop():
                        continue
                    _play_audio_with_recovery(item, self._external_stop)
                except (OSError, ValueError, RuntimeError, wave.Error,
                        pygame.error, *INFERENCE_ERRORS) as error:
                    self._record_error(error, "Erreur TTS locale")
                finally:
                    item.close()
        finally:
            self._drain_audio_queue()
            if pygame.mixer.get_init() is not None:
                try:
                    pygame.mixer.music.stop()
                    pygame.mixer.music.unload()
                except pygame.error as error:
                    print(f"Erreur de nettoyage audio : {error}")
                    cleanup_failed = True
            if cleanup_failed:
                with self._error_lock:
                    if self._error is None:
                        self._error = TextToSpeechError("Erreur de nettoyage audio.")

    def finish(self) -> bool:
        if self._finished:
            return self._error is None
        self._finished = True
        if not self._started:
            return self._error is None
        self._sentence_queue.put(None)
        if self._synth_thread is not None:
            self._synth_thread.join()
        if self._play_thread is not None:
            self._play_thread.join()
        return self._error is None

    def abort(self) -> None:
        self._abort_event.set()
        self._finished = True
        self._drain_sentence_queue()
        if self._started:
            self._sentence_queue.put(None)
            self._drain_audio_queue()
            if self._synth_thread is not None:
                self._synth_thread.join()
            if self._play_thread is not None:
                self._play_thread.join()


def speak(text: str, stop_event: threading.Event | None = None) -> bool:
    if not text.strip():
        print("Erreur TTS : texte vide.")
        return False
    if stop_event is not None and stop_event.is_set():
        return True

    succeeded = False
    audio: BytesIO | None = None
    try:
        initialize()
        audio = _synthesize_to_wav(text)
        if stop_event is not None and stop_event.is_set():
            return True
        _play_audio_with_recovery(audio, stop_event)
        succeeded = True
    except (OSError, ValueError, KeyError, RuntimeError, wave.Error,
            pygame.error, *INFERENCE_ERRORS) as error:
        print(f"Erreur TTS locale : {error}")
    finally:
        if audio is not None:
            audio.close()
        if pygame.mixer.get_init() is not None:
            try:
                pygame.mixer.music.stop()
                pygame.mixer.music.unload()
            except pygame.error as error:
                print(f"Erreur de nettoyage audio : {error}")
                succeeded = False

    return succeeded
