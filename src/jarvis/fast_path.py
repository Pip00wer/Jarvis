import re
import unicodedata

from jarvis.tools.notes import MAX_NOTE_LENGTH
from jarvis.tools.timers import MAX_DURATION_SECONDS, MAX_LABEL_LENGTH, MIN_DURATION_SECONDS


_POLITE_SUFFIX = re.compile(
    r"(?:\s+(?:s\s+il\s+(?:te|vous)\s+plait|sil\s+(?:te|vous)\s+plait|stp|svp|merci))+$"
)
_RAW_POLITE_SUFFIX = re.compile(
    r"(?:[\s,;]+(?:s['’]?\s*il\s+(?:te|vous)\s+pla[îi]t|sil\s+(?:te|vous)\s+pla[îi]t|stp|svp|merci))[\s.!?…]*$",
    re.IGNORECASE,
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
    r"^(?:mets?|lance|demarre)\s+un\s+minuteur\s+(?:de|d)\s+(.+?)"
    r"(?:\s+(?:pour|appele|nomme)\s+(.+))?$"
)
_TIMER_CANCEL_RE = re.compile(
    r"^(?:annule|supprime|arrete|stoppe)\s+le\s+minuteur\s+"
    r"(?:(?:de|des|du|pour|numero|n)\s+)?(.+)$"
)
_TIMER_DURATION_UNIT_RE = re.compile(
    r"^(.+?)\s+(secondes?|minutes?|heures?)(?:\s+et\s+demie?)?$"
)

_APP_VOLUME_GET_RE = re.compile(
    r"^quel\s+est\s+le\s+(?:son|volume)\s+(?:de|d|pour)\s+(.+)$"
)
_APP_VOLUME_MUTE_RE = re.compile(
    r"^(?:coupe|mute)\s+le\s+(?:son|volume)\s+(?:de|d|pour)\s+(.+)$"
)
_APP_VOLUME_UNMUTE_RE = re.compile(
    r"^(?:retablis?|remets?|reactive)\s+le\s+(?:son|volume)\s+(?:de|d|pour)\s+(.+)$"
)
_APP_VOLUME_SET_RE = re.compile(
    r"^(?:mets?|regle)\s+le\s+(?:son|volume)\s+(?:de|d|pour)\s+(.+?)\s+a\s+(\d{1,3})"
    r"\s*(?:%|pour\s*cent|pourcent)?$"
)
_APP_VOLUME_SCALE_HALF_RE = re.compile(
    r"^(?:reduis?|baisse)\s+le\s+(?:son|volume)\s+(?:de|d|pour)\s+(.+?)\s+de\s+moitie$"
)
_APP_VOLUME_SCALE_THREE_QUARTERS_RE = re.compile(
    r"^(?:reduis?|baisse)\s+le\s+(?:son|volume)\s+(?:de|d|pour)\s+(.+?)\s+d\s+un\s+quart$"
)
_APP_VOLUME_SCALE_QUARTER_RE = re.compile(
    r"^(?:mets?|regle)\s+le\s+(?:son|volume)\s+(?:de|d|pour)\s+(.+?)\s+au\s+quart$"
)
_APP_VOLUME_SCALE_DOUBLE_RE = re.compile(
    r"^double\s+le\s+(?:son|volume)\s+(?:de|d|pour)\s+(.+)$"
)
_APP_VOLUME_CHANGE_EXPLICIT_RE = re.compile(
    r"^(baisse|diminue|monte|augmente)\s+le\s+(?:son|volume)\s+(?:de|d|pour)\s+(.+?)\s+de\s+"
    r"(\d{1,3}|vin)\s*(?:%|points?|pour\s*cent|pourcent)?$"
)
_APP_VOLUME_CHANGE_DEFAULT_RE = re.compile(
    r"^(baisse|diminue|monte|augmente)\s+le\s+(?:son|volume)\s+(?:de|d|pour)\s+(.+)$"
)

_RAW_NOTE_PREFIX_RE = re.compile(
    r"^(?:(?:prends?\s+(?:une\s+|en\s+)?note|ajoute\s+une\s+note|[eé]cris\s+une\s+note)"
    r"(?:\s*[:,]\s*|\s+(?![:,]))|note\s*[:,]\s*)(.+)$",
    re.IGNORECASE | re.DOTALL,
)
_OPEN_APP_RE = re.compile(r"^(?:ouvres?|lance|demarre)\s+(.+)$")
_RAW_OPEN_APP_RE = re.compile(
    r"^(?:ouvres?|lance|d[eé]marre)\s+(.+?)[.!?\s…]*$",
    re.IGNORECASE,
)

_GUARDRAIL_RE = re.compile(
    r"\b(?:ne|pas|jamais|aucun|aucune|explique|expliquer|comment|pourquoi|quand|"
    r"combien|est ce que)\b"
)
_CONJUNCTION_RE = re.compile(r"\b(?:et|puis|ensuite|mais|car|parce|ou)\b")

_UNIT_SECONDS = {
    "seconde": 1, "secondes": 1,
    "minute": 60, "minutes": 60,
    "heure": 3600, "heures": 3600,
}

_FRENCH_UNITS = {
    "zero": 0, "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4,
    "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9, "dix": 10,
    "onze": 11, "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15,
    "seize": 16,
}
_FRENCH_TENS = {
    "vingt": 20, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60,
}
_SPECIAL_TIMER_DURATIONS = {
    "demi heure": 1800,
    "une demi heure": 1800,
    "quart d heure": 900,
    "un quart d heure": 900,
    "trois quarts d heure": 2700,
}
_NON_APP_TARGETS = {
    "windows", "systeme", "pc", "ordinateur", "general", "principal", "son", "volume", "musique",
}
_INVALID_APP_TARGETS = {
    "une application", "l application", "application", "quelque chose", "un logiciel", "logiciel",
}


def normalize_command(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.casefold())
    ascii_like = "".join(
        ch for ch in decomposed if not unicodedata.combining(ch)
    )
    cleaned = re.sub(r"['’\-.,!?;:…«»\"()]+", " ", ascii_like)
    normalized = " ".join(cleaned.split())
    return _POLITE_SUFFIX.sub("", normalized).strip()


def _strip_raw_polite_suffix(text: str) -> str:
    cleaned = text.strip()
    while True:
        updated = _RAW_POLITE_SUFFIX.sub("", cleaned).strip()
        if updated == cleaned:
            return updated
        cleaned = updated


def _parse_french_number(raw: str) -> int | None:
    text = " ".join(raw.split())
    if not text:
        return None
    if text.isdigit():
        return int(text)
    if text in _FRENCH_UNITS:
        return _FRENCH_UNITS[text]
    if text == "cent":
        return 100

    tokens = text.split()
    if tokens == ["dix", "sept"]:
        return 17
    if tokens == ["dix", "huit"]:
        return 18
    if tokens == ["dix", "neuf"]:
        return 19
    if tokens[0] in _FRENCH_TENS:
        base = _FRENCH_TENS[tokens[0]]
        if len(tokens) == 1:
            return base
        rest = tokens[1:]
        if rest[0] == "et":
            rest = rest[1:]
        if not rest:
            return None
        sub = _parse_french_number(" ".join(rest))
        if sub is None or sub >= 20 or (base < 60 and sub >= 10):
            return None
        return base + sub
    if len(tokens) >= 2 and tokens[0] == "quatre" and tokens[1] in {"vingt", "vingts"}:
        if len(tokens) == 2:
            return 80
        sub = _parse_french_number(" ".join(tokens[2:]))
        if sub is None or sub >= 20:
            return None
        return 80 + sub
    return None


def _parse_timer_duration(raw_duration: str) -> int | None:
    text = " ".join(raw_duration.split())
    if text in _SPECIAL_TIMER_DURATIONS:
        return _SPECIAL_TIMER_DURATIONS[text]
    match = _TIMER_DURATION_UNIT_RE.fullmatch(text)
    if not match:
        return None
    number = _parse_french_number(match.group(1))
    if number is None:
        return None
    unit = match.group(2)
    duration = number * _UNIT_SECONDS[unit]
    if text.endswith((" et demi", " et demie")) and unit in {"heure", "heures"}:
        duration += 1800
    if MIN_DURATION_SECONDS <= duration <= MAX_DURATION_SECONDS:
        return duration
    return None


def _clean_raw_tail(user_input: str, marker_pattern: str) -> str | None:
    stripped = _strip_raw_polite_suffix(user_input)
    stripped = re.sub(r"[.!?…]+$", "", stripped).strip()
    match = re.search(marker_pattern, stripped, re.IGNORECASE)
    if not match:
        return None
    value = " ".join(match.group(1).split()).strip(" \"'«»")
    return value or None


def _is_valid_app_name(normalized_app: str, raw_app: str) -> bool:
    if not normalized_app or len(raw_app) > 120:
        return False
    if any(ch in raw_app for ch in "\\/:"):
        return False
    if normalized_app in _NON_APP_TARGETS or normalized_app in _INVALID_APP_TARGETS:
        return False
    if _GUARDRAIL_RE.search(normalized_app) or _CONJUNCTION_RE.search(normalized_app):
        return False
    return True


def _match_note(user_input: str) -> tuple[str, dict[str, object]] | None:
    raw = _strip_raw_polite_suffix(user_input)
    match = _RAW_NOTE_PREFIX_RE.fullmatch(raw)
    if not match:
        return None
    content = " ".join(match.group(1).split())
    if not content or not re.search(r"[^\W_]|[\d]", content) or len(content) > MAX_NOTE_LENGTH:
        return None
    return "manage_notes", {"action": "add", "content": content}


def _match_timer(normalized: str, user_input: str) -> tuple[str, dict[str, object]] | None:
    start_match = _TIMER_START_RE.fullmatch(normalized)
    if start_match:
        duration = _parse_timer_duration(start_match.group(1))
        if duration is None:
            return None
        arguments: dict[str, object] = {"action": "start", "duration_seconds": duration}
        raw_label_norm = start_match.group(2)
        if raw_label_norm:
            if _GUARDRAIL_RE.search(raw_label_norm):
                return None
            label = _clean_raw_tail(
                user_input,
                r"\b(?:pour|appel[eé]|nomm[eé])\s+(.+)$",
            ) or raw_label_norm
            if len(label) > MAX_LABEL_LENGTH:
                return None
            arguments["label"] = label
        return "manage_timer", arguments

    cancel_match = _TIMER_CANCEL_RE.fullmatch(normalized)
    if cancel_match:
        target_norm = cancel_match.group(1).strip()
        if not target_norm or _GUARDRAIL_RE.search(target_norm) or _CONJUNCTION_RE.search(target_norm):
            return None
        label = _clean_raw_tail(
            user_input,
            r"\b(?:annule|supprime|arr[eê]te|stoppe)\s+le\s+minuteur\s+"
            r"(?:(?:de|des|du|pour|num[eé]ro|n[°o]?)\s+)?(.+)$",
        ) or target_norm
        if len(label) > MAX_LABEL_LENGTH:
            return None
        return "manage_timer", {"action": "cancel", "label": label}

    return None


def _match_app_volume(normalized: str) -> tuple[str, dict[str, object]] | None:
    def _build(app_norm: str, action: str, value: float | None = None) -> tuple[str, dict[str, object]] | None:
        if not _is_valid_app_name(app_norm, app_norm):
            return None
        args: dict[str, object] = {"app_name": app_norm, "action": action}
        if value is not None:
            args["value"] = value
        return "control_app_volume", args

    if match := _APP_VOLUME_GET_RE.fullmatch(normalized):
        return _build(match.group(1).strip(), "get")
    if match := _APP_VOLUME_MUTE_RE.fullmatch(normalized):
        return _build(match.group(1).strip(), "mute")
    if match := _APP_VOLUME_UNMUTE_RE.fullmatch(normalized):
        return _build(match.group(1).strip(), "unmute")
    if match := _APP_VOLUME_SET_RE.fullmatch(normalized):
        value = int(match.group(2))
        if 0 <= value <= 100:
            return _build(match.group(1).strip(), "set", value)
        return None
    if match := _APP_VOLUME_SCALE_HALF_RE.fullmatch(normalized):
        return _build(match.group(1).strip(), "scale", 0.5)
    if match := _APP_VOLUME_SCALE_THREE_QUARTERS_RE.fullmatch(normalized):
        return _build(match.group(1).strip(), "scale", 0.75)
    if match := _APP_VOLUME_SCALE_QUARTER_RE.fullmatch(normalized):
        return _build(match.group(1).strip(), "scale", 0.25)
    if match := _APP_VOLUME_SCALE_DOUBLE_RE.fullmatch(normalized):
        return _build(match.group(1).strip(), "scale", 2)
    if match := _APP_VOLUME_CHANGE_EXPLICIT_RE.fullmatch(normalized):
        raw_value = match.group(3)
        value = 20 if raw_value == "vin" else int(raw_value)
        if 1 <= value <= 100:
            delta = -value if match.group(1) in {"baisse", "diminue"} else value
            return _build(match.group(2).strip(), "change", delta)
        return None
    if match := _APP_VOLUME_CHANGE_DEFAULT_RE.fullmatch(normalized):
        app_norm = match.group(2).strip()
        if re.search(r"\s+de\s+(?:\d+|vin)\b", app_norm):
            return None
        delta = -10 if match.group(1) in {"baisse", "diminue"} else 10
        return _build(app_norm, "change", delta)
    return None


def _match_open_application(normalized: str, user_input: str) -> tuple[str, dict[str, object]] | None:
    match = _OPEN_APP_RE.fullmatch(normalized)
    if not match:
        return None
    app_norm = match.group(1).strip()
    if app_norm.startswith(("un minuteur", "une minuterie", "le minuteur", "timer")):
        return None
    raw_stripped = _strip_raw_polite_suffix(user_input)
    raw_match = _RAW_OPEN_APP_RE.fullmatch(raw_stripped)
    raw_app = " ".join(raw_match.group(1).split()) if raw_match else app_norm
    if not _is_valid_app_name(app_norm, raw_app) or len(raw_app) > 80:
        return None
    if re.search(r"\b(?:pour|avec|dans|sur)\b", app_norm):
        return None
    return "open_application", {"app_name": raw_app}


def match_fast_path(user_input: str) -> tuple[str, dict[str, object]] | None:
    """
    Associe une commande vocale courte et non ambiguë à un outil local sans appel LLM.

    Retourne ``(function_name, arguments)`` uniquement sur correspondance exacte de
    toute la phrase normalisée ; retourne ``None`` pour toute négation, question
    ouverte ou formulation incertaine afin de déléguer au LLM.
    """
    if not isinstance(user_input, str) or not user_input.strip():
        return None

    note_match = _match_note(user_input)
    if note_match is not None:
        return note_match

    normalized = normalize_command(user_input)
    if not normalized:
        return None

    exact = _EXACT_COMMANDS.get(normalized)
    if exact is not None:
        name, arguments = exact
        return name, dict(arguments)

    if _GUARDRAIL_RE.search(normalized):
        return None

    if match := _VOLUME_SET_RE.fullmatch(normalized):
        value = int(match.group(1))
        if 0 <= value <= 100:
            return "control_volume", {"action": "set", "value": value}
        return None

    if match := _VOLUME_DOWN_RE.fullmatch(normalized):
        value = int(match.group(1))
        if 1 <= value <= 100:
            return "control_volume", {"action": "change", "value": -value}
        return None

    if match := _VOLUME_UP_RE.fullmatch(normalized):
        value = int(match.group(1))
        if 1 <= value <= 100:
            return "control_volume", {"action": "change", "value": value}
        return None

    if timer_match := _match_timer(normalized, user_input):
        return timer_match

    if app_volume_match := _match_app_volume(normalized):
        return app_volume_match

    return _match_open_application(normalized, user_input)
