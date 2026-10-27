# État du projet Jarvis

Dernière vérification : **26 octobre 2026**.

## Règles de suivi

Mettre ce document à jour à la fin de chaque tâche importante : relire les
fichiers concernés, noter les changements réellement effectués, les commandes
de validation exécutées et les limites restantes. Ne pas transformer une
recommandation en fonctionnalité réalisée.

Les mentions « implémenté » et « testé automatiquement » ne signifient pas
« validé sur le microphone et les services réels ». Une validation manuelle
doit préciser son scénario et son résultat ; aucune n'est attestée ici.

## Architecture et technologies

Projet Python pour Windows, organisé sous [src/jarvis](src/jarvis/).
Python requis : `>=3.14`, selon [pyproject.toml](pyproject.toml).
Gestion du projet avec `uv`, dépendances verrouillées dans [uv.lock](uv.lock),
point d'entrée `jarvis = jarvis.main:main`.

| Responsabilité | Module | Technologie et configuration actuelle |
|---|---|---|
| Orchestration synchrone et conversation | [main.py](src/jarvis/main.py) | Ollama, modèle `llama3.2:latest`, historique en mémoire |
| Mot d'activation | [wake_word.py](src/jarvis/voice/wake_word.py) | OpenWakeWord, modèle ONNX `Salut_Jarvisse_20260601_005854.onnx` |
| Capture et transcription | [speech_to_text.py](src/jarvis/voice/speech_to_text.py) | sounddevice, NumPy, SciPy ; faster-whisper `small`, CPU, `int8`, français, `beam_size=5` |
| Détection de parole | [voice_activity.py](src/jarvis/voice/voice_activity.py) | WebRTC VAD mode 1 et filtre RMS à 50 |
| Synthèse et lecture | [text_to_speech.py](src/jarvis/voice/text_to_speech.py) | edge-tts, voix `fr-FR-HenriNeural`, pygame-ce ; synthèse dépendante du réseau |
| Outils Windows | [application.py](src/jarvis/tools/application.py) | pywin32/COM, raccourcis du menu Démarrer, `os.startfile` |
| Heure et sortie de Jarvis | [time.py](src/jarvis/tools/time.py), [shutdown.py](src/jarvis/tools/shutdown.py) | Bibliothèque standard |

`av` est également déclaré dans les dépendances, avec la contrainte `<19`.
Les modèles Whisper et OpenWakeWord sont chargés au premier besoin et conservés
en mémoire ; pygame initialise son mixer au premier appel à `speak`.

## Fonctionnalités implémentées

- Cycle : attente de « Salut Jarvis » → invite « Je vous écoute » → capture →
  transcription → traitement local de la sortie ou requête Ollama → outils
  éventuels → réponse vocale → retour en veille.
- Mot d'activation : audio mono à 16 kHz, blocs de 1 280 échantillons (80 ms),
  seuil de 0,5 et `patience=2` transmis à OpenWakeWord. Après déclenchement, le
  réarmement exige cinq scores bruts consécutifs `<=0,3` (400 ms d'audio reçu).
- Capture STT : blocs de 320 échantillons (20 ms), pré-buffer de 500 ms,
  confirmation de parole sur trois blocs, arrêt après 1,5 seconde de silence.
  Attente initiale limitée à 10 secondes d'audio et fichier enregistré limité
  à 20 secondes d'audio, pré-buffer compris.
- Absence de parole : retour `None`, sans transcription ni appel Ollama.
  Une transcription vide ne déclenche pas Ollama.
- Deux outils exposés au modèle : ouverture d'application et heure courante.
  Les résultats sont renvoyés à Ollama ; les noms inconnus et exceptions
  d'outils produisent un résultat d'erreur.
- Sortie de Jarvis par phrase complète normalisée, notamment `exit`,
  « arrête-toi », « quitte Jarvis » et « au revoir ». Ce module n'arrête pas Windows.
- Gestion partielle des erreurs : capture débordée et certaines erreurs STT
  permettent une nouvelle tentative ; `PortAudioError` ou `WakeWordError`
  arrêtent la boucle avec un message console. Les exceptions d'inférence du
  callback wake word sont remontées au thread principal.
- `RequestError` et `ResponseError` d'Ollama sont signalées ; le tour concerné
  est retiré de l'historique. La TTS affiche ses erreurs et retourne un booléen.

Statut global : **prototype implémenté avec tests simulés ; validation de bout
en bout sur matériel et services réels encore nécessaire**.

## Dernières modifications réalisées

Les changements suivants sont présents dans le code vérifié :

1. Intégration de l'attente du wake word avant chaque capture et ajout de
   l'invite vocale avant ouverture du flux STT.
2. Remplacement du cooldown local par la validation OpenWakeWord et un
   réarmement après scores bas ; extraction de `WakeWordGate` testable.
3. Chargement différé des modèles et initialisation différée du mixer.
4. Limites de capture, erreur explicite de débordement et traitement de `None`.
5. Gestion de certaines erreurs microphone, STT, Ollama et du callback wake word.
6. Reconnaissance des commandes de sortie par phrase entière plutôt que
   sous-chaîne.
7. Extension des tests à cinq fichiers ; documentation des limites d'écoute
   dans [README.md](README.md).
8. Création du présent suivi, sans modification du code applicatif.

## Tests exécutés et preuves

### Exécution du 26 octobre 2026

Commande réellement exécutée à la racine :

```powershell
uv run --no-sync python -m unittest discover -s tests -v
```

**Résultat : 15 tests exécutés, 15 réussis, aucun échec ni erreur.**
L'option `--no-sync` utilise l'environnement existant sans synchronisation
des dépendances. Les sorties accentuées sont mal rendues dans le terminal
de cette exécution, sans faire échouer les tests.

| Fichier | Nombre | Ce que les tests vérifient |
|---|---:|---|
| [test_main.py](tests/test_main.py) | 4 | Ordre réveil/invite/capture, transcription vide, capture absente, reprise après une `RequestError` Ollama simulée et retrait du tour échoué |
| [test_wake_word.py](tests/test_wake_word.py) | 5 | Porte logique de réarmement, score haut maintenu, nouveau déclenchement, paramètres transmis au modèle simulé, propagation d'une erreur du callback |
| [test_speech_to_text.py](tests/test_speech_to_text.py) | 3 | Absence de parole, débordement, nombre d'échantillons maximal sauvegardé, avec limites réduites et écriture simulée |
| [test_shutdown.py](tests/test_shutdown.py) | 2 | Phrases de sortie complètes et absence de correspondance dans certaines autres phrases |
| [test_text_to_speech.py](tests/test_text_to_speech.py) | 1 | Initialisation du mixer à l'appel et retour `False` si le runner asynchrone simulé échoue |

### Limites de ces preuves

- Aucun enregistrement réel, modèle ONNX/Whisper réel, appel réseau Ollama/TTS
  ou lancement d'application n'est exercé par cette suite.
- Le test du pic wake word fournit directement un score déjà filtré de zéro
  à `WakeWordGate` : il ne valide pas le filtrage OpenWakeWord lui-même.
- Le simulateur de `patience` accepte `all(recent_scores)` même avec un seul
  score. Son test d'intégration peut donc déclencher dès le premier bloc ;
  il vérifie les paramètres, mais pas l'exigence de deux blocs.
- Les erreurs PortAudio et STT dans la boucle principale, la sortie par
  interruption clavier, les appels d'outils, l'arrêt STT sur silence et le
  nettoyage TTS ne sont pas couverts directement.
- Aucune mesure de couverture ou de performance n'a été réalisée.

Lors de la tâche précédente, `compileall` et `git diff --check` ont réussi.
Les diagnostics Pylance consultés n'avaient pas d'erreur, mais comportaient
des paramètres inutilisés. Ces vérifications ne sont pas présentées comme
réexécutées lors de la création de ce document.

## Problèmes connus et limites confirmées

- **Gestion d'erreurs incomplète** : la boucle n'intercepte explicitement
  que `RequestError`/`ResponseError` pour Ollama. Les erreurs de transport
  réelles et les autres exceptions doivent être caractérisées et testées.
  L'absence du modèle wake word lève `FileNotFoundError` hors des exceptions
  traitées dans `main`. Aucun traitement explicite de `KeyboardInterrupt`.
- **Échecs TTS peu exploitables** : `speak` retourne un booléen ignoré par
  `main`; une erreur de nettoyage n'annule pas nécessairement un succès.
  Certaines erreurs de suppression du MP3 temporaire sont ignorées.
- **Contexte après actions** : supprimer le tour Ollama après une erreur ne
  peut pas annuler une application déjà ouverte par un outil. L'historique
  pourrait perdre la trace d'une action effectuée avant cette erreur.
- **Boucles non bornées partout** : historique conversationnel et boucle
  d'appels d'outils sans limite applicative explicite ; les limites STT
  comptent l'audio reçu, pas un délai mural indépendant d'une lecture bloquée.
- **Audio discontinu** : le microphone wake word se ferme avant l'invite TTS ;
  le microphone STT s'ouvre ensuite. Le pré-buffer STT ne récupère pas une
  commande prononcée pendant cette transition. Le modèle wake word conserve
  son contexte et ne reçoit pas d'audio pendant la réponse.
- **Actions Windows** : première correspondance partielle dans les raccourcis,
  sans clarification d'ambiguïté ni confirmation imposée par le code.
  La consigne de demande explicite est une description d'outil, pas un contrôle
  d'autorisation indépendant du modèle. Aucun outil destructif n'est exposé.
- **Confidentialité** : la dernière capture est écrite dans `voice/test.wav`,
  relatif au répertoire de lancement et remplacée à chaque commande. La TTS
  dépend d'un service distant ; Jarvis n'est pas entièrement hors ligne.
- **Paramètres et documentation** : réglages principalement dans le code ;
  le README explique l'écoute mais pas encore l'installation complète,
  les modèles requis ou les procédures de diagnostic.

## Vérifications manuelles restantes

À effectuer et consigner avant de déclarer la fiabilité réelle validée :

1. Mesurer vrais réveils et faux positifs dans le calme puis avec bruit ambiant,
   relever les scores et vérifier une nouvelle invocation après réarmement.
2. Tester des commandes après l'invite, puis immédiatement après le wake word ;
   documenter les pertes éventuelles au changement de flux.
3. Vérifier 10 secondes sans parole, arrêt sur silence et capture maximale ;
   mesurer la latence totale et le coût du premier chargement Whisper.
4. Tester microphone absent/déconnecté, sortie audio indisponible, TTS sans
   réseau, Ollama arrêté ou modèle absent, et interruption clavier.
5. Tester heure courante, ouverture d'une application demandée et nom ambigu ;
   vérifier qu'une panne après appel d'outil ne conduit pas à répéter l'action.
6. Confirmer les phrases de sortie sur de vraies transcriptions.

Aucun résultat manuel positif n'a été collecté lors de cette tâche.

## Prochaines tâches recommandées

1. **Corriger les lacunes de tests** : simulateur `patience` fidèle, séquence
   complète sans déclenchement sur pic isolé, interruption d'une séquence de
   relâchement, conservation de l'état entre deux attentes ; arrêt STT sur
   silence, débordement et fermeture des flux vérifiés.
2. **Compléter la gestion des défaillances réelles** : identifier les exceptions
   de transport Ollama installées, tester les erreurs microphone/STT/TTS dans
   l'orchestrateur, sortie clavier et modèle manquant. Préserver la trace des
   outils déjà exécutés en cas de panne.
3. **Valider au microphone avant réglages supplémentaires** : mesures de scores
   et de latence, sans hausser arbitrairement le seuil ni réécrire l'audio.
4. **Ensuite** : configuration minimale et guide d'installation, résolution
   d'applications ambiguës et protections avant nouvelles actions sensibles.
   Notes ou rappels locaux uniquement après stabilisation.

Ne pas prioriser pour l'instant une réécriture, une interface graphique, une
mémoire automatique persistante ou des commandes Windows destructives.
