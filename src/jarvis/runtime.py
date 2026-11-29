from collections import deque
from collections.abc import Callable
from enum import StrEnum
import threading
from typing import Any, TextIO


class TrayState(StrEnum):
    STARTING = "starting"
    IDLE = "idle"
    LISTENING = "listening"
    BUSY = "busy"
    PAUSED = "paused"


STATE_LABELS: dict[TrayState, str] = {
    TrayState.STARTING: "Jarvis — Démarrage…",
    TrayState.IDLE: "Jarvis — En veille",
    TrayState.LISTENING: "Jarvis — Écoute…",
    TrayState.BUSY: "Jarvis — Traitement…",
    TrayState.PAUSED: "Jarvis — En pause",
}


class RuntimeController:
    """Coordonne l'état d'exécution, la pause micro et l'arrêt propre (mode tray)."""

    def __init__(
        self,
        on_state_change: Callable[[TrayState], None] | None = None,
        on_fatal_error: Callable[[str], None] | None = None,
    ) -> None:
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()
        self.on_state_change = on_state_change
        self.on_fatal_error = on_fatal_error
        self._lock = threading.Lock()
        self._state = TrayState.STARTING
        self._active_client: Any = None

    @property
    def state(self) -> TrayState:
        with self._lock:
            return self._state

    def set_state(self, state: TrayState) -> None:
        callback: Callable[[TrayState], None] | None = None
        with self._lock:
            if state != self._state:
                self._state = state
                callback = self.on_state_change
        if callback is not None:
            try:
                callback(state)
            except Exception:
                pass

    def is_paused(self) -> bool:
        return self.pause_event.is_set()

    def set_paused(self, paused: bool) -> None:
        if paused:
            self.pause_event.set()
        else:
            self.pause_event.clear()

    def toggle_paused(self) -> bool:
        with self._lock:
            if self.pause_event.is_set():
                self.pause_event.clear()
                return False
            self.pause_event.set()
            return True

    def register_client(self, client: Any) -> None:
        with self._lock:
            self._active_client = client
            already_stopped = self.stop_event.is_set()
        if already_stopped and client is not None:
            self._close_client(client)

    def unregister_client(self, client: Any) -> None:
        with self._lock:
            if self._active_client is client:
                self._active_client = None

    def request_stop(self) -> None:
        with self._lock:
            self.stop_event.set()
            client = self._active_client
        if client is not None:
            self._close_client(client)

    @staticmethod
    def _close_client(client: Any) -> None:
        close = getattr(client, "close", None)
        if not callable(close):
            inner = getattr(client, "_client", None)
            close = getattr(inner, "close", None)
        if callable(close):
            try:
                close()
            except Exception:
                pass

    def wait_while_paused(
        self,
        poll_interval: float = 0.05,
        wake_event: threading.Event | None = None,
    ) -> bool:
        """Attend la reprise, un réveil ponctuel (ex. minuteur) ou l'arrêt."""
        while self.pause_event.is_set():
            if wake_event is not None and wake_event.is_set():
                return not self.stop_event.is_set()
            if self.stop_event.wait(poll_interval):
                return False
        return not self.stop_event.is_set()


class MemoryLogBuffer:
    """Tampon circulaire de logs en mémoire (aucune écriture sur disque)."""

    def __init__(
        self,
        max_lines: int = 400,
        mirror: TextIO | None = None,
        on_update: Callable[[], None] | None = None,
    ) -> None:
        self._lines: deque[str] = deque(maxlen=max_lines)
        self._partial = ""
        self._lock = threading.Lock()
        self._mirror = mirror
        self.on_update = on_update
        self._version = 0

    @property
    def version(self) -> int:
        with self._lock:
            return self._version

    def write(self, text: str) -> int:
        if not text:
            return 0
        if self._mirror is not None:
            try:
                self._mirror.write(text)
            except (OSError, ValueError):
                pass
        normalized = text.replace("\r\n", "\n").replace("\r", "\n")
        callback: Callable[[], None] | None = None
        with self._lock:
            combined = self._partial + normalized
            parts = combined.split("\n")
            for line in parts[:-1]:
                self._lines.append(line)
            self._partial = parts[-1]
            self._version += 1
            callback = self.on_update
        if callback is not None:
            try:
                callback()
            except Exception:
                pass
        return len(text)

    def flush(self) -> None:
        if self._mirror is not None:
            try:
                self._mirror.flush()
            except (OSError, ValueError):
                pass

    def isatty(self) -> bool:
        return False

    def get_text(self, line_sep: str = "\r\n") -> str:
        with self._lock:
            lines = list(self._lines)
            if self._partial:
                lines.append(self._partial)
            return line_sep.join(lines)
