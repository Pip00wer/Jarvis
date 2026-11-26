---
name: jarvis-audio-pipeline
description: Modifier, diagnostiquer ou optimiser la chaîne audio sous src/jarvis/voice/ (wake word ONNX, VAD, Whisper STT, Piper TTS, benchmarks).
---

# Pipeline audio Jarvis

## Composants et contraintes
- **Wake word (`wake_word.py`)** : utilise les modèles ONNX dans `src/jarvis/ww_models/`. Ne jamais modifier ou supprimer les fichiers `.onnx` existants sans demande explicite.
- **Voice Activity Detection (`voice_activity.py`)** : gère le découpage de la parole et la capture continue (`test_continuous_capture.py`).
- **Speech-to-Text (`speech_to_text.py`)** : modèle Whisper local. Respecter le mécanisme de déchargement mémoire après 60 secondes d'inactivité (PR #15).
- **Text-to-Speech (`text_to_speech.py`)** : synthèse vocale via Piper (ne pas réintroduire Edge TTS).
- **Diagnostic et benchmarks** : s'appuyer sur `src/jarvis/diagnose_audio.py`, `src/jarvis/benchmark_models.py` et l'échantillon `voice/test.wav`.

## Règles de test
- Dans `tests/`, ne jamais ouvrir de flux microphone réel ni jouer de son sur les haut-parleurs.
- Simuler les entrées audio ou utiliser `voice/test.wav` avec des mocks sur les périphériques matériels.
- Toute validation sur microphone réel ou mesure de latence matérielle doit être signalée comme nécessitant un test manuel sur Windows.
