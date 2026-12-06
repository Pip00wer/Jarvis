from collections.abc import Callable
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx

from jarvis.config import (
    DEFAULT_LOCAL_API_PORT,
    LOCAL_API_HOST,
    METRICS_MAX_ENTRIES,
    OLLAMA_HOST,
    OLLAMA_MODEL,
)
from jarvis.metrics import MetricsStore, turn_metrics
from jarvis.runtime import RuntimeController
from jarvis.voice import speech_to_text as stt

_ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost"})
_MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_MAX_BODY_BYTES = 4096
_DEFAULT_METRICS_LIMIT = 20


def _extract_hostname(host_header: str | None) -> str:
    if not host_header:
        return ""
    value = host_header.strip().lower()
    if not value or "/" in value or "@" in value:
        return ""
    if value.startswith("["):
        return ""
    return value.split(":", 1)[0]


def _is_allowed_host(host_header: str | None) -> bool:
    return _extract_hostname(host_header) in _ALLOWED_HOSTS


def _is_allowed_origin(method: str, headers: Any) -> bool:
    if method not in _MUTATING_METHODS:
        return True
    if headers.get("Origin") is not None:
        return False
    fetch_site = headers.get("Sec-Fetch-Site")
    if fetch_site is not None and fetch_site.strip().lower() != "none":
        return False
    return True


def fetch_ollama_status(model: str = OLLAMA_MODEL) -> dict[str, Any]:
    """Interroge `/api/ps` sur Ollama local sans lever d'exception."""
    status: dict[str, Any] = {
        "reachable": False,
        "loaded": False,
        "model": model,
        "size_vram_gb": None,
        "size_gb": None,
    }
    try:
        response = httpx.get(
            f"{OLLAMA_HOST}/api/ps",
            timeout=1.5,
            trust_env=False,
            follow_redirects=False,
        )
        response.raise_for_status()
        payload = response.json()
    except (httpx.TransportError, httpx.HTTPStatusError, ValueError):
        return status

    status["reachable"] = True
    models = payload.get("models") if isinstance(payload, dict) else None
    if not isinstance(models, list):
        return status

    candidates = {model} if ":" in model else {model, f"{model}:latest"}
    for entry in models:
        if not isinstance(entry, dict):
            continue
        if entry.get("name") in candidates or entry.get("model") in candidates:
            vram = entry.get("size_vram")
            total = entry.get("size")
            status["loaded"] = True
            status["size_vram_gb"] = (
                round(vram / (1024 ** 3), 2) if isinstance(vram, (int, float)) else None
            )
            status["size_gb"] = (
                round(total / (1024 ** 3), 2) if isinstance(total, (int, float)) else None
            )
            return status
    return status


class _LocalThreadingHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False


class LocalApiServer:
    """Serveur HTTP local strictement lié à 127.0.0.1 pour supervision et contrôle."""

    def __init__(
        self,
        controller: RuntimeController | None = None,
        port: int = DEFAULT_LOCAL_API_PORT,
        metrics_store: MetricsStore = turn_metrics,
        stt_status_provider: Callable[[], dict[str, Any]] = stt.get_status,
        ollama_status_provider: Callable[[], dict[str, Any]] = fetch_ollama_status,
    ) -> None:
        self._controller = controller
        self._requested_port = port
        self._metrics_store = metrics_store
        self._stt_status_provider = stt_status_provider
        self._ollama_status_provider = ollama_status_provider
        self._lock = threading.Lock()
        self._server: _LocalThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._routes: dict[
            tuple[str, str],
            Callable[[dict[str, list[str]]], tuple[int, dict[str, Any]]],
        ] = {
            ("GET", "/status"): self._handle_status,
            ("GET", "/metrics"): self._handle_metrics,
            ("POST", "/control/pause"): self._handle_pause,
            ("POST", "/control/resume"): self._handle_resume,
            ("POST", "/control/stop"): self._handle_stop,
        }

    @property
    def port(self) -> int:
        with self._lock:
            if self._server is not None:
                return int(self._server.server_address[1])
            return self._requested_port

    def start(self) -> None:
        with self._lock:
            if self._server is not None:
                return
            handler_cls = self._build_handler()
            server = _LocalThreadingHTTPServer((LOCAL_API_HOST, self._requested_port), handler_cls)
            thread = threading.Thread(
                target=server.serve_forever,
                name="jarvis-local-api",
                daemon=True,
            )
            self._server = server
            self._thread = thread
            thread.start()

    def stop(self) -> None:
        with self._lock:
            server = self._server
            thread = self._thread
            self._server = None
            self._thread = None
        if server is None:
            return
        try:
            server.shutdown()
        finally:
            server.server_close()
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)

    def _handle_status(self, _query: dict[str, list[str]]) -> tuple[int, dict[str, Any]]:
        state = self._controller.state.value if self._controller is not None else "running"
        paused = self._controller.is_paused() if self._controller is not None else False
        return 200, {
            "state": state,
            "paused": paused,
            "stt": self._stt_status_provider(),
            "ollama": self._ollama_status_provider(),
        }

    def _handle_metrics(self, query: dict[str, list[str]]) -> tuple[int, dict[str, Any]]:
        limit = _DEFAULT_METRICS_LIMIT
        raw_limits = query.get("limit")
        if raw_limits:
            try:
                parsed = int(raw_limits[0])
            except ValueError:
                return 400, {"error": "Paramètre 'limit' invalide."}
            if parsed < 1 or parsed > METRICS_MAX_ENTRIES:
                return 400, {
                    "error": f"Paramètre 'limit' hors plage (1..{METRICS_MAX_ENTRIES})."
                }
            limit = parsed
        recent = [asdict(entry) for entry in self._metrics_store.recent(limit=limit)]
        return 200, {
            "summary": self._metrics_store.summary(),
            "recent": recent,
        }

    def _handle_pause(self, _query: dict[str, list[str]]) -> tuple[int, dict[str, Any]]:
        if self._controller is None:
            return 409, {"error": "Contrôle indisponible sans RuntimeController."}
        self._controller.set_paused(True)
        return 200, {
            "ok": True,
            "paused": self._controller.is_paused(),
            "state": self._controller.state.value,
        }

    def _handle_resume(self, _query: dict[str, list[str]]) -> tuple[int, dict[str, Any]]:
        if self._controller is None:
            return 409, {"error": "Contrôle indisponible sans RuntimeController."}
        self._controller.set_paused(False)
        return 200, {
            "ok": True,
            "paused": self._controller.is_paused(),
            "state": self._controller.state.value,
        }

    def _handle_stop(self, _query: dict[str, list[str]]) -> tuple[int, dict[str, Any]]:
        if self._controller is None:
            return 409, {"error": "Contrôle indisponible sans RuntimeController."}
        self._controller.request_stop()
        return 200, {
            "ok": True,
            "stopping": True,
        }

    def _build_handler(self) -> type[BaseHTTPRequestHandler]:
        api = self

        class _Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self) -> None:
                self._dispatch("GET")

            def do_POST(self) -> None:
                self._dispatch("POST")

            def do_PUT(self) -> None:
                self._dispatch("PUT")

            def do_PATCH(self) -> None:
                self._dispatch("PATCH")

            def do_DELETE(self) -> None:
                self._dispatch("DELETE")

            def do_OPTIONS(self) -> None:
                self._dispatch("OPTIONS")

            def log_message(self, format: str, *args: Any) -> None:
                return

            def _send_json(
                self,
                status_code: int,
                payload: dict[str, Any],
                extra_headers: dict[str, str] | None = None,
            ) -> None:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status_code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                if extra_headers:
                    for key, value in extra_headers.items():
                        self.send_header(key, value)
                self.end_headers()
                self.wfile.write(body)

            def _dispatch(self, method: str) -> None:
                if not _is_allowed_host(self.headers.get("Host")):
                    self._send_json(403, {"error": "Hôte non autorisé."})
                    return
                if not _is_allowed_origin(method, self.headers):
                    self._send_json(403, {"error": "Origine non autorisée."})
                    return

                raw_length = self.headers.get("Content-Length")
                if raw_length is not None:
                    try:
                        content_length = int(raw_length)
                    except ValueError:
                        self._send_json(400, {"error": "En-tête Content-Length invalide."})
                        return
                    if content_length < 0:
                        self._send_json(400, {"error": "En-tête Content-Length invalide."})
                        return
                    if content_length > _MAX_BODY_BYTES:
                        self._send_json(413, {"error": "Corps de requête trop volumineux."})
                        return
                    if content_length > 0:
                        self.rfile.read(content_length)

                parsed = urlparse(self.path)
                handler = api._routes.get((method, parsed.path))
                if handler is not None:
                    status_code, payload = handler(parse_qs(parsed.query))
                    self._send_json(status_code, payload)
                    return

                allowed = sorted(
                    route_method
                    for route_method, route_path in api._routes
                    if route_path == parsed.path
                )
                if allowed:
                    self._send_json(
                        405,
                        {"error": "Méthode non autorisée."},
                        extra_headers={"Allow": ", ".join(allowed)},
                    )
                    return
                self._send_json(404, {"error": "Route introuvable."})

        return _Handler
