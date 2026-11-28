---
description: Cadre, implémente et teste une modification ciblée sur Jarvis dans le respect des règles Windows.
---
1. Inspecter les modules concernés dans `src/jarvis/` et les tests existants dans `tests/`.
2. Présenter un court plan d'implémentation (fichiers touchés, impacts Windows/audio/modèles, stratégie de test) et attendre le feu vert si la modification est structurante.
3. Implémenter le changement de manière ciblée sans ajouter de dépendance non justifiée.
4. Écrire ou mettre à jour les tests unitaires dans `tests/` en simulant tout effet de bord (pas d'action Windows réelle, pas de micro, pas de fermeture système).
5. Exécuter la suite de tests via `uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -v` (ou la commande définie dans `README.md`).
6. Vérifier le diff complet (`git diff`) avant de conclure.
