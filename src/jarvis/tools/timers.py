from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
import math
import threading
import time
import unicodedata


TIMER_ACTIONS = {"start", "status", "cancel", "cancel_all"}
MIN_DURATION_SECONDS = 1
MAX_DURATION_SECONDS = 24 * 3600
MAX_LABEL_LENGTH = 80
MAX_ACTIVE_TIMERS = 10


@dataclass(frozen=True)
class ExpiredTimer:
    timer_id: int
    label: str
    duration_seconds: int


@dataclass
class _ActiveTimer:
    timer_id: int
    label: str
    duration_seconds: int
    deadline: float
    handle: threading.Timer


def _search_key(text: str) -> str:
    return "".join(
        character for character in unicodedata.normalize("NFD", text.casefold())
        if not unicodedata.combining(character)
    )


def normalize_label(label: object) -> str:
    if label is None:
        return ""
    if not isinstance(label, str):
        raise ValueError("Le libellé du minuteur doit être un texte.")
    cleaned = " ".join(label.split())
    if len(cleaned) > MAX_LABEL_LENGTH:
        raise ValueError(
            f"Le libellé du minuteur ne doit pas dépasser {MAX_LABEL_LENGTH} caractères."
        )
    return cleaned


def validate_duration(duration_seconds: object) -> int:
    if type(duration_seconds) is not int:
        raise ValueError(
            "La durée du minuteur doit être un nombre entier de secondes."
        )
    if not MIN_DURATION_SECONDS <= duration_seconds <= MAX_DURATION_SECONDS:
        raise ValueError(
            "La durée du minuteur doit être comprise entre 1 seconde et 24 heures."
        )
    return duration_seconds


def validate_timer_arguments(
    action: object,
    duration_seconds: object = None,
    label: object = "",
) -> tuple[str, int | None, str]:
    if not isinstance(action, str) or action not in TIMER_ACTIONS:
        raise ValueError(
            "Action de minuteur inconnue ; attendues : start, status, cancel ou cancel_all."
        )
    clean_label = normalize_label(label)
    if action == "start":
        if duration_seconds is None:
            raise ValueError("Une durée en secondes est requise pour lancer un minuteur.")
        return action, validate_duration(duration_seconds), clean_label
    if duration_seconds is not None:
        raise ValueError(f"L'action {action} n'accepte pas de durée.")
    if action == "cancel_all" and clean_label:
        raise ValueError("L'action cancel_all n'accepte pas de libellé.")
    return action, None, clean_label


def format_duration(seconds: int) -> str:
    total = max(0, int(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)

    parts: list[str] = []
    if hours:
        parts.append(f"{hours} heure" if hours == 1 else f"{hours} heures")
    if minutes:
        parts.append(f"{minutes} minute" if minutes == 1 else f"{minutes} minutes")
    if secs or not parts:
        parts.append(f"{secs} seconde" if secs == 1 else f"{secs} secondes")

    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return f"{parts[0]} et {parts[1]}"
    return f"{parts[0]}, {parts[1]} et {parts[2]}"


def _describe_timer(label: str, duration_seconds: int) -> str:
    if label:
        return f"minuteur {label}"
    return f"minuteur de {format_duration(duration_seconds)}"


def format_expired_announcement(expired: list[ExpiredTimer]) -> str:
    sentences = []
    for item in expired:
        sentences.append(
            f"Le {_describe_timer(item.label, item.duration_seconds)} est terminé."
        )
    return " ".join(sentences)


class TimerManager:
    """Gestionnaire thread-safe de minuteurs en mémoire (sans I/O ni persistance)."""

    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        timer_factory: Callable[..., threading.Timer] = threading.Timer,
    ) -> None:
        self._clock = clock
        self._timer_factory = timer_factory
        self._lock = threading.Lock()
        self._timers: dict[int, _ActiveTimer] = {}
        self._expired: deque[ExpiredTimer] = deque()
        self._next_id = 1
        self.due_event = threading.Event()

    def _on_expire(self, timer_id: int) -> None:
        with self._lock:
            entry = self._timers.pop(timer_id, None)
            if entry is None:
                return
            self._expired.append(
                ExpiredTimer(
                    timer_id=entry.timer_id,
                    label=entry.label,
                    duration_seconds=entry.duration_seconds,
                )
            )
            self.due_event.set()

    def start(self, duration_seconds: int, label: str = "") -> str:
        duration = validate_duration(duration_seconds)
        clean_label = normalize_label(label)
        with self._lock:
            if len(self._timers) >= MAX_ACTIVE_TIMERS:
                return (
                    f"La limite de {MAX_ACTIVE_TIMERS} minuteurs simultanés est atteinte. "
                    "Annulez-en un avant d'en lancer un autre."
                )
            timer_id = self._next_id
            self._next_id += 1
            deadline = self._clock() + duration
            handle = self._timer_factory(duration, self._on_expire, args=(timer_id,))
            handle.daemon = True
            self._timers[timer_id] = _ActiveTimer(
                timer_id=timer_id,
                label=clean_label,
                duration_seconds=duration,
                deadline=deadline,
                handle=handle,
            )
            handle.start()
        if clean_label:
            return f"Minuteur {clean_label} lancé pour {format_duration(duration)}."
        return f"Minuteur lancé pour {format_duration(duration)}."

    def _match_timers(self, entries: list[_ActiveTimer], selector: str) -> list[_ActiveTimer]:
        if not selector:
            return entries
        if selector.isdigit():
            target_id = int(selector)
            id_matches = [entry for entry in entries if entry.timer_id == target_id]
            if id_matches:
                return id_matches
        key = _search_key(selector)
        exact = [entry for entry in entries if entry.label and _search_key(entry.label) == key]
        if exact:
            return exact
        return [entry for entry in entries if entry.label and key in _search_key(entry.label)]

    def _remaining_seconds(self, entry: _ActiveTimer, now: float) -> int:
        return max(1, math.ceil(entry.deadline - now))

    def status(self, label: str = "") -> str:
        clean_label = normalize_label(label)
        with self._lock:
            now = self._clock()
            entries = sorted(self._timers.values(), key=lambda item: (item.deadline, item.timer_id))
            matches = self._match_timers(entries, clean_label)

        if not matches:
            if clean_label:
                return f"Aucun minuteur actif trouvé pour {clean_label}."
            return "Aucun minuteur en cours."

        if len(matches) == 1:
            entry = matches[0]
            remaining = self._remaining_seconds(entry, now)
            return (
                f"Il reste {format_duration(remaining)} sur le "
                f"{_describe_timer(entry.label, entry.duration_seconds)}."
            )

        descriptions = [
            f"minuteur {entry.timer_id} "
            + (f"{entry.label}" if entry.label else f"de {format_duration(entry.duration_seconds)}")
            + f", {format_duration(self._remaining_seconds(entry, now))} restantes"
            for entry in matches
        ]
        return "Minuteurs en cours : " + " ; ".join(descriptions) + "."

    def cancel(self, label: str = "") -> str:
        clean_label = normalize_label(label)
        with self._lock:
            now = self._clock()
            entries = sorted(self._timers.values(), key=lambda item: (item.deadline, item.timer_id))
            if not entries:
                return "Aucun minuteur en cours à annuler."
            matches = self._match_timers(entries, clean_label)
            if not matches:
                return f"Aucun minuteur actif trouvé pour {clean_label}."
            if len(matches) > 1:
                choices = [
                    f"minuteur {entry.timer_id} "
                    + (f"{entry.label}" if entry.label else f"de {format_duration(entry.duration_seconds)}")
                    + f", {format_duration(self._remaining_seconds(entry, now))} restantes"
                    for entry in matches
                ]
                return (
                    "Plusieurs minuteurs correspondent : "
                    + " ; ".join(choices)
                    + ". Lequel voulez-vous annuler ?"
                )
            entry = self._timers.pop(matches[0].timer_id)
            entry.handle.cancel()
        return f"{_describe_timer(entry.label, entry.duration_seconds).capitalize()} annulé."

    def cancel_all(self) -> str:
        with self._lock:
            entries = list(self._timers.values())
            self._timers.clear()
            for entry in entries:
                entry.handle.cancel()
        count = len(entries)
        if count == 0:
            return "Aucun minuteur en cours à annuler."
        if count == 1:
            entry = entries[0]
            return f"{_describe_timer(entry.label, entry.duration_seconds).capitalize()} annulé."
        return f"{count} minuteurs annulés."

    def clear_all(self) -> None:
        """Annule tous les minuteurs et vide les échéances en attente (arrêt / tests)."""
        with self._lock:
            for entry in self._timers.values():
                entry.handle.cancel()
            self._timers.clear()
            self._expired.clear()
            self.due_event.clear()

    def has_active(self) -> bool:
        with self._lock:
            return bool(self._timers)

    def has_expired(self) -> bool:
        with self._lock:
            return bool(self._expired)

    def pop_expired(self) -> list[ExpiredTimer]:
        with self._lock:
            items = list(self._expired)
            self._expired.clear()
            self.due_event.clear()
            return items


_manager = TimerManager()
due_event = _manager.due_event


def manage_timer(
    action: str,
    duration_seconds: int | None = None,
    label: str = "",
) -> str:
    """
    Gère les minuteurs locaux en mémoire sans confirmation.

    Args:
        action: Action demandée : start pour lancer un minuteur, status pour
            consulter le temps restant, cancel pour annuler un minuteur, ou
            cancel_all pour annuler tous les minuteurs en cours.
        duration_seconds: Durée entière en secondes (1 à 86400), uniquement
            pour action=start.
        label: Nom court optionnel du minuteur (ex. pâtes) ou numéro pour
            cancel / status.
    """
    valid_action, duration, clean_label = validate_timer_arguments(
        action, duration_seconds=duration_seconds, label=label,
    )
    if valid_action == "start":
        assert duration is not None
        return _manager.start(duration, clean_label)
    if valid_action == "status":
        return _manager.status(clean_label)
    if valid_action == "cancel":
        return _manager.cancel(clean_label)
    return _manager.cancel_all()


def has_active() -> bool:
    return _manager.has_active()


def has_expired() -> bool:
    return _manager.has_expired()


def pop_expired() -> list[ExpiredTimer]:
    return _manager.pop_expired()


def clear_all() -> None:
    _manager.clear_all()
