import re
import unicodedata

from jarvis.tools.timers import MAX_DURATION_SECONDS, MIN_DURATION_SECONDS


_POLITE_SUFFIX = re.compile(
    r"(?:\s+(?:s\s+il\s+(?:te|vous)\s+plait|sil\s+(?:te|vous)\s+plait|stp|svp|merci))+$"
)

_EXACT_COMMANDS: dict[str, tuple[str, dict[str, object]]] = {
    # Heure courante
    "quelle heure est il": ("get_current_time", {}),
    "quelle heure il est": ("get_current_time", {}),
    "il est quelle heure": ("get_current_time", {}),
    "donne moi l heure": ("get_current_time", {}),
    "dis moi l heure": ("get_current_time", {}),
    # Lecture multimédia
    "pause": ("control_playback", {"action": "pause"}),
    "mets en pause": ("control_playback", {"action": "pause"}),
    "met en pause": ("control_playback", {"action": "pause"}),
    "mets la musique en pause": ("control_playback", {"action": "pause"}),
    "met la musique en pause": ("control_playback", {"action": "pause"}),
    "play": ("control_playback", {"action": "play"}),
    "reprends": ("control_playback", {"action": "play"}),
    "reprend": ("control_playback", {"action": "play"}),
    "reprends la musique": ("control_playback", {"action": "play"}),
    "reprend la musique": ("control_playback", {"action": "play"}),
    "relance la musique": ("control_playback", {"action": "play"}),
    "remets la musique": ("control_playback", {"action": "play"}),
    "remet la musique": ("control_playback", {"action": "play"}),
    "suivant": ("control_playback", {"action": "next"}),
    "suivante": ("control_playback", {"action": "next"}),
    "morceau suivant": ("control_playback", {"action": "next"}),
    "musique suivante": ("control_playback", {"action": "next"}),
    "chanson suivante": ("control_playback", {"action": "next"}),
    "passe au morceau suivant": ("control_playback", {"action": "next"}),
    "passe a la musique suivante": ("control_playback", {"action": "next"}),
    "passe a la chanson suivante": ("control_playback", {"action": "next"}),
    "precedent": ("control_playback", {"action": "previous"}),
    "precedente": ("control_playback", {"action": "previous"}),
    "morceau precedent": ("control_playback", {"action": "previous"}),
    "musique precedente": ("control_playback", {"action": "previous"}),
    "chanson precedente": ("control_playback", {"action": "previous"}),
    "reviens au morceau precedent": ("control_playback", {"action": "previous"}),
    "reviens a la musique precedente": ("control_playback", {"action": "previous"}),
    # Volume général Windows (jamais d'application ciblée ici)
    "baisse le son": ("control_volume", {"action": "change", "value": -10}),
    "baisse le volume": ("control_volume", {"action": "change", "value": -10}),
    "diminue le son": ("control_volume", {"action": "change", "value": -10}),
    "diminue le volume": ("control_volume", {"action": "change", "value": -10}),
    "monte le son": ("control_volume", {"action": "change", "value": 10}),
    "monte le volume": ("control_volume", {"action": "change", "value": 10}),
    "augmente le son": ("control_volume", {"action": "change", "value": 10}),
    "augmente le volume": ("control_volume", {"action": "change", "value": 10}),
    "coupe le son": ("control_volume", {"action": "mute"}),
    "coupe le volume": ("control_volume", {"action": "mute"}),
    "mute": ("control_volume", {"action": "mute"}),
    "mets en muet": ("control_volume", {"action": "mute"}),
    "met en muet": ("control_volume", {"action": "mute"}),
    "retablis le son": ("control_volume", {"action": "unmute"}),
    "retabli le son": ("control_volume", {"action": "unmute"}),
    "retablis le volume": ("control_volume", {"action": "unmute"}),
    "remets le son": ("control_volume", {"action": "unmute"}),
    "remet le son": ("control_volume", {"action": "unmute"}),
    "unmute": ("control_volume", {"action": "unmute"}),
    "reactive le son": ("control_volume", {"action": "unmute"}),
    "quel est le volume": ("control_volume", {"action": "get"}),
    "quel est le volume actuel": ("control_volume", {"action": "get"}),
    "niveau du volume": ("control_volume", {"action": "get"}),
    "reduis le son de moitie": ("control_volume", {"action": "scale", "value": 0.5}),
    "reduis le volume de moitie": ("control_volume", {"action": "scale", "value": 0.5}),
    "baisse le son de moitie": ("control_volume", {"action": "scale", "value": 0.5}),
    "baisse le volume de moitie": ("control_volume", {"action": "scale", "value": 0.5}),
    "reduis le son d un quart": ("control_volume", {"action": "scale", "value": 0.75}),
    "reduis le volume d un quart": ("control_volume", {"action": "scale", "value": 0.75}),
    "mets le son au quart": ("control_volume", {"action": "scale", "value": 0.25}),
    "mets le volume au quart": ("control_volume", {"action": "scale", "value": 0.25}),
    "met le volume au quart": ("control_volume", {"action": "scale", "value": 0.25}),
    "double le son": ("control_volume", {"action": "scale", "value": 2}),
    "double le volume": ("control_volume", {"action": "scale", "value": 2}),
    # Minuteurs simples
    "quels minuteurs sont en cours": ("manage_timer", {"action": "status"}),
    "liste mes minuteurs": ("manage_timer", {"action": "status"}),
    "annule tous les minuteurs": ("manage_timer", {"action": "cancel_all"}),
    "supprime tous les minuteurs": ("manage_timer", {"action": "cancel_all"}),
}

_VOLUME_SET_RE = re.compile(
    r"^(?:mets?|regle)\s+le\s+(?:son|volume)\s+a\s+(\d{1,3})\s*(?:%|pour\s*cent|pourcent)?$"
)
_VOLUME_DOWN_RE = re.compile(
    r"^(?:baisse|diminue)\s+le\s+(?:son|volume)\s+de\s+(\d{1,3})\s*(?:%|points?|pour\s*cent|pourcent)?$"
)
_VOLUME_UP_RE = re.compile(
    r"^(?:monte|augmente)\s+le\s+(?:son|volume)\s+de\s+(\d{1,3})\s*(?:%|points?|pour\s*cent|pourcent)?$"
)
_TIMER_START_RE = re.compile(
    r"^(?:mets?|lance|demarre)\s+un\s+minuteur\s+de\s+(\d{1,5})\s+(secondes?|minutes?|heures?)$"
)

_UNIT_SECONDS = {
    "seconde": 1, "secondes": 1,
    "minute": 60, "minutes": 60,
    "heure": 3600, "heures": 3600,
}


def normalize_command(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.casefold())
    ascii_like = "".join(
        ch for ch in decomposed if not unicodedata.combining(ch)
    )
    cleaned = re.sub(r"['’\-.,!?;:…«»\"()]+", " ", ascii_like)
    normalized = " ".join(cleaned.split())
    return _POLITE_SUFFIX.sub("", normalized).strip()


def match_fast_path(user_input: str) -> tuple[str, dict[str, object]] | None:
    """
    Associe une commande vocale courte et non ambiguë à un outil local sans appel LLM.

    Retourne ``(function_name, arguments)`` uniquement sur correspondance exacte de
    toute la phrase normalisée ; retourne ``None`` pour toute négation, question
    ouverte, application ciblée ou formulation incertaine afin de déléguer au LLM.
    """
    if not isinstance(user_input, str) or not user_input.strip():
        return None
    normalized = normalize_command(user_input)
    if not normalized:
        return None

    exact = _EXACT_COMMANDS.get(normalized)
    if exact is not None:
        name, arguments = exact
        return name, dict(arguments)

    match = _VOLUME_SET_RE.fullmatch(normalized)
    if match:
        value = int(match.group(1))
        if 0 <= value <= 100:
            return "control_volume", {"action": "set", "value": value}
        return None

    match = _VOLUME_DOWN_RE.fullmatch(normalized)
    if match:
        value = int(match.group(1))
        if 1 <= value <= 100:
            return "control_volume", {"action": "change", "value": -value}
        return None

    match = _VOLUME_UP_RE.fullmatch(normalized)
    if match:
        value = int(match.group(1))
        if 1 <= value <= 100:
            return "control_volume", {"action": "change", "value": value}
        return None

    match = _TIMER_START_RE.fullmatch(normalized)
    if match:
        duration = int(match.group(1)) * _UNIT_SECONDS[match.group(2)]
        if MIN_DURATION_SECONDS <= duration <= MAX_DURATION_SECONDS:
            return "manage_timer", {"action": "start", "duration_seconds": duration}
        return None

    return None
