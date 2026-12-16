# État du projet Jarvis

Dernière mise à jour : **6 décembre 2026** (validations automatiques Windows et retour matériel microphone consignés : **6 décembre 2026**).


## Configuration des agents de code — 23 novembre 2026

- Les consignes partagées par Codex et Google Antigravity sont centralisées dans [`AGENTS.md`](AGENTS.md).
- [`docs/agent-workflow.md`](docs/agent-workflow.md) décrit l'ouverture du dépôt dans les deux outils, le passage de relais et l'usage d'un checkout ou d'un worktree distinct par agent.
- Le dossier `.github/` et son profil Copilot personnalisé ont été supprimés : ils ne contenaient que des instructions Copilot, dont la description de stack mentionnait encore Edge TTS. Le README et le code actuels utilisent Piper.
- La revue de l'historique GitHub a identifié la PR #15, fusionnée le 18 novembre, comme dernier changement fusionné connu au moment de cette mise à jour.
- Aucun test applicatif n'a été exécuté pour ces changements documentaires. Les vérifications antérieures restent des preuves rapportées dans les sections datées correspondantes.
- 29 novembre 2026 : `AGENTS.md` et `docs/agent-workflow.md` mis à jour jusqu'à la PR #27 (`5eed57f`) ; attribution PR #26 / PR #27 corrigée dans l'en-tête de ce document et prochaines étapes complétées. Modification documentaire seule, seul `git diff --check` exécuté.

## Règles de suivi

Mettre ce document à jour à la fin de chaque tâche importante : noter les
changements réels, les commandes exécutées et les limites restantes.
Ne pas transformer une recommandation en fonctionnalité réalisée.

« Implémenté », « testé automatiquement avec modèles réels » et « validé au
microphone » sont des preuves différentes. Les essais matériels rapportés
par l'utilisateur sont consignés ci-dessous sans généraliser leurs résultats.

Statut global : **chaîne locale implémentée et validée avec modèles/services
réels sur audio synthétique ; échanges vocaux successifs et arrêt clavier
confirmés par l'utilisateur ; contrôle des outils avec confirmation vocale
implémenté et testé automatiquement ; notes SQLite locales implémentées et
testées avec Ollama et audio synthétique, fonctionnement après relancement
et recherche vocale confirmés par l'utilisateur ;
Qwen3 8B retenu après comparaison locale pour la compréhension ;
gain wake word passé à 1,0 par défaut (surchargeable via `JARVIS_WAKE_WORD_GAIN`,
après relevés sans saturation sur Sonos Ace USB ; 2,5 conservé en option pour
les micros plus faibles), diagnostic disponible ;
capture wake word et demande sur un flux continu implémentée et testée
sur audio synthétique, fonctionnement confirmé par l'utilisateur ;
tâches datées et suppression confirmée des notes/tâches implémentées,
essais au microphone encore à effectuer ;
achèvement sans confirmation d'une tâche unique et historique séparé
implémentés et testés, fonctionnement confirmé par l'utilisateur ;
contrôles multimédias Windows et volume par application implémentés ;
retour utilisateur positif sur les commandes générales, réglages par application
à essayer au microphone ;
contexte Ollama explicite de 8 192 tokens et historique borné en taille,
session de 30 demandes avec Qwen réel validée sans actions Windows réelles ;
discussion prolongée et utilisation de la plupart des outils sans bug
rapportées par l'utilisateur le 28 octobre ;
déchargement du LLM après une minute d'inactivité et reprise avec historique
validés avec Ollama réel ;
déchargement de Whisper après une minute d'inactivité implémenté, durci et testé
hors réseau avec Whisper réel (validation manuelle au micro après 60 s restante) ;
lanceur pratique Windows (`launch_jarvis.cmd` + `jarvis.launcher`, démarrage
auto d'Ollama si absent et raccourci Menu Démarrer opt-in) implémenté, testé
automatiquement avec mocks, validé en réel sous Windows (démarrage à froid
d'`ollama serve`, détachement sans `ResourceWarning`, création/suppression de
`Jarvis.lnk`) et fonctionnement confirmé au micro/haut-parleurs par l'utilisateur ;
signal sonore discret au réveil (carillon en mémoire non bloquant via
`pygame.mixer.Sound`, non fatal) implémenté, testé automatiquement avec mocks
et sortie virtuelle `pygame-ce`, et fonctionnement confirmé par l'utilisateur ;
mode discret dans la barre système Windows (`tray.py` + `runtime.py`, Win32
pur via `pywin32`, journal en mémoire, pause micro réelle, verrou d'instance
unique et lancement `pythonw.exe` via `launch_jarvis.cmd`) implémenté, testé
automatiquement avec mocks et fonctionnement confirmé sur le bureau Windows par
l'utilisateur ;
résilience aux déconnexions micro en mode barre système (PR #23) et
réinitialisation automatique de la sortie audio `pygame.mixer` (PR #24)
implémentées, testées automatiquement avec mocks et pilote audio virtuel
`SDL_AUDIODRIVER=dummy`, et fonctionnement confirmé par l'utilisateur ;
minuteurs locaux vocaux en mémoire (`timers.py`, carillon dédié et réveil
propre en veille/pause) et capture `ValueError` en mode `--console`
implémentés, testés automatiquement avec mocks et sortie virtuelle
`pygame-ce`, et fonctionnement confirmé par l'utilisateur ;
optimisation des tokens prompt/outils et de la gestion mémoire conversationnelle
(PR #26 : compaction prompt/docstrings et fenêtre à 8 tours ; PR #27 : regroupement
en 8 outils avec `manage_notes`/`manage_tasks` ramenant le prompt de 3 853 à
2 238 tokens Qwen3, réserve à 2 560, et fast-path déterministe 0 token avant Ollama
dans `fast_path.py` ; PR #29 : Lot 2 étendant le fast-path aux minuteurs en lettres /
libellés / annulation, `control_app_volume`, notes explicites et `open_application`
confirmé, plus `initial_prompt` Whisper et variantes wake word) implémentée, validée
par tests unitaires, benchmark `qwen3:8b` (18/18, médiane 0,26 s), 12 tests Qwen3 réels
et essais vocaux au microphone ;
instrumentation légère des latences et tokens en mémoire (PR #30 : `metrics.py`,
trace `[Perf]`) implémentée et validée au micro ;
capture audio adaptative post-réveil et suivi/confirmation (Phase 2 — Lot 1 :
fin anticipée `0,8 s` / `1,0 s` après parole confirmée, suivi `0,9 s`, confirmation
`0,6 s` et filtrage des micro-clics de 20 ms) implémentée, validée par tests
unitaires, flux synthétique Piper/Whisper hors réseau et essais au microphone
réel sur commandes courtes, suivis et confirmations (`1,70 s`–`2,26 s` post-réveil) ;
essai Internet coupé reporté**.

## Architecture et technologies

Projet Python pour Windows x64, sous [src/jarvis](src/jarvis/).
Python requis : `>=3.14` ; environnement vérifié : **CPython 3.14.5**.
Gestion avec `uv`, dépendances verrouillées dans [uv.lock](uv.lock),
point d'entrée `jarvis = jarvis.main:main`.

| Responsabilité | Module | Technologie et configuration actuelle |
|---|---|---|
| Conversation et orchestration | [main.py](src/jarvis/main.py) | Ollama local, `qwen3:8b`, réflexion désactivée, température zéro, contexte de 8 192 tokens et historique en mémoire borné en taille et en tours |
| Routage déterministe 0 token | [fast_path.py](src/jarvis/fast_path.py) | Correspondance stricte avant Ollama (heure, multimédia, volume général et par application, minuteurs chiffres/lettres/libellés/annulation, notes rapides, ouverture d'app avec confirmation) |
| Métriques en mémoire | [metrics.py](src/jarvis/metrics.py) | Tampon borné `O(1)` (`deque(maxlen=200)`), durées par étape et tokens par tour, trace `[Perf]` sans transcription conservée |
| API locale de supervision | [local_api.py](src/jarvis/local_api.py) | `ThreadingHTTPServer` lié à `127.0.0.1:8765` (`JARVIS_API_PORT`), `/status`, `/metrics`, `/control/*`, garde-fous `Host`/`Origin`, zéro dépendance |
| Lancement pratique Windows et barre système | [launcher.py](src/jarvis/launcher.py), [tray.py](src/jarvis/tray.py), [runtime.py](src/jarvis/runtime.py), [launch_jarvis.cmd](launch_jarvis.cmd) | Vérification locale Ollama + démarrage auto `ollama serve` (10 s max), mode tray Win32 pur (`pywin32`, sans console via `pythonw.exe`, 5 états, pause micro, journal en mémoire, verrou d'instance unique), raccourci Menu Démarrer opt-in |
| Paramètres et chemins | [config.py](src/jarvis/config.py) | Modèles dans `%LOCALAPPDATA%\Jarvis\models`, surcharge `JARVIS_MODELS_DIR` |
| Installation des modèles | [prepare_models.py](src/jarvis/prepare_models.py) | Préparation explicite Piper/Whisper, réseau autorisé uniquement pour cette étape |
| Mot d'activation et capture enchaînée | [wake_word.py](src/jarvis/voice/wake_word.py) | OpenWakeWord 0.4.0, pré-buffer hybride de 0,4 s (purgé sur pause >= 60 ms avant commande), grâce de 3 s avant parole puis coupure adaptative (0,8 s / 1,0 s) sur le même flux micro |
| Diagnostic audio | [diagnose_audio.py](src/jarvis/diagnose_audio.py) | Niveaux dBFS, saturation, scores wake word, gain temporaire, aucune sauvegarde audio |
| Comparatif LLM | [benchmark_models.py](src/jarvis/benchmark_models.py) | Demandes synthétiques, vérification du routage/arguments, aucun outil exécuté |
| Capture et transcription | [speech_to_text.py](src/jarvis/voice/speech_to_text.py) | sounddevice, NumPy ; `onnx-asr` Parakeet TDT 0.6B v3 (`int8` CPU) par défaut, ou `faster-whisper` `small` (`int8` CPU, `initial_prompt="Jarvis. Salut Jarvis."`) en repli via `JARVIS_STT_BACKEND=whisper` |
| Détection de parole | [voice_activity.py](src/jarvis/voice/voice_activity.py) | WebRTC VAD mode 1, filtre RMS à 50, `SilenceTracker` anti-clics de 20 ms |
| Synthèse et lecture | [text_to_speech.py](src/jarvis/voice/text_to_speech.py) | Piper 1.8.0 sur CPU, `fr_FR-siwis-medium`, WAV en mémoire et pygame-ce |
| Outils Windows | [application.py](src/jarvis/tools/application.py) | pywin32/COM, raccourcis du menu Démarrer, `os.startfile` |
| Volume et multimédia | [media.py](src/jarvis/tools/media.py) | Core Audio Windows général/par application via ctypes/COM, WM_APPCOMMAND via pywin32, sans dépendance supplémentaire |
| Notes et tâches persistantes | [notes.py](src/jarvis/tools/notes.py) | SQLite standard, `%LOCALAPPDATA%\Jarvis\notes.sqlite3`, notes libres et tâches datées, suppression confirmée |
| Minuteurs locaux | [timers.py](src/jarvis/tools/timers.py) | `threading.Timer` et `time.monotonic()` en mémoire (1 s à 24 h, 10 max), carillon dédié `pygame-ce` et annonce vocale |
| Heure et sortie de Jarvis | [time.py](src/jarvis/tools/time.py), [shutdown.py](src/jarvis/tools/shutdown.py) | Bibliothèque standard ; aucune extinction de Windows |

Edge TTS et ses dépendances spécifiques ont été retirés. `httpx`, déjà utilisé
par Ollama, est maintenant déclaré directement pour les contrôles HTTP locaux
et la gestion de ses erreurs de transport. Aucune version Python n'a changé.
`av<19` et les autres dépendances existantes sont conservés.

## Fonctionnement implémenté

- Démarrage : vérification des fichiers non vides, compatibilité des réglages
  microphone, présence d'un modèle Ollama local, chargement des modèles et
  initialisation du mixer avant l'annonce de disponibilité.
- Cycle : attente de « Jarvis » ou « Salut Jarvis » et capture de la demande sur un seul
  flux micro → transcription et retrait du préfixe → sortie locale ou Ollama →
  outils éventuels → réponse vocale. Aucune invite TTS entre réveil et demande.
- Wake word : mono 16 kHz, blocs de 1 280 échantillons, gain d'entrée par
  défaut de 1,0 (surchargeable entre 1 et 8 via `JARVIS_WAKE_WORD_GAIN`),
  écrêtage sûr avant conversion PCM, seuil 0,5, `patience=2` ; réarmement après
  cinq scores bruts consécutifs `<=0,3` ; bref carillon non bloquant en mémoire
  (~110 ms, désactivable via `WAKE_SOUND_ENABLED`) à la détection.
- Demande après réveil : pré-buffer hybride de 0,4 seconde (`COMMAND_PRE_BUFFER_SECONDS = 0.4`, purgé automatiquement dès 3 trames / 60 ms de silence avant commande afin d'exclure le wake word en cas de pause), fenêtre d'établissement de 140 ms (isolant le carillon et la fin du mot d'activation), grâce de 3 secondes tant qu'aucune parole post-réveil n'est confirmée, puis arrêt adaptatif après 0,8 seconde de silence (`<= 2,0 s` de parole) ou 1,0 seconde (`> 2,0 s`) avec filtrage des clics isolés de 20 ms ; 20 secondes maximum, tampon compris.
- Confirmations et réponses de suivi : blocs de 20 ms, pré-buffer de 500 ms,
  confirmation de début sur trois blocs, arrêt après 0,9 seconde de silence en
  suivi (0,6 seconde en confirmation « oui/non »), attente initiale de 10 secondes
  d'audio, capture maximale de 20 secondes d'audio, pré-buffer compris.
- Absence de parole ou transcription vide : aucun appel au LLM.
- Capture microphone normalisée en tableau mono `float32`, passée directement
  à Whisper : plus de nouvelle écriture automatique de `voice/test.wav`.
- Piper garde la voix en mémoire et ne crée aucun fichier audio temporaire
  pour parler. Les échecs de synthèse, de lecture et de nettoyage sont signalés.
- Un échec TTS stoppe l'interaction au lieu de continuer silencieusement.
  Les erreurs fatales renvoient le code 1 ; `Ctrl+C` termine avec nettoyage.
  Le client HTTP Ollama et le mixer sont fermés en sortie.
- Huit outils exposés au modèle : `open_application`, `get_current_time`,
  `manage_notes` (`add`/`recent`/`search`/`delete`), `manage_tasks`
  (`add`/`today`/`list`/`for_date`/`complete`/`completed`/`delete`),
  `control_volume`, `control_app_volume`, `control_playback` et `manage_timer`.
  Un fast-path déterministe ([fast_path.py](src/jarvis/fast_path.py)) traite
  avant Ollama (0 token) les commandes courantes non ambiguës (heure, lecture,
  volume général et par application, minuteurs chiffres/lettres/libellés/annulation,
  notes rapides explicites et ouverture d'application confirmée) hors réponses de suivi.
  Une liste d'autorisation indépendante du modèle contrôle les noms, les
  arguments attendus et leurs types avant exécution. Les outils inconnus,
  arguments invalides et exceptions sont signalés et conservés dans l'historique.
- L'heure reste sans confirmation. Chaque ouverture d'application exige
  une nouvelle confirmation vocale après résolution du nom : seul « oui »
  comme réponse entière autorise ce lancement. Silence, refus, réponse
  incertaine et erreur d'écoute annulent l'ouverture. Aucun nouveau wake
  word n'est nécessaire pendant cette confirmation.
- Résolution des applications : nom exact prioritaire, sinon correspondance
  partielle unique ; ambiguïté refusée. Les raccourcis équivalents sont
  dédupliqués par cible, arguments et répertoire de travail. Seuls les
  raccourcis vers des fichiers `.exe` existants sont retenus, sans nom
  fourni sous forme de chemin ou d'URL. Le raccourci résolu est lancé
  après confirmation pour conserver ses paramètres Windows.
- Un même nom d'application, casse et espaces normalisés, ne peut être
  traité qu'une fois pendant une demande, même après un refus. Une nouvelle
  demande repart sans autorisation et exige un nouvel accord.
- Après une tentative d'ouverture, le résultat réel de l'outil est prononcé
  et termine la demande, sans reformulation par le modèle.
- Une réponse de Jarvis terminée par « ? » ouvre une seule écoute de suivi
  sans wake word ; sans parole, retour silencieux en veille.
- Notes locales : ajout explicite sans confirmation supplémentaire, texte
  limité à 1 000 caractères, date UTC et identifiant persistants. Lecture et
  recherche textuelle sans casse ni accents, cinq résultats maximum ; aucune
  modification ou mémoire automatique des conversations.
  Les consultations réussies sont présentées naturellement par le modèle
  local, sans accès aux outils ; les réussites d'action connues sont accusées
  brièvement, les détails restent dans la console et les messages d'outils.
  Erreurs, annulations et ambiguïtés restent intégrales. La ponctuation du
  contenu ou du résumé n'active pas l'écoute de suivi.
- Tâches : date prévue locale et création UTC, table distincte dans la même
  base, sans conversion des notes existantes. Aujourd'hui et retards sont
  lus séparément ; liste générale paginée des tâches restant à faire.
  Achèvement sans confirmation après résolution unique ; historique des
  tâches terminées séparé et paginé. Aucun rappel automatique.
- Suppression d'une note ou tâche : correspondance unique par numéro ou
  extrait littéral sans casse/accents, relecture et confirmation vocale
  obligatoire. Pas de suppression groupée ; ambiguïté refusée. La base
  est fermée pendant l'écoute, puis la version confirmée est vérifiée
  avant suppression.
- Multimédia : volume absolu, variation en points ou multiplication du niveau
  réel, lecture du niveau, muet/rétablissement et commandes de lecture distinctes
  (reprise, pause, suivant, précédent). Sans confirmation, arguments contrôlés,
  résultats directs et même action non répétée dans une demande. Le mode muet
  Windows coupe aussi la voix de Jarvis ; aucune restauration implicite.
  Le volume par application ajuste toutes les sessions d'un même exécutable
  sur la sortie par défaut, sans toucher au volume général. Une ambiguïté
  entre exécutables différents ou une application absente n'entraîne aucun réglage.
- Historique limité à 8 demandes au maximum et à un budget de taille.
  Contexte Ollama explicite de 8 192 tokens, réserve système/outils de 2 560,
  réponse de 512 ; les messages restants sont estimés à 1 token pour 2 octets
  JSON UTF-8 avec 24 de marge par message. Suppression des anciens tours complets
  sans séparer leurs échanges d'outils ; consignes, demande en cours et
  clarifications préservées. Dépassement irréductible signalé sans appel LLM
  ni répétition automatique d'action.
- Cinq cycles d'outils exécutables au maximum par demande ; les appels du
  cycle suivant sont refusés et consignés. Chaque génération a une limite
  de 512 tokens, chaque requête un timeout HTTP de 60 secondes.
- Erreur Ollama avant une action : retrait du tour échoué. Après une tentative
  d'outil : trace conservée, avertissement sur l'action potentiellement effectuée,
  aucune relance automatique. Une réponse vide du LLM est signalée.
- Sortie par phrase entière normalisée, notamment « arrête-toi », « quitte
  Jarvis », « au revoir » ou `exit`.

## Fonctionnement local et confidentialité

La préparation des modèles et des dépendances nécessite Internet. Ensuite :

- Whisper reçoit un chemin local et `local_files_only=True`. La présence du
  tokenizer est vérifiée avant le chargement pour empêcher son téléchargement
  de secours par la bibliothèque.
- Piper utilise le modèle français local, sans Edge TTS ni secours cloud.
- Ollama est contacté uniquement sur `http://127.0.0.1:11434`, sans proxy
  d'environnement ni suivi de redirections. Le contrôle brut de `/api/show`
  refuse `remote_host`, `remote_model` et les formats autres que GGUF.
  Le SDK installé ignorant les champs `remote_*`, ce contrôle utilise `httpx`.
- Le lancement recommandé est `uv run --offline --no-sync jarvis` :
  `uv` ne tente pas non plus de synchroniser les dépendances.

Ce dispositif n'est pas un pare-feu et ne contrôle pas le trafic propre au
processus Ollama ou aux applications Windows ouvertes. Le test loopback ne
surveille que les connexions du processus Python.

Une ancienne capture `voice/test.wav` existait encore lors de la vérification.
Elle n'a pas été supprimée sans accord. Les transcriptions et réponses sont
toujours affichées en console ; l'historique conversationnel reste en mémoire.

## Tests exécutés et preuves

### Baseline du 27 octobre, avant modifications

```powershell
uv run --no-sync python -m unittest discover -s tests -v
```

**15 tests réussis**, conformément à la baseline documentée le 26 octobre.

### Migration et validation du 27 octobre

Commandes de préparation réellement exécutées :

```powershell
uv sync
uv run --no-sync python -m jarvis.prepare_models
```

Piper installé et modèle français chargé sous CPython 3.14.5. Whisper a été
préparé depuis les ressources déjà en cache ; le modèle Ollama local GGUF
`llama3.2:latest` était déjà installé. Aucun `ollama pull` n'a été nécessaire.

Commande de validation complète :

```powershell
$env:JARVIS_TEST_LOCAL_MODELS = "1"
$env:JARVIS_TEST_OLLAMA = "1"
uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -q
```

**Résultat : 50 tests réussis, aucun échec ni test ignoré, en 20,305 secondes.**
Il s'agit de 47 tests unitaires et 3 tests d'intégration opt-in. Aucune fuite
de socket n'a été signalée lors de cette exécution finale.

La suite standard a aussi été exécutée sans ces variables :
**47 tests réussis, 3 tests d'intégration ignorés**, aucun échec.

Vérifications supplémentaires réellement exécutées : `compileall -q src tests`,
`uv lock --check` et `git diff --check` réussis. Les diagnostics Pylance du
workspace ne contiennent aucune erreur ; il reste des informations sur des
paramètres inutilisés. Git signale seulement sa conversion LF/CRLF habituelle
pour les fichiers de dépendances.

| Fichier | Tests | Preuves principales |
|---|---:|---|
| [test_main.py](tests/test_main.py) | 17 | Ordre réveil/invite/capture, données absentes, erreurs capture/STT/transport, TTS fatale, sortie clavier, contrôles locaux, boucles bornées, historique et conservation des actions |
| [test_wake_word.py](tests/test_wake_word.py) | 6 | Réarmement, interruption du relâchement, callback défaillant, simulateur `patience` corrigé et séquence avec pic isolé |
| [test_speech_to_text.py](tests/test_speech_to_text.py) | 7 | Silence, débordement, fermeture du flux, limites, tableau mono normalisé, chargement local et tokenizer manquant |
| [test_shutdown.py](tests/test_shutdown.py) | 2 | Sortie par phrases complètes |
| [test_text_to_speech.py](tests/test_text_to_speech.py) | 10 | WAV en mémoire, voix réutilisée, chargement local, initialisation différée, erreurs explicites, WAV vide refusé, arrêt et nettoyage |
| [test_prepare_models.py](tests/test_prepare_models.py) | 5 | Préparation réexécutable, téléchargements interrompus, tokenizer manquant, cache incomplet et fichiers vides |
| [test_local_models.py](tests/test_local_models.py) | 3 | Modèles réels sans connexions réseau, lecture pygame virtuelle, orchestrateur avec Whisper/Ollama/Piper réels et connexions Python limitées au loopback |

Un premier essai réel isolé a mesuré environ **3,40 s** de chargement Piper,
**0,31 s** de synthèse pour une phrase de 5,58 s, **1,62 s** de chargement
Whisper et **2,54 s** de transcription de ce WAV synthétique. Un essai
d'intégration à chaud a synthétisé une autre phrase en **0,14 s**.
Ce sont des observations ponctuelles, pas des garanties de performance ni
des mesures de latence au microphone.

Le vrai lanceur a également été exécuté avec un répertoire de modèles absent :
message explicite, aucun démarrage de conversation et **code de sortie 1**
observé.

### Limites des preuves

- Les tests d'intégration utilisent des phrases synthétiques, une capture et
  un réveil simulés et une sortie pygame virtuelle ; ils ne prouvent pas la
  qualité d'écoute ni les vrais/faux réveils au microphone.
- Les connexions sont interdites ou limitées au loopback par interception
  dans le processus Python, pas par déconnexion physique d'Internet.
- OpenWakeWord avertit que CUDA n'est pas disponible ; l'inférence réelle
  sur CPU fonctionne. Aucun GPU n'est requis.
- Le simulateur `patience` exige maintenant deux scores et teste quatre
  blocs, mais ne reproduit pas tout le prétraitement du modèle réel.
- Pas de mesure de couverture, de test d'endurance ou de benchmark complet.

## Contrôle des outils — validation du 27 octobre

Politique choisie par l'utilisateur : confirmation vocale systématique avant
chaque ouverture ; heure consultable sans confirmation. Le contrôle utilise
la chaîne audio locale existante, sans dépendance supplémentaire.

Fichiers applicatifs modifiés :
[main.py](src/jarvis/main.py) pour le filtrage, la confirmation et les doublons ;
[application.py](src/jarvis/tools/application.py) pour la résolution non ambiguë
et l'autorisation obligatoire avant lancement.

Commandes réellement exécutées après implémentation :

```powershell
uv run --offline --no-sync python -m unittest discover -s tests -q
```

**Résultat : 73 tests réussis, 4 intégrations ignorées, aucun échec**
(77 tests découverts).

```powershell
$env:JARVIS_TEST_LOCAL_MODELS = "1"
$env:JARVIS_TEST_OLLAMA = "1"
uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -p test_local_models.py -v
```

**Résultat : 4 tests d'intégration réussis, aucun test ignoré, en 30,697 s.**
Whisper a transcrit les WAV Piper « Oui. » et « Non. », avec respectivement
autorisation et refus par le code, sans réseau. L'orchestrateur avec Ollama
local et sortie audio virtuelle reste fonctionnel.

| Fichier | Tests actuels | Vérifications ajoutées ou adaptées |
|---|---:|---|
| [test_application.py](tests/test_application.py) | 13 | Noms exacts/partiels, ambiguïtés, doublons, cibles et arguments différents, types de cibles refusés, confirmation avant lancement, refus et erreurs |
| [test_main.py](tests/test_main.py) | 30 | Filtrage par défaut, arguments invalides dont fausse autorisation du modèle, confirmation indépendante, réponse entière, absence de parole, erreurs audio, sortie, absence de répétition et nouvelle autorisation par demande |
| [test_local_models.py](tests/test_local_models.py) | 4 | Nouvelle validation des réponses courtes avec Piper et Whisper réels ; intégrations précédentes conservées |

Le schéma réellement généré par le SDK Ollama pour `open_application` a été
vérifié : seul `app_name`, chaîne obligatoire, est exposé ; aucun paramètre
de confirmation n'est fourni au modèle.

Une recherche réelle en lecture seule a résolu le raccourci « Steam » vers
une cible `.exe`. **Aucune application n'a été lancée par ces validations** :
les tests interceptent le lancement Windows. `compileall -q src tests` et
`git diff --check` ont réussi ; Pylance n'a signalé aucune erreur, uniquement
des informations sur des paramètres inutilisés.

Validation manuelle restante pour ce lot : demander une ouverture, répondre
« non », recommencer puis répondre « oui », et tester un nom ambigu.

### Correctif après essai réel : relances et wake word

Retour de l'utilisateur : après un premier « non », il a dû redire le wake
word. Reproduction avec le modèle Ollama réel (`llama3.2`), lancement
intercepté : après un refus, le modèle demandait « Puis-je vous aider avec
autre chose ? » ou parlait à tort d'une « erreur » ; après un accord, il
affirmait « Vous êtes connecté à Steam. Qu'est-ce que vous souhaitez faire ? ».
Jarvis posait donc une question puis repartait en veille. Une consigne
supplémentaire dans le prompt a été essayée sans effet mesurable, puis retirée.

Correctif dans [main.py](src/jarvis/main.py) :
- Après une tentative d'ouverture, Jarvis prononce le résultat réel de l'outil
  et termine la demande sans rappeler le modèle.
- Une réponse terminée par « ? » ouvre une seule écoute de suivi, sans wake
  word ni « Je vous écoute » ; silence = retour en veille sans message.
- [application.py](src/jarvis/tools/application.py) : une ambiguïté se termine
  par « Laquelle voulez-vous ouvrir ? », ce qui active l'écoute de suivi.

Tests réellement exécutés : suite standard **80 tests, 76 réussis,
4 intégrations ignorées** ; intégrations avec `JARVIS_TEST_LOCAL_MODELS=1` et
`JARVIS_TEST_OLLAMA=1` : **4 réussis**. `compileall` et `git diff --check` OK.
Nouveaux tests : suivi sans wake word, silence pendant le suivi, sortie pendant
le suivi, résultat de refus prononcé tel quel, ambiguïté suivie d'une écoute.
Les tests de limite d'outils et de panne après action utilisent maintenant
l'outil heure, l'ouverture concluant la demande dès son premier cycle.
Après ce correctif, le 27 octobre 2026, l'utilisateur indique que le
fonctionnement est satisfaisant (« ça fonctionne plutôt bien »).
Les scénarios précis et le nombre d'essais ne sont pas détaillés :
la clarification d'un nom ambigu reste à valider explicitement.
La confirmation ne reconnaît pas le locuteur et reste dépendante de Whisper.
Elle n'est pas une authentification ni un sandbox ; les raccourcis installés
sont supposés fiables. De nouveaux outils exigent une politique explicite,
ils ne sont pas autorisés par leur simple ajout au registre des fonctions.

## Notes locales — validation du 27 octobre

Implémentation sur la branche `feat/local-notes`, sans commit ni push.
Aucune dépendance ni version Python modifiée. [config.py](src/jarvis/config.py)
ajoute uniquement le chemin de la base, distinct du répertoire des modèles.
La base et son dossier sont créés au premier usage, pas à l'import du module.

[notes.py](src/jarvis/tools/notes.py) gère les transactions SQLite et ferme
explicitement les connexions, y compris en cas d'erreur. Le contenu est stocké
sans réécriture, avec une date UTC ; la lecture présente les dates en heure
locale, par identifiant décroissant. Les recherches sont littérales et limitées
à 200 caractères, les requêtes SQL sont paramétrées. La base n'est pas chiffrée.

[main.py](src/jarvis/main.py) expose `add_note`, `get_recent_notes` et
`search_notes`, contrôle leurs arguments et prononce leurs résultats réels.
Le texte lu ne déclenche pas d'écoute de suivi et n'est pas renvoyé au modèle
pour reformulation. Les erreurs de stockage sont annoncées explicitement.
Un ajout répété avec le même contenu pendant une demande n'écrit qu'une fois ;
une nouvelle demande peut volontairement enregistrer une note identique.

L'essai avec Ollama a révélé une déformation du mot « café » dans les arguments
générés, avant stockage. Pour les commandes usuelles (« Prends une note… »,
« Note que… », « Ajoute/Enregistre/Crée une note… »), Jarvis extrait donc le
contenu de la transcription originale. Pour les autres formulations, il exige
que le texte proposé figure dans la transcription ; sinon il refuse l'ajout
et indique la formulation recommandée. Cela protège contre une réécriture par
le modèle, pas contre une erreur de transcription. L'interprétation de
l'intention reste confiée au modèle local, sans authentification du locuteur.

Commandes exécutées :

```powershell
uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -q
$env:JARVIS_TEST_LOCAL_MODELS = "1"
$env:JARVIS_TEST_OLLAMA = "1"
uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -p test_local_models.py -v
```

Résultats : **105 tests découverts, 99 réussis et 6 intégrations ignorées** pour
la suite standard ; **6 intégrations réussies**, en 24,736 s, pour le dernier
passage avec les modèles réels. Les bases utilisées sont temporaires : aucune
note de test n'a été ajoutée aux notes personnelles.
`compileall -q src tests` et `git diff --check` ont réussi ; Pylance ne signale
aucun diagnostic dans les cinq fichiers Python applicatifs/de test examinés
([main.py](src/jarvis/main.py), [notes.py](src/jarvis/tools/notes.py) et les
trois fichiers de tests de ce lot).

- [test_notes.py](tests/test_notes.py) : 11 tests de stockage réel, persistance,
  ordre, limites, accents Unicode, recherche littérale et erreurs explicites.
- [test_main.py](tests/test_main.py) : 45 tests au total ; nouveaux cas pour
  l'exposition des outils, leurs arguments, le texte source, les répétitions,
  les erreurs de stockage et l'absence de réécriture ou d'écoute supplémentaire.
- [test_local_models.py](tests/test_local_models.py) : ajout/lecture/recherche
  avec Ollama réel ; dictée Piper → Whisper → Ollama → SQLite. Whisper a
  transcrit « Penser » en « Pensez » dans cet essai : c'est bien la transcription
  qui est conservée. L'arrêt de ce test est simulé par `KeyboardInterrupt`,
  sans prétendre valider la reconnaissance vocale du mot anglais « exit ».
  Le test de salutation précédent accepte désormais l'écoute de suivi
  optionnelle introduite dans le lot antérieur.

Le 27 octobre 2026, l'utilisateur confirme que les notes fonctionnent après
relancement du programme. Ce retour valide la persistance dans son usage réel ;
le détail des commandes et le nombre d'essais ne sont pas précisés.
L'utilisateur confirme également le fonctionnement de la recherche vocale
le même jour. Les requêtes exactes et le nombre d'essais ne sont pas précisés.
Aucun test automatique réexécuté pour cette mise à jour documentaire.
Ni suppression, modification,
recherche sémantique ou mémorisation automatique ajoutée.

## Diagnostic micro et comparaison de modèles — 27 octobre

L'utilisateur signale devoir parler fort pour déclencher le wake word et
une compréhension insuffisante du modèle de langage. Il autorise le diagnostic
audio et le téléchargement d'un candidat local pour comparaison.

Constats :
- Wake word : seuil 0,5 et patience de deux fenêtres consécutives, pas de gain
  logiciel. Le filtre RMS à 50 concerne la capture pour Whisper, pas le wake word.
- Entrée par défaut observée : Microphone Realtek, MME. La liste des périphériques
  a été consultée sans ouvrir de capture.
- Matériel observé : RTX 3080, 10 240 Mio de VRAM, environ 15,9 Gio de RAM.
- Aucun réglage audio de production n'est modifié sans essai avec la voix
  de l'utilisateur. Une baisse de seuil ou une amplification systématique
  pourrait augmenter les faux réveils.

[diagnose_audio.py](src/jarvis/diagnose_audio.py) ajoute une commande locale
bornée : niveau RMS/crête dBFS, saturation, scores bruts du modèle, réveils,
proportion de trames acceptées par le filtre STT et débordements signalés.
Le gain optionnel est limité à ce diagnostic, avec écrêtage sûr avant conversion
en PCM. Aucun audio n'est écrit et aucun LLM n'est appelé. Un premier relevé
réel a été transmis par l'utilisateur ; le gain 2,5 retenu ensuite est jugé
satisfaisant dans son usage.

[benchmark_models.py](src/jarvis/benchmark_models.py) compare 18 demandes
synthétiques : heure, applications, notes, reformulations, conversation,
négations et demandes hors périmètre. Aucun outil n'est exécuté et aucune
note personnelle n'est lue. Deux passages utilisent température zéro,
graine 42 et `think=False`. Un cas n'est réussi que si le routage et les
arguments correspondent ; la pertinence sémantique des réponses libres n'est
pas mesurée. La vérification GGUF local de [main.py](src/jarvis/main.py) est
extraite pour être réutilisée sans initialiser le micro ou la TTS.

Comparatif réellement exécuté (modèles installés localement, mêmes paramètres) :

| Modèle | Routage | Arguments et cas sans outil | Médiane | Maximum, chargement inclus |
|---|---:|---:|---:|---:|
| `llama3.2:latest` | 18/36 | 16/36 | 0,11 s | 7,75 s |
| `qwen3:8b` | 36/36 | 34/36 | 0,28 s | 21,78 s |

Ce résultat porte sur ce jeu et ces paramètres seulement. Exemples d'échecs :
outil d'ouverture proposé malgré « Ne lance pas Steam », ajout proposé malgré
« ne mémorise rien », mauvaise sélection d'outil pour une salutation et
déformation du contenu d'une note. Les protections existantes restent
nécessaires, même en changeant de modèle.

Qwen3 conserve le préfixe « Note que » dans les arguments pour un cas répété
deux fois. L'extraction du texte source déjà présente dans Jarvis retire ce
préfixe ; le benchmark note volontairement les arguments bruts, avant cette
protection. Son code de sortie est donc 1 pour les deux modèles, ce qui indique
des cas non conformes, pas un échec technique d'exécution.

Qwen3 8B a été téléchargé avec l'accord de l'utilisateur (environ 5,2 Go).
Ollama 0.40.11 le charge entièrement sur GPU : 5,6 Go affichés, contexte
4 096 tokens. [config.py](src/jarvis/config.py) le définit désormais comme modèle
par défaut. [main.py](src/jarvis/main.py) utilise `think=False`, température zéro
et graine 42, comme le comparatif, pour limiter la latence et stabiliser les
appels d'outils. Llama reste installé, aucun modèle supprimé.
Cette mesure ne garantit ni une compréhension parfaite ni la qualité de toute
conversation longue. Les essais subjectifs au microphone restent à effectuer.

Validation réellement exécutée après changement :
- Suite standard avec avertissements de ressources traités comme erreurs :
  **119 tests, 113 réussis, 6 intégrations ignorées**.
- Six intégrations locales avec Piper, Whisper et Qwen3 : **6 réussies**,
  en 32,919 s. Bases de notes temporaires et sortie audio virtuelle.
- Nouveaux tests : 7 pour le diagnostic audio et 6 pour le benchmark ;
  test supplémentaire du contrôle de modèle local partagé avec le démarrage.
- Interfaces `--help` des deux commandes exécutées sans capture.
- `compileall -q src tests` et `git diff --check` réussis ; aucun diagnostic
  Pylance dans l'orchestrateur, les deux nouvelles commandes et leurs trois
  fichiers de tests examinés. Les deux nouvelles commandes sont sans erreur
  de syntaxe selon Pylance.

Premier relevé transmis par l'utilisateur le 27 octobre :
- Un réveil à 10,7 s, score maximal 0,912, aucun débordement.
- Saturation affichée à 0,00 % sur tous les intervalles.
- Au début, niveaux RMS de -58,6 à -68,1 dBFS ; pendant les intervalles
  contenant de l'activité, niveaux approximativement de -45 à -23 dBFS.
  Ces moyennes par seconde incluent les pauses, pas uniquement la parole.
- Pic brut à 0,587 vers 7,3 s sans réveil : dépasser le seuil une fois
  n'assure pas deux fenêtres consécutives au-dessus de 0,5.
- Proportion de trames acceptées par le filtre STT souvent très faible.
  Le seuil RMS de 50 correspond à environ -26 dBFS par trame de 20 ms ;
  les niveaux moyens par seconde ne permettent pas de conclure à eux seuls
  sur chaque trame ou sur la qualité de transcription.

Le nombre et les horaires exacts des mots d'activation prononcés ne figurent
pas dans le relevé : aucun taux de réussite sur cinq essais n'est affirmé.
Deuxième relevé avec `--gain 2` : trois réveils à 7,9, 9,1 et 10,4 secondes,
score maximal 0,994, aucun débordement et saturation affichée à 0,00 %.
L'utilisateur confirme cinq ou six tentatives, les trois réveils correspondant
au mot d'activation, aucun faux réveil observé, à voix normale, distance et
volume Windows inchangés. Les essais étant des prononciations distinctes,
ce n'est pas une comparaison sur un enregistrement identique ni une preuve
d'absence générale de faux réveils.

Après ce retour, gain fixe de 2 appliqué uniquement au wake word dans
[wake_word.py](src/jarvis/voice/wake_word.py). La conversion PCM commune au
diagnostic écrête dans [-1, 1] avant conversion, évitant les débordements signés.
Seuil 0,5, patience 2 et réarmement inchangés. Aucun gain appliqué à Whisper,
aucun filtre STT ni volume Windows modifié. Le diagnostic garde son défaut
à gain 1 pour permettre une comparaison explicite avec `--gain 2`.
L'amélioration constatée justifie cet essai en production mais les réveils
manqués restent à évaluer avec Jarvis complet ; le problème n'est pas déclaré
entièrement résolu.

Retour utilisateur suivant, le 27 octobre : le réveil fonctionne mieux avec
Jarvis complet et Qwen3 comprend nettement mieux ses demandes. Le nombre
d'essais et les formulations exactes ne sont pas précisés. À sa demande
d'augmenter encore légèrement le gain, celui du wake word passe de 2 à 2,5
(environ +1,9 dB supplémentaires), sans changement de seuil, patience, filtre
STT ou volume Windows. Après essai, l'utilisateur indique « C'est parfait » :
le gain 2,5 est retenu comme satisfaisant dans son usage. La durée et le nombre
d'essais ne sont pas précisés ; ce retour ne prouve pas l'absence générale de
saturation ou de faux réveils. Le gain amplifie aussi le bruit.
Le diagnostic permet de le reproduire avec `--gain 2.5`.
Aucun test automatique relancé pour consigner ce dernier retour.
Validation de cette hausse : 11 tests wake word et 7 tests du diagnostic
réussis avec `-W error::ResourceWarning`, dont un cas de gain fractionnaire
avec écrêtage. `git diff --check` réussi. Aucun essai matériel effectué par
l'assistant pour ce nouveau réglage.

Validation initiale après application du gain 2 : 10 tests wake word et 7 tests du
diagnostic réussis, avec `-W error::ResourceWarning`. Ils vérifient notamment
le gain réellement transmis par le callback, l'écrêtage sans inversion de signe,
le maintien du comportement à gain 1 et le réarmement inchangé.
`compileall -q src tests` et `git diff --check` réussis. Pas de nouvel essai
au microphone ni de nouvelle intégration LLM pour cette modification audio.

## Demande enchaînée au wake word — 27 octobre

Implémentation sur `feat/continuous-wake-command`, sans nouvelle dépendance.
[wake_word.py](src/jarvis/voice/wake_word.py) ajoute `record_command()` :
un flux bloquant à 16 kHz lit des trames de 20 ms, regroupées par 80 ms
pour le détecteur existant. Les trois dernières secondes sont conservées
en mémoire ; dès la détection, elles deviennent le début de la capture,
qui continue sans fermeture ni réouverture du microphone.
Le gain 2,5 n'est appliqué qu'à l'inférence du wake word, pas au signal
transmis à Whisper. Seuil, patience et réarmement sont inchangés.
La fonction de détection est partagée avec l'ancienne attente utilisée
pour le test direct du wake word.

La fenêtre minimale de 3 secondes après détection permet une courte pause
avant la demande. L'arrêt survient ensuite après 1,5 seconde de silence,
ou à 20 secondes d'audio total, pré-buffer compris. Cette fenêtre introduit
un délai minimal pour les commandes très courtes. L'attente du wake word
reste sans limite ; une lecture audio bloquée par le pilote n'est pas
couverte par une échéance murale indépendante.

[main.py](src/jarvis/main.py) utilise cette capture combinée pour une nouvelle
demande, sans « Je vous écoute ». Les confirmations et réponses de suivi
gardent la capture précédente. La transcription est débarrassée uniquement
du préfixe d'activation en tête ; son apparition au milieu d'une note est
conservée. « Salut Jarvis » seul, une fois retiré, n'appelle aucun modèle
ni outil et revient en veille. Le flux est fermé avant toute réponse TTS :
pas d'interruption vocale de Jarvis pendant sa réponse.

L'essai Piper/Whisper a produit les variantes « Salut Jervis » et
« Salut Jarvie » : elles sont acceptées pour le retrait du préfixe, avec
« Jarvis » et « Jarvisse », sans suppression floue de mots arbitraires.
Whisper a aussi transcrit « acheter » en « achetez », ce qui reste une
limite STT et non une perte du premier mot de la capture.
Un préfixe autrement mal transcrit ou des paroles antérieures conservées
dans le tampon peuvent perturber le traitement ; les essais au micro restent
nécessaires. Le filtre de parole reste inchangé pour isoler cette évolution.

Vérifications réellement exécutées :

```powershell
uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -q
$env:JARVIS_TEST_LOCAL_MODELS = "1"
$env:JARVIS_TEST_OLLAMA = "1"
uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -p test_local_models.py -v
```

- Suite standard : **137 tests, 130 réussis, 7 intégrations ignorées**.
- Intégrations réelles : **7 réussies**, en 40,375 s pour le dernier passage.
- `compileall -q src tests` et `git diff --check` réussis. Pylance ne signale
  aucune erreur dans l'orchestrateur, la capture et les tests examinés ;
  uniquement des informations sur des paramètres de callback inutilisés.
  La syntaxe de la capture est également validée par Pylance.
- [test_continuous_capture.py](tests/test_continuous_capture.py) : 8 tests
  vérifiant un seul flux, l'égalité échantillon par échantillon de l'audio
  conservé, le tampon borné, la pause de deux secondes, le délai de retour,
  la durée maximale, le gain uniquement pour le détecteur, les débordements,
  l'interruption et l'échec d'inférence avec fermeture du flux.
- [test_main.py](tests/test_main.py) : parcours sans deuxième capture ni TTS
  intermédiaire, wake word seul, préfixes transcrits, conservation du corps
  d'une note, enregistrement sans préfixe et tests existants adaptés.
- [test_local_models.py](tests/test_local_models.py) : Piper et Whisper réels,
  flux synthétique, déclenchement simulé, demandes avec zéro et 1,5 seconde
  de pause ; premier mot « Prends » et contenu de la demande conservés.
  Ce test ne mesure pas la sensibilité du modèle wake word à la voix réelle.
  Les six intégrations précédentes restent réussies.

À valider par l'utilisateur : « Salut Jarvis, quelle heure est-il ? »,
note enchaînée, courte pause après le réveil, réveil seul, sortie et
confirmation d'ouverture sans changement de la politique des outils.

Après essai, le 27 octobre 2026, l'utilisateur indique « ça fonctionne du
tonnerre ». Ce retour confirme le fonctionnement de la capture enchaînée
dans son usage réel ; les scénarios exacts, le nombre d'essais et leur durée
ne sont pas précisés. Les cas particuliers ci-dessus ne sont donc pas tous
considérés comme validés individuellement. Aucun test automatique relancé
pour cette mise à jour documentaire et la publication du lot.

## Tâches datées et suppression confirmée — 27 octobre 2026

Lot sur `feat/dated-tasks-and-confirmed-deletion`, sans commit ni push.
Choix utilisateur : programme du jour incluant les retards dans un groupe
distinct ; suppression après identification et relecture ; ajout, consultation
et suppression seulement, sans statut terminé.

- [notes.py](src/jarvis/tools/notes.py) : table `tasks` additive,
  contenu limité à 1 000 caractères, échéance locale, création UTC,
  agenda du jour et liste générale paginée. Les notes existantes restent intactes.
- Dates prises dans la transcription : aujourd'hui, demain, après-demain,
  prochaine occurrence d'un jour de semaine (aujourd'hui inclus), ou date
  complète JJ/MM/AAAA / AAAA-MM-JJ. Les dates non reconnues sont refusées
  explicitement ; les dates relatives sont résolues en Python à chaque usage.
- [main.py](src/jarvis/main.py) : dix outils autorisés avec validation stricte,
  copie du texte source, déduplication d'ajout de tâche, une suppression
  par type et demande. Confirmation vocale commune à l'ouverture et aux
  suppressions ; `oui` entier uniquement, sans nouveau wake word.
- Les résultats sont prononcés directement, sans reformulation LLM.
  Une ambiguïté annonce les numéros et demande de refaire une demande précise
  avec le wake word ; aucune sélection automatique.
- Le vrai Qwen3 a proposé une date absente lors d'un ajout sans échéance :
  le garde-fou refuse l'écriture et pose une question de date. La réponse
  de suivi est associée au texte de la demande initiale, sans réutiliser
  arbitrairement l'ancien historique.
- La confirmation n'immobilise pas SQLite. Le DELETE conditionnel vérifie
  identifiant, contenu, création et échéance ; un élément changé ou disparu
  n'est pas annoncé comme supprimé. Une erreur TTS pendant la confirmation
  interrompt Jarvis, sans suppression.

Validations : [test_tasks_and_deletion.py](tests/test_tasks_and_deletion.py),
[test_main.py](tests/test_main.py) et
[test_local_models.py](tests/test_local_models.py). Bases temporaires
uniquement, aucune note personnelle utilisée ou effacée.

Commandes réellement exécutées :

```powershell
uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -q
$env:JARVIS_TEST_LOCAL_MODELS = "1"
$env:JARVIS_TEST_OLLAMA = "1"
uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -p test_local_models.py -q
uv run --offline --no-sync python -m compileall -q src tests
git diff --check
```

- Suite standard : **163 tests découverts, 154 réussis, 9 intégrations ignorées**.
- Intégrations locales : **9 réussies**, avec Piper, Whisper, OpenWakeWord
  et Ollama réels selon les scénarios, sortie audio virtuelle.
- Les nouveaux scénarios Qwen vérifient ajout daté, consultation du jour,
  liste générale, suppression de note acceptée, suppression de tâche refusée,
  puis ajout sans date avec précision « demain » sans nouveau wake word.
- Pylance : aucune erreur dans les deux modules modifiés et les trois fichiers
  de tests examinés ; seulement des informations sur des paramètres de callback
  inutilisés. Compilation et vérification du diff réussies.

Essais au microphone de ce lot à effectuer : ajout pour demain, programme
du jour avec retards, suppression confirmée puis refusée, précision de date.
Pas de notification automatique, de statut terminé, de modification,
de suppression groupée ni d'annulation d'une suppression confirmée.

### Ajustement : moments de la journée et confirmations naturelles

« Ce matin », « cet après-midi », « cette après midi » et « ce soir » sont
résolus comme aujourd'hui (variantes avec/sans trait d'union acceptées).
La date locale est calculée côté Python ; aucun horaire ni report automatique
au lendemain si la période est déjà passée. Le contrôle de provenance accepte
aussi que Qwen normalise ces expressions en « aujourd'hui », sans autoriser
une date du jour depuis « demain matin » ou « hier soir ».

Les confirmations demandent simplement « Voulez-vous ouvrir … ? » et,
après relecture, « Voulez-vous supprimer définitivement cet élément ? ».
L'instruction répétitive « Répondez oui ou non » a été retirée ; seul « oui »
entier reste accepté, les règles de refus/silence/erreur restent inchangées.

Vérifications de cet ajustement :
- Suite standard : **166 tests, 157 réussis, 9 intégrations ignorées**.
- Avec `JARVIS_TEST_OLLAMA=1`, les **3 tests d'intégration Qwen réussissent**
  (6 tests audio ignorés), incluant les quatre formulations de moments du
  jour enregistrées dans la catégorie aujourd'hui, sur une base temporaire.
- Aucun nouvel essai physique au microphone effectué.

### Consultation des tâches de demain ou d'un autre jour

Ajout de `get_tasks_for_date` dans [notes.py](src/jarvis/tools/notes.py),
exposé et validé par [main.py](src/jarvis/main.py). Réutilisation du résolveur
de dates et de la pagination de la liste générale : demain, après-demain,
jour de semaine ou date complète. La date résolue est annoncée, seuls les
éléments de cette date sont lus. Au-delà de cinq résultats, la suite conserve
le filtre de date. Le programme d'aujourd'hui garde ses groupes jour/retards.
L'ajout pour demain était déjà disponible, sans modification de stockage.

Vérifications réellement exécutées :
- Suite standard (`unittest discover -s tests -q`, via `uv run --offline --no-sync`,
  avec `-W error::ResourceWarning`) : **169 tests, 160 réussis, 9 ignorés**.
- Avec `JARVIS_TEST_OLLAMA=1`, les **3 tests d'intégration Qwen réussissent**
  (6 tests audio ignorés), incluant les consultations demain, lundi et
  15/12/2026, sur une base temporaire.
- Tests SQLite : exclusion des autres jours, date vide, changement de jour,
  dates relatives et complètes, pagination filtrée, arguments invalides.
- `compileall -q src tests` et `git diff --check` réussis ; aucun diagnostic
  Pylance dans les deux modules modifiés.
- Pas d'essai physique au microphone de cette consultation. Aucune dépendance,
  configuration ou donnée personnelle modifiée ; aucun commit ni push.

### Présentation naturelle des consultations

Choix utilisateur : consultations naturelles, confirmations d'action précises.
[main.py](src/jarvis/main.py) reformule uniquement les lots de consultations
réussies de notes et tâches. Les ajouts, suppressions, confirmations,
ambiguïtés, erreurs et lots mêlant action et lecture sont prononcés tels quels.

La reformulation est un appel Qwen séparé, sans outil ni historique de
conversation : uniquement la demande actuelle et les résultats dans un objet
JSON, avec consigne de traiter les contenus comme des données. Consignes :
phrases naturelles, tutoiement, conservation des éléments, noms, nombres,
dates, groupes jour/retards, limites et pagination ; pas de question de suivi.
Les numéros et dates de création ne sont plus récités systématiquement.

Les données SQLite ne sont pas modifiées par la présentation. Le modèle
ne peut déclencher aucune action pendant cette étape. Un résumé ne réarme pas
l'écoute de suivi, même s'il se termine par un point d'interrogation.
Un seul appel supplémentaire, avec les limites existantes de 512 tokens et
60 secondes de timeout HTTP. Réponse vide, tronquée, appel d'outil ou panne :
avertissement explicite et lecture des résultats originaux, sans réexécution.
Les dates de tâches sont vérifiées : une date unique omise est rappelée en
tête ; plusieurs échéances dont une est omise entraînent une lecture exacte.

Limite : les consignes et contrôles de dates ne garantissent pas la fidélité
sémantique totale du modèle. Les résultats exacts restent dans la console et
l'historique d'outils ; pas de stockage du résumé dans les notes/tâches.
Cette étape ajoute de la latence locale ; essai au microphone à effectuer.

Vérifications :
- Suite standard via `uv run --offline --no-sync python -W error::ResourceWarning
  -m unittest discover -s tests -q` : **175 tests, 165 réussis, 10 ignorés**.
- Avec `JARVIS_TEST_OLLAMA=1`, **4 tests d'intégration Qwen réussis**, 6 tests
  audio ignorés. Vérification des consultations de notes et tâches,
  dates dont un jour vide, éléments du jour, retards, montant de 42 euros et
  indication de pagination. Bases temporaires et données synthétiques.
- Dernier passage avec `JARVIS_TEST_LOCAL_MODELS=1` et `JARVIS_TEST_OLLAMA=1` :
  **10 intégrations réussies**, incluant les modèles audio réels et une
  sortie audio virtuelle. Compilation et `git diff --check` réussis ;
  aucun diagnostic Pylance dans l'orchestrateur et ses tests, seulement deux
  informations préexistantes sur des paramètres de callback dans les
  intégrations.
- Tests simulés : contexte isolé sans outils, résumé prononcé, absence de
  suivi, erreurs sans reformulation, actions inchangées, lot mixte inchangé,
  panne, troncature, réponse vide, appel d'outil refusé, dates omises.

### Retour utilisateur sur les consultations naturelles

Le 27 octobre 2026, l'utilisateur indique « ça marche super bien » après
essai des dernières évolutions. Ce retour confirme sa satisfaction dans
son usage réel, sans valider individuellement tous les scénarios précédents.
Il signale une difficulté lors de l'ajout d'une tâche à une date précise,
liée au format attendu. La formulation et la transcription exactes ne sont
pas disponibles ; la cause n'est donc pas établie.

Correction volontairement reportée à sa demande. À reprendre ultérieurement
avec un exemple de demande et sa transcription avant d'adapter le traitement
des dates. Aucun changement de code ni test relancé pour cette mise à jour
documentaire.

## Contrôles multimédias Windows — 27 octobre 2026

Implémentation sur `feat/windows-media-controls`, sans commit ni push.
Choix utilisateur : réglages absolus et relatifs, fractions naturelles, commandes
de lecture et pas de confirmation pour ces actions réversibles.

- [media.py](src/jarvis/tools/media.py) : Core Audio Windows pour le volume
  du périphérique de sortie par défaut, rôle multimédia. Lecture et réglages
  exacts sans simuler un nombre approximatif de touches volume. COM initialisé
  et libéré par appel, interfaces relâchées même en cas d'erreur.
- `control_volume` : niveau absolu 0–100 %, variations -100 à +100 points,
  multiplication 0–2 du niveau actuel, muet, rétablissement, consultation.
  Hausse/baisse simples de 10 points ; moitié 0,5, quart 0,25, réduction d'un
  quart 0,75, double 2. Le résultat est borné et le niveau relu après réglage.
- `control_playback` : WM_APPCOMMAND pause 47, reprise 46, bascule 14,
  suivant 11, précédent 12. Fenêtre au premier plan, relais au shell Windows
  si non traité ; timeout d'envoi d'une seconde. Pas de broadcast ni de
  lecteur lancé. Pas de preuve de lecture : seul l'envoi est annoncé.
- [main.py](src/jarvis/main.py) : exposition des deux outils, validation des
  noms/types/plages et arguments exacts, valeur obligatoire pour set/scale,
  consignes de routage pour les fractions et les négations. Exécution directe
  sans confirmation ni reformulation LLM ; même action du même outil non
  répétée au sein d'une demande, même après erreur.

Limites : prise en charge des commandes par le lecteur à valider physiquement ;
Windows et les applications choisissent le destinataire, pas de sélection
Spotify ni de recherche de musique. Un lecteur peut ignorer une commande.
Muet ou volume nul peut rendre Jarvis inaudible ; « rétablis le son » puis
« mets le volume à 30 % » restent possibles au microphone. Changer le niveau
ne retire pas le mode muet. Aucun démutage automatique pendant le TTS.
Les erreurs Core Audio/COM et d'envoi sont annoncées explicitement.

Lecture Core Audio réelle vérifiée sur cette machine, ainsi que l'écriture
du niveau et du mode muet **à leurs valeurs initiales**, sans modification
audible du réglage (100 %, non muet lors du contrôle). Aucune commande de
lecture n'a été envoyée à un lecteur personnel pendant les tests.

Vérifications :
- [test_media.py](tests/test_media.py) : 15 tests, calculs et bornes,
  lecture du niveau réel, mode muet, invalides sans accès Windows,
  ABI et nettoyage COM, erreurs, codes de lecture distincts, timeout,
  validation d'arguments, absence de confirmation, déduplication et résultats directs.
- Suite standard via `uv run --offline --no-sync python -W error::ResourceWarning
  -m unittest discover -s tests -q` : **192 tests, 180 réussis, 12 intégrations ignorées**.
- Intégrations réelles : **12 tests réussis** avec
  `JARVIS_TEST_LOCAL_MODELS=1` et `JARVIS_TEST_OLLAMA=1`, via
  `uv run --offline --no-sync python -W error::ResourceWarning -m unittest
  discover -s tests -p test_local_models.py -q`.
  Le nouveau scénario Qwen vérifie 17 formulations (volumes, fractions,
  lecture et négations/explications) avec tous les outils d'action simulés.
  Aucune modification du volume et aucun lecteur personnel commandé par ces tests.
- L'API réelle d'envoi des cinq commandes a été vérifiée sur une fenêtre
  Windows privée, invisible et détruite après test, pas sur un lecteur actif.
- Les intégrations antérieures Piper/Whisper/Ollama, notes et tâches restent
  réussies. Les essais du nouveau lot au microphone restent à effectuer.
- Compilation `compileall -q src tests` et `git diff --check` réussis.
  Aucun diagnostic Pylance dans les modules modifiés ; seulement des
  informations de paramètres de callback inutilisés dans les tests examinés.

### Volume par application — 27 octobre 2026

Après les commandes générales, l'utilisateur indique « c'est au top ».
Ce retour est positif sans préciser chaque lecteur ni chaque scénario.
Il demande ensuite les mêmes opérations par application et choisit explicitement
de régler ensemble toutes les sessions d'un même exécutable.

Ajout de `control_app_volume` dans [media.py](src/jarvis/tools/media.py),
sans dépendance ni changement de configuration :
- Partage de l'activation Core Audio et des calculs avec le volume général.
  Énumération des sessions du périphérique de sortie par défaut, rôle multimédia,
  identification du processus par QueryFullProcessImageNameW, regroupement
  par nom d'exécutable, casse et suffixe .exe ignorés.
- Nom exact prioritaire, sinon portion unique ; plusieurs exécutables possibles
  donnent une ambiguïté sans modification. Toutes les sessions actives ou
  inactives non expirées d'un même nom sont ciblées ; sons système exclus.
- Même choix de volume absolu, variation en points, multiplication de chaque
  niveau réel, consultation et muet/rétablissement. Pas de confirmation.
  Aucun secours vers le volume général ni lancement d'application.
- Ressources COM et handles de processus fermés y compris en cas d'erreur.
  Une impossibilité d'identifier une session arrête l'énumération avant les
  changements ; seuls les processus disparus sont ignorés avec diagnostic.
- Un échec pendant un lot interrompt les sessions restantes et prévient
  explicitement d'une éventuelle modification partielle, sans faux succès
  ni réessai. Déduplication orchestrateur par outil/action/application normalisée,
  sans empêcher de régler deux applications distinctes dans une demande.

Les tests réels ont aussi révélé deux changements de routage de Qwen avec
le nouvel outil : un niveau actuel inventé sans appel et une demande de date
formulée sans question, donc sans écoute de suivi. Les consignes ont été
précisées : consultation du volume obligatoirement via get et question de
clarification terminée par « ? ». Ces deux scénarios passent à nouveau.

Vérifications réellement exécutées :
- Suite standard via `uv run --offline --no-sync python -W error::ResourceWarning
  -m unittest discover -s tests -q` : **205 tests, 192 réussis, 13 ignorés**.
- [test_media.py](tests/test_media.py) : **27 tests réussis**, incluant
  plusieurs sessions à niveaux différents, mode muet, isolation des autres
  applications et du volume général, priorité exacte, ambiguïté, absence,
  arguments invalides, échec partiel, ABI ISimpleAudioVolume et nettoyage.
- Avec `JARVIS_TEST_LOCAL_MODELS=1` et `JARVIS_TEST_OLLAMA=1` :
  **13 intégrations réussies**, via
  `uv run --offline --no-sync python -W error::ResourceWarning -m unittest
  discover -s tests -p test_local_models.py -q`.
  Le routage Qwen vérifie désormais 25 formulations multimédias, dont
  8 ajoutées pour les applications et une négation ; les outils d'action
  sont simulés, aucune application personnelle n'est réglée.
- Session native privée à GUID aléatoire : niveau 25 %, réduction de moitié,
  muet et rétablissement vérifiés réellement, sans flux sonore personnel.
  Énumération et lecture des sessions existantes vérifiées en lecture seule.
- Compilation `compileall -q src tests` et `git diff --check` réussis.
  Aucun diagnostic Pylance dans les deux modules modifiés ; seulement des
  informations sur des paramètres de callback inutilisés dans les tests examinés.

Limites : sortie par défaut uniquement, pas de volume d'onglet ou d'appel
séparé, pas d'alias commerciaux arbitraires. Cibler python peut toucher
Jarvis et d'autres programmes hébergés par cet exécutable. Le mode muet
général reste indépendant de celui des applications. Le regroupement est
un instantané : une nouvelle session créée ensuite n'est pas automatiquement
réglée. Les sessions réglées ne sont pas annulées en cas d'échec ultérieur.
Essai au microphone des commandes par application à effectuer.
Aucun commit ni push pour cette extension.

### Correction des refus de lecture sans appel d'outil

L'utilisateur signale un refus pour « Salut de Jervis, musique suivante »
alors que YouTube Music joue dans Chrome, sans appel de control_playback.
Reproduction avec Qwen réel et les outils déclarés : le modèle demande
inutilement de préciser le lecteur ; « Musique suivante » seule appelle
correctement l'outil. Il s'agit donc d'un refus de routage observé, pas
d'une preuve d'échec de WM_APPCOMMAND.

Le prompt précise que les demandes courtes, même précédées d'une salutation
mal transcrite, doivent utiliser control_playback. Le modèle ne connaît pas
l'état du lecteur et ne doit pas exiger une musique déjà lancée ou un nom
d'application. Nommer YouTube Music/Chrome conserve le routage Windows,
sans sélection d'onglet. Les négations et explications restent sans action.

Vérifications après correction :
- Suite standard : **205 tests, 192 réussis, 13 intégrations ignorées**.
- Suite locale complète avec les deux variables d'intégration activées :
  **13 tests réussis**, dont le routage réel Qwen sur **33 formulations
  multimédias** avec tous les outils d'action simulés.
- Huit cas ajoutés : demandes courtes, transcription rapportée, YouTube
  Music/Chrome, négation et explication.
- Avertissement ONNX : fournisseur CUDA indisponible, exécution CPU disponible ;
  les tests passent.

L'envoi Windows n'est pas modifié. Après correction, l'utilisateur confirme
le 27 octobre 2026 que les commandes fonctionnent avec YouTube Music dans
Chrome. Le fonctionnement pendant une partie de jeu reste à essayer.
L'utilisateur autorise la publication du lot multimédia et de sa correction
sur la branche feat/windows-media-controls.

## Deux mots d'activation — 27 octobre 2026

L'utilisateur a ajouté un modèle pour dire simplement « Jarvis », en
complément de « Salut Jarvis ». Les deux fichiers sont désormais chargés
explicitement par OpenWakeWord depuis src/jarvis/ww_models :
- Salut_Jarvisse_20260601_005854.onnx ;
- jarvisse_rung3_quarter_20260916_004416.onnx.

Chaque modèle conserve une patience de deux fenêtres et un seuil de 0,5,
sur le même flux micro avec gain 2,5. Le maximum des prédictions filtrées
déclenche un verrou commun : aucune double activation si les deux modèles
réagissent. Le réarmement exige cinq fenêtres avec les deux scores bruts
au plus à 0,3. La capture continue de la commande est conservée.
Les deux fichiers sont vérifiés avant le démarrage, sans secours silencieux
vers un seul modèle en cas d'absence. Le diagnostic utilise la même logique
et affiche le maximum des deux scores bruts.

Le nettoyage de transcription accepte « Jarvis » seul et « Salut Jarvis »,
avec les variantes déjà reconnues, uniquement en tête de phrase. Un mot
d'activation isolé revient en veille sans appel au LLM.

Validation réellement exécutée :
- Suite standard : **209 tests, 196 réussis, 13 intégrations ignorées**.
- Suite locale complète avec JARVIS_TEST_LOCAL_MODELS=1 et
  JARVIS_TEST_OLLAMA=1 : **13 tests réussis** ; chargement et inférence réels
  des deux ONNX sur du silence, sans connexion réseau pour ce test.
- Tests du déclenchement par chacun, des activations simultanées, du
  réarmement commun, des chemins transmis, du fichier manquant, des préfixes
  et du diagnostic ; capture continue et régressions existantes conservées.
- Compilation compileall et git diff --check réussis.

Limites : essais au microphone des deux expressions et mesure des faux
réveils à effectuer par l'utilisateur ; la réussite du chargement ne prouve
pas la qualité de détection. Aucune modification de voix ni de dépendances.
L'utilisateur autorise ensuite
la publication du lot ; le nouveau modèle est inclus pour reproduire cette
configuration sur une autre machine.

## Lecture multimédia : accès refusé à la fenêtre active — 27 octobre 2026

L'utilisateur fournit un appel correct à control_playback(action=pause),
suivi de l'erreur Windows 5 de SendMessageTimeout. La cause exacte des
droits de la fenêtre n'est pas mesurée ; une fenêtre élevée est notamment
susceptible de bloquer cet envoi. Ce problème est distinct du routage Qwen.

Après ce refus uniquement, l'outil signale le blocage puis adresse la même
commande au shell Windows obtenu par GetShellWindow via ctypes. Aucun
changement de droits, broadcast, remplacement de pause par une bascule,
ni lancement d'application. Le shell identique à la cible refusée ou
indisponible produit une erreur explicite. Un échec du shell remonte sans
troisième envoi. Les timeouts et autres erreurs ne sont jamais réessayés,
pour éviter une action doublée. Chaque envoi conserve le timeout d'une seconde.

Validation réellement exécutée :
- 30 tests du module multimédia réussis, avec refus Windows 5 pour chacune
  des cinq actions, échec/absence du shell et timeout sans nouvel envoi.
- Suite standard : **212 tests, 199 réussis, 13 intégrations ignorées**.
- Intégrations locales audio/API : **6 réussies, 7 ignorées** (Qwen non
  réexécuté pour ce changement limité au transport Windows).
- Fenêtre native privée : refus initial simulé, puis vrai SendMessageTimeout
  vers la fenêtre privée pour pause et suivant ; réception des codes 47
  et 11 vérifiée. Le handle réel du shell est vérifié sans lui envoyer
  de commande ni toucher à un lecteur personnel.
- Compilation compileall et git diff --check réussis.

Après correction, l'utilisateur rapporte un résultat positif et autorise
la publication le 27 octobre 2026. Le contexte exact de son essai (fenêtre
active et droits) n'est pas précisé. Le lot des deux mots d'activation et
du correctif multimédia est préparé sur feat/dual-wake-words-media-fix.

## Comparaison de voix locales — 27 octobre 2026

Avec l'accord de l'utilisateur, trois modèles Piper supplémentaires ont
été téléchargés dans le répertoire local des modèles, sans dépendance
supplémentaire : fr_FR-tom-medium, fr_FR-gilles-low, fr_FR-upmc-medium.
Après essai de Tom puis Jessica, l'utilisateur conserve la voix d'origine
fr_FR-siwis-medium. Les adaptations de code, tests et README introduites
pour ces essais sont retirées : retour exact à leur état versionné.
Les modèles téléchargés et extraits comparatifs restent locaux, non utilisés
par Jarvis et non ajoutés au dépôt. Aucun commit ni push.
Après nettoyage : 212 tests standard (199 réussis, 13 ignorés), puis
6 intégrations locales réussies (7 ignorées, Ollama non activé).
git diff --check réussi ; seul ce bilan documentaire reste modifié.

## Tâches terminées — 27 octobre 2026

Première étape du lot convenu : tâches terminées, puis dates orales,
réponses discrètes et lancement pratique Windows, une étape à la fois.
Seule la première étape est implémentée ici.

Choix utilisateur : pas de confirmation si une seule tâche correspond ;
ambiguïté résolue par une question ; conservation des tâches terminées,
masquées des listes à faire et consultables sur demande.

- Ajout de completed_at nullable dans la table tasks existante, migration
  automatique conservant notes, identifiants, contenus et échéances.
  Les anciennes tâches restent à faire ; les nouvelles aussi par défaut.
- complete_task sélectionne par numéro ou extrait sans casse/accents.
  La résolution et la mise à jour sont dans une transaction verrouillée,
  sans attente de parole pendant le verrou. Un numéro déjà terminé ne
  modifie pas son horodatage UTC. Aucun effacement ni achèvement groupé.
- Plusieurs correspondances : jusqu'à cinq choix numérotés et datés,
  annonce des choix supplémentaires, puis écoute du numéro sans wake word.
  Pas de modification avant une sélection unique.
- get_today_tasks, get_tasks et get_tasks_for_date excluent les tâches faites,
  avant leur tri et pagination. get_completed_tasks présente cinq tâches
  par page, par achèvement décroissant, avec échéance et date locale de fin.
  La consultation utilise la présentation naturelle existante.
- Registry, outils Ollama, validation stricte, provenance du sélecteur
  depuis la demande, prévention des répétitions et consignes adaptés.
  Les actions gardent leur résultat direct. Une suppression reste confirmée,
  et refuse une version dont le statut a changé pendant la confirmation.

Validation réellement exécutée :
- Suite standard : **224 tests, 209 réussis, 15 intégrations ignorées**.
- Suite locale complète avec JARVIS_TEST_LOCAL_MODELS=1 et
  JARVIS_TEST_OLLAMA=1 : **15 intégrations réussies**.
- Migration d'une ancienne table, conservation des données, persistance,
  masquage de toutes les vues à faire, pagination indépendante, répétition,
  ambiguïté et suppression confirmée d'une tâche terminée testés en base temporaire.
- Qwen réel : déclaration faite, numéro explicite, historique et suite,
  négation, projet, hypothèse, explication, clarification ambiguë par numéro.
  Tests de régression existants, dont multimédia, exécutés aussi. L'ajout
  des outils avait perturbé des routes existantes ; les consignes compactées
  et rappels explicites rétablissent les scénarios testés.
- Compilation compileall et git diff --check réussis ; aucun diagnostic
  Pylance dans main.py et notes.py. Pas d'accès aux données personnelles
  ni d'action sur un lecteur personnel pendant les tests.

Limites : sélection textuelle par extrait, pas de rapprochement sémantique
complet ; utiliser un numéro si la formulation ne correspond pas au titre.
L'intention reste interprétée par Qwen et la transcription par Whisper ;
les scénarios testés ne prouvent pas toutes les formulations possibles.
Pas de commande de réouverture, de rappel ni de notification.
L'utilisateur confirme ensuite que cette étape fonctionne, avant de passer
à l'étape 2 (dates orales).
Aucune dépendance ajoutée, aucun commit ni push.

## Dates à l'oral — 27 octobre 2026

Étape 2 du lot convenu, après validation utilisateur des tâches terminées.
Choix explicites : une date sans année prend sa prochaine occurrence,
aujourd'hui inclus ; « vendredi prochain » désigne le vendredi de la semaine
suivante, avec des semaines du lundi au dimanche.

Le résolveur partagé accepte les mois français, les jours en chiffres ou
en lettres de un à trente et un, premier/1er et les traits d'union ou espaces :
« le trois novembre », « le vingt-et-un décembre 2027 ». Une année explicite
reste en quatre chiffres dans la transcription ; pas de calcul de date par Qwen.
Les anciens formats ISO et JJ/MM/AAAA, jours simples et expressions relatives
sont conservés. Une année explicitement passée reste possible.

Les dates impossibles sont refusées avant écriture. Sans année, le
29 février vise sa prochaine occurrence réelle, même au passage d'un siècle
non bissextile. Les ajouts et consultations utilisent le même résolveur.
Le contrôle de provenance accepte trois/3 et premier/1er comme équivalents,
mais refuse une année ou le qualificatif « prochain » omis par le modèle.
Ce contrôle s'applique désormais aussi aux consultations datées.

Validation réellement exécutée :
- Suite standard finale : **234 tests, 217 réussis, 17 intégrations ignorées**.
- Suite locale complète audio/API/Qwen : **16 intégrations réussies**, avant
  ajout du dernier test de transcription des dates.
- Après ajout de ce test : suite audio réelle **7 réussies, 10 ignorées**
  (Ollama non activé), dont synthèse Siwis et transcription Whisper de
  « trois novembre » et « vendredi prochain », réseau Python bloqué.
- Qwen réel : huit formulations d'ajout/consultation avec dates en chiffres,
  lettres, premier janvier, année explicite et vendredi prochain ; les routes
  existantes, les tâches terminées, négations et clarifications passent aussi.
- Tests du prochain jour dans la semaine suivante depuis lundi, vendredi,
  dimanche et au changement d'année ; jours de 1 à 31 ; dates impossibles ;
  29 février y compris autour de 2100 ; provenance de la date, sans suppression
  de « prochain » ou de l'année ; filtrage des tâches terminées conservé.
- Compilation compileall et git diff --check réussis ; aucun diagnostic
  Pylance dans main.py et notes.py. Pas d'accès aux données personnelles.

Limites : pas d'année en lettres, d'heure, de mois sans jour ni d'expressions
floues comme « bientôt » ou « la semaine prochaine » sans jour précis.
La transcription réelle de l'utilisateur et les formulations non testées
restent à vérifier au microphone ; aucun test synthétique ne garantit toute
la reconnaissance vocale. Essai utilisateur avant l'étape 3 (mode discret).
Pas de dépendance ajoutée ni de modification des données existantes pour
cette étape. Pas de mode discret ni de lancement Windows implémentés ici.
Aucun commit ni push pour cette étape.

### Correction du périmètre des résumés datés

L'utilisateur fournit une consultation correcte du 19/11/2026, mais Qwen
présente cette date comme « aujourd'hui » et invente une absence de retards.
La résolution et les données de l'outil sont correctes ; le défaut porte
sur la présentation naturelle.

Les consultations « Tâches du … » demandent désormais une formulation par
date absolue, sans groupes absents ni bilan des retards. Un garde-fou refuse
les repères aujourd'hui/demain/hier et le mot retard dans ces résumés, même
si la date exacte est présente ou peut être ajoutée en préfixe. Le refus
est signalé puis les résultats exacts sont lus, sans nouvel appel d'outil.
Les consultations du jour avec leur vrai groupe de retards restent inchangées.
Le contrôle est conservateur : ces termes dans un titre peuvent aussi
déclencher la lecture exacte ; la fidélité sémantique complète n'est pas garantie.

Validation : **75 tests d'orchestration réussis**, dont refus de la réponse
rapportée et acceptation d'un résumé correctement daté ; **2 tests de
présentation avec Qwen réel réussis**, couvrant l'exemple Paul, les retards
réellement fournis et la pagination. Aucun commit ni push.

### Publication du lot tâches et dates

Après la correction des résumés datés, l'utilisateur rapporte un résultat
positif et autorise la publication du lot le 27 octobre 2026.
Vérification finale avant publication : **237 tests standard, 219 réussis,
18 intégrations ignorées**. Les intégrations réellement exécutées sont
détaillées dans les sections précédentes.
Branche de publication : feat/task-completion-spoken-dates.
La voix active reste Siwis ; aucune modification de voix n'est incluse.
Les étapes suivantes restent le mode discret puis le lancement pratique Windows.

## Réponses concises aux actions réussies — 27 octobre 2026

Étape 3 : à la demande de l'utilisateur, les actions réussies ont désormais
une réponse courte par défaut. Pas de détection de jeu ni de mode à activer.

La présentation est déterministe dans main.py, sans nouvel appel au LLM :
- « Note enregistrée », sans relire le contenu ;
- ajout de tâche : « Tâche prévue le JJ/MM/AAAA », pour conserver le contrôle
  de la date résolue ; achèvement : « Tâche terminée » ;
- suppression : « Note supprimée » ou « Tâche supprimée », toujours après
  la relecture et la confirmation existantes ;
- lecture : « Commande pause envoyée » ou « Commande morceau suivant envoyée »,
  sans annoncer un effet non vérifié sur le lecteur ;
- réglage de volume par application : cible conservée, liste des sessions
  abrégée, avertissement conservé si des sessions restent muettes.

Le volume général conserve son pourcentage déjà court ; la lecture de volume
(action get) garde tous les niveaux. Ouvertures et leurs confirmations
restent inchangées. Les consultations naturelles, erreurs, refus, ambiguïtés,
résultats inconnus et échecs partiels ne sont pas raccourcis. Les détails
complets restent dans la console, les messages d'outils et les données locales.
Dans un lot mixte, seules les réussites d'action reconnues sont abrégées.

Validation finale : **242 tests standard, 224 réussis, 18 ignorés**.
Tests des réussites brèves, conservation des dates/cibles et avertissements,
erreurs inchangées, résultats inconnus intacts, lots mixtes et résultats
complets dans la console et les messages d'outils. Compilation compileall
et git diff --check réussis ; aucun diagnostic Pylance dans main.py.
Les deux passages complets d'intégration ont montré une instabilité STT
sur audio synthétique, sans changement du code audio : « vendredi prochain »
transcrit « vendre dix prochains » lors du premier passage, puis « note »
transcrit « natte » lors du second. Au second passage, les 17 autres
intégrations réussissent ; le dernier test de note rejoué isolément avec
Whisper et Qwen réels réussit aussi. Aucune tolérance ni règle STT modifiée
pour masquer ces erreurs. Les assertions sont adaptées uniquement pour
la nouvelle réponse brève et une majuscule autorisée dans les consultations.

L'utilisateur confirme au microphone que les réponses courtes fonctionnent
et autorise leur publication le 27 octobre 2026. La qualité de transcription
reste une limite indépendante. Branche de publication :
feat/concise-action-replies. Prochaine étape : lancement pratique sous
Windows (étape 4).

## Refus verbal d'ouverture Steam — 27 octobre 2026

L'utilisateur rapporte « Ouvre Steam » puis « Lance Steam » refusés sans
appel d'outil, avec une affirmation erronée sur un appareil externe.
Les mêmes demandes avec Qwen réel passent en contexte court, y compris
après insertion du refus rapporté : la cause contextuelle exacte n'est
pas reproduite. Le prompt rappelle explicitement open_application pour
ces deux demandes et l'ouverture locale, sans changer l'outil ni contourner
la résolution des raccourcis et la confirmation obligatoire.

Test réel ajouté : Steam/Spotify, contexte vierge et après faux refus,
négation et demande d'explication, dix cas sans exécution des outils.
Suite standard : **243 tests, 224 réussis, 19 ignorés**.
Suite Qwen : **10 intégrations réussies, 9 ignorées** (audio non activé),
incluant les routes tâches, dates et multimédia existantes.
Essai au microphone après redémarrage nécessaire ; aucune garantie de
routage pour tous les historiques. Aucun commit ni push.

## Dégradation après plusieurs échanges — 28 octobre 2026

L'utilisateur rapporte une perte de cohérence et de reconnaissance des outils
après quelques échanges. Le contrôle par nombre de tours ne tenait pas compte
du volume réel des instructions, des schémas et des résultats.

Mesures avec le vrai Qwen3 8B, sans exécuter les outils :

- Le message système contient 6 780 caractères ; les 16 schémas sérialisés
  représentent environ 7 437 caractères. La requête « Ouvre Steam » en contexte
  vierge représente **3 589 tokens de prompt**.
- Ollama utilisait implicitement **4 096 tokens**. Avec 4 puis 12 tours
  synthétiques ajoutés, le prompt effectivement évalué atteignait 3 953
  puis 4 046 tokens au lieu de conserver tout l'historique croissant.
  La troncature est observée ; le refus exact rapporté par l'utilisateur
  n'est pas reproduit dans cette mesure et ne peut pas lui être attribué
  exclusivement.
- Le passage à **8 192 tokens**, approuvé par l'utilisateur, charge environ
  **6,3 Go entièrement sur GPU**, contre 5,6 Go à 4 096 sur cette machine.

Changements :

- [config.py](src/jarvis/config.py) définit le contexte et la réserve des
  instructions/outils. Le modèle et les dépendances restent inchangés.
- [main.py](src/jarvis/main.py) limite aussi la taille avant chaque génération.
  Le comptage UTF-8 est volontairement conservateur, pas un tokenizer exact.
  Les anciens échanges sont retirés en blocs complets et le retrait est
  affiché ; une clarification conserve sa demande initiale et ses réponses.
  Une demande/résultat trop grand déclenche un message explicite. Aucun outil
  n'est rejoué pour récupérer du contexte. Une consultation trop volumineuse
  est lue exactement avec avertissement, sans reformulation.
- [benchmark_models.py](src/jarvis/benchmark_models.py) et la présentation
  isolée des consultations utilisent eux aussi le contexte explicite.
- [test_main.py](tests/test_main.py) couvre les seuils exacts, les accents UTF-8,
  les arguments d'outils, le retrait sans outil orphelin, les clarifications
  protégées et les demandes/résultats surdimensionnés.
- [test_local_models.py](tests/test_local_models.py) ajoute **30 demandes
  successives dans le même orchestrateur** : note, Steam, volume Chrome,
  négation, pause, répétés six fois. Routage et arguments sont contrôlés,
  ainsi que le budget réel et le retrait effectif des anciens échanges.
  Tous les outils sont simulés avec des résultats représentatifs, aucun
  accès aux notes personnelles ni action Windows. La réserve système/outils
  est également contrôlée contre le comptage réel Ollama.

Vérifications exécutées :

- Avant correction, les tests ciblés constatent l'absence de `num_ctx` et
  l'envoi au modèle d'un résultat d'outil trop volumineux.
- `uv run --offline --no-sync python -m unittest discover -s tests -v` :
  **252 tests, 232 réussis, 20 ignorés**.
- Avec `JARVIS_TEST_OLLAMA=1`,
  `uv run --offline --no-sync python -m unittest discover -s tests -p test_local_models.py -v` :
  **20 tests, 11 réussis, 9 ignorés**, en environ 158 secondes.
  La session de 30 demandes passe également isolément ; prompt maximal
  observé **4 019 tokens**, sans troncature nécessaire dans le contexte de 8 192.
- Pylance : pas d'erreur diagnostiquée dans les fichiers Python vérifiés ;
  syntaxe de l'orchestrateur validée. `git diff --check` sans erreur.

Retour utilisateur du 28 octobre : discussion prolongée avec Jarvis et
utilisation de la plupart des outils, sans bug constaté. Le nombre d'échanges
et la liste précise des outils ne sont pas fournis ; cette validation d'usage
ne constitue pas un test exhaustif.

Limites : le routage reste probabiliste ; ces scénarios ne prouvent pas tous les historiques
possibles. L'historique gardé est volontairement court, sans résumé automatique
ni mémoire conversationnelle persistante. Réévaluer la réserve de 4 096 si les
consignes, schémas ou modèle changent. Les notes/tâches SQLite restent intactes.
Les modifications préexistantes sur le rappel d'ouverture Steam et ses tests
sont conservées. Publication de ces changements demandée par l'utilisateur
le 28 octobre. Les optimisations de ressources évoquées (déchargement du
modèle à la fermeture ou après inactivité, cache KV quantifié) ne sont pas
implémentées.

## LLM à la demande et veille continue — 28 octobre 2026

Objectif : laisser Jarvis disponible en continu sans réserver en permanence
la mémoire GPU de Qwen. L'utilisateur retient un délai d'inactivité d'une minute.
Le fonctionnement reste local, sans changement de modèle, de dépendances
ni de version Python. Branche de travail : `feat/idle-llm-unloading`.

- [config.py](src/jarvis/config.py) définit `OLLAMA_KEEP_ALIVE_SECONDS = 60`.
- [main.py](src/jarvis/main.py) applique ce délai aux générations de
  conversation, aux cycles d'outils et aux présentations de consultations.
  [benchmark_models.py](src/jarvis/benchmark_models.py) utilise la même politique.
- Ollama gère lui-même l'expiration pendant l'écoute bloquante ou après la
  fermeture de Jarvis. Pas de thread, de minuterie locale ni de déchargement
  forcé susceptible d'interrompre une autre application.
- Au prochain appel, Ollama recharge le modèle ; l'historique conservé par
  Jarvis est renvoyé normalement. Le démarrage vérifie les métadonnées sans
  demander de préchargement du LLM.
- Whisper, Piper et le mot d'activation restent chargés. Première réponse
  après expiration potentiellement plus lente ; délai réel de rechargement
  variable selon la machine. Les notes et tâches restent intactes.

Vérifications exécutées :

- `uv run --offline --no-sync python -m unittest discover -s tests -p test_main.py -v` :
  **88 tests réussis**, incluant la politique de résidence pour la conversation
  et les consultations isolées.
- `uv run --offline --no-sync python -m unittest discover -s tests -p test_benchmark_models.py -v` :
  **6 tests réussis**, dont le passage du délai au comparatif.
- Avec `JARVIS_TEST_OLLAMA=1`,
  `uv run --offline --no-sync python -m unittest discover -s tests -p test_local_models.py -k unloads_while_listening -v` :
  **1 test réussi**, en environ 79 secondes. Déchargement observé dans
  `/api/ps` après **60,1 secondes**, reprise avec deux demandes « Ouvre Steam »,
  conservation du premier échange et nouvel appel correct après rechargement.
  Microphone, TTS et outils simulés, aucune application réellement lancée.
- Avec `JARVIS_TEST_OLLAMA=1`,
  `uv run --offline --no-sync python -m unittest discover -s tests -p test_local_models.py -k long_session -v` :
  **1 test réussi**, 30 demandes successives avec Qwen réel et outils simulés,
  prompt maximal observé de 4 019 tokens.
- Syntaxe de l'orchestrateur validée par Pylance ; aucun diagnostic d'erreur
  dans le fichier de tests d'intégration vérifié (deux indications préexistantes
  de variables non utilisées). `git diff --check` sans erreur.

Retour matériel du 28 octobre : l'utilisateur observe des pics d'activité
GPU à chaque utilisation et confirme le déchargement côté mémoire après
une minute. Aucun volume de mémoire libérée ni délai de reprise n'est mesuré
dans ce retour ; il ne distingue pas explicitement RAM système et VRAM.
Cette observation confirme le comportement attendu sur sa machine.
Aucun test automatique réexécuté pour cet ajout documentaire.

Limites : délai d'expiration partagé pour un même modèle Ollama ; une autre
application peut prolonger sa résidence. Le test d'expiration suppose l'absence
d'utilisation concurrente de ce modèle. Réactivité de la première réponse
après déchargement encore à apprécier à l'usage. Pas de libération des
modèles vocaux à cette étape. Aucun commit ni push pour cette évolution.

## Déchargement de Whisper après inactivité — 18 novembre 2026

Objectif : libérer la RAM de Whisper `small` quand Jarvis reste en veille.
Piper et openWakeWord restent chargés (écoute continue, gain jugé faible).

- [config.py](src/jarvis/config.py) : `WHISPER_IDLE_SECONDS = 60`.
- [speech_to_text.py](src/jarvis/voice/speech_to_text.py) : verrou, minuterie
  `threading.Timer` daemon réarmée à chaque chargement/transcription,
  `unload()`, `preload()`. La minuterie revérifie l'inactivité sous verrou
  (un timer déjà déclenché ne s'annule pas) ; aucun déchargement pendant
  une transcription.
- [wake_word.py](src/jarvis/voice/wake_word.py) : `stt.preload()` dès la
  détection du mot d'activation, pour masquer le rechargement.

Vérifications (Linux, Python 3.14.10, dépendances installées à la main dans
`.venv` : le `uv sync` complet échoue sur pywin32) :
`PYTHONPATH=src uv run --no-sync python -m unittest discover -s tests -p <fichier>`
→ `test_speech_to_text` **10 tests**, `test_wake_word` **15**,
`test_continuous_capture` **8**, tous réussis (3 nouveaux tests : déchargement
et rechargement, inactivité récente, attente d'une transcription en cours).

Limites : **aucun essai avec le vrai modèle ni sous Windows** ; RAM libérée et
latence de rechargement non mesurées (Python peut ne pas rendre toute la
mémoire à l'OS). Le chargement au réveil s'exécute en parallèle de la capture
et consomme du CPU pendant la demande. Aucun commit ni push.

### Validation et durcissement Windows — 28 novembre 2026

- [main.py](src/jarvis/main.py) : `stt.unload()` appelé dans `finally` de
  `main()` (après `tts.close()` en `try/finally` imbriqué) pour garantir la
  fermeture du mixer puis l'annulation du timer d'inactivité Whisper à l'arrêt.
- [speech_to_text.py](src/jarvis/voice/speech_to_text.py) : `preload()` tente
  un verrou non bloquant (`acquire(blocking=False)`) et réarme le timer sans
  lancer de thread inutile si le modèle est déjà chargé.
- Tests ajoutés/mis à jour : [test_main.py](tests/test_main.py) (annulation du
  timer à la sortie), [test_speech_to_text.py](tests/test_speech_to_text.py)
  (`preload()` avec et sans modèle chargé), [test_continuous_capture.py](tests/test_continuous_capture.py)
  (mock et vérification de `stt.preload()` au déclenchement),
  [test_local_models.py](tests/test_local_models.py) (`test_whisper_unloads_and_reloads_locally_without_network`).
- Documentation alignée : [README.md](README.md) (veille mémoire LLM + Whisper
  60 s, liste des 16 outils), [AGENTS.md](AGENTS.md) et `.agents/` (remplacement
  des mentions `pytest` par `unittest`).

Vérifications réellement exécutées sous Windows (CPython 3.14.5) :
- `uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -q` :
  **260 tests découverts, 238 réussis, 22 intégrations ignorées** en 3,862 s.
- `uv run --offline --no-sync python -m compileall -q src tests` : réussi.
- `JARVIS_TEST_LOCAL_MODELS=1` sur [test_local_models.py](tests/test_local_models.py)
  (14 tests Ollama ignorés) : **6/8 tests réussis**, dont
  `test_whisper_unloads_and_reloads_locally_without_network` (déchargement puis
  rechargement hors réseau et transcription en 2,65 s). Les 2 anomalies
  observées sont hors régression : instabilité STT déjà connue sur audio Piper
  synthétique (`pause=1.5` : « Prends une note » transcrit « Prends une hâte »,
  `pause=0` réussi) et `GetShellWindow()` indisponible (`0`) dans un terminal
  non interactif pour `test_native_media_commands_target_only_a_private_test_window`.

Limites restantes : validation manuelle au microphone après 60 s de veille et
observation de la RAM réellement rendue à Windows à effectuer par l'utilisateur.
Fusionné dans `main` via la PR #19.

## Lancement pratique sous Windows — 28 novembre 2026

Étape 4 du lot convenu, sans nouvelle dépendance Python.

- [launcher.py](src/jarvis/launcher.py) : vérifie `http://127.0.0.1:11434/api/version`
  sans proxy ni redirections ; si Ollama ne répond pas, lance `ollama serve` en
  arrière-plan (`CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW`), attend jusqu'à
  10 s avec échec rapide si le processus s'arrête (y compris pendant le dernier
  intervalle) ou si `ollama` est absent du PATH, puis détache proprement le
  handle Windows sans `ResourceWarning`.
  Expose aussi `--install-shortcut` et `--remove-shortcut` (opt-in) pour gérer
  un raccourci `Jarvis.lnk` dans le Menu Démarrer Windows via `WScript.Shell`
  (`pywin32`), en convertissant `pywintypes.com_error` en `RuntimeError`, sans
  Bureau, démarrage automatique ni registre.
- [launch_jarvis.cmd](launch_jarvis.cmd) : script cliquable à la racine du dépôt
  (`cd /d "%~dp0"`, fins de ligne `CRLF` garanties par [.gitattributes](.gitattributes)),
  exécute `uv run --offline --no-sync python -m jarvis.launcher`,
  garde la fenêtre ouverte avec `pause` uniquement en cas d'erreur et préserve
  le code de sortie.
- Documentation resynchronisée : [README.md](README.md), [AGENTS.md](AGENTS.md),
  [docs/agent-workflow.md](docs/agent-workflow.md) et ce fichier.

Vérifications réellement exécutées sous Windows (CPython 3.14.5) :
- `uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -q` :
  **278 tests découverts, 256 réussis, 22 intégrations ignorées** en 3,708 s
  (dont 18 tests unitaires dans [test_launcher.py](tests/test_launcher.py),
  tous effets de bord simulés : `httpx`, `subprocess.Popen`, `WScript.Shell`,
  `pywintypes.com_error`, `APPDATA` temporaire).
- `uv run --offline --no-sync python -m compileall -q src tests` : réussi.
- `uv run --offline --no-sync python -m jarvis.launcher --help` et
  `cmd.exe /c launch_jarvis.cmd --help` : réussis.
- Validation Windows réelle supervisée (hors mocks, avec `-W error::ResourceWarning`) :
  - `--remove-shortcut` puis `--install-shortcut` : suppression puis recréation
    réelle de `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Jarvis.lnk`,
    vérifié via `WScript.Shell` (`Targetpath` vers `launch_jarvis.cmd`,
    `WorkingDirectory` à la racine du dépôt, `Description` conforme).
  - `ensure_ollama()` avec Ollama déjà actif + `_check_local_model("qwen3:8b")` : réussi.
  - `ensure_ollama()` à froid après arrêt réel du processus `ollama.exe` :
    détection `before: False`, démarrage automatique de `ollama serve`, attente
    jusqu'à `Ollama est prêt.` (`after_ensure: True`), aucun `ResourceWarning`
    après `gc.collect()` et maintien d'`ollama serve` actif après sortie de Python
    (`after_python_exit: True`).

Retour utilisateur du 28 novembre 2026 : après passage en `CRLF`, l'utilisateur
confirme que le lancement fonctionne (« Parfait tout fonctionne ») et indique
que les tests au microphone et sur haut-parleurs ont également été effectués.
Le détail individuel des scénarios vocaux et les conditions d'essai ne sont pas
précisés.

Limites restantes : `ollama serve` lancé automatiquement reste actif après
fermeture de Jarvis (partageable par d'autres outils locaux).
Fusionné dans `main` via la PR #20 (`feat-ldav-add-jarvis-executable-file`,
commit `42a3374`).

## Signal sonore discret au réveil — 29 novembre 2026

Lot A sur la branche `feat/wake-word-chime`, sans nouvelle dépendance ni fichier
audio binaire ajouté au dépôt.

- [config.py](src/jarvis/config.py) : ajoute `WAKE_SOUND_ENABLED = True` et
  `WAKE_SOUND_VOLUME = 0.28`.
- [text_to_speech.py](src/jarvis/voice/text_to_speech.py) : synthétise en
  mémoire un court carillon doux à deux notes (~110 ms, 22 050 Hz mono PCM 16 bits,
  fondu cosinus anti-clic), mis en cache dans un `pygame.mixer.Sound` et joué
  de façon non bloquante par `play_wake_sound()` uniquement si le mixer est déjà
  initialisé et le signal activé. Tout échec de volume ou de lecture est
  journalisé, invalide le cache et reste **non fatal**. `close()` réinitialise
  le cache avant `pygame.mixer.quit()`.
- [wake_word.py](src/jarvis/voice/wake_word.py) : appelle `tts.play_wake_sound()`
  dès la détection du wake word dans `record_command()` (uniquement sur réveil,
  pas sur écoute de suivi, confirmation ou diagnostic audio).
- [test_text_to_speech.py](tests/test_text_to_speech.py) et
  [test_continuous_capture.py](tests/test_continuous_capture.py) : 7 nouveaux
  tests unitaires avec mocks couvrant la forme d'onde anti-clic, le cache et le
  volume, la désactivation / mixer non initialisé, les volumes invalides, les
  erreurs non fatales avec réinitialisation du cache, le nettoyage dans `close()`,
  l'appel au réveil et la poursuite de capture si le bip échoue.

Vérifications réellement exécutées sous Windows (CPython 3.14.5) :
- `uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -q` :
  **285 tests découverts, 263 réussis, 22 intégrations ignorées** en 5,683 s
  (tous effets matériels simulés, aucun `ResourceWarning`).
- `uv run --offline --no-sync python -m compileall -q src tests` : réussi.
- Vérification sur sortie audio virtuelle `pygame-ce` (`SDL_AUDIODRIVER=dummy`,
  `-W error::ResourceWarning`, sans haut-parleurs) : chargement et lecture de
  `play_wake_sound()` réussis (`0,11 s`), réinitialisation du cache après `close()`.

Retour utilisateur du 29 novembre 2026 : l'utilisateur confirme que le signal
sonore discret au réveil fonctionne (« Parfait ça fonctionne nickel »). Le
nombre d'essais et les conditions précises ne sont pas détaillés. Aucun test
automatique réexécuté pour cet ajout documentaire.

Limites restantes : usage validé au casque ; le comportement sur haut-parleurs
forts reste à apprécier si utilisé sans casque. Fusionné dans `main` via la PR #21.

## Mode discret dans la barre système Windows — 29 novembre 2026

Lot B sur la branche `feat/windows-system-tray`, implémenté en Win32 pur via
`pywin32` et `ctypes` (zéro nouvelle dépendance Python).

- [runtime.py](src/jarvis/runtime.py) : ajoute `TrayState` (5 états :
  `STARTING`, `IDLE`, `LISTENING`, `BUSY`, `PAUSED`), `STATE_LABELS`,
  `RuntimeController` (événements `stop_event` et `pause_event`, suivi d'état,
  fermeture propre du client Ollama enregistré lors d'un arrêt) et
  `MemoryLogBuffer` (tampon circulaire de 400 lignes uniquement en mémoire,
  zéro fichier log écrit sur disque).
- [tray.py](src/jarvis/tray.py) : ajoute `SingleInstanceLock` (mutex Windows
  nommé `Local\JarvisAssistantSingleInstance`), synthèse GDI en mémoire de
  pastilles anti-aliasées 32×32 (`CreateDIBSection` + `CreateIconIndirect`,
  libérées via `DestroyIcon`), icône barre système `Shell_NotifyIcon` avec
  gestion de `TaskbarCreated`, menu clic droit à 3 actions (*Mettre en pause /
  Reprendre l'écoute*, *Afficher / Masquer le journal*, *Quitter*), double-clic
  pour afficher/masquer le journal Win32 en lecture seule (croix `X` = masquer
  sans quitter Jarvis) et boîte d'alerte Windows native sur erreur fatale.
- [wake_word.py](src/jarvis/voice/wake_word.py),
  [speech_to_text.py](src/jarvis/voice/speech_to_text.py),
  [text_to_speech.py](src/jarvis/voice/text_to_speech.py) et
  [main.py](src/jarvis/main.py) : prise en charge optionnelle de `stop_event`,
  `pause_event` (fermeture effective de `sd.InputStream` en pause sans couper
  une commande déjà détectée) et `controller` (sans casser les signatures
  existantes) ; annonce de démarrage simplifiée en « Jarvis est prêt. ».
- [launcher.py](src/jarvis/launcher.py) et [launch_jarvis.cmd](launch_jarvis.cmd) :
  drapeaux `--tray` et `--console` ; sans argument, `launch_jarvis.cmd` (en
  `CRLF`) lance `.venv\Scripts\pythonw.exe -m jarvis.launcher --tray` de façon
  détachée (compatible avec le raccourci Menu Démarrer existant sans
  réinstallation) ; `ensure_ollama()` accepte aussi `stop_event`.
- [test_tray.py](tests/test_tray.py) et [test_launcher.py](tests/test_launcher.py) :
  22 nouveaux tests unitaires avec mocks couvrant `RuntimeController`,
  `MemoryLogBuffer`, interruptions audio (`wake_word`, `stt`, `tts`),
  intégration `main(controller=...)`, `SingleInstanceLock`, `TrayApp` (menu,
  double-clic, `WM_CLOSE`, `TaskbarCreated`, `WM_APP_WORKER_DONE`),
  `run_tray()` et drapeaux `--tray`/`--console`.

Vérifications réellement exécutées sous Windows (CPython 3.14.5) :
- `uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -q` :
  **307 tests découverts, 285 réussis, 22 intégrations ignorées** (tous effets
  matériels et Win32 simulés, aucun `ResourceWarning`).
- `uv run --offline --no-sync python -m compileall -q src tests` : réussi.
- `cmd.exe /c launch_jarvis.cmd --help` et vérification `CRLF` (36 `CRLF`, 0 `LF`
  isolé) : réussis.
- Contrôle local `pywin32` hors UI visible (`Shell_NotifyIcon` simulé,
  `-W error::ResourceWarning`) : création/destruction réelle des 5 `HICON` GDI
  32×32, cycle complet `RegisterClass` / `CreateWindow` / `EDIT` / police
  Consolas / `GetClientRect` / `DestroyWindow` / `UnregisterClass` réussi.

Retour utilisateur du 29 novembre 2026 : l'utilisateur confirme que le mode
barre système fonctionne (« Tout fonctionne parfaitement ») et signale avoir
changé de microphone, ce qui semble modifier la perception de Jarvis (à évaluer
plus tard via `jarvis.diagnose_audio` si nécessaire). Le détail individuel des
scénarios testés n'est pas précisé. Aucun test automatique réexécuté pour cet
ajout documentaire.

Limites restantes : réévaluer si besoin le gain wake word (2,5) avec le nouveau
microphone via `jarvis.diagnose_audio` ; `ollama serve` reste actif après
fermeture. Fusionné dans `main` via la PR #22.

## Réglage du gain wake word pour le nouveau micro — 29 novembre 2026

Relevés `jarvis.diagnose_audio --duration 30` transmis par l'utilisateur sur
son nouveau microphone **Sonos Ace (USB)** :
- Avec `--gain 2.5` : silence à `-96,7 dBFS`, parole brute déjà entre `-12,3`
  et `-21,3 dBFS` (crêtes `-0,3` à `-1,5 dBFS`), entraînant **1,1 % à 12,8 %
  de saturation** après gain (4 réveils jusqu'à `0,994`, aucun faux réveil).
- Avec `--gain 1` : **0,00 % de saturation** partout, 6 tentatives réussies
  sur 6 (scores `0,78` à `0,98`), aucun faux réveil observé (un double réveil
  à 15,5 s / 16,2 s spécifique à l'écoute continue du diagnostic, sans impact
  sur `record_command()`).

Changement appliqué :
- [config.py](src/jarvis/config.py) et [wake_word.py](src/jarvis/voice/wake_word.py) :
  passage du gain wake word par défaut à **`1.0`** (`DEFAULT_WAKE_WORD_GAIN`),
  surchargeable entre `1` et `8` par la variable d'environnement
  `JARVIS_WAKE_WORD_GAIN` (virgule ou point acceptés, validation explicite).
- [test_wake_word.py](tests/test_wake_word.py) et
  [test_continuous_capture.py](tests/test_continuous_capture.py) : test de
  `parse_wake_word_gain` (défaut, surcharges valides et rejet hors plage) et
  isolation explicite d'un gain `2.5` dans le test de capture continue.
- [README.md](README.md) aligné sur le défaut `1.0` et `JARVIS_WAKE_WORD_GAIN`.

Vérifications exécutées : suite complète `unittest` avec `-W error::ResourceWarning`
(**308 tests découverts, 286 réussis, 22 intégrations ignorées**), `compileall`
et `git diff --check`. Essai en usage réel avec Jarvis complet sur le Sonos Ace
à apprécier par l'utilisateur.

## Résilience audio en mode barre système et correctifs mineurs — 29 novembre 2026

Correctif ciblé sans nouvelle dépendance, orienté fiabilité en veille prolongée
(casque USB/Bluetooth susceptible de se déconnecter ou de changer de périphérique) :

- [main.py](src/jarvis/main.py) : interception de `sd.PortAudioError` dans `_run()`
  en mode barre système (`controller` actif) ; une première erreur tente une
  réinitialisation de l'énumération PortAudio (`_refresh_audio_devices()` via
  `sd._terminate()` puis `sd._initialize()`) pour absorber un basculement de micro ;
  si le micro reste indisponible, Jarvis journalise l'erreur et passe automatiquement
  en état `PAUSED` (sans appel TTS ni arrêt fatal), puis rafraîchit PortAudio lors
  de la reprise depuis le menu. En mode console (`controller is None`), le
  comportement existant (code de sortie `1`) est préservé. `_prepare()` valide
  aussi `get_wake_word_gain()` avant tout accès fichier, audio ou réseau.
- [config.py](src/jarvis/config.py) et [tray.py](src/jarvis/tray.py) : évaluation
  paresseuse de `WAKE_WORD_GAIN` via `get_wake_word_gain()` / `__getattr__` (pour
  ne pas faire échouer `jarvis.launcher` à l'import) et déplacement des imports
  `launcher`/`main` dans le bloc protégé de `run_worker()` avec capture de
  `ValueError`, afin qu'une variable `JARVIS_WAKE_WORD_GAIN` invalide en mode
  `pythonw.exe` affiche bien la boîte d'erreur Windows.
- [diagnose_audio.py](src/jarvis/diagnose_audio.py) : le compteur `parole STT`
  évalue désormais le VAD sur l'audio brut (gain `1.0`) même lorsque `--gain > 1`,
  en cohérence avec la chaîne de production et [README.md](README.md).
- Tests unitaires ajoutés avec mocks (aucun matériel ni fenêtre Win32 réelle) dans
  [test_tray.py](tests/test_tray.py), [test_main.py](tests/test_main.py),
  [test_diagnose_audio.py](tests/test_diagnose_audio.py) et
  [test_wake_word.py](tests/test_wake_word.py).

Vérifications réellement exécutées sous Windows (CPython 3.14.5) :
- `uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -v` :
  **313 tests découverts, 291 réussis, 22 intégrations ignorées** en 6,065 s
  (tous effets matériels/Win32 simulés, aucun `ResourceWarning`).
- `uv run --offline --no-sync python -m compileall -q src tests` : réussi.
- `git diff --check` : réussi.

Limites restantes : validation matérielle réelle (débrancher/rebrancher le casque
USB en mode barre système puis reprendre l'écoute) à effectuer par l'utilisateur ;
la réinitialisation de la sortie audio (`pygame.mixer`) a été ajoutée dans le
lot suivant. Fusionné dans `main` via la PR #23 (`0ff3f48`).

## Résilience de la sortie audio (`pygame.mixer`) — 29 novembre 2026

Complément ciblé sur la branche `fix/audio-output-resilience`, sans nouvelle
dépendance :

- [text_to_speech.py](src/jarvis/voice/text_to_speech.py) : ajoute
  `reinitialize()` qui appelle `close()` (invalidant le cache `_wake_sound` et
  fermant `pygame.mixer` si actif, en tolérant une erreur `pygame.error` à la
  fermeture) puis réouvre `pygame.mixer.init()` sur le périphérique de sortie
  actif sans recharger Piper. Dans `speak()`, un échec `pygame.error` à la
  lecture tente **une seule** réinitialisation puis rejoue le WAV déjà synthétisé
  en mémoire (sauf si `stop_event` est déclenché) ; un échec persistant reste
  fatal via `TextToSpeechError` (aucune interaction silencieuse).
- [main.py](src/jarvis/main.py) : `_refresh_audio_devices()` rafraîchit
  désormais aussi la sortie audio via `tts.reinitialize()`, de façon indépendante
  de PortAudio et non fatale si la sortie n'est pas encore disponible lors d'une
  reprise depuis la barre système.
- [test_text_to_speech.py](tests/test_text_to_speech.py) et
  [test_tray.py](tests/test_tray.py) : 5 nouveaux tests unitaires TTS + mise à
  jour du test `_refresh_audio_devices()` (tous effets audio simulés par mocks).
- Documentation resynchronisée : [README.md](README.md), [AGENTS.md](AGENTS.md),
  [docs/agent-workflow.md](docs/agent-workflow.md) et ce fichier.

Vérifications réellement exécutées sous Windows (CPython 3.14.5) :
- `uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -v` :
  **318 tests découverts, 296 réussis, 22 intégrations ignorées** en 4,846 s
  (tous effets matériels/Win32 simulés, aucun `ResourceWarning`).
- `uv run --offline --no-sync python -m compileall -q src tests` : réussi.
- Vérification sur sortie audio virtuelle `pygame-ce` (`SDL_AUDIODRIVER=dummy`,
  `-W error::ResourceWarning`, sans haut-parleurs) : `play_wake_sound()` →
  `reinitialize()` (invalidation de `_wake_sound`) → `play_wake_sound()` →
  `close()` réussi.
- `git diff --check` : réussi.

Retour utilisateur du 29 novembre 2026 : l'utilisateur confirme après essais
manuels que le fonctionnement est bon (« les tests ont été faits, ça fonctionne
très bien »). Le détail individuel des scénarios et le nombre d'essais ne sont
pas précisés ; aucun test automatique n'a été réexécuté pour cet ajout
documentaire. Fusionné dans `main` via la PR #24 (`06dce16`).

## Minuteurs locaux vocaux et correctifs ciblés — 29 novembre 2026

Implémentation sans nouvelle dépendance, 100 % en mémoire, accompagnée de deux
resynchronisations code/documentation :

- [timers.py](src/jarvis/tools/timers.py) : ajoute `TimerManager` (thread-safe,
  horloge `time.monotonic()`, `threading.Timer`, événement `due_event` sans I/O
  dans les threads timer) et l'outil compact `manage_timer(action, duration_seconds=None, label="")`
  couvrant `start` (1 s à 24 h, 10 minuteurs max, libellé ≤ 80 car.), `status`,
  `cancel` (résolution exacte/partielle/numérique, ambiguïté avec question de
  suivi « Lequel voulez-vous annuler ? ») et `cancel_all`.
- [config.py](src/jarvis/config.py) et [text_to_speech.py](src/jarvis/voice/text_to_speech.py) :
  ajoute `TIMER_SOUND_VOLUME = 0.40` et `play_timer_sound(stop_event=None)`,
  carillon distinct à trois notes généré en mémoire (~480 ms, fondu anti-clic,
  non fatal, cache invalidé dans `close()` / `reinitialize()`).
- [wake_word.py](src/jarvis/voice/wake_word.py), [runtime.py](src/jarvis/runtime.py)
  et [main.py](src/jarvis/main.py) : paramètre optionnel `alert_event` dans
  `record_command()` (fermeture propre du flux micro en veille sans couper une
  commande déjà détectée), `wake_event` dans `RuntimeController.wait_while_paused()`
  (annonce d'un minuteur expiré même en pause micro sans rouvrir le micro),
  enregistrement de `manage_timer` (17e outil), validation stricte, déduplication
  par demande, annonce sonore + vocale à l'échéance et `timers.clear_all()` dans
  le `finally` de `main()`.
- [launcher.py](src/jarvis/launcher.py) : import de `jarvis.main` déplacé dans
  le bloc `try` avec capture de `ValueError` en mode `--console` (message propre
  et code de sortie `1` si `JARVIS_WAKE_WORD_GAIN` est invalide, comme en mode
  barre système).
- Documentation resynchronisée : [AGENTS.md](AGENTS.md) et
  [docs/agent-workflow.md](docs/agent-workflow.md) (ajout de la PR #24 et de ce
  lot), [README.md](README.md) (section Minuteurs locaux, 17 outils) et ce
  fichier.
- Tests unitaires ajoutés/mis à jour (tous effets matériels/horloges/timers
  simulés) dans [test_timers.py](tests/test_timers.py),
  [test_main.py](tests/test_main.py),
  [test_continuous_capture.py](tests/test_continuous_capture.py),
  [test_text_to_speech.py](tests/test_text_to_speech.py),
  [test_tray.py](tests/test_tray.py) et [test_launcher.py](tests/test_launcher.py).

Vérifications réellement exécutées sous Windows (CPython 3.14.5) :
- `uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -p test_timers.py -v` :
  **6 tests réussis** en 0,001 s.
- `uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -q` :
  **334 tests découverts, 312 réussis, 22 intégrations ignorées** en 5,444 s
  (aucun `ResourceWarning`).
- `uv run --offline --no-sync python -m compileall -q src tests` : réussi.
- Vérification sur sortie audio virtuelle `pygame-ce` (`SDL_AUDIODRIVER=dummy`,
  `-W error::ResourceWarning`, sans haut-parleurs) : `play_timer_sound()` puis
  `close()` (invalidation de `_timer_sound`) réussis.

Retour utilisateur du 29 novembre 2026 : l'utilisateur confirme après essai
que le minuteur fonctionne (« ça fonctionne plutôt bien »). Le détail
individuel des scénarios et le nombre d'essais ne sont pas précisés ; aucun
test automatique n'a été réexécuté pour cet ajout documentaire.

Limites restantes : mesure exacte du prompt système + 17 outils avec Qwen3 réel
(`JARVIS_TEST_OLLAMA=1`) effectuée dans le lot d'optimisation tokens/mémoire
ci-dessous. Les minuteurs restent en mémoire et sont perdus à la fermeture de
Jarvis.

## Optimisation des tokens prompt/outils et mémoire conversationnelle — 29 novembre 2026

Objectif : réduire la surcharge de tokens fixes à 17 outils (qui atteignait
**3 853 tokens** sur `qwen3:8b`, à 243 tokens du plafond 4 096) et mieux
calibrer l'historique conversationnel sans casser aucun nom d'outil ni
dégrader la précision de routage.

Mesures réelles sur `qwen3:8b` local (`num_ctx=8192`, `think=False`,
`temperature=0`, `seed=42`) sur la requête vierge « Ouvre Steam » :

| Élément | Avant | Après | Gain |
|---|---:|---:|---:|
| `SYSTEM_PROMPT` | 7 219 car. (1 867 tokens) | 3 865 car. (1 034 tokens) | -833 tokens (-44,6 %) |
| 17 schémas d'outils | 8 097 car. (1 967 tokens) | 5 875 car. (1 387 tokens) | -580 tokens (-29,5 %) |
| Total prompt vierge (+19 base) | **3 853 tokens** | **2 440 tokens** | **-1 413 tokens (-36,7 %)** |
| Max en session longue (30 demandes) | 4 019 tokens (à 16 outils) | **2 943 tokens** (à 17 outils) | -1 076 tokens (-26,8 %) |
| Benchmark `benchmark_models` (18 cas) | 18/18, médiane 0,38 s | **18/18, médiane 0,26 s** | -31,6 % latence médiane |

Changements appliqués (aucune dépendance ajoutée, les 17 noms d'outils conservés) :
- [main.py](src/jarvis/main.py) : `SYSTEM_PROMPT` dédupliqué et structuré ;
  docstrings de `open_application`, `delete_note` et `delete_task` compactées ;
  `_history_size()` calibré à `(utf8_bytes + 1) // 2 + 24` (~2× plus prudent
  que le ratio réel ~3,9 octets/token de Qwen3, au lieu de 1 octet = 1 token + 64).
- [notes.py](src/jarvis/tools/notes.py), [media.py](src/jarvis/tools/media.py),
  [timers.py](src/jarvis/tools/timers.py) : docstrings des outils dédupliquées
  et allégées sans modifier leurs signatures ni validations.
- [config.py](src/jarvis/config.py) : `SYSTEM_TOOLS_TOKEN_BUDGET` ramené de
  `4096` à **`2816`** (~376 tokens de marge pour les évolutions) et
  `MAX_HISTORY_TURNS` fixé à **`8`** (évite qu'une accumulation de 10–14 traces
  d'actions identiques pousse Qwen3 8B à répéter une réponse textuelle sans
  rappeler l'outil, tout en conservant davantage d'échanges utiles qu'auparavant).
- [test_main.py](tests/test_main.py) : seuils de taille des tests d'historique
  adaptés au nouveau budget.
- [test_local_models.py](tests/test_local_models.py) : ajout de
  `test_real_model_routes_timer_requests_without_unrequested_actions` pour
  couvrir aussi le 17e outil (`manage_timer`) sur `qwen3:8b` réel.
- Documentation alignée dans [README.md](README.md) et ce fichier.

Vérifications réellement exécutées sous Windows (CPython 3.14.5) :
- `uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -q` :
  **335 tests découverts, 312 réussis, 23 intégrations ignorées** (aucun
  `ResourceWarning`).
- `uv run --offline --no-sync python -m jarvis.benchmark_models --models qwen3:8b --repeats 1` :
  **18/18 routage, 18/18 arguments**, médiane **0,26 s**, max 1,17 s.
- `JARVIS_TEST_OLLAMA=1` sur les 12 tests de routage, présentation, minuteurs
  et session longue de `LocalNotesOllamaTests` dans
  [test_local_models.py](tests/test_local_models.py) : **12/12 réussis** en
  62,996 s (outils simulés, aucune action Windows réelle ; session de 30 demandes
  à 2 943 tokens max).
- `uv run --offline --no-sync python -m compileall -q src tests` et
  `git diff --check` : réussis.

Limites restantes : le test d'expiration 60 s (`test_real_model_unloads_while_listening_then_reloads_with_history`)
et les essais au microphone physique n'ont pas été relancés dans ce lot ; les
validations vocales réelles (qualité de compréhension en usage continu et wake
word) restent à faire dans le lot suivant.

## Regroupement d'outils (`manage_notes`, `manage_tasks`) et fast-path 0 token — 29 novembre 2026

Branche `perf/grouped-tools-fastpath` (après fusion de la PR #26), sans nouvelle
dépendance Python :

- [notes.py](src/jarvis/tools/notes.py) et [main.py](src/jarvis/main.py) :
  regroupement des 11 outils notes/tâches en **2 façades** (`manage_notes` et
  `manage_tasks`, ramenant le total de **17 à 8 outils** exposés au modèle),
  tout en conservant intactes les fonctions métier unitaires dans `notes.py`
  (réutilisables pour la future GUI et les tests). Toutes les protections
  existantes sont préservées : confirmation vocale obligatoire avant suppression
  (jamais contrôlable par le modèle), refus des actions/suppressions groupées,
  provenance exacte du contenu/date/sélecteur, déduplication par demande et
  écoute de suivi automatique si la date manque lors d'un ajout de tâche.
- [fast_path.py](src/jarvis/fast_path.py) et [main.py](src/jarvis/main.py) :
  ajout d'un **fast-path déterministe avant Ollama (0 token)** exécutant
  directement l'outil local sur correspondance stricte de la phrase complète
  normalisée (heure, lecture multimédia, volume général Windows sans application
  nommée, minuteurs simples sans libellé). Négations, explications, applications
  ciblées, valeurs hors bornes et réponses de suivi (`awaiting_reply`) restent
  systématiquement déléguées à Qwen3.
- [config.py](src/jarvis/config.py) : `SYSTEM_TOOLS_TOKEN_BUDGET` ramené de
  `2816` à **`2560`** (~322 tokens de marge au-dessus des 2 238 tokens mesurés).
- [benchmark_models.py](src/jarvis/benchmark_models.py),
  [test_fast_path.py](tests/test_fast_path.py),
  [test_notes.py](tests/test_notes.py),
  [test_main.py](tests/test_main.py),
  [test_media.py](tests/test_media.py),
  [test_benchmark_models.py](tests/test_benchmark_models.py) et
  [test_local_models.py](tests/test_local_models.py) : suite adaptée aux 8
  outils et couvrant le fast-path (correspondances exactes, garde-fous négations
  / applications / hors bornes, exécution sans appel Ollama et non-interception
  en suivi).

Mesures réelles cumulées sur `qwen3:8b` (`num_ctx=8192`, `think=False`,
`temperature=0`, `seed=42`) :

| Étape | Outils | Tokens schémas | Total prompt vierge | Max session 30 demandes | Benchmark 18 cas |
|---|---:|---:|---:|---:|---|
| Baseline initiale (avant PR #26) | 17 | 1 967 | 3 853 | 4 019 (16 outils) | 18/18, médiane 0,38 s |
| Après PR #26 (compaction) | 17 | 1 387 | 2 440 | 2 943 | 18/18, médiane 0,26 s |
| **Après regroupement + fast-path** | **8** | **1 070** (-45,6 %) | **2 238** (-41,9 %) | **2 749** (-31,6 %) | **18/18, médiane 0,26 s** (+ 0 token sur fast-path) |

Vérifications réellement exécutées sous Windows (CPython 3.14.5) :
- `uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -q` :
  **342 tests découverts, 319 réussis, 23 intégrations ignorées** (aucun
  `ResourceWarning`).
- `uv run --offline --no-sync python -m jarvis.benchmark_models --models qwen3:8b --repeats 1` :
  **18/18 routage, 18/18 arguments**, médiane **0,26 s**, max 1,09 s.
- `JARVIS_TEST_OLLAMA=1` sur les 12 tests de `LocalNotesOllamaTests` dans
  [test_local_models.py](tests/test_local_models.py) : **12/12 réussis**
  (outils simulés, aucune action Windows réelle ; fast-path neutralisé dans les
  tests de routage LLM pour continuer à vérifier `qwen3:8b` lui-même ; session
  longue de 30 demandes à 2 749 tokens max).
- `uv run --offline --no-sync python -m compileall -q src tests` et
  `git diff --check` : réussis.

Limites restantes : essais vocaux au microphone physique (boucle vocale, wake
word, transcription Whisper et réactivité fast-path à froid après 60 s de veille)
et test d'expiration 60 s d'Ollama non relancés dans ce lot.

## Essais matériels rapportés par l'utilisateur

Le 27 octobre 2026, après la migration vers Piper, l'utilisateur confirme :

- Les réponses vocales fonctionnent et Jarvis lui rend la parole après réponse.
- Plusieurs échanges successifs ont été effectués, sans faux réveil observé.
- L'arrêt avec `Ctrl+C` fonctionne.

Le nombre exact d'échanges, la durée de l'essai et les conditions sonores
n'ont pas été précisés. Ce retour valide ces scénarios sur son matériel,
pas l'absence générale de faux réveils ni un test d'endurance.

L'essai avec Internet coupé est volontairement reporté. L'objectif prioritaire
de l'utilisateur était de supprimer le recours aux services externes pendant
les échanges ; Edge TTS est remplacé par Piper et Ollama utilise le modèle local.
Aucun test automatique n'a été réexécuté pour cette mise à jour documentaire.

## Limites restantes et prochaines étapes

1. **Validation complémentaire, sans urgence pour le test hors ligne** :
   lorsque l'utilisateur le souhaite, couper Internet et reproduire les
   échanges. Compléter les essais dans le bruit, l'heure, l'ouverture d'une
   application demandée et la sortie par commande vocale. Les échanges
   successifs et `Ctrl+C` sont déjà confirmés ci-dessus.
2. **Choix de la voix** : Siwis est une voix initiale ; valider son rendu
   subjectif et la prononciation des noms propres avant choix définitif.
   Vérifier les licences et attributions avant redistribution.
3. **Capture enchaînée** : flux unique testé sur audio synthétique et
   fonctionnement confirmé par l'utilisateur. Compléter les essais de pauses courtes, premières
   syllabes et le réveil seul. Une pause trop longue exige une nouvelle
   activation ; le filtre de parole peut encore rejeter une voix faible.
   Le contexte du modèle wake word n'est pas alimenté pendant la réponse.
4. **Défaillances physiques et délais** : tester périphérique absent ou
   déconnecté, sortie indisponible, Ollama réellement arrêté et modèle absent.
   Les limites STT comptent l'audio reçu, pas une échéance murale indépendante
   d'une lecture bloquée. Le timeout HTTP n'est pas un timeout global.
5. **Actions Windows** : la résolution refuse désormais les ambiguïtés et
   le code impose une confirmation vocale. Tester cette nouvelle interaction
   au microphone. Aucune action destructive Windows n'est exposée ; la
   suppression est limitée aux notes/tâches et exige confirmation.
   Le filtrage des répétitions porte sur le nom normalisé au sein
   d'une demande, pas sur les alias différents d'une même application.
   Une nouvelle demande exige une nouvelle confirmation et peut relancer
   une application : il n'existe pas d'idempotence persistante.
6. **Modèles corrompus** : la préparation réutilise les fichiers non vides ;
   pour réparer un fichier corrompu, le déplacer puis relancer la préparation.
7. **Notes locales** : fonctionnement après relancement et recherche vocale
   confirmés par l'utilisateur. Tester au microphone le nouveau programme
   du jour et les suppressions confirmées/refusées de notes et tâches.
   Le contenu dépend de Whisper et l'intention du modèle ; privilégier
   « Prends une note… ». Sauvegarder la base hors de Jarvis si nécessaire ;
   elle n'est ni chiffrée ni sauvegardée automatiquement.
8. **Fast-path, minuteurs, barre système et volume par application** : essais au
   microphone physique encore à consigner pour le fast-path à froid après
   60 s de veille (réactivité et absence d'interception pendant une réponse
   de suivi), la sonnerie et l'annonce d'un minuteur pendant la veille et la
   pause micro du mode barre système, et les réglages de volume par
   application. Le test d'expiration 60 s d'Ollama n'a pas été relancé depuis
   le regroupement des outils.
9. **Améliorations ultérieures** : consigner les essais matériels et mesurer
   la latence complète avant d'ajuster les seuils ou d'étendre les outils.
10. **Feuille de route séquencée (réactivité, empreinte ressources et observabilité)** :
   cible globale sur les commandes courantes : latence perçue `< 1 s`, VRAM `<= 3–4 Go`
   (0 Go pour l'audio) et séquençage incrémental (mesurer avant de migrer) :
   - **Phase 0 — Validation Windows du Lot 2 (implémenté le 4 décembre 2026 sur `perf/fast-path-lot2`, suite automatique et premiers essais micro validés sous Windows le 5 décembre 2026)** ([fast_path.py](src/jarvis/fast_path.py), [main.py](src/jarvis/main.py), [speech_to_text.py](src/jarvis/voice/speech_to_text.py), [test_fast_path.py](tests/test_fast_path.py), [test_main.py](tests/test_main.py), [test_speech_to_text.py](tests/test_speech_to_text.py)) :
     prise en charge 0 token des minuteurs avec nombres en lettres, libellés et annulation ciblée,
     du volume par application (`control_app_volume`), des notes rapides explicites
     (`manage_notes` `add` avec préservation de la casse/ponctuation) et de l'ouverture
     d'application (`open_application` avec confirmation vocale obligatoire et suivi
     d'ambiguïté dans `main.py`).
     *Ajustements suite à la validation Windows et aux essais micro :*
     - Neutralisation de `fast_path.match_fast_path` dans les `setUp` de `MainWakeWordTests`,
       `NotesOrchestrationTests` et `MainTimerTests` de [test_main.py](tests/test_main.py)
       (comme dans `test_local_models.py` et `test_media.py`), 12 tests d'orchestration LLM
       ayant échoué initialement parce que leurs phrases d'entrée étaient interceptées par le Lot 2.
     - Guidage `initial_prompt="Salut Jarvis."` dans [speech_to_text.py](src/jarvis/voice/speech_to_text.py)
       et extension de `_strip_wake_word` dans [main.py](src/jarvis/main.py) (répétitions consécutives
       du mot d'activation et variantes phonétiques Whisper comme `j'ai revis` / `gervis` / `gervais`).
     - Extension de [fast_path.py](src/jarvis/fast_path.py) pour la virgule après `"prends une note,"`,
       `"ouvres"` et l'homophone `"vin"` (`20`) sur les variations de volume par application.
     *Vérifications exécutées sous Windows (CPython 3.14.5, le 5 décembre 2026) :*
     - `uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -q` :
       **348 tests découverts, 325 réussis, 23 intégrations ignorées** en 4,376 s (aucun `ResourceWarning`).
     - `uv run --offline --no-sync python -m compileall -q src tests` et `git diff --check` : réussis.
     - *Essai réel au microphone rapporté par l'utilisateur le 5 décembre 2026 (`--console`) :*
       fast-path `open_application` confirmé (*oui* et *non* sans wake word), `manage_timer` (création
       avec libellé, annulation ciblée, expiration en veille) et garde-fous délégués à Qwen3 ;
       les variantes d'homophones/répétitions observées dans ce log ont été corrigées ensuite
       (re-vérification unitaire OK, nouvel essai micro optionnel avant ou après fusion).
     *Reste à faire éventuellement :* essai au micro du son de minuteur en pause barre système
     et passage à la **Phase 1** (instrumentation légère des latences).
   - **Phase 1 — Instrumentation légère des latences en mémoire (implémenté le 5 décembre 2026)** ([metrics.py](src/jarvis/metrics.py), [config.py](src/jarvis/config.py), [wake_word.py](src/jarvis/voice/wake_word.py), [main.py](src/jarvis/main.py), [test_metrics.py](tests/test_metrics.py), [test_wake_word.py](tests/test_wake_word.py), [test_main.py](tests/test_main.py)) :
     collecte en mémoire et en $O(1)$ (`collections.deque(maxlen=200)` dans `MetricsStore`) sans écriture disque ni conservation de transcriptions, des métriques par tour (`route`, `awaiting_reply`, `capture_ms` post-réveil via `consume_last_capture_ms()`, `stt_ms`, `llm_ms`, `tool_ms`, `tts_ms`, `total_ms`, `prompt_eval_count`, `eval_count`, `trim_count`, `tool_rounds`) et journalisation en ligne `[Perf]` dans la console / `MemoryLogBuffer` du mode barre système.
      *Vérifications exécutées sous Windows (CPython 3.14.5, le 5 décembre 2026) :*
      - `uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -q` :
        **354 tests découverts, 331 réussis, 23 intégrations ignorées** en 4,632 s (aucun `ResourceWarning`).
      - `uv run --offline --no-sync python -m compileall -q src tests` et `git diff --check` : réussis.
      - *Essai réel au microphone rapporté par l'utilisateur le 5 décembre 2026 (`--console`) :*
        commande fast-path « Jarvis, quelle heure est-il ? » exécutée avec sortie
        `[Perf] route=fast_path total=3504.2ms (capture=4668.6ms stt=1481.8ms llm=0.0ms tool=0.0ms tts=2020.8ms) | tokens=0+0 | trim=0`
        (confirmant que la capture fixe post-réveil + silence est le principal levier pour la Phase 2).
      *Reste à faire :* relever également un tour LLM réel au micro si souhaité, puis engager la Phase 2.
   - **Phase 2 — Lot 1 : Capture audio adaptative (implémenté et validé au microphone sur commandes courtes/suivis/confirmations le 6 décembre 2026 sur `perf/adaptive-audio-capture`)** ([voice_activity.py](src/jarvis/voice/voice_activity.py), [wake_word.py](src/jarvis/voice/wake_word.py), [speech_to_text.py](src/jarvis/voice/speech_to_text.py), [main.py](src/jarvis/main.py), [test_continuous_capture.py](tests/test_continuous_capture.py), [test_speech_to_text.py](tests/test_speech_to_text.py), [test_main.py](tests/test_main.py)) :
     - `SilenceTracker` (`SPEECH_RESUME_FRAMES = 2`) dans [voice_activity.py](src/jarvis/voice/voice_activity.py) ignorant les pics/clics isolés de 20 ms pendant le silence de fin tout en laissant `is_speech()` intact pour `diagnose_audio`.
     - Fenêtre d'établissement post-réveil `POST_WAKE_SETTLE_SECONDS = 0.14` (7 trames, audio intégralement conservé) dans `record_command()` ([wake_word.py](src/jarvis/voice/wake_word.py)) ; maintien de `COMMAND_PAUSE_SECONDS = 3.0` uniquement tant qu'aucune parole post-réveil n'est confirmée (`>= 3` trames), puis levée du plancher de 3 s et arrêt adaptatif après **`0,8 s`** de silence (`<= 2,0 s` de parole voisée) ou **`1,0 s`** (`> 2,0 s` pour les dictées longues), avec trace console `Capture post-réveil : ...`.
     - Silence de fin ramené à **`0,9 s`** (`SILENCE_DURATION`) dans `record_audio()` ([speech_to_text.py](src/jarvis/voice/speech_to_text.py)) pour les réponses de suivi et à **`0,6 s`** (`CONFIRM_SILENCE_DURATION`) pour `_confirm_action` (« oui/non ») dans [main.py](src/jarvis/main.py).
     - Documentation resynchronisée ([AGENTS.md](AGENTS.md), [docs/agent-workflow.md](docs/agent-workflow.md), [README.md](README.md) et haut de ce fichier).
     *Vérifications exécutées sous Windows (CPython 3.14.5, le 6 décembre 2026) :*
     - `uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -q` :
       **360 tests découverts, 337 réussis, 23 intégrations ignorées** en 4,713 s (mocks uniquement, aucun `ResourceWarning`).
     - `JARVIS_TEST_LOCAL_MODELS=1` sur `LocalModelsTests.test_continuous_capture_keeps_command_with_real_transcription` :
       **réussi** en 14,292 s hors réseau (flux synthétique Piper + VAD WebRTC + Whisper `small` `int8` réel, pauses `0 s` et `1,5 s` sur « Salut Jarvis. Prends une note : acheter du café. »).
     - `uv run --offline --no-sync python -m compileall -q src tests` et `git diff --check` : réussis.
     - *Essais réels au microphone rapportés par l'utilisateur le 6 décembre 2026 (`--console`) :*
       - `Capture post-réveil : 1.70s audio (mur 1.73s, parole=0.38s, arrêt=silence_court)`, `1.72s audio (mur 1.73s, parole=0.30s, arrêt=silence_court)` et `2.26s audio (mur 2.29s, parole=0.64s, arrêt=silence_court)` (contre `~4,67 s` post-réveil en Phase 1).
       - Confirmation vocale « Oui » : `Durée : 1.12s`–`1.20s` ; écoutes de suivi : `Durée : 1.44s`–`1.48s`.
       - L'utilisateur confirme que le fonctionnement est bon ; les pauses longues post-réveil (`~1,5 s`) et dictées longues (`> 2 s`) restent testées sur flux synthétique et mocks.
     *Reste à faire :* engager la **Phase 3a** (Streaming TTS vers Piper).
   - **Phase 3 — Streaming TTS puis migration STT** :
     - **3a — Streaming TTS vers Piper (extrait du Lot 4)** ([main.py](src/jarvis/main.py), [text_to_speech.py](src/jarvis/voice/text_to_speech.py)) :
       diffuser les réponses conversationnelles phrase par phrase vers Piper, indépendamment du modèle LLM (implémenté le 6 décembre 2026 sur `perf/streaming-tts`).
        - `iter_complete_sentences()` et `StreamingSpeaker` dans [text_to_speech.py](src/jarvis/voice/text_to_speech.py) : pipeline asynchrone en mémoire (file de phrases + thread de synthèse WAV `BytesIO` protégé par `_voice_lock` + thread de lecture `pygame.mixer.music` avec reprise `reinitialize()` et gestion de `stop_event` / `abort()`), sans écriture disque ni `ResourceWarning`.
        - Streaming Ollama (`stream=True`) dans [main.py](src/jarvis/main.py) via `_consume_chat_response()` : dès qu'une phrase complète arrive sans `tool_calls`, la synthèse et la lecture démarrent avant la fin de la génération LLM, tout en conservant `speak()` synchrone pour le fast-path, `_present_consultation`, les confirmations et les minuteurs, ainsi que la compatibilité avec les retours synchrones dans les tests existants.
        *Vérifications exécutées sous Windows (CPython 3.14.5, le 6 décembre 2026) :*
        - `uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -q` : **369 tests découverts, 346 réussis, 23 intégrations ignorées** en 5,369 s (mocks uniquement, aucun `ResourceWarning`).
        - `uv run --offline --no-sync python -m compileall -q src tests` et `git diff --check` : réussis.
        *Essai réel au microphone rapporté par l'utilisateur le 6 décembre 2026 (`--console`) :*
        - Question ouverte sur les trous noirs (4 phrases, 124 tokens) : lecture fluide et enchaînée dès la première phrase ; trace `[Perf]` initiale (`total=37615.9ms`, `tts=24226.0ms`) ayant mis en évidence que `llm_ms` incluait `speaker.finish()`, corrigé ensuite en soustrayant `streamed_tts_ms` de `llm_ms`.
        *Reste à faire :* tester une interruption en cours de lecture si souhaité, puis engager la **Phase 3b** (migration STT).
     - **3b — Lot 3 : Migration STT vers NVIDIA Parakeet TDT 0.6B v3 (ONNX `int8` CPU via `onnx-asr`)** ([pyproject.toml](pyproject.toml), [config.py](src/jarvis/config.py), [prepare_models.py](src/jarvis/prepare_models.py), [speech_to_text.py](src/jarvis/voice/speech_to_text.py), [main.py](src/jarvis/main.py), [test_speech_to_text.py](tests/test_speech_to_text.py), [test_prepare_models.py](tests/test_prepare_models.py), [test_local_models.py](tests/test_local_models.py), [test_main.py](tests/test_main.py)) :
       ajout de `onnx-asr==0.12.0` (compatible Python 3.14, réutilisant `onnxruntime==1.31.0`), bascule du backend par défaut vers `parakeet` (`JARVIS_STT_BACKEND=whisper` conservé en repli), préparation explicite hors ligne (`prepare_models` via `istupakov/parakeet-tdt-0.6b-v3-onnx`, incluant `config.json` pour `features_size=128`), préchargement `preload()`, déchargement après 60 s d'inactivité conservés, et ajout des variantes phonétiques (`jarvi`, `charvis`, `janvie`, `jarly`, `jan v`, `charlie`, `service`) dans `_strip_wake_word`.
       *Vérifications exécutées sous Windows (CPython 3.14.5, le 6 décembre 2026) :*
       - `uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -q` : **376 tests découverts, 352 réussis, 24 intégrations ignorées** en 4,408 s (mocks uniquement, aucun `ResourceWarning`).
       - `JARVIS_TEST_LOCAL_MODELS=1` + `JARVIS_STT_BACKEND=parakeet` sur `tests.test_local_models` : **24 tests découverts, 9 réussis hors réseau, 15 Ollama ignorés** en 21,014 s (aucun `ResourceWarning` ; chargement à froid + transcription Parakeet : `3,45 s` contre `2,41 s` pour Whisper).
       - `uv run --offline --no-sync python -m compileall -q src tests` et `git diff --check` : réussis.
       - *Essai réel au microphone rapporté par l'utilisateur le 6 décembre 2026 (`--console`, `JARVIS_STT_BACKEND=parakeet` après calibration micro à gain `1.0`, `4/4` réveils, `0 %` saturation) :*
         - Latence STT mesurée : **`109,8 ms` à `331,9 ms`** (`stt=242.2ms`, `196.2ms`, `273.3ms`, `109.8ms`, `267.2ms`, `257.9ms`, `312.9ms`, `251.3ms`, `243.0ms`, `251.7ms`, `275.4ms`, `331.9ms`, `239.5ms`, `236.6ms` — environ **6× plus rapide** que les `1 481,8 ms` mesurés avec Whisper en Phase 1).
         - Transcription solide sur le français, les confirmations (`Oui.`) et les noms d'applications anglais (`Google Chrome`, `Steam`, `Apple Music`, `Python`).
         - Point d'attention observé : sans `initial_prompt`, Parakeet transcrit parfois le mot d'activation en variantes (`Charvis`, `Janvie`, `Jarly`, `Jan V`, `Salut Charlie`, `Service`), ce qui contourne `_strip_wake_word` et empêche le `fast_path` / `exit` sur ces tours ; une phrase rapide *« Jarvis. Qu'est-ce que tu penses, Estim? »* a aussi été mal comprise (*« Estim »* pour *« Steam »*).
     - **Suppression hybride du wake word en capture post-réveil (implémenté le 6 décembre 2026)** ([wake_word.py](src/jarvis/voice/wake_word.py), [speech_to_text.py](src/jarvis/voice/speech_to_text.py), [test_continuous_capture.py](tests/test_continuous_capture.py), [test_speech_to_text.py](tests/test_speech_to_text.py)) :
       - `COMMAND_PRE_BUFFER_SECONDS` réduit de `3` à `0.4` s (20 trames de 20 ms) et ajout de `POST_WAKE_PAUSE_DROP_FRAMES = 3` (60 ms) dans `record_command()` : si l'utilisateur fait une pause après le réveil, le pré-buffer est purgé pour ne plus envoyer le wake word au STT (Parakeet ou Whisper) ; s'il enchaîne sans pause, les 0,4 s sont conservés pour ne pas couper la première syllabe.
       - `initial_prompt` du repli Whisper ajusté à `"Jarvis. Salut Jarvis."` dans [speech_to_text.py](src/jarvis/voice/speech_to_text.py).
       *Essai réel au microphone rapporté par l'utilisateur le 6 décembre 2026 (`--console`, après fusion PR #34) :*
       - `Capture post-réveil : 1.74s audio (mur 1.77s, parole=0.24s, arrêt=silence_court)` sur « Quelle heure est-il? » — transcription propre sans résidu du mot d'activation, `fast_path` déclenché du premier coup, `stt=145.4ms`, `llm=0.0ms`, `tts=1852.5ms`, `total=2029.8ms`.
       *Reste à faire :* engager la **Phase 5** (API locale `127.0.0.1` et GUI compagnon).
   - **Phase 4 — Lot 4 (suite) : Allègement LLM (comparatif exécuté le 6 décembre 2026 ; `qwen3:8b` conservé par défaut)** ([benchmark_models.py](src/jarvis/benchmark_models.py), [test_benchmark_models.py](tests/test_benchmark_models.py), [main.py](src/jarvis/main.py)) :
     extension de `benchmark_models.py` de 18 à 29 cas couvrant désormais les **8 outils** exposés (`manage_tasks`, `control_volume`, `control_app_volume`, `control_playback` et `manage_timer` en plus des outils initiaux et cas négatifs), avec relevé des tokens (`prompt_eval_count`, `eval_count`), du débit médian (`tok/s`) et de l'empreinte VRAM/RAM via `/api/ps` sur Ollama local, ainsi que resynchronisation documentaire ([AGENTS.md](AGENTS.md), [docs/agent-workflow.md](docs/agent-workflow.md), [README.md](README.md)).
     *Vérifications exécutées sous Windows (CPython 3.14.5, le 6 décembre 2026) :*
     - `uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -q` : **380 tests découverts, 356 réussis, 24 intégrations ignorées** en 5,449 s (mocks uniquement, aucun `ResourceWarning`).
     - `uv run --offline --no-sync python -m compileall -q src tests` et `git diff --check` : réussis.
     - *Comparatif réel sur Ollama / RTX 3080 (`uv run --offline --no-sync python -m jarvis.benchmark_models --models ... --repeats 2`, 58 essais par modèle) :*
       - `qwen3:8b` : **58/58 routage, 58/58 arguments**, médiane **`0.28s`** (`97.3 tok/s`), **`5.88 Go` VRAM**.
       - `qwen3:4b` : 52/58 routage, 52/58 arguments, médiane `3.49s` (`100.3 tok/s`, `3.61 Go` VRAM) — réflexion résiduelle dans `content` saturant les 512 tokens.
       - `qwen3:4b-instruct` : 56/58 routage, 44/58 arguments, médiane `0.30s` (`141.2 tok/s`, `3.61 Go` VRAM) — remplissage d'arguments hors-sujet (`value=0` sur `mute`, `selector="1"` sur `add`, etc.).
       - `ministral-3:3b` : 38/58 routage, 36/58 arguments, médiane `0.20s` (`165.8 tok/s`, `3.03 Go` VRAM) — hallucinations de réponses sans appel d'outil.
     *Décision :* **`qwen3:8b` conservé par défaut** (100 % fiable, déjà à `0.28s` médian, déchargé après 60 s d'inactivité et contourné à 0 Go VRAM par le `fast_path` pour les commandes courantes). Les 3 modèles de test ont été supprimés d'Ollama.
   - **Phase 5 — API locale `127.0.0.1` et GUI compagnon découplée :**
     - **Lot 1 : API locale `127.0.0.1` (implémenté et testé le 6 décembre 2026)** ([local_api.py](src/jarvis/local_api.py), [config.py](src/jarvis/config.py), [speech_to_text.py](src/jarvis/voice/speech_to_text.py), [main.py](src/jarvis/main.py), [test_local_api.py](tests/test_local_api.py), [test_speech_to_text.py](tests/test_speech_to_text.py)) :
       serveur `ThreadingHTTPServer` sans dépendance externe lié exclusivement à `127.0.0.1:8765` (`JARVIS_API_PORT` ou `off`), démarré de façon non bloquante dans `main()`, avec table de routage centralisée (`GET /status`, `GET /metrics`, `POST /control/pause`, `POST /control/resume`, `POST /control/stop`), état STT sans chargement via `speech_to_text.get_status()`, relevé Ollama `/api/ps` borné à 1,5 s, et garde-fous locaux (validation `Host` local, rejet `Origin` / `Sec-Fetch-Site` cross-site sur `POST`, zéro CORS, corps borné à 4 Ko, aucune transcription ni note exposée).
       *Vérifications exécutées sous Windows (CPython 3.14.5, le 6 décembre 2026) :*
       - `uv run --offline --no-sync python -W error::ResourceWarning -m unittest tests.test_local_api -v` : **8/8 réussis** (serveur réel sur `127.0.0.1:0`, mocks Ollama/STT, aucun `ResourceWarning`).
       - `uv run --offline --no-sync python -W error::ResourceWarning -m unittest discover -s tests -q` : **389 tests découverts, 365 réussis, 24 intégrations ignorées** en 60,978 s (aucun `ResourceWarning`).
       - `uv run --offline --no-sync python -m compileall -q src tests` et `git diff --check` : réussis.
       - *Essai réel sous Windows rapporté par l'utilisateur le 6 décembre 2026 (`launch_jarvis.cmd` en mode barre système) :*
         `GET /status` (`state="idle"`, `stt.backend="parakeet"`, `stt.loaded=True`, `ollama.reachable=True`), `GET /metrics?limit=5`, `POST /control/pause`, `POST /control/resume` et `POST /control/stop` tous validés.
     - **Lot 2 : GUI compagnon découplée (non implémenté)** ([runtime.py](src/jarvis/runtime.py), [tray.py](src/jarvis/tray.py)) :
       brancher une **GUI** purement cliente de cette API locale (à compléter selon les besoins : flux de logs en mémoire, minuteurs actifs, notes/tâches).
   - **Phase 6 — Ouverture long terme (pistes non implémentées)** :
     recherche sémantique locale sur les notes/tâches SQLite (index/embeddings locaux chiffrés) et
     nouveaux outils Windows ciblés (presse-papiers, fenêtres ou passerelle MCP locale), en conservant
     la liste blanche stricte et les confirmations vocales sur les actions sensibles.
     - *Pistes d'inspiration issues d'[OpenJarvis](https://github.com/open-jarvis/OpenJarvis) (non implémentées — à évaluer en conservant l'empreinte légère et le ciblage Windows de Jarvis) :*
       1. **Recherche plein texte SQLite FTS5 (BM25)** : enrichir `notes.sqlite3` ([notes.py](src/jarvis/tools/notes.py)) avec l'extension FTS5 intégrée à SQLite (zéro dépendance lourde, sans FAISS ni PyTorch) pour retrouver rapidement notes, tâches ou anciens résumés.
       2. **Interruption vocale (*barge-in*)** : exploiter le `stop_event` déjà présent dans [text_to_speech.py](src/jarvis/voice/text_to_speech.py) en maintenant `openWakeWord` actif pendant la lecture Piper (avec garde-fou contre l'écho haut-parleur) pour couper net une réponse longue à la voix.
       3. **Exposition sélective des outils** : au-delà de ~10–12 outils exposés, ne plus injecter tous les schémas en permanence dans `qwen3:8b`, mais filtrer/charger dynamiquement les schémas par domaine (fenêtres, clavier, lecture d'écran, mails) afin de préserver la réserve de 2 560 tokens, le contexte de 8 192 tokens et la précision du routage 8B.
       4. **Pont MCP optionnel encapsulé** : si un serveur MCP (*Model Context Protocol*) est branché ultérieurement pour des services externes, l'encapsuler derrière des façades compactes ou un filtrage explicite au lieu d'exposer ses schémas bruts, tout en conservant la liste blanche et les confirmations vocales côté Jarvis.
       5. **Enrichissement continu du benchmark et du fast-path** : transformer les cas d'hésitation ou d'erreur observés à l'usage (en opt-in, sans journalisation disque automatique des transcriptions) en nouveaux cas dans [benchmark_models.py](src/jarvis/benchmark_models.py) et en règles déterministes dans [fast_path.py](src/jarvis/fast_path.py).
       6. **Télémétrie TTFT / premier son prononcé** : compléter [metrics.py](src/jarvis/metrics.py) avec le délai jusqu'à la première phrase synthétisée/jouée en streaming Piper pour mesurer au plus près la latence perçue.
       7. **Compléments GUI compagnon & contrôle Windows sur-mesure (lien Phase 5 Lot 2)** : exposer dans [local_api.py](src/jarvis/local_api.py) un tampon borné en mémoire des derniers résumés/brouillons générés (ex. depuis la lecture de fenêtre active via UI Automation / OCR natif Windows) pour consultation et copier/coller depuis la GUI compagnon, en privilégiant des actions Windows ciblées (gestion de fenêtres, URLs de recherche pré-remplies) plutôt qu'une navigation web autonome fragile.

Pas de réécriture, interface graphique ni mémoire persistante automatique à ce
jour. Les actions Windows exposées restent celles décrites ci-dessus.
