# Workflow d'agents — Jarvis

## Configuration commune

Le dépôt utilise un seul contrat d'instructions, à la racine dans `AGENTS.md`. Codex et Google Antigravity savent lire ce fichier dans un workspace. Le contenu commun décrit le projet, ses limites, la méthode de travail et les preuves attendues ; il ne contient pas de réglages propres à une interface.

- **Codex** : ouvrir le dépôt local comme projet dans Codex. Le fichier racine `AGENTS.md` fournit le contexte persistant. Pour travailler sur GitHub, utiliser un checkout local authentifié et vérifier la branche avant de commencer.
- **Google Antigravity** : ouvrir le même dépôt comme workspace local. Antigravity prend également en charge les règles de dépôt dans `AGENTS.md`. Les workflows propres à Antigravity peuvent être ajoutés sous `.agents/workflows/` si une routine réutilisable devient nécessaire.

## Une tâche, un espace de travail

Ne pas laisser Codex et Antigravity modifier simultanément le même checkout. Cela évite les collisions de fichiers, les index Git incohérents et les validations faites sur un état qui change sous les pieds de l'agent.

Pour passer la main :

1. Demander à l'agent actif de terminer ou de s'arrêter à un point propre.
2. Examiner `git status` et le diff ; conserver les modifications non commitées.
3. Ouvrir le même checkout dans l'autre outil, ou lui fournir une branche/worktree distincte.
4. Dire explicitement à l'agent suivant quelle tâche est faite, ce qui reste, les vérifications effectuées et les fichiers modifiés.
5. Ne jamais laisser le second agent écraser ou réinitialiser les modifications du premier.

Pour du travail en parallèle, attribuer une branche ou un worktree séparé à chaque agent, puis intégrer les changements après revue. Ne pas demander aux deux agents de modifier les mêmes fichiers.

## Flux recommandé

1. **Cadrer** : décrire le comportement attendu et les critères d'acceptation dans la demande. Demander à l'agent d'inspecter le code avant de proposer une conception.
2. **Implémenter** : travailler par changement vertical limité, préserver les interfaces existantes et isoler les effets matériels/réseau dans les tests.
3. **Vérifier** : exécuter les tests pertinents disponibles dans l'environnement. Les tests synthétiques ne prouvent pas le fonctionnement au microphone ou sous Windows.
4. **Documenter** : mettre à jour `PROJECT_STATUS.md` pour toute tâche importante ; ajuster le README si l'utilisation publique change.
5. **Relire** : demander un résumé du diff, des risques et des vérifications. Un second agent peut faire une revue indépendante sur une branche stable.
6. **Intégrer** : l'utilisateur choisit le moment du commit, du push ou de la fusion. L'agent ne publie pas de changements sans instruction explicite.

## État connu au 6 décembre 2026

- Dépôt : `Pip00wer/Jarvis`, branche principale `main` (PR #35 `0bad193` fusionnée, Phase 5 Lot 1 API locale `127.0.0.1` en espace de travail ; prochaine étape : Phase 5 Lot 2 GUI compagnon).
- Derniers changements sur `main` : PR #35 (`0bad193`, `perf/phase4-benchmark-docs`, extension du benchmark à 29 cas / 8 outils, maintien de `qwen3:8b` par défaut et synchronisation documentaire — Phase 4), PR #34 (`c2cb402`, `perf/hybrid-wake-word-capture`, purge du pré-buffer wake word `0,4 s` / `3` trames de pause post-réveil et `initial_prompt` Whisper), PR #33 (`3b19769`, `perf/stt-parakeet`, bascule du STT par défaut vers NVIDIA Parakeet TDT 0.6B v3 `int8` CPU via `onnx-asr`, repli `JARVIS_STT_BACKEND=whisper` et variantes wake word dans `_strip_wake_word` — Phase 3b Lot 3), PR #32 (`2648f09`, `perf/streaming-tts`, streaming LLM phrase par phrase vers Piper TTS — Phase 3a), PR #31 (`cec0f36`, `perf/adaptive-audio-capture`, capture audio adaptative post-réveil `0,8 s` / `1,0 s`, suivi `0,9 s`, confirmation `0,6 s` et filtrage des micro-clics de 20 ms — Phase 2 Lot 1), PR #30 (`4a4d291`, `perf/latency-metrics-phase1`, métriques de latence et tokens en mémoire `metrics.py` et trace `[Perf]`), PR #29 (`e48c486`, `perf/fast-path-lot2`, extension du fast-path 0 token aux minuteurs avec nombres en lettres/libellés/annulation, volume par application, notes rapides explicites et ouverture d'application confirmée, `initial_prompt` Whisper et variantes phonétiques du wake word), PR #28 (`5d90895`, synchronisation documentaire), PR #27 (`5eed57f`, `perf/grouped-tools-fastpath`, façades `manage_notes`/`manage_tasks` ramenant les outils exposés à 8 et fast-path déterministe 0 token initial), PR #26 (`66de054`, `perf/token-budget-optimization`, compaction du prompt, des schémas d'outils et du budget d'historique), PR #25 (`131ef48`, `feat/local-voice-timers`, minuteurs locaux vocaux `tools/timers.py` et garde `ValueError` en mode `--console`), PR #24 (`06dce16`, `fix/audio-output-resilience`, réinitialisation automatique de la sortie audio `pygame.mixer`), PR #23 (`0ff3f48`, `fix/tray-audio-resilience`, résilience aux déconnexions micro en mode barre système, garde config en `pythonw.exe` et alignement VAD du diagnostic audio), commit `d8c7d22` (gain wake word par défaut à `1.0` surchargeable via `JARVIS_WAKE_WORD_GAIN`), PR #22 (`feat/windows-system-tray`, mode discret dans la barre système Windows en Win32 pur via `pywin32`, journal en mémoire, pause micro et instance unique) et PR #21 (`feat/wake-word-chime`, carillon sonore discret non bloquant au réveil), après la PR #20 (lanceur pratique Windows) et la PR #19 (durcissement du déchargement de Whisper après 60 s d'inactivité).
- `README.md` et le code actuel décrivent Piper ; d'anciennes instructions Copilot mentionnaient Edge TTS et ont été supprimées.
- `PROJECT_STATUS.md` est à jour au 6 décembre 2026. Confronter systématiquement les sections historiques au code et au diff courant avant de reprendre une prochaine étape.
- Les validations rapportées dans ce document ont été réalisées dans différents environnements. Ne pas les attribuer à la session courante ni les relancer implicitement.

## Première demande utile à un agent

« Lis `AGENTS.md`, `docs/agent-workflow.md`, `README.md` et `PROJECT_STATUS.md`. Vérifie la branche et l'état de travail, puis compare l'état documenté aux derniers changements réels. Propose une prochaine tâche utile et limitée avec ses critères d'acceptation. Ne modifie rien avant d'avoir présenté ce diagnostic. »
