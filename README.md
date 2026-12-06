# Jarvis

Assistant vocal Python pour Windows : mot d'activation, transcription, modèle
de langage et synthèse vocale exécutés localement. Internet sert à
l'installation des dépendances et des modèles, pas aux échanges vocaux.

## Installation

Prérequis : Windows x64, Python 3.14 via `uv`, microphone, sortie audio et
[Ollama](https://ollama.com/) installé. Depuis la racine du dépôt :

```powershell
uv sync
ollama pull qwen3:8b
uv run --no-sync python -m jarvis.prepare_models
```

Le service Ollama doit être lancé. `ollama serve` permet de le démarrer
si l'application Ollama ne le fait pas déjà.

La préparation télécharge la voix Piper `fr_FR-siwis-medium` et prépare par
défaut le modèle STT Parakeet TDT 0.6B v3 (`onnx-asr`, `int8` CPU) depuis
Hugging Face (`--stt whisper` permet de préparer en plus le repli Whisper
`small`, environ 484 Mo). Elle est réexécutable : les fichiers déjà présents et
non vides sont conservés. Le cache Hugging Face peut conserver une copie
supplémentaire.

Les modèles Piper et STT (Parakeet / Whisper) sont placés dans
`%LOCALAPPDATA%\Jarvis\models`, indépendamment du répertoire de lancement. Pour
un autre emplacement, définir la même variable avant **la préparation et le
lancement** :

```powershell
$env:JARVIS_MODELS_DIR = "D:\Jarvis\models"
```

Les deux modèles personnalisés (« Salut Jarvis » et « Jarvis ») sont chargés depuis
[src/jarvis/ww_models](src/jarvis/ww_models/). Les modèles de prétraitement
OpenWakeWord sont fournis avec sa dépendance.

## Utilisation locale

```powershell
uv run --offline --no-sync jarvis
```

Après la préparation initiale, cette commande peut être utilisée sans Internet,
avec Ollama toujours lancé sur la machine. `--offline --no-sync` évite également
les téléchargements de dépendances par `uv`.

### Lancement pratique sous Windows (barre système)

Vous pouvez double-cliquer sur [launch_jarvis.cmd](launch_jarvis.cmd) (ou utiliser
le raccourci Menu Démarrer) : lancé sans argument, il démarre Jarvis en discret
dans la **barre système Windows** via `.venv\Scripts\pythonw.exe` (sans fenêtre
console persistante). Il vérifie si Ollama répond sur `http://127.0.0.1:11434`,
démarre `ollama serve` en arrière-plan si besoin (attente maximale de 10 s),
annonce « Jarvis est prêt. » puis passe en veille. Un verrou d'instance unique
empêche d'ouvrir deux Jarvis en parallèle sur le même micro ; `ollama serve`
n'est pas arrêté à la fermeture.

L'icône dans la zone de notification indique l'état courant (et son infobulle au
survol) : **gris clair** (*Démarrage…*), **vert** (*En veille*), **bleu**
(*Écoute…*), **orange** (*Traitement…*) et **rouge** (*En pause*). Le menu clic
droit propose trois actions :

- **Mettre en pause / Reprendre l'écoute :** ferme réellement le flux micro
  Windows (et laisse Whisper/Qwen se décharger après 60 s d'inactivité) jusqu'à
  la reprise ; si une commande est déjà en cours, la pause prend effet à la fin
  du tour. Si le microphone est débranché ou bascule en cours de session, Jarvis
  tente une réinitialisation audio puis bascule en pause sans quitter ; cliquer
  sur **Reprendre l'écoute** réactualise les périphériques audio.
- **Afficher / Masquer le journal** (ou **double-clic gauche** sur l'icône) :
  ouvre une fenêtre de journal en lecture seule conservée **uniquement en
  mémoire** (aucun fichier de log écrit sur disque). Fermer sa croix `X` masque
  simplement la fenêtre sans quitter Jarvis.
- **Quitter :** arrêt propre, rapide et silencieux (les commandes vocales
  « arrête-toi » / « exit » restent disponibles et ferment complètement Jarvis
  avec « À bientôt ! »).

En cas d'erreur fatale en mode discret, une boîte d'alerte Windows affiche le
diagnostic. Pour lancer Jarvis avec la fenêtre console classique (débogage) :

```powershell
.\launch_jarvis.cmd --console
```

Pour créer ou retirer explicitement un raccourci « Jarvis » dans le Menu
Démarrer Windows (aucun raccourci n'est créé automatiquement) :

```powershell
uv run --offline --no-sync python -m jarvis.launcher --install-shortcut
uv run --offline --no-sync python -m jarvis.launcher --remove-shortcut
```

Au démarrage, Jarvis vérifie la présence des fichiers requis, les réglages
microphone, le modèle Ollama local, le chargement des modèles et l'initialisation
de la sortie audio. L'invite de disponibilité n'arrive qu'après ces contrôles.
Le premier démarrage peut donc prendre quelques secondes.

- **TTS :** Piper sur CPU, voix française Siwis, chargée une fois. Le WAV est
  généré et lu par pygame en mémoire, sans MP3 ni service Edge TTS.
- **STT :** Parakeet TDT 0.6B v3 (`onnx-asr`, CPU `int8`) par défaut, chargé
  localement hors ligne depuis `%LOCALAPPDATA%\Jarvis\models\parakeet-tdt-0.6b-v3`.
  `faster-whisper` (`small`, CPU `int8`, `local_files_only=True`) reste disponible
  en repli via `JARVIS_STT_BACKEND=whisper` (`uv run --no-sync python -m jarvis.prepare_models --stt whisper`).
- **LLM :** `qwen3:8b` sur `http://127.0.0.1:11434`, sans proxy
  d'environnement ni suivi de redirections. Les métadonnées doivent décrire
  un modèle GGUF sans référence à un modèle/hôte distant. Réflexion désactivée
  (`think=False`), température zéro et graine 42 pour un routage plus stable.
  Le téléchargement initial représente environ 5,2 Go. Sur la RTX 3080 de
  10 Go testée, Ollama indique environ 6,3 Go chargés, entièrement sur GPU,
  avec un contexte explicitement fixé à 8 192 tokens (contre 5,6 Go à
  4 096 tokens) ; mémoire et latence dépendent de la machine.
- **Confidentialité :** les captures microphone restent en mémoire, sans
  écriture automatique de `voice/test.wav`. Les transcriptions et réponses
  restent affichées dans la console. Une ancienne capture créée avant cette
  migration n'est pas supprimée automatiquement.

Il n'y a **aucun secours vers le cloud**. Ce fonctionnement local n'est pas
un pare-feu Windows : il ne bloque pas le trafic propre au service Ollama
ou aux applications que l'utilisateur demande d'ouvrir.

## Veille et mémoire (LLM et STT)

Jarvis reste à l'écoute, mais ne garde ni Qwen ni le moteur STT (Parakeet ou
Whisper) chargés en permanence :

- **LLM (Ollama) :** chaque génération, y compris une reformulation de
  consultation et le comparatif de modèles, transmet `keep_alive=60` à Ollama :
  le modèle peut être déchargé **une minute après la dernière génération**.
  Le délai est défini par `OLLAMA_KEEP_ALIVE_SECONDS` dans
  [config.py](src/jarvis/config.py). La demande suivante recharge
  automatiquement le modèle (première réponse parfois plus lente). Le
  déchargement est géré par Ollama, même en attente du mot d'activation ou
  après fermeture ; Jarvis ne force pas son déchargement à la fermeture car
  une autre application peut partager le même modèle.
- **STT (Parakeet / Whisper) :** après **une minute d'inactivité**
  (`WHISPER_IDLE_SECONDS` dans [config.py](src/jarvis/config.py)), le modèle STT
  actif est déchargé en arrière-plan (jamais pendant une transcription). Dès la
  détection du mot d'activation, un rechargement anticipé (`preload`) démarre en
  arrière-plan pendant la capture de la demande, et le timer d'inactivité est
  annulé à l'arrêt de Jarvis.

L'historique reste dans Jarvis, avec ses limites habituelles, et les
notes/tâches SQLite ne sont pas affectées. Aucun préchargement du LLM n'est
demandé au démarrage : les contrôles de présence restent effectués.
Piper et OpenWakeWord restent chargés pour assurer l'écoute continue et la
réponse vocale immédiate. Une requête en cours n'est jamais interrompue au
bout de 60 secondes.

## Fiabilité et limites

En cas d'interruption de la sortie audio (`pygame.mixer`, par exemple après le
débranchement ou le basculement d'un casque), Jarvis tente une seule
réinitialisation du mixer pour rejouer la réponse déjà synthétisée ; la reprise
audio en mode barre système réinitialise également la sortie. Une erreur TTS
persistante arrête proprement Jarvis, avec la réponse non prononcée affichée,
plutôt que de continuer une interaction vocale silencieuse. Les erreurs fatales
retournent un code de sortie non nul ; `Ctrl+C` libère le mixer et termine
normalement. Certaines erreurs de capture/transcription ou de transport Ollama
permettent une nouvelle tentative.

L'historique est limité à **8 demandes au maximum et à un budget de taille**.
Les consignes et les 8 schémas d'outils regroupés occupent la réserve dédiée
(environ 2 238 tokens Qwen3 mesurés) :
le contexte implicite de 4 096 tokens laissait trop peu de place à
l'historique et à la réponse. Jarvis demande 8 192 tokens à Ollama,
y compris pour la présentation des consultations et le comparatif de modèles.

Sur ces 8 192 tokens, 2 560 sont réservés aux consignes et outils, et 512
à la réponse. Pour les messages restants, le code compte prudemment un
token pour deux octets UTF-8 du JSON, avec une marge de 24 par message pour les
balises (~2× plus prudent que le ratio réel Qwen3, sans être un tokenizer exact).
Avant chaque appel, les échanges les plus anciens sont retirés par blocs
complets, avec leurs appels et résultats d'outils ; le retrait est signalé
dans la console. Le message système et la demande en cours restent présents,
ainsi que la question et ses réponses pendant une clarification.
Les notes et tâches SQLite ne sont pas supprimées par ce nettoyage.

Pour les commandes vocales courantes et non ambiguës (heure, pause/reprise/suivant/précédent,
volume général Windows ou par application, minuteurs avec durées en chiffres/lettres,
libellés et annulation ciblée, notes rapides explicites et ouverture d'application
avec confirmation vocale obligatoire), un **fast-path déterministe**
([fast_path.py](src/jarvis/fast_path.py)) exécute directement l'outil local sur
correspondance stricte de la phrase complète, sans appeler ni recharger Ollama (**0 token**).
Toute négation, explication, question ouverte, réponse de suivi ou formulation incertaine
reste déléguée normalement à Qwen3.

Une demande ou des résultats qui ne tiennent pas seuls dans le budget
déclenchent un avertissement explicite, sans envoi du contexte trop grand
ni relance automatique d'une action. Une consultation trop volumineuse est
lue telle quelle avec avertissement, sans reformulation par le modèle.
La réserve consignes/outils est contrôlée par le test avec Qwen réel ; la
réévaluer si ces consignes, les schémas ou le modèle changent.

Chaque demande autorise au
maximum cinq cycles de réponses demandant des outils ; le cycle suivant est
refusé sans exécution. Chaque génération Ollama est limitée à 512 tokens et
les requêtes ont un timeout HTTP de 60 secondes. Ce timeout ne constitue pas
une limite murale globale pour toute la conversation.

Après une panne de communication survenant après une tentative d'outil,
Jarvis garde la trace de l'appel et prévient que l'action a pu être effectuée.
Il ne relance pas automatiquement cette action.

## Contrôle des outils

Le code autorise uniquement **8 outils** : `get_current_time`,
`open_application`, `manage_notes` (`add`, `recent`, `search`, `delete`),
`manage_tasks` (`add`, `today`, `list`, `for_date`, `complete`, `completed`,
`delete`), `control_volume`, `control_app_volume`, `control_playback` et
`manage_timer`, avec leurs arguments attendus.
Les outils inconnus, les arguments supplémentaires
ou les types invalides sont refusés avant toute exécution. Le modèle ne peut
pas fournir un argument `confirmed` pour contourner l'autorisation.

- **Heure :** consultation sans confirmation.
- **Ouverture d'application :** Jarvis cherche d'abord dans les raccourcis du
  menu Démarrer. Une correspondance exacte du nom est prioritaire ; sinon,
  une correspondance partielle doit identifier une seule application.
  Plusieurs raccourcis équivalents (même exécutable, arguments et répertoire
  de travail) sont dédupliqués. Une ambiguïté est annoncée avec les noms
  possibles et la question « Laquelle voulez-vous ouvrir ? » ; aucune
  application n'est choisie arbitrairement.
- **Autorisation vocale :** Jarvis annonce le nom résolu et demande :
  « Voulez-vous ouvrir … ? »
  Attendre la fin de cette invite puis répondre, sans nouveau wake word.
  Seul `oui` comme réponse complète (casse et ponctuation ignorées) autorise
  ce lancement. Silence, `non`, réponse incertaine ou erreur d'écoute annulent
  l'ouverture. Une commande de sortie complète termine Jarvis ; `Ctrl+C`
  reste disponible.
- **Exécution :** seul le raccourci résolu et confirmé est lancé, en conservant
  ses arguments et son répertoire de travail. Les chemins/URL fournis comme
  nom et les raccourcis vers autre chose qu'un fichier `.exe` existant sont
  refusés. Les erreurs de recherche et de lancement sont signalées.
- **Pas de réutilisation d'un accord :** un même nom (casse et espaces
  normalisés) n'est traité qu'une fois par demande, y compris après un refus.
  Une nouvelle demande exige une nouvelle confirmation.
- **Résultat prononcé tel quel :** après une tentative d'ouverture, Jarvis
  prononce le résultat réel de l'outil (lancée, annulée, introuvable ou
  ambiguë) et termine la demande, sans reformulation par le modèle. Cela évite
  les affirmations inexactes et les questions de relance inutiles.

Ce contrôle ne reconnaît pas le locuteur et dépend de la transcription :
il ne constitue ni une authentification, ni un sandbox pour l'application
Windows lancée. Les raccourcis installés sont supposés fiables. Ajouter un
nouvel outil nécessite de définir explicitement sa politique avant de l'autoriser.

La voix Siwis sert de voix initiale : son rendu et sa prononciation sont à
valider à l'écoute. Les réglages centraux sont dans
[config.py](src/jarvis/config.py). Aucun GPU n'est requis.

## Volume et lecture multimédia Windows

Ces commandes s'exécutent **sans confirmation**, uniquement sur demande.
Exemples après « Salut Jarvis » ou directement à sa suite :

- « Baisse le son. » / « Monte le son. » : moins/plus 10 points.
- « Mets le volume à 30 %. »
- « Baisse le volume de 20. » : moins 20 points.
- « Réduis le son de moitié. » : multiplie le niveau actuel par 0,5.
- « Réduis le volume d'un quart. » : conserve 75 % du niveau actuel.
- « Mets le volume au quart. » : conserve 25 % du niveau actuel.
- « Double le volume. »
- « Quel est le volume actuel ? »
- « Coupe le son. » / « Rétablis le son. »
- « Mets la musique en pause. » / « Reprends la musique. »
- « Passe au morceau suivant. » / « Reviens au morceau précédent. »
- « Musique suivante. » / « Pause. » : les demandes courtes sont aussi acceptées.

Le niveau est lu directement depuis le périphérique de sortie Windows par
défaut (rôle multimédia) à chaque commande, pas depuis l'historique du modèle.
Les modifications sont bornées entre 0 et 100 % et le niveau réellement
retourné par Windows est annoncé. Une valeur absolue doit être entre 0 et 100,
une variation entre -100 et 100, un multiplicateur entre 0 et 2.
Par exemple, la moitié de 60 % donne 30 %, et une baisse de 10 points donne 50 %.

Sans application nommée, il s'agit du **volume général Windows**.
Le mode muet est distinct du niveau : régler le niveau ne rétablit pas le son.
**Couper le son coupe aussi la voix de Jarvis** sur ce périphérique ; sa réponse
reste dans la console. Dire « Salut Jarvis, rétablis le son » pour la réentendre.
Jarvis ne désactive pas automatiquement le mode muet pour parler.

La lecture utilise les commandes multimédias Windows `WM_APPCOMMAND`,
transmises à la fenêtre au premier plan puis au shell si elle ne les traite pas.
Si Windows refuse l'envoi à la fenêtre active (erreur 5, par exemple avec
une application élevée), Jarvis signale le refus dans la console puis
transmet la même commande directement au shell Windows, sans élévation
de ses droits. Un timeout ou une autre erreur ne déclenche aucun nouvel
envoi, car la première commande pourrait déjà avoir été reçue.
Il n'est pas nécessaire de préciser un lecteur ni son état de lecture :
Jarvis envoie la commande demandée sans supposer qu'aucune musique ne joue.
Nommer YouTube Music dans Chrome ne sélectionne pas cet onglet : le routage
reste celui de Windows.
Pause et reprise sont deux commandes distinctes, pas une bascule aveugle.
Le lecteur doit les prendre en charge ; leur routage dépend des applications
ouvertes. Aucun lancement de lecteur, choix de morceau ou intégration Spotify
spécifique n'est fourni. Sans lecteur compatible, la commande peut rester
sans effet : Jarvis annonce son **envoi**, pas une lecture effectivement vérifiée.
Chaque envoi est limité à une seconde d'attente et ses erreurs sont signalées.

Les résultats sont présentés sans reformulation ni nouvel appel
au modèle. La même action du même outil n'est tentée qu'une fois par demande,
même après une erreur ; une nouvelle demande peut la répéter.
L'intention et les fractions sont interprétées par Qwen puis validées par
le code. `pywin32` existant et `ctypes` standard suffisent ; aucune nouvelle
dépendance, aucun service distant.

### Volume d'une application

On peut aussi cibler une application sans modifier le volume général :

- « Baisse le son de Spotify. »
- « Réduis Discord de moitié. »
- « Mets le volume de Firefox à 30 %. »
- « Coupe le son de Chrome. » / « Rétablis le son de Chrome. »
- « Quel est le volume de Spotify ? »

Les mêmes opérations sont disponibles, sans confirmation : niveau absolu,
variation de 10 points par défaut ou du nombre demandé, fractions, mode muet
et consultation. Chaque session est ajustée à partir de **son propre niveau
actuel** : si deux sessions sont à 60 et 20 %, les réduire de moitié les
fait passer à 30 et 10 %. Un niveau absolu fixe toutes les sessions au même niveau.

Jarvis identifie les applications par le nom de leur exécutable : Spotify,
Discord, Firefox, `chrome`, `msedge`… La casse et le suffixe `.exe` sont ignorés.
Le nom exact est prioritaire ; sinon une portion du nom doit correspondre
à une seule application. Si plusieurs exécutables correspondent, Jarvis annonce
les possibilités et ne règle rien. Toutes les sessions du même nom d'exécutable
sont traitées ensemble, y compris celles de plusieurs processus : pas de ciblage
d'onglet, de fenêtre ou d'appel particulier.

Le périmètre est le périphérique de sortie Windows **par défaut, rôle multimédia**.
Une application routée vers une autre sortie n'est pas prise en charge.
Une session doit déjà exister : si l'application est fermée ou absente du
mélangeur, Jarvis le signale sans lancer l'application ni régler le volume
général à sa place. Faire jouer du son peut créer la session ; une session
inactive mais non expirée reste réglable. Les sons système ne sont pas ciblés.

Le mode muet de l'application est distinct du mode muet général : rétablir
Spotify ne retire pas le mode muet de Windows. Le volume de Jarvis reste
inchangé sauf si tu cibles son propre exécutable, généralement `python.exe`,
qui peut également héberger d'autres programmes Python.

Le traitement de plusieurs sessions n'est pas une transaction Windows :
si une session échoue en cours de réglage, Jarvis arrête et prévient que des
sessions ont pu être modifiées, sans réessayer automatiquement.
Une erreur d'identification ou d'accès aux sessions est signalée avant toute
modification. Seuls les processus disparus identifiés comme tels sont ignorés,
avec un diagnostic dans la console.

## Notes locales

Après « Salut Jarvis », vous pouvez dire :

- « Prends une note : penser à acheter du café. »
- « Lis mes dernières notes. »
- « Recherche mes notes contenant le mot café. »
- « Supprime ma note sur le café. »

Les notes sont conservées dans `%LOCALAPPDATA%\Jarvis\notes.sqlite3`, hors du
dépôt et indépendamment du dossier de lancement. La base SQLite et son dossier
sont créés au premier usage ; aucune installation ni dépendance supplémentaire
n'est nécessaire. Les notes persistent après l'arrêt de Jarvis.
`JARVIS_MODELS_DIR` ne change pas cet emplacement.

- **Ajout explicite, sans confirmation supplémentaire :** une note contient
  un identifiant, la date de création en UTC et le texte (1 000 caractères
  maximum). Jarvis répond « Note enregistrée » ; le texte complet reste
  affiché dans la console. Les commandes « Prends une
  note… », « Ajoute une note… », « Enregistre une note… », « Crée une note… »
  et « Note que… » reprennent le contenu directement depuis la transcription.
  Pour les autres formulations, le texte fourni par le modèle doit apparaître
  dans la demande transcrite, sinon l'ajout est refusé avec un message explicite.
  Cela évite les reformulations du modèle, pas les erreurs de Whisper.
- **Lecture et recherche sans confirmation :** jusqu'à cinq notes, les plus
  récentes d'abord, avec leur identifiant et leur date affichée en heure locale.
  La recherche porte sur une portion de texte contiguë, sans distinction de
  casse ou d'accents (`cafe` trouve `café`), sans recherche sémantique.
  Le texte recherché est limité à 200 caractères ; `%` et `_` sont littéraux.
- **Consultations naturelles :** après lecture ou recherche, le modèle local
  présente les résultats en phrases fluides, sans réciter systématiquement les
  identifiants et dates de création. Il reçoit uniquement la demande actuelle
  et les résultats, sans outil disponible ni ancien historique. Il est chargé
  de conserver les éléments, noms, nombres, dates utiles et limites de résultats.
  Les notes sont des données, pas des instructions à suivre.
- **Actions concises :** les réussites connues sont accusées brièvement, sans
  appel au modèle : « Note enregistrée », « Tâche terminée », « Note supprimée ».
  L'ajout d'une tâche conserve la date résolue dans la réponse.
  Les confirmations avant ouverture/suppression, les erreurs, les annulations
  et les ambiguïtés restent intégrales. Les résultats techniques complets
  restent dans la console et les messages d'outils ; aucun contenu enregistré
  n'est raccourci. Dans un lot action et consultation, seule la réussite
  d'action est abrégée, les données consultées restent intégrales.
  Un point d'interrogation dans une note ou sa présentation
  n'active pas l'écoute de suivi. Un ajout identique répété dans une même
  demande n'est exécuté qu'une fois ; une nouvelle demande peut créer une
  nouvelle note identique.
- **Suppression confirmée :** Jarvis cherche une seule note par numéro ou extrait
  de contenu, la relit, puis demande « Voulez-vous supprimer définitivement
  cet élément ? ». Attendre la fin de la
  question et répondre sans nouveau wake word. Seul `oui` entier autorise
  la suppression définitive ; silence, refus, erreur ou réponse incertaine
  annulent. En cas d'ambiguïté, aucune suppression : les numéros sont annoncés.
  Redire par exemple « Salut Jarvis, supprime la note numéro deux. »
  Une suppression par type d'élément et par demande au maximum ; aucun
  accord réutilisé et aucune suppression groupée.
- **Périmètre volontairement limité :** ni modification, ni
  mémorisation automatique des conversations. L'intention est interprétée par
  le modèle local ; ce n'est pas une authentification du locuteur.

La base est locale mais **non chiffrée** : un utilisateur ou programme ayant
accès à ce fichier peut lire les notes. Leur contenu est aussi affiché dans
la console et présent dans l'historique temporaire de la conversation locale.
Pour les sauvegarder, copier `notes.sqlite3` lorsque Jarvis est arrêté.
Une erreur de stockage (fichier corrompu, verrouillé ou inaccessible) est
signalée, jamais présentée comme une note enregistrée ou une liste vide.

## Tâches datées et programme du jour

Les notes restent du texte libre ; les tâches sont des éléments séparés avec
une date prévue. Les anciennes notes sont conservées sans transformation.
Les tâches utilisent une nouvelle table dans la même base SQLite locale :
aucune dépendance, installation ni import de données supplémentaire.

Exemples, après « Salut Jarvis » ou directement à sa suite :

- « Ajoute une tâche pour aujourd'hui : acheter du café. »
- « Ajoute une tâche pour demain : appeler Lucie. »
- « Ajoute une tâche pour le trois novembre : appeler Lucie. »
- « Ajoute une tâche pour vendredi prochain : ranger le bureau. »
- « Qu'est-ce que j'ai à faire aujourd'hui ? »
- « Qu'est-ce que j'ai à faire demain ? »
- « Qu'ai-je à faire lundi ? »
- « Quelles sont mes tâches du 15/12/2026 ? »
- « Qu'ai-je à faire le 3 novembre ? »
- « Quelles sont mes tâches ? »
- « J'ai appelé Lucie. »
- « Marque la tâche 2 comme terminée. »
- « Quelles sont mes tâches terminées ? »
- « Supprime la tâche appeler Lucie. »

La consultation du jour distingue **aujourd'hui** et **en retard**, selon
la date locale du PC, même si Jarvis reste lancé à minuit. Les tâches futures
n'y figurent pas. Chaque groupe est limité à cinq résultats, avec annonce
explicite s'il en reste. La liste générale inclut les tâches futures,
ordonnées par date puis numéro ; elle lit cinq tâches à la fois et indique
le décalage à demander pour la suite.
Ces listes, ainsi que les consultations par date, ne montrent que les
tâches **restant à faire**.

Une tâche déclarée faite est marquée comme terminée **sans confirmation** si
un seul élément correspond au numéro ou à l'extrait demandé. Par exemple,
« J'ai appelé Lucie » recherche les tâches à faire contenant « Lucie »,
sans distinction de casse ou d'accents. Si plusieurs correspondent, aucune
n'est modifiée : Jarvis lit les choix avec leurs numéros et leurs dates,
puis demande le numéro. Répondre directement « 2 », sans nouveau wake word.
Une reformulation sémantique complète n'est pas garantie : en cas d'échec,
utiliser un extrait du titre ou son numéro.

La tâche n'est pas supprimée : son contenu, son échéance et un horodatage
de fin sont conservés dans la même base. L'historique des tâches terminées
est consultable sur demande, par cinq résultats, du plus récemment terminé
au plus ancien ; demander la suite avec « Les tâches terminées à partir du
décalage cinq ». Les anciennes tâches migrent automatiquement comme tâches
à faire, sans modification de leurs identifiants, dates ou contenus.
Un numéro déjà terminé ne change pas l'horodatage de fin.
Une demande de suppression reste soumise à confirmation, même pour une tâche
terminée. Pas d'achèvement groupé ni de commande de réouverture pour l'instant.

La consultation d'un autre jour utilise les mêmes dates que l'ajout et ne
lit que les tâches de ce jour, sans y ajouter les retards. La date résolue est
annoncée pour éviter toute confusion. Au-delà de cinq tâches, demander la
suite en conservant le jour : « Les tâches de demain à partir du décalage cinq. »
Le programme d'aujourd'hui conserve ses deux groupes, aujourd'hui et retards.

Les consultations des tâches sont également présentées naturellement, par
exemple « Tu dois appeler Lucie demain », tout en conservant les dates et
la distinction entre tâches du jour et retards. La reformulation ajoute un
appel au modèle local (512 tokens maximum, timeout HTTP 60 secondes).
Si elle échoue, est vide, tronquée ou demande un outil, Jarvis le signale
et lit les résultats exacts, sans relancer les outils.
Une unique date omise est réintroduite en tête par le code ; si plusieurs
dates sont présentes et que le modèle en omet, la lecture exacte est utilisée.
Ces contrôles ne prouvent pas la fidélité sémantique complète d'un résumé
généré : les résultats exacts restent affichés dans la console, et aucune
reformulation n'est enregistrée à la place du contenu original.
Pour une consultation d'un jour précis, le résumé utilise une date absolue
et ne fait pas de bilan des retards, qui ne sont pas consultés par cet outil.
Un résumé contenant « aujourd'hui », « demain », « hier » ou « retard »
dans ce contexte est refusé avec lecture des résultats exacts. Ce contrôle
est conservateur : ces mots présents dans le titre d'une tâche peuvent
aussi provoquer ce retour au texte exact.

Les dates sont résolues par Python, pas calculées par le modèle :
aujourd'hui, demain, après-demain, un jour de semaine (la prochaine occurrence,
aujourd'hui inclus), ou une date complète `JJ/MM/AAAA` / `AAAA-MM-JJ`.
Les mois français sont aussi acceptés, avec ou sans année : « le 3 novembre »,
« le trois novembre 2027 », « le premier janvier », « le vingt-et-un décembre ».
Les jours de 1 à 31 peuvent être écrits en chiffres ou en lettres, avec
espaces ou traits d'union ; l'année, si elle est indiquée, doit être en
quatre chiffres dans la transcription. Sans année, la prochaine occurrence
est retenue, **aujourd'hui inclus**. Un 29 février sans année vise le
prochain 29 février ; une date impossible comme le 31 avril est refusée.

**« Vendredi prochain » signifie le vendredi de la semaine prochaine**
(semaines du lundi au dimanche), même si un vendredi arrive cette semaine.
« Vendredi » seul conserve la prochaine occurrence, aujourd'hui inclus.
Ces règles sont communes aux ajouts et aux consultations ; Jarvis annonce
la date retenue au format `JJ/MM/AAAA`.
« Ce matin », « cet après-midi » (ou « cette après midi ») et « ce soir »
désignent également aujourd'hui, même si ce moment de la journée est déjà
passé. La tâche conserve une date seulement, sans horaire.
Les expressions floues comme « bientôt », un mois sans jour, une année
en toutes lettres ou un horaire ne sont pas interprétés.
Le contenu doit provenir de la transcription et l'expression de date doit
figurer dans la demande ou sa réponse de suivi. Une date inventée par le
modèle n'est pas enregistrée : Jarvis demande une précision. Après une
question de date, répondre par exemple « demain », sans nouveau wake word.
Les variantes « trois novembre » et « 3 novembre » sont équivalentes pour
ce contrôle, mais omettre l'année fournie ou « prochain » est refusé.
La consultation par date vérifie aussi la provenance de l'expression.

La suppression d'une tâche suit les mêmes règles que celle d'une note :
identification unique, relecture du contenu et de la date, confirmation
vocale obligatoire. Un élément changé ou disparu pendant la confirmation
n'est pas annoncé comme supprimé par cette demande.

Il n'y a **ni rappel automatique, ni notification**.
Une tâche passée reste dans les retards jusqu'à son achèvement ou sa suppression.
Une date ancienne peut être saisie explicitement. Les limites de
confidentialité et de sauvegarde des notes s'appliquent aussi aux tâches.

## Minuteurs locaux

Jarvis gère des minuteurs **en mémoire** (sans confirmation, sans persistance
sur disque et sans nouvelle dépendance). Exemples après « Salut Jarvis » :

- « Mets un minuteur de 10 minutes pour les pâtes. »
- « Lance un minuteur de 30 secondes. »
- « Combien de temps reste-t-il sur le minuteur pâtes ? »
- « Quels minuteurs sont en cours ? »
- « Annule le minuteur pâtes. » / « Annule tous les minuteurs. »

La durée est validée entre **1 seconde et 24 heures** (entier en secondes),
avec un maximum de **10 minuteurs simultanés** et un libellé optionnel jusqu'à
80 caractères. En cas d'ambiguïté lors d'une annulation, Jarvis liste les
minuteurs correspondants avec leur numéro et demande « Lequel voulez-vous
annuler ? » (écoute de suivi directe, sans nouveau wake word).

À l'échéance, Jarvis joue un bref carillon dédié généré en mémoire
(`TIMER_SOUND_VOLUME` dans [config.py](src/jarvis/config.py)) puis annonce le
minuteur terminé par synthèse vocale. Si Jarvis est en veille ou en pause micro
dans la barre système, l'alerte se déclenche proprement sans ouvrir ni laisser
ouvert le microphone ; si une commande est déjà en cours, l'annonce passe
juste après la fin du tour. Tous les minuteurs en cours sont annulés à la
fermeture de Jarvis.

## Écoute vocale

### Réponses courtes par défaut

Pas besoin de détecter un jeu ni d'activer un mode : les actions réussies
ont une réponse concise. Pour la lecture, Jarvis dit « Commande pause envoyée »
ou « Commande morceau suivant envoyée », sans prétendre avoir vérifié l'effet
sur le lecteur. Pour un réglage par application, il indique la cible sans
réciter toutes ses sessions. Si une session reste muette malgré le réglage
de niveau, l'avertissement est conservé. Le volume général conserve son
pourcentage, déjà court ; une consultation du volume garde tous les niveaux.
Les consultations de notes/tâches gardent leur présentation naturelle.
Un résultat non reconnu n'est pas raccourci, pour ne pas masquer une erreur.

Vous pouvez dire directement **« Salut Jarvis, quelle heure est-il ? »** ou
**« Salut Jarvis, prends une note : acheter du café. »**, sans attendre de
réponse intermédiaire. L'invite parlée « Je vous écoute » est supprimée.
Vous pouvez aussi dire simplement **« Jarvis, baisse le son. »** :
les deux modèles écoutent le même flux, avec un seuil de 0,5 et une patience
de deux fenêtres chacun. Un verrou commun empêche une double activation ;
il se réarme après cinq fenêtres où les deux scores bruts sont au plus à 0,3.
Les deux fichiers ONNX sont obligatoires au démarrage. Accepter deux modèles
peut augmenter les faux réveils : leur fiabilité doit être vérifiée au micro.
Le diagnostic audio utilise le même verrou commun et affiche le maximum
des scores bruts des deux modèles, pas un score séparé par modèle.

Un seul flux micro couvre le wake word et la demande. Les trois dernières
secondes sont conservées dans un tampon circulaire en mémoire ; à la
détection, ce tampon est récupéré, un bref carillon non bloquant (~110 ms,
généré en mémoire) confirme la détection et l'enregistrement continue sans
fermeture du microphone. Ce signal est activable et réglable via
`WAKE_SOUND_ENABLED` et `WAKE_SOUND_VOLUME` dans [config.py](src/jarvis/config.py) ;
un échec de lecture du carillon est journalisé sans interrompre la commande.
Le gain wake word (`WAKE_WORD_GAIN`, `1.0` par défaut, surchargeable via
`JARVIS_WAKE_WORD_GAIN` entre `1` et `8`) sert uniquement au détecteur ; Whisper
reçoit toujours l'audio original non amplifié.

Une fenêtre de grâce de trois secondes après la détection laisse le temps de
faire une courte pause avant de commencer à parler (et referme le micro au bout
de 3 s si seul le réveil a été prononcé). Dès que la parole de la demande est
confirmée après un bref établissement de 140 ms (isolant le carillon et la fin
du mot d'activation), la fin de phrase devient adaptative sans attendre ces
3 secondes : **0,8 seconde** de silence suffit pour une commande courte (`<= 2 s`
de parole voisée) et **1,0 seconde** au-delà (notes ou dictées longues), avec
filtrage des micro-bruits isolés de 20 ms. La capture reste limitée à 20 secondes,
tampon compris.

Whisper transcrit l'ensemble (guidé par `initial_prompt="Salut Jarvis."`). Le
préfixe « Salut Jarvis » ou « Jarvis » est retiré uniquement en tête du texte
(y compris en cas de répétition consécutive), avec les variantes phonétiques
observées « Jarvisse », « Jervis », « Jarvie », « Gervis », « J'ai revis » et
« Gervais » (suivi d'une ponctuation). Une transcription contenant seulement ce
préfixe revient en veille sans appel au modèle. Une variante non reconnue ou des
paroles précédant le wake word dans le tampon peuvent nécessiter de répéter la
demande.

Quand la réponse de Jarvis se termine par un point d'interrogation, il écoute
une seule fois la réponse, sans nouveau mot d'activation : attente de parole
de 10 secondes maximum, arrêt après **0,9 seconde** de silence (et **0,6 seconde**
lors d'une confirmation « oui » / « non »), capture de 20 secondes maximum. Cette
capture et celle des confirmations restent distinctes du réveil. Sans parole
détectée, il revient silencieusement en veille.

Une capture audio incomplète (débordement du tampon) est signalée et la commande
peut être répétée. Les commandes de sortie ne sont reconnues que lorsqu'elles
correspondent à une phrase complète, comme « arrête-toi » ou « exit ».

Le microphone est fermé avant la réponse de Jarvis : cette évolution ne permet
pas de l'interrompre pendant qu'il parle. Aucun audio n'est sauvegardé sur
disque. Le filtre de parole reste inchangé ; une voix très faible peut encore
être considérée comme du silence.

## Vérifications

Tests unitaires, sans service ni matériel requis (les tests d'intégration
restent ignorés par défaut) :

```powershell
uv run --offline --no-sync python -m unittest discover -s tests -v
```

Tests avec modèles réels, après préparation ; les connexions réseau du
processus Python sont interdites pendant ces tests :

```powershell
$env:JARVIS_TEST_LOCAL_MODELS = "1"
uv run --offline --no-sync python -m unittest discover -s tests -p test_local_models.py -v
```

Pour inclure aussi l'orchestrateur avec Ollama réel :

```powershell
$env:JARVIS_TEST_OLLAMA = "1"
uv run --offline --no-sync python -m unittest discover -s tests -v
Remove-Item Env:\JARVIS_TEST_OLLAMA
Remove-Item Env:\JARVIS_TEST_LOCAL_MODELS
```

Le test d'orchestration autorise uniquement les connexions loopback du processus
Python. Le microphone et sa vérification sont simulés, le WAV d'entrée est
synthétique et pygame utilise une sortie virtuelle : cela ne valide ni le
microphone physique, ni les haut-parleurs, ni les vrais/faux réveils.
Les tests de notes avec Ollama utilisent des bases temporaires et ne touchent
pas aux notes personnelles. Ils vérifient le routage ajout/lecture/recherche
et l'ajout depuis une transcription Whisper d'un WAV Piper réel.
Un test supplémentaire enchaîne 30 demandes dans le même orchestrateur et
le même historique : notes, Steam, volume de Chrome, négation et pause.
Il vérifie les noms et arguments d'outils, le retrait effectif des anciens
échanges et la taille réelle des prompts. Tous les outils de ce test sont
simulés : aucune application n'est ouverte et aucun volume n'est modifié.
Un test d'expiration attend également le déchargement réel dans Ollama
après une minute de veille (marge d'attente jusqu'à 90 secondes), puis
vérifie la reprise avec l'historique et l'appel d'outil conservés.
Ne pas utiliser simultanément le même modèle dans une autre application
pendant ce test, car son utilisation peut empêcher l'expiration attendue.
Le test de capture enchaînée utilise un flux synthétique et une détection
simulée, avec Piper, le filtre de parole et Whisper réels : il ne valide pas
la précision du détecteur sur la voix de l'utilisateur.

Validation manuelle restante : couper Internet, lancer Jarvis, tester plusieurs
échanges au microphone, l'heure, une application demandée, les erreurs de
périphérique et `Ctrl+C`. Mesurer la latence à froid puis à chaud.

## Diagnostic

### Microphone et réveils manqués

Arrêter Jarvis avant le diagnostic pour ne pas partager le microphone.
Lister les périphériques ne capture aucun audio :

```powershell
uv run --offline --no-sync python -m jarvis.diagnose_audio --list-devices
uv run --offline --no-sync python -m jarvis.diagnose_audio --duration 30
```

Le diagnostic utilise les deux modèles wake word locaux, leur seuil actuel de 0,5 et
sa patience de deux fenêtres. Aucun audio n'est sauvegardé et aucun modèle
de langage n'est appelé. Pendant les cinq premières secondes, rester
silencieux ; dire ensuite « Salut Jarvis » cinq fois à volume normal, en
espaçant les essais de trois secondes ; finir par des phrases sans wake word.

Chaque seconde, la console affiche le niveau RMS et la crête en **dBFS**
(plus proche de zéro = plus fort), le taux de saturation, le score brut maximal
du wake word et la proportion de trames acceptées par le filtre de parole
utilisé pour la transcription. Ce dernier filtre ne commande pas le wake word.
Le bilan compte les réveils et les débordements audio.

Pour comparer le même protocole avec une amplification logicielle de diagnostic :

```powershell
uv run --offline --no-sync python -m jarvis.diagnose_audio --duration 30 --gain 2
```

Le gain amplifie aussi le bruit : il n'améliore pas le rapport signal/bruit et
peut saturer. Il est limité à ce diagnostic et ne modifie ni Windows ni Jarvis.
Le wake word de Jarvis utilise désormais un gain par défaut de **1,0** (sans
amplification, adapté au micro casque USB sans saturation), surchargeable au
besoin entre `1` et `8` via la variable d'environnement `JARVIS_WAKE_WORD_GAIN`
(ex. `2.5` pour un micro plus faible). Le seuil 0,5 et la patience de deux
fenêtres restent inchangés. Le gain ne s'applique pas à la capture Whisper
ni à son filtre de parole ; il ne modifie aucun réglage de volume Windows.
`--device 23`, par exemple, sélectionne un index de la liste ; les index peuvent
changer selon la machine et ne sont pas mémorisés.

Comparer les scores à volume normal, les réveils attendus et les faux réveils
avant de modifier le seuil, la patience ou le gain en production. Un faible
score peut aussi refléter les limites du modèle wake word personnalisé.
La durée est bornée à 300 secondes (hors chargement du modèle et lecture audio
éventuellement bloquée par le pilote). `Ctrl+C` ferme le flux.

En exécution normale, chaque tour affiche également une ligne `[Perf]` (visible
dans la console et dans le journal en mémoire de la barre système, bornée aux
200 derniers tours dans [metrics.py](src/jarvis/metrics.py) sans conserver
aucune transcription ni écrire sur disque) détaillant la route (`fast_path`,
`llm`, `exit`, `error`), les durées `capture` / `stt` / `llm` / `tool` / `tts`
et les tokens consommés.

### API locale de supervision (`127.0.0.1`)

Jarvis démarre un serveur HTTP local léger ([local_api.py](src/jarvis/local_api.py))
strictement lié à `127.0.0.1` sur le port `8765` par défaut (configurable via
`JARVIS_API_PORT` entre `1024` et `65535`, ou `off` pour le désactiver ; si le
port est déjà occupé, un avertissement est affiché sans bloquer l'assistant) :

- `GET /status` : état courant (`state`, `paused`), état du moteur STT
  (`backend`, `loaded`) et statut Ollama local (`/api/ps`).
- `GET /metrics` (`?limit=N`) : résumé agrégé et derniers tours numériques
  issus de [metrics.py](src/jarvis/metrics.py) (aucune transcription exposée).
- `POST /control/pause`, `POST /control/resume`, `POST /control/stop` :
  contrôle du runtime en mode barre système (requêtes avec en-tête `Host`
  non local ou `Origin` / `Sec-Fetch-Site` cross-site refusées, sans CORS).

### Comparer les modèles de compréhension

Le comparatif utilise des demandes synthétiques en français, sans consulter
les notes personnelles ni exécuter les outils. Les modèles doivent être déjà
installés dans Ollama ; le comparatif ne télécharge rien :

```powershell
uv run --offline --no-sync python -m jarvis.benchmark_models --models llama3.2:latest qwen3:8b --repeats 2
```

Il vérifie le routage vers les 8 outils, leurs arguments et l'absence d'appel
dans les cas négatifs, puis affiche la médiane des durées, le maximum
(chargement inclus), les tokens/débit et la VRAM occupée via `/api/ps`
lorsqu'elle est disponible. Les demandes de conversation exigent seulement une réponse
non vide sans outil : ce n'est pas une évaluation sémantique complète.
La température est à zéro, la graine à 42 et `think=False` désactive le mode
réflexion pour ce comparatif vocal. Chaque appel est limité à 512 tokens.
Un échec de cas ou une erreur retourne un code de sortie non nul.

- **Modèle absent ou vide :** relancer la préparation explicite. Pour un
  modèle corrompu non vide, déplacer le fichier concerné hors du répertoire
  des modèles puis relancer la préparation ; ne pas effacer tout le cache.
- **Ollama inaccessible :** vérifier qu'il est lancé sur le port local 11434.
  Modèle absent : exécuter explicitement `ollama pull qwen3:8b`.
- **Modèle distant refusé :** utiliser le modèle local prévu, pas un modèle
  Ollama relayé vers le cloud.
- **Microphone/sortie indisponible :** vérifier les périphériques par défaut
  et les autorisations microphone Windows.
- **Avertissement CUDA d'OpenWakeWord :** la version installée demande aussi
  ce fournisseur, mais utilise le CPU disponible ; l'avertissement n'indique
  pas à lui seul un échec.

## Licences des voix

Le moteur [Piper](https://github.com/OHF-Voice/piper1-gpl) est sous GPL-3.0.
Les modèles ont leurs propres conditions : la
[fiche Siwis](https://huggingface.co/rhasspy/piper-voices/blob/main/fr/fr_FR/siwis/medium/MODEL_CARD)
mentionne le jeu de données [SIWIS](https://datashare.is.ed.ac.uk/handle/10283/2353)
sous CC-BY 4.0, et un affinage depuis la voix Lessac. Vérifier les conditions
du moteur et des modèles, et conserver les attributions nécessaires avant
une redistribution de Jarvis avec ces composants.
