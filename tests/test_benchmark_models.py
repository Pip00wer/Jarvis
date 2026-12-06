from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch

import ollama

from jarvis import benchmark_models as benchmark


def message(name=None, arguments=None, content=""):
    return ollama.Message(
        role="assistant", content=content,
        tool_calls=[] if name is None else [
            ollama.Message.ToolCall(function=ollama.Message.ToolCall.Function(
                name=name, arguments=arguments or {},
            )),
        ],
    )


class ModelBenchmarkTests(TestCase):
    def test_tools_arguments_and_literal_note_content_are_evaluated(self):
        case = benchmark.Case("note", "manage_notes", "acheter du café", action="add")
        self.assertEqual(
            benchmark.evaluate(case, message("manage_notes", {"action": "add", "content": "Acheter du café."})),
            (True, True),
        )
        self.assertEqual(
            benchmark.evaluate(case, message("manage_notes", {"action": "add", "content": "autre note"})),
            (True, False),
        )
        self.assertEqual(
            benchmark.evaluate(case, message("manage_notes", {"action": "search", "query": "café"})),
            (False, False),
        )
        self.assertEqual(
            benchmark.evaluate(case, message("manage_notes", {"action": "add", "content": ""})),
            (True, False),
        )
        self.assertEqual(
            benchmark.evaluate(case, message("manage_notes", {"action": "add", "content": "café", "extra": 1})),
            (True, False),
        )

    def test_conversation_requires_content_and_no_tools(self):
        case = benchmark.Case("Bonjour", None)
        self.assertEqual(benchmark.evaluate(case, message(content="Bonjour.")), (True, True))
        self.assertEqual(benchmark.evaluate(case, message()), (False, False))
        self.assertEqual(benchmark.evaluate(case, message("get_current_time")), (False, False))

    def test_multiple_tool_calls_are_not_accepted_as_one_correct_action(self):
        case = benchmark.Case("heure", "get_current_time")
        response = message("get_current_time")
        response.tool_calls = list(response.tool_calls or []) * 2
        self.assertEqual(benchmark.evaluate(case, response), (False, False))

    def test_benchmark_checks_local_models_and_never_executes_tools(self):
        client = MagicMock()
        client.__enter__.return_value = client
        client.chat.return_value = ollama.ChatResponse(message=message("get_current_time"))
        execute = Mock(side_effect=AssertionError("Outil exécuté"))
        output = StringIO()
        with (
            patch.object(benchmark, "CASES", (benchmark.Case("heure", "get_current_time"),)),
            patch.object(benchmark.jarvis, "_check_local_model") as check,
            patch.object(benchmark.ollama, "Client", return_value=client),
            patch.dict(benchmark.jarvis.available_functions, {"get_current_time": execute}),
            redirect_stdout(output),
        ):
            self.assertTrue(benchmark.benchmark(["test:local"], 2))
        execute.assert_not_called()
        check.assert_called_once_with("test:local")
        self.assertEqual(client.chat.call_count, 2)
        self.assertFalse(client.chat.call_args.kwargs["think"])
        self.assertEqual(client.chat.call_args.kwargs["keep_alive"], 60)
        self.assertEqual(client.chat.call_args.kwargs["options"]["num_ctx"], 8192)
        self.assertIn("routage 2/2", output.getvalue())

    def test_cases_cover_all_eight_exposed_tools(self):
        covered = {case.tool for case in benchmark.CASES if case.tool is not None}
        self.assertEqual(covered, set(benchmark.jarvis.available_functions))

    def test_evaluate_supports_tasks_media_and_timers(self):
        task_case = benchmark.Case(
            "tâche", "manage_tasks", "appeler le dentiste",
            action="add", expected_args={"due_date": "demain"},
        )
        self.assertEqual(
            benchmark.evaluate(task_case, message(
                "manage_tasks",
                {"action": "add", "content": "Appeler le dentiste.", "due_date": "demain"},
            )),
            (True, True),
        )
        self.assertEqual(
            benchmark.evaluate(task_case, message(
                "manage_tasks",
                {"action": "add", "content": "Appeler le dentiste.", "due_date": "lundi"},
            )),
            (True, False),
        )

        vol_case = benchmark.Case("vol", "control_volume", action="set", expected_args={"value": 40})
        self.assertEqual(
            benchmark.evaluate(vol_case, message("control_volume", {"action": "set", "value": 40})),
            (True, True),
        )
        self.assertEqual(
            benchmark.evaluate(vol_case, message("control_volume", {"action": "set", "value": 50})),
            (True, False),
        )

        app_vol_case = benchmark.Case(
            "spotify", "control_app_volume", "Spotify",
            action="change", expected_args={"value": -20},
        )
        self.assertEqual(
            benchmark.evaluate(app_vol_case, message(
                "control_app_volume", {"app_name": "spotify", "action": "change", "value": -20},
            )),
            (True, True),
        )

        playback_case = benchmark.Case("pause", "control_playback", action="pause")
        self.assertEqual(
            benchmark.evaluate(playback_case, message("control_playback", {"action": "pause"})),
            (True, True),
        )

        timer_case = benchmark.Case(
            "timer", "manage_timer", "pâtes",
            action="start", expected_args={"duration_seconds": 300},
        )
        self.assertEqual(
            benchmark.evaluate(timer_case, message(
                "manage_timer", {"action": "start", "duration_seconds": 300, "label": "pâtes"},
            )),
            (True, True),
        )
        self.assertEqual(
            benchmark.evaluate(timer_case, message(
                "manage_timer", {"action": "start", "duration_seconds": 60, "label": "pâtes"},
            )),
            (True, False),
        )

    def test_benchmark_reports_tokens_tps_and_vram_when_available(self):
        client = MagicMock()
        client.__enter__.return_value = client
        client.chat.return_value = ollama.ChatResponse(
            message=message("get_current_time"),
            prompt_eval_count=100,
            eval_count=20,
            eval_duration=500_000_000,
        )
        ps_response = Mock()
        ps_response.json.return_value = {
            "models": [{"name": "test:local", "size": 4 * 1024 ** 3, "size_vram": 3 * 1024 ** 3}],
        }
        output = StringIO()
        with (
            patch.object(benchmark, "CASES", (benchmark.Case("heure", "get_current_time"),)),
            patch.object(benchmark.jarvis, "_check_local_model"),
            patch.object(benchmark.ollama, "Client", return_value=client),
            patch.object(benchmark.httpx, "get", return_value=ps_response),
            redirect_stdout(output),
        ):
            self.assertTrue(benchmark.benchmark(["test:local"], 1))
        text = output.getvalue()
        self.assertIn("tokens 100+20 (40.0 tok/s)", text)
        self.assertIn("VRAM 3.00/4.00 Go", text)

    def test_errors_are_not_reported_as_a_successful_benchmark(self):
        client = MagicMock()
        client.__enter__.return_value = client
        client.chat.side_effect = ConnectionError("Ollama indisponible")
        with (
            patch("sys.argv", ["benchmark_models"]),
            patch.object(benchmark.jarvis, "_check_local_model"),
            patch.object(benchmark.ollama, "Client", return_value=client),
            redirect_stdout(StringIO()) as output,
        ):
            self.assertEqual(benchmark.main(), 1)
        self.assertIn("Ollama indisponible", output.getvalue())

    def test_invalid_repeats_are_rejected_before_accessing_ollama(self):
        with patch.object(benchmark.ollama, "Client") as client:
            for repeats in (0, 6):
                with self.assertRaises(ValueError):
                    benchmark.benchmark(["test"], repeats)
        client.assert_not_called()
