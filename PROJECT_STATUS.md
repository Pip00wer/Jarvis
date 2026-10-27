# État du projet Jarvis

Dernière vérification : **27 octobre 2026**.

## Règles de suivi

Mettre ce document à jour à la fin de chaque tâche importante : noter les
changements réels, les commandes exécutées et les limites restantes.
Ne pas transformer une recommandation en fonctionnalité réalisée.

« Implémenté », « testé automatiquement avec modèles réels » et « validé au
microphone » sont des preuves différentes. Les essais matériels rapportés
par l'utilisateur sont consignés ci-dessous sans généraliser leurs résultats.

Statut global : **chaîne locale implémentée et validée avec modèles/services
réels sur audio synthétique ; échanges vocaux successifs et arrêt clavier
confirmés par l'utilisateur ; essai Internet coupé reporté**.

## Architecture et technologies

Projet Python pour Windows x64, sous [src/jarvis](src/jarvis/).
Python requis : `>=3.14` ; environnement vérifié : **CPython 3.14.5**.
Gestion avec `uv`, dépendances verrouillées dans [uv.lock](uv.lock),
point d'entrée `jarvis = jarvis.main:main`.

| Responsabilité | Module | Technologie et configuration actuelle |
|---|---|---|
| Conversation et orchestration | [main.py](src/jarvis/main.py) | Ollama local, `llama3.2:latest`, historique en mémoire borné |
| Paramètres et chemins | [config.py](src/jarvis/config.py) | Modèles dans `%LOCALAPPDATA%\Jarvis\models`, surcharge `JARVIS_MODELS_DIR` |
| Installation des modèles | [prepare_models.py](src/jarvis/prepare_models.py) | Préparation explicite Piper/Whisper, réseau autorisé uniquement pour cette étape |
| Mot d'activation | [wake_word.py](src/jarvis/voice/wake_word.py) | OpenWakeWord 0.4.0, modèle ONNX personnalisé fourni dans le dépôt |
| Capture et transcription | [speech_to_text.py](src/jarvis/voice/speech_to_text.py) | sounddevice, NumPy ; faster-whisper `small`, CPU `int8`, français, `beam_size=5` |
| Détection de parole | [voice_activity.py](src/jarvis/voice/voice_activity.py) | WebRTC VAD mode 1, filtre RMS à 50 |
| Synthèse et lecture | [text_to_speech.py](src/jarvis/voice/text_to_speech.py) | Piper 1.8.0 sur CPU, `fr_FR-siwis-medium`, WAV en mémoire et pygame-ce |
| Outils Windows | [application.py](src/jarvis/tools/application.py) | pywin32/COM, raccourcis du menu Démarrer, `os.startfile` |
| Heure et sortie de Jarvis | [time.py](src/jarvis/tools/time.py), [shutdown.py](src/jarvis/tools/shutdown.py) | Bibliothèque standard ; aucune extinction de Windows |

Edge TTS et ses dépendances spécifiques ont été retirés. `httpx`, déjà utilisé
par Ollama, est maintenant déclaré directement pour les contrôles HTTP locaux
et la gestion de ses erreurs de transport. Aucune version Python n'a changé.
`av<19` et les autres dépendances existantes sont conservés.

## Fonctionnement implémenté

- Démarrage : vérification des fichiers non vides, compatibilité des réglages
  microphone, présence d'un modèle Ollama local, chargement des modèles et
  initialisation du mixer avant l'annonce de disponibilité.
- Cycle : attente de « Salut Jarvis » → « Je vous écoute » → capture →
  transcription → sortie locale ou Ollama → outils éventuels → réponse vocale.
- Wake word : mono 16 kHz, blocs de 1 280 échantillons, seuil 0,5,
  `patience=2` ; réarmement après cinq scores bruts consécutifs `<=0,3`.
- STT : blocs de 20 ms, pré-buffer de 500 ms, confirmation sur trois blocs,
  arrêt après 1,5 seconde de silence, attente initiale de 10 secondes d'audio,
  capture maximale de 20 secondes d'audio, pré-buffer compris.
- Absence de parole ou transcription vide : aucun appel au LLM.
- Capture microphone normalisée en tableau mono `float32`, passée directement
  à Whisper : plus de nouvelle écriture automatique de `voice/test.wav`.
- Piper garde la voix en mémoire et ne crée aucun fichier audio temporaire
  pour parler. Les échecs de synthèse, de lecture et de nettoyage sont signalés.
- Un échec TTS stoppe l'interaction au lieu de continuer silencieusement.
  Les erreurs fatales renvoient le code 1 ; `Ctrl+C` termine avec nettoyage.
  Le client HTTP Ollama et le mixer sont fermés en sortie.
- Deux outils exposés au modèle : ouverture d'application et heure courante.
  Les noms inconnus et exceptions sont retournés comme erreurs d'outils.
- Historique limité à 20 demandes, message système conservé, suppression des
  anciens tours complets sans séparer leurs échanges d'outils.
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
3. **Transitions audio** : le microphone wake word ferme avant l'invite,
   le STT ouvre après ; une commande prononcée trop tôt peut être perdue.
   Le contexte du modèle wake word n'est pas alimenté pendant la réponse.
4. **Défaillances physiques et délais** : tester périphérique absent ou
   déconnecté, sortie indisponible, Ollama réellement arrêté et modèle absent.
   Les limites STT comptent l'audio reçu, pas une échéance murale indépendante
   d'une lecture bloquée. Le timeout HTTP n'est pas un timeout global.
5. **Actions Windows** : recherche par première correspondance partielle,
   sans clarification d'ambiguïté ni contrôle d'autorisation indépendant du
   modèle. Aucun outil destructif n'est exposé. Conserver cette restriction.
   La conservation de la trace ne constitue pas un mécanisme d'idempotence
   face à une nouvelle demande explicite ou à un nouvel appel du modèle.
6. **Modèles corrompus** : la préparation réutilise les fichiers non vides ;
   pour réparer un fichier corrompu, le déplacer puis relancer la préparation.
7. **Avant de nouvelles fonctionnalités** : consigner les essais matériels,
   mesurer la latence complète à froid/à chaud, puis seulement ajuster les
   seuils ou traiter les ambiguïtés d'applications.

Pas de réécriture, interface graphique, mémoire persistante automatique ou
nouvel outil sensible ajouté dans cette étape.
