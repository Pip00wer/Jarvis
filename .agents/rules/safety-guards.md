---
description: Garde-fous critiques sur les actions système Windows, les modèles ONNX et les tests.
globs: ["src/jarvis/tools/shutdown.py", "src/jarvis/ww_models/*", "tests/**/*.py"]
---
- Ne jamais modifier, renommer ou supprimer les fichiers `.onnx` dans `src/jarvis/ww_models/` sans demande explicite.
- Dans `tests/`, tout appel à `subprocess`, `os.system`, arrêt/redémarrage Windows, microphone ou sortie audio doit être impérativement mocké.
