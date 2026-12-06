# Jarvis — consignes pour les agents de code

## Démarrage obligatoire

Avant toute modification :

1. Lire `README.md` et `PROJECT_STATUS.md`.
2. Lire `docs/agent-workflow.md` pour les règles de collaboration Codex / Antigravity.
3. Vérifier l'état Git, la branche active et les changements déjà présents. Les préserver.
4. Lire le code concerné et vérifier que la documentation correspond encore à l'implémentation.

Le dépôt est un assistant vocal Python destiné à Windows. Le statut détaillé est historique et peut contenir des entrées datées : confronter toute affirmation utile au code et aux changements récents. Au 6 décembre 2026, les derniers changements incluent la Phase 5 — Lot 1 en espace de travail (API locale `127.0.0.1:8765` dans `local_api.py`, `JARVIS_API_PORT` et `speech_to_text.get_status()`), après sur `main` la PR #35 (`0bad193`, extension de `benchmark_models.py` à 29 cas / 8 outils, maintien de `qwen3:8b` par défaut et resynchronisation documentaire — Phase 4), la PR #34 (`c2cb402`, suppression hybride du pré-buffer wake word `0,4 s` / `3` trames de pause post-réveil dans `wake_word.py` et `initial_prompt` Whisper dans `speech_to_text.py`), la PR #33 (`3b19769`, bascule du STT par défaut vers NVIDIA Parakeet TDT 0.6B v3 `int8` CPU via `onnx-asr` avec repli `JARVIS_STT_BACKEND=whisper`, et extension des variantes wake word dans `_strip_wake_word` — Phase 3b Lot 3), la PR #32 (`2648f09`, streaming LLM phrase par phrase vers Piper TTS — Phase 3a), la PR #31 (`cec0f36`, capture audio adaptative post-réveil `0,8 s` / `1,0 s`, suivi `0,9 s`, confirmation `0,6 s` et filtrage des micro-clics de 20 ms dans `voice_activity.py`, `wake_word.py`, `speech_to_text.py` et `main.py` — Phase 2 Lot 1), la PR #30 (`4a4d291`, métriques de latence et tokens en mémoire `metrics.py` et trace `[Perf]` — Phase 1), la PR #29 (`e48c486`, extension du fast-path 0 token Lot 2 aux minuteurs en lettres/libellés/annulation, volume par application, notes explicites et ouverture d'application confirmée, `initial_prompt` Whisper et variantes phonétiques du wake word), la PR #28 (`5d90895`, synchronisation documentaire), la PR #27 (`5eed57f`, regroupement des outils notes/tâches en façades `manage_notes`/`manage_tasks` — 8 outils exposés — et fast-path déterministe 0 token initial dans `fast_path.py`), la PR #26 (`66de054`, compaction du prompt, des schémas d'outils et du budget d'historique), la PR #25 (`131ef48`, minuteurs locaux vocaux en mémoire `tools/timers.py`, carillon dédié et réveil propre en veille/pause, capture de `ValueError` au lancement `--console`), la PR #24 (`06dce16`, réinitialisation automatique de la sortie audio `pygame.mixer` sur erreur de lecture et rafraîchissement audio), la PR #23 (`0ff3f48`, résilience aux déconnexions micro en mode barre système, garde d'erreur config en mode `pythonw.exe` et alignement VAD du diagnostic audio), le commit `d8c7d22` (gain wake word par défaut à `1.0` surchargeable via `JARVIS_WAKE_WORD_GAIN`), la PR #22 (mode discret dans la barre système Windows `tray.py` + `runtime.py`, Win32 pur via `pywin32`, journal en mémoire, pause micro réelle et verrou d'instance unique) et la PR #21 (carillon sonore discret en mémoire au réveil), qui suivent la PR #20 (lanceur pratique Windows `launch_jarvis.cmd` + `jarvis.launcher`) et la PR #19 (durcissement du déchargement de Whisper après 60 s d'inactivité introduit en PR #15) ; les PR #16 à #18 portent sur la documentation et la configuration d'agents. L'en-tête de `PROJECT_STATUS.md` peut être plus ancien que ses dernières sections.

## Règles de travail

- Répondre en français, expliquer brièvement les décisions structurantes et accompagner le propriétaire dans son apprentissage sans surcharger les explications.
- Utiliser les versions et commandes réellement définies par `pyproject.toml`, `.python-version`, `uv.lock` et le README. Ne pas supposer que des instructions historiques sont encore exactes.
- Préserver la structure sous `src/jarvis/` et les responsabilités séparées.
- Faire des changements ciblés, cohérents avec le code existant. Éviter les réécritures et dépendances sans besoin démontré.
- Le développement principal s'effectue sur Windows. Distinguer systématiquement les tests automatiques (`uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -v` avec mocks) des validations matérielles réelles (microphone, sortie audio Piper, commandes système Windows) qui nécessitent une exécution manuelle supervisée.
- Ne jamais présenter une recommandation comme une fonctionnalité réalisée.
- Distinguer tests unitaires, intégrations avec modèles/services réels et validations au microphone ou sur Windows. Ne déclarer que les vérifications réellement exécutées.
- Ne pas lancer d'action Windows réelle, d'application ou de commande vocale pendant les tests ; simuler les effets de bord.
- Ne pas afficher ni inscrire de secrets, jetons ou données personnelles dans les changements.
- Ne pas supprimer des données, modifier l'environnement utilisateur, publier, fusionner, créer un tag, faire un commit ou pousser des modifications sans demande explicite.
- Préserver tous les changements préexistants, même s'ils ne concernent pas la tâche.

## Validation et clôture

- Consulter `pyproject.toml` et le README pour choisir les commandes adaptées.
- Après une modification de code, exécuter les vérifications pertinentes si l'environnement le permet. Si elles ne sont pas exécutées, donner la raison sans suggérer qu'elles ont réussi.
- Pour une modification documentaire seule, ne pas prétendre qu'une validation applicative a été faite.
- Mettre à jour `PROJECT_STATUS.md` à la fin d'une tâche qui modifie le comportement, les preuves de validation, une limite ou une prochaine étape. Garder les observations utilisateur distinctes des tests automatiques.
- Dans le compte rendu, indiquer les fichiers touchés, le résultat, les vérifications réellement exécutées et les limites restantes.
- Avant de finir, examiner le diff complet et vérifier qu'il ne contient que le travail demandé.
