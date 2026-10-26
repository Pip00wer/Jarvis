# Jarvis

## Écoute vocale

Après le mot d'activation, Jarvis attend jusqu'à 10 secondes qu'une parole
commence. L'enregistrement s'arrête après 1,5 seconde de silence ou au bout de
20 secondes au maximum. Si aucune parole n'est détectée, Jarvis revient en
veille sans lancer la transcription.

Une capture audio incomplète (débordement du tampon) est signalée et la commande
peut être répétée. Les commandes de sortie ne sont reconnues que lorsqu'elles
correspondent à une phrase complète, comme « arrête-toi » ou « exit ».
