import argparse
from dataclasses import dataclass
import math
from time import monotonic

import numpy as np
from numpy.typing import NDArray
import sounddevice as sd

from jarvis.voice import INFERENCE_ERRORS, wake_word
from jarvis.voice import voice_activity


@dataclass
class AudioLevels:
    rms_dbfs: float
    peak_dbfs: float
    clipped_percent: float


def audio_levels(audio: NDArray[np.float32]) -> AudioLevels:
    samples = np.asarray(audio, dtype=np.float64)
    if samples.size == 0 or not np.isfinite(samples).all():
        raise ValueError("Le bloc audio doit contenir des valeurs finies.")
    rms = float(np.sqrt(np.mean(samples * samples)))
    peak = float(np.max(np.abs(samples)))
    return AudioLevels(
        20 * math.log10(rms) if rms else -math.inf,
        20 * math.log10(peak) if peak else -math.inf,
        float(np.mean(np.abs(samples) >= 1.0) * 100),
    )


def diagnose(duration: float, device: int | None, gain: float) -> None:
    if not math.isfinite(duration) or not 1 <= duration <= 300:
        raise ValueError("La durée doit être comprise entre 1 et 300 secondes.")
    if not math.isfinite(gain) or not 1 <= gain <= 8:
        raise ValueError("Le gain de diagnostic doit être compris entre 1 et 8.")
    info = sd.query_devices(device, "input")
    print(f"Entrée : {info['name']} ; gain de diagnostic : x{gain:g}")
    print("Aucun audio sauvegardé, aucune transcription, aucun appel réseau.")
    print("Fermez Jarvis. Restez silencieux 5 s, puis dites « Salut Jarvis »")
    print("5 fois à volume normal, en espaçant les essais de 3 secondes.")
    print("Continuez avec des phrases sans le mot d'activation.")
    print(
        f"Réglage mesuré : seuil {wake_word.THRESHOLD}, "
        f"patience {wake_word.DETECTION_PATIENCE}."
    )
    model = wake_word._get_model()
    model.reset()
    gate = wake_word.WakeWordGate()
    detections = 0
    maximum_score = 0.0
    peak_score = 0.0
    overflow_count = 0
    vad_frames = 0
    total_vad_frames = 0
    levels: list[NDArray[np.float32]] = []
    with sd.InputStream(
        device=device, samplerate=wake_word.RATE, channels=1,
        dtype="float32", blocksize=wake_word.CHUNK,
    ) as stream:
        started = last_report = monotonic()
        while monotonic() - started < duration:
            audio, overflowed = stream.read(wake_word.CHUNK)
            if overflowed:
                overflow_count += 1
                print("ATTENTION : débordement audio ; mesure de score interrompue.")
                model.reset()
                gate.reset()
                continue
            samples = audio[:, 0].copy()
            levels.append(samples)
            pcm = wake_word.to_pcm16(samples, gain)
            prediction = model.predict(
                pcm, patience={wake_word.MODEL_NAME: wake_word.DETECTION_PATIENCE},
                threshold={wake_word.MODEL_NAME: wake_word.THRESHOLD},
            )
            raw_score = float(model.prediction_buffer[wake_word.MODEL_NAME][-1])
            maximum_score = max(maximum_score, raw_score)
            peak_score = max(peak_score, raw_score)
            for frame in np.split(pcm, 4):
                vad_frames += int(voice_activity.is_speech(frame.tobytes(), wake_word.RATE))
                total_vad_frames += 1
            if gate.update(prediction[wake_word.MODEL_NAME], raw_score):
                detections += 1
                print(f"RÉVEIL #{detections}, à {monotonic() - started:.1f} s")
            now = monotonic()
            if now - last_report >= 1:
                block = np.concatenate(levels)
                raw = audio_levels(block)
                gained = audio_levels(block * gain)
                print(
                    f"{now - started:5.1f}s | micro RMS {raw.rms_dbfs:6.1f} dBFS "
                    f"| crête {raw.peak_dbfs:6.1f} dBFS "
                    f"| saturation après gain {gained.clipped_percent:.2f}% "
                    f"| score max {peak_score:.3f} "
                    f"| parole STT {100 * vad_frames / total_vad_frames:.0f}%"
                )
                levels.clear()
                peak_score = 0.0
                vad_frames = total_vad_frames = 0
                last_report = now
    print(
        f"Bilan : {detections} réveil(s), score maximal {maximum_score:.3f}, "
        f"{overflow_count} débordement(s)."
    )
    print("Les scores ne prouvent pas à eux seuls la qualité : distinguez essais et faux réveils.")
    print("Le gain ne s'applique qu'à ce diagnostic ; les réglages de Jarvis sont inchangés.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Diagnostic local du micro et du wake word.")
    parser.add_argument("--list-devices", action="store_true", help="Lister sans capturer.")
    parser.add_argument("--device", type=int, help="Index du microphone, défaut Windows sinon.")
    parser.add_argument("--duration", type=float, default=30, help="Durée en secondes, de 1 à 300.")
    parser.add_argument("--gain", type=float, default=1, help="Gain de diagnostic de 1 à 8.")
    args = parser.parse_args()
    try:
        if args.list_devices:
            print(sd.query_devices())
        else:
            diagnose(args.duration, args.device, args.gain)
    except KeyboardInterrupt:
        print("\nDiagnostic interrompu.")
    except (OSError, ValueError, RuntimeError, sd.PortAudioError, *INFERENCE_ERRORS) as error:
        print(f"Diagnostic impossible : {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
