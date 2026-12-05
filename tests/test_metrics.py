import unittest

from jarvis import metrics


class MetricsTests(unittest.TestCase):
    def _sample(self, route: str = "llm", prompt_tokens: int = 100, eval_tokens: int = 20) -> metrics.TurnMetrics:
        return metrics.TurnMetrics(
            timestamp=1700000000.0,
            route=route,
            awaiting_reply=False,
            capture_ms=1500.0,
            stt_ms=200.0,
            llm_ms=300.0 if route == "llm" else 0.0,
            tool_ms=10.0,
            tts_ms=400.0,
            total_ms=910.0,
            prompt_eval_count=prompt_tokens,
            eval_count=eval_tokens,
            trim_count=2 if route == "llm" else 0,
            tool_rounds=1,
        )

    def test_store_records_bounds_and_clears(self):
        store = metrics.MetricsStore(max_entries=2)
        store.record(self._sample(route="fast_path", prompt_tokens=0, eval_tokens=0))
        store.record(self._sample(route="llm", prompt_tokens=50, eval_tokens=10))
        store.record(self._sample(route="llm", prompt_tokens=80, eval_tokens=15))

        recent = store.recent()
        self.assertEqual(len(recent), 2)
        self.assertEqual([item.prompt_eval_count for item in recent], [50, 80])
        self.assertEqual(len(store.recent(limit=1)), 1)
        self.assertEqual(store.recent(limit=1)[0].prompt_eval_count, 80)
        self.assertEqual(store.recent(limit=0), [])

        store.clear()
        self.assertEqual(store.recent(), [])
        self.assertEqual(store.summary()["turns"], 0)

    def test_summary_aggregates_routes_and_tokens(self):
        store = metrics.MetricsStore(max_entries=10)
        store.record(self._sample(route="fast_path", prompt_tokens=0, eval_tokens=0))
        store.record(self._sample(route="llm", prompt_tokens=2200, eval_tokens=40))

        summary = store.summary()
        self.assertEqual(summary["turns"], 2)
        self.assertEqual(summary["routes"], {"fast_path": 1, "llm": 1})
        self.assertEqual(summary["prompt_eval_tokens"], 2200)
        self.assertEqual(summary["eval_tokens"], 40)
        self.assertEqual(summary["trim_count"], 2)
        self.assertEqual(summary["avg_ms"]["llm"], 150.0)

    def test_format_turn_metrics_includes_key_fields(self):
        line = metrics.format_turn_metrics(
            self._sample(route="fast_path", prompt_tokens=0, eval_tokens=0)
        )
        self.assertIn("[Perf]", line)
        self.assertIn("route=fast_path", line)
        self.assertIn("tokens=0+0", line)
        self.assertIn("trim=0", line)

    def test_store_rejects_non_positive_capacity(self):
        with self.assertRaises(ValueError):
            metrics.MetricsStore(max_entries=0)


if __name__ == "__main__":
    unittest.main()
