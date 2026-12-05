from collections import deque
from dataclasses import dataclass
import threading
import time
from typing import Any

from jarvis.config import METRICS_MAX_ENTRIES


@dataclass(frozen=True, slots=True)
class TurnMetrics:
    """Métriques numériques d'un tour vocal (aucune transcription conservée)."""

    timestamp: float
    route: str
    awaiting_reply: bool
    capture_ms: float
    stt_ms: float
    llm_ms: float
    tool_ms: float
    tts_ms: float
    total_ms: float
    prompt_eval_count: int = 0
    eval_count: int = 0
    trim_count: int = 0
    tool_rounds: int = 0


class MetricsStore:
    """Tampon borné en mémoire O(1) pour l'historique récent des tours."""

    def __init__(self, max_entries: int = METRICS_MAX_ENTRIES) -> None:
        if max_entries <= 0:
            raise ValueError("max_entries doit être strictement positif.")
        self._entries: deque[TurnMetrics] = deque(maxlen=max_entries)
        self._lock = threading.Lock()

    def record(self, entry: TurnMetrics) -> None:
        with self._lock:
            self._entries.append(entry)

    def recent(self, limit: int | None = None) -> list[TurnMetrics]:
        with self._lock:
            items = list(self._entries)
        if limit is None:
            return items
        if limit <= 0:
            return []
        return items[-limit:]

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def summary(self) -> dict[str, Any]:
        with self._lock:
            items = list(self._entries)
        count = len(items)
        if count == 0:
            return {
                "turns": 0,
                "routes": {},
                "prompt_eval_tokens": 0,
                "eval_tokens": 0,
                "trim_count": 0,
                "avg_ms": {
                    "capture": 0.0,
                    "stt": 0.0,
                    "llm": 0.0,
                    "tool": 0.0,
                    "tts": 0.0,
                    "total": 0.0,
                },
            }
        routes: dict[str, int] = {}
        for item in items:
            routes[item.route] = routes.get(item.route, 0) + 1
        return {
            "turns": count,
            "routes": routes,
            "prompt_eval_tokens": sum(item.prompt_eval_count for item in items),
            "eval_tokens": sum(item.eval_count for item in items),
            "trim_count": sum(item.trim_count for item in items),
            "avg_ms": {
                "capture": round(sum(item.capture_ms for item in items) / count, 1),
                "stt": round(sum(item.stt_ms for item in items) / count, 1),
                "llm": round(sum(item.llm_ms for item in items) / count, 1),
                "tool": round(sum(item.tool_ms for item in items) / count, 1),
                "tts": round(sum(item.tts_ms for item in items) / count, 1),
                "total": round(sum(item.total_ms for item in items) / count, 1),
            },
        }


turn_metrics = MetricsStore()


def now_epoch() -> float:
    return time.time()


def perf_counter() -> float:
    return time.perf_counter()


def elapsed_ms(start: float) -> float:
    return round(max(0.0, (time.perf_counter() - start) * 1000.0), 1)


def format_turn_metrics(entry: TurnMetrics) -> str:
    return (
        f"[Perf] route={entry.route} total={entry.total_ms:.1f}ms "
        f"(capture={entry.capture_ms:.1f}ms stt={entry.stt_ms:.1f}ms "
        f"llm={entry.llm_ms:.1f}ms tool={entry.tool_ms:.1f}ms tts={entry.tts_ms:.1f}ms) "
        f"| tokens={entry.prompt_eval_count}+{entry.eval_count} "
        f"| trim={entry.trim_count}"
    )
