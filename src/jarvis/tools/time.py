from datetime import datetime

def get_current_time() -> str:
    """
    Retourne l'heure actuelle de l'ordinateur.

    Returns:
        L'heure actuelle au format HH:MM.
    """
    return datetime.now().strftime("%H:%M")