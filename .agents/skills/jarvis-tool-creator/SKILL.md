---
name: jarvis-tool-creator
description: Créer, modifier ou tester un outil / une commande vocale dans src/jarvis/tools/ (applications, médias, notes, système Windows).
---

# Création et modification d'outils Jarvis

## Architecture des outils
- Chaque domaine fonctionnel possède son propre module sous `src/jarvis/tools/` (`application.py`, `media.py`, `notes.py`, `shutdown.py`, `time.py`).
- Inspecter `src/jarvis/tools/__init__.py` et `src/jarvis/main.py` avant toute création pour respecter la signature d'enregistrement et le routage des intentions.

## Règles de conception
1. **Réponses vocales naturelles** : les retours des outils sont lus par Piper TTS. Retourner des phrases courtes, en français naturel, sans caractères spéciaux, balises Markdown ou symboles techniques.
2. **Sécurité Windows** : isoler les appels OS (`subprocess`, `os`, APIs Windows) dans des fonctions dédiées faciles à mocker. Ne jamais exécuter d'arrêt système, de fermeture d'application ou d'action destructive sans confirmation explicite prévue par le flux.
3. **Gestion d'erreurs** : capturer les erreurs attendues (application introuvable, fichier absent) et retourner un message vocal clair plutôt que de faire planter la boucle principale.

## Tests obligatoires
- Créer ou mettre à jour `tests/test_<nom_outil>.py`.
- Mocker systématiquement les effets de bord Windows (`subprocess.run`, `os.system`, accès disque utilisateur).
- Exécuter `uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -p test_<nom_outil>.py -v` après modification.
