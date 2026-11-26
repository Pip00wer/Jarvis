---
description: Relit le diff Git courant avec un regard critique (sécurité Windows, audio, tests, simplicité).
---
1. Exécuter `git status` et `git diff` (ainsi que `git diff --cached` si des fichiers sont indexés).
2. Vérifier chaque changement selon ces 4 axes :
   - **Simplicité (YAGNI)** : pas de sur-ingénierie, d'abstraction inutile ou de dépendance non justifiée.
   - **Sécurité Windows & Audio** : aucun appel système destructeur non protégé, respect du déchargement Whisper (60 s), aucune modification des modèles `.onnx`.
   - **Tests** : tout nouveau comportement est couvert dans `tests/` avec mocks complets (aucun accès micro, haut-parleur ou OS réel).
   - **Documentation** : `PROJECT_STATUS.md` reflète-t-il l'état réel ?
3. Lister uniquement les problèmes bloquants ou risques concrets avec le fichier et la ligne concernés.
4. **Ne modifier aucun fichier** sauf demande explicite de correction.
