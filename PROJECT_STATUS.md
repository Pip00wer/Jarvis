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
confirmés par l'utilisateur ; contrôle des outils avec confirmation vocale
implémenté et testé automatiquement ; notes SQLite locales implémentées et
testées avec Ollama et audio synthétique, fonctionnement après relancement
et recherche vocale confirmés par l'utilisateur ;
essai Internet coupé reporté**.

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
| Notes persistantes | [notes.py](src/jarvis/tools/notes.py) | SQLite standard, `%LOCALAPPDATA%\Jarvis\notes.sqlite3`, ajout/lecture/recherche |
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
- Cinq outils exposés au modèle : ouverture d'application, heure courante,
  ajout d'une note, dernières notes et recherche dans les notes.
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
  modification, suppression ou mémoire automatique des conversations.
  Les résultats sont prononcés sans reformulation ni écoute de suivi déclenchée
  par la ponctuation du contenu.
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
5. **Actions Windows** : la résolution refuse désormais les ambiguïtés et
   le code impose une confirmation vocale. Tester cette nouvelle interaction
   au microphone. Aucun outil destructif n'est exposé ; conserver cette
   restriction. Le filtrage des répétitions porte sur le nom normalisé au sein
   d'une demande, pas sur les alias différents d'une même application.
   Une nouvelle demande exige une nouvelle confirmation et peut relancer
   une application : il n'existe pas d'idempotence persistante.
6. **Modèles corrompus** : la préparation réutilise les fichiers non vides ;
   pour réparer un fichier corrompu, le déplacer puis relancer la préparation.
7. **Notes locales** : fonctionnement après relancement et recherche vocale
   confirmés par l'utilisateur.
   Le contenu dépend de Whisper et l'intention du modèle ; privilégier
   « Prends une note… ». Sauvegarder la base hors de Jarvis si nécessaire ;
   elle n'est ni chiffrée ni sauvegardée automatiquement.
8. **Améliorations ultérieures** : consigner les essais matériels et mesurer
   la latence complète avant d'ajuster les seuils ou d'étendre les outils.

Pas de réécriture, interface graphique, mémoire persistante automatique ou
nouvel outil sensible ajouté dans cette étape.
