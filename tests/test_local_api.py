import http.client
import json
import unittest
from unittest.mock import Mock, patch

import httpx

from jarvis import config, local_api
from jarvis.metrics import MetricsStore, TurnMetrics
from jarvis.runtime import RuntimeController, TrayState


class LocalApiConfigTests(unittest.TestCase):
    def test_parse_local_api_port(self):
        self.assertEqual(config.parse_local_api_port(None), config.DEFAULT_LOCAL_API_PORT)
        self.assertEqual(config.parse_local_api_port(""), config.DEFAULT_LOCAL_API_PORT)
        self.assertEqual(config.parse_local_api_port(" 9000 "), 9000)
        self.assertEqual(config.parse_local_api_port("0"), 0)
        self.assertIsNone(config.parse_local_api_port("off"))
        self.assertIsNone(config.parse_local_api_port("NONE"))
        self.assertIsNone(config.parse_local_api_port("disabled"))

        for invalid in ("80", "70000", "abc", "-1"):
            with self.assertRaises(ValueError):
                config.parse_local_api_port(invalid)


class OllamaStatusTests(unittest.TestCase):
    def test_fetch_ollama_status_loaded(self):
        response = Mock()
        response.json.return_value = {
            "models": [
                {
                    "name": "qwen3:8b",
                    "size_vram": 6 * 1024 ** 3,
                    "size": 6 * 1024 ** 3,
                }
            ]
        }
        with patch("jarvis.local_api.httpx.get", return_value=response) as get_mock:
            status = local_api.fetch_ollama_status("qwen3:8b")

        get_mock.assert_called_once()
        self.assertEqual(
            status,
            {
                "reachable": True,
                "loaded": True,
                "model": "qwen3:8b",
                "size_vram_gb": 6.0,
                "size_gb": 6.0,
            },
        )

    def test_fetch_ollama_status_unreachable(self):
        with patch(
            "jarvis.local_api.httpx.get",
            side_effect=httpx.ConnectError("connection refused"),
        ):
            status = local_api.fetch_ollama_status("qwen3:8b")

        self.assertFalse(status["reachable"])
        self.assertFalse(status["loaded"])
        self.assertIsNone(status["size_vram_gb"])


class LocalApiServerTests(unittest.TestCase):
    def setUp(self):
        self.controller = RuntimeController()
        self.controller.set_state(TrayState.IDLE)
        self.metrics = MetricsStore(max_entries=10)
        self.metrics.record(
            TurnMetrics(
                timestamp=1000.0,
                route="fast_path",
                awaiting_reply=False,
                capture_ms=120.0,
                stt_ms=150.0,
                llm_ms=0.0,
                tool_ms=1.5,
                tts_ms=300.0,
                total_ms=571.5,
            )
        )
        self.server = local_api.LocalApiServer(
            controller=self.controller,
            port=0,
            metrics_store=self.metrics,
            stt_status_provider=lambda: {
                "backend": "parakeet",
                "loaded": True,
                "loaded_backend": "parakeet",
            },
            ollama_status_provider=lambda: {
                "reachable": True,
                "loaded": False,
                "model": "qwen3:8b",
                "size_vram_gb": None,
                "size_gb": None,
            },
        )
        self.server.start()

    def tearDown(self):
        self.server.stop()

    def _request(
        self,
        method: str,
        path: str,
        headers: dict[str, str] | None = None,
        body: bytes | None = None,
    ) -> tuple[int, dict[str, str], dict]:
        conn = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=2.0)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            response = conn.getresponse()
            raw = response.read().decode("utf-8")
            resp_headers = {k.lower(): v for k, v in response.getheaders()}
            return response.status, resp_headers, json.loads(raw)
        finally:
            conn.close()

    def test_get_status_and_metrics_without_cors_or_transcriptions(self):
        status_code, headers, payload = self._request("GET", "/status")
        self.assertEqual(status_code, 200)
        self.assertNotIn("access-control-allow-origin", headers)
        self.assertEqual(payload["state"], "idle")
        self.assertFalse(payload["paused"])
        self.assertEqual(payload["stt"]["backend"], "parakeet")
        self.assertTrue(payload["ollama"]["reachable"])

        status_code, _, metrics_payload = self._request("GET", "/metrics?limit=5")
        self.assertEqual(status_code, 200)
        self.assertEqual(metrics_payload["summary"]["turns"], 1)
        self.assertEqual(len(metrics_payload["recent"]), 1)
        entry = metrics_payload["recent"][0]
        self.assertEqual(entry["route"], "fast_path")
        self.assertNotIn("transcript", entry)
        self.assertNotIn("text", entry)

    def test_invalid_metrics_limit_returns_400(self):
        status_code, _, payload = self._request("GET", "/metrics?limit=abc")
        self.assertEqual(status_code, 400)
        self.assertIn("error", payload)

        status_code, _, _ = self._request("GET", "/metrics?limit=9999")
        self.assertEqual(status_code, 400)

    def test_control_pause_resume_and_stop(self):
        code, _, payload = self._request("POST", "/control/pause")
        self.assertEqual(code, 200)
        self.assertTrue(payload["paused"])
        self.assertTrue(self.controller.is_paused())

        code, _, payload = self._request("POST", "/control/resume")
        self.assertEqual(code, 200)
        self.assertFalse(payload["paused"])
        self.assertFalse(self.controller.is_paused())

        code, _, payload = self._request("POST", "/control/stop")
        self.assertEqual(code, 200)
        self.assertTrue(payload["stopping"])
        self.assertTrue(self.controller.stop_event.is_set())

    def test_security_guardrails_reject_foreign_host_and_browser_origin(self):
        code, _, _ = self._request("GET", "/status", headers={"Host": "evil.example"})
        self.assertEqual(code, 403)

        code, _, _ = self._request(
            "POST",
            "/control/pause",
            headers={"Origin": "https://evil.example"},
        )
        self.assertEqual(code, 403)
        self.assertFalse(self.controller.is_paused())

        code, _, _ = self._request(
            "POST",
            "/control/stop",
            headers={"Sec-Fetch-Site": "cross-site"},
        )
        self.assertEqual(code, 403)
        self.assertFalse(self.controller.stop_event.is_set())

    def test_404_and_405_and_without_controller(self):
        code, _, _ = self._request("GET", "/unknown")
        self.assertEqual(code, 404)

        code, headers, _ = self._request("GET", "/control/pause")
        self.assertEqual(code, 405)
        self.assertEqual(headers.get("allow"), "POST")

        console_server = local_api.LocalApiServer(controller=None, port=0)
        console_server.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", console_server.port, timeout=2.0)
            try:
                conn.request("POST", "/control/pause")
                resp = conn.getresponse()
                resp.read()
                self.assertEqual(resp.status, 409)
            finally:
                conn.close()
        finally:
            console_server.stop()
