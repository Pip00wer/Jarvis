from unittest import TestCase

from jarvis.tools import timers


class FakeTimerHandle:
    def __init__(self, interval, callback, args=()):
        self.interval = interval
        self.callback = callback
        self.args = args
        self.daemon = False
        self.started = False
        self.cancelled = False

    def start(self):
        self.started = True

    def cancel(self):
        self.cancelled = True

    def fire(self):
        if not self.cancelled:
            self.callback(*self.args)


class FakeClock:
    def __init__(self, start: float = 100.0):
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class TimerFormattingAndValidationTests(TestCase):
    def test_format_duration_handles_singular_plural_and_combinations(self):
        cases = (
            (1, "1 seconde"),
            (45, "45 secondes"),
            (60, "1 minute"),
            (120, "2 minutes"),
            (90, "1 minute et 30 secondes"),
            (3600, "1 heure"),
            (5400, "1 heure et 30 minutes"),
            (3661, "1 heure, 1 minute et 1 seconde"),
            (7325, "2 heures, 2 minutes et 5 secondes"),
        )
        for seconds, expected in cases:
            with self.subTest(seconds=seconds):
                self.assertEqual(timers.format_duration(seconds), expected)

    def test_validate_timer_arguments_enforces_strict_bounds_and_types(self):
        self.assertEqual(
            timers.validate_timer_arguments("start", 300, "  pâtes  "),
            ("start", 300, "pâtes"),
        )
        self.assertEqual(
            timers.validate_timer_arguments("status", None, "pâtes"),
            ("status", None, "pâtes"),
        )
        self.assertEqual(
            timers.validate_timer_arguments("cancel"),
            ("cancel", None, ""),
        )
        self.assertEqual(
            timers.validate_timer_arguments("cancel_all"),
            ("cancel_all", None, ""),
        )

        invalid_cases = (
            ("unknown", None, ""),
            ("start", None, ""),
            ("start", 0, ""),
            ("start", -5, ""),
            ("start", timers.MAX_DURATION_SECONDS + 1, ""),
            ("start", True, ""),
            ("start", 12.5, ""),
            ("start", "60", ""),
            ("start", 60, 123),
            ("start", 60, "x" * (timers.MAX_LABEL_LENGTH + 1)),
            ("status", 60, ""),
            ("cancel", 60, ""),
            ("cancel_all", 60, ""),
            ("cancel_all", None, "pâtes"),
        )
        for action, duration, label in invalid_cases:
            with self.subTest(action=action, duration=duration, label=label):
                with self.assertRaises(ValueError):
                    timers.validate_timer_arguments(action, duration, label)


class TimerManagerTests(TestCase):
    def setUp(self):
        self.clock = FakeClock(1000.0)
        self.handles: list[FakeTimerHandle] = []

        def factory(interval, callback, args=()):
            handle = FakeTimerHandle(interval, callback, args=args)
            self.handles.append(handle)
            return handle

        self.manager = timers.TimerManager(clock=self.clock, timer_factory=factory)

    def test_start_status_and_expiration_flow(self):
        self.assertEqual(self.manager.status(), "Aucun minuteur en cours.")
        self.assertFalse(self.manager.has_active())
        self.assertFalse(self.manager.has_expired())

        reply = self.manager.start(300, "pâtes")
        self.assertEqual(reply, "Minuteur pâtes lancé pour 5 minutes.")
        self.assertTrue(self.manager.has_active())
        self.assertEqual(len(self.handles), 1)
        self.assertTrue(self.handles[0].started)
        self.assertTrue(self.handles[0].daemon)

        self.clock.advance(47.2)
        # 252.8 s restantes -> arrondi supérieur à 253 s = 4 minutes et 13 secondes.
        self.assertEqual(
            self.manager.status("pates"),
            "Il reste 4 minutes et 13 secondes sur le minuteur pâtes.",
        )

        self.handles[0].fire()
        self.assertFalse(self.manager.has_active())
        self.assertTrue(self.manager.has_expired())
        self.assertTrue(self.manager.due_event.is_set())

        expired = self.manager.pop_expired()
        self.assertFalse(self.manager.has_expired())
        self.assertFalse(self.manager.due_event.is_set())
        self.assertEqual(
            timers.format_expired_announcement(expired),
            "Le minuteur pâtes est terminé.",
        )

    def test_unnamed_timer_announcement_and_multiple_status(self):
        self.assertEqual(self.manager.start(90), "Minuteur lancé pour 1 minute et 30 secondes.")
        self.assertEqual(self.manager.start(600, "four"), "Minuteur four lancé pour 10 minutes.")

        self.clock.advance(30)
        status = self.manager.status()
        self.assertIn("minuteur 1 de 1 minute et 30 secondes, 1 minute restantes", status)
        self.assertIn("minuteur 2 four, 9 minutes et 30 secondes restantes", status)

        self.handles[0].fire()
        self.handles[1].fire()
        expired = self.manager.pop_expired()
        self.assertEqual(
            timers.format_expired_announcement(expired),
            "Le minuteur de 1 minute et 30 secondes est terminé. Le minuteur four est terminé.",
        )

    def test_cancel_single_ambiguous_by_id_and_cancel_all(self):
        self.assertEqual(self.manager.cancel(), "Aucun minuteur en cours à annuler.")

        self.manager.start(120, "thé")
        self.assertEqual(self.manager.cancel(), "Minuteur thé annulé.")
        self.assertTrue(self.handles[0].cancelled)
        self.assertFalse(self.manager.has_active())
        # Un callback tardif sur un minuteur annulé ne produit pas d'échéance.
        self.manager._on_expire(1)
        self.assertFalse(self.manager.has_expired())

        self.manager.start(180, "thé vert")
        self.manager.start(300, "thé noir")
        ambiguous = self.manager.cancel("the")
        self.assertIn("Plusieurs minuteurs correspondent", ambiguous)
        self.assertTrue(ambiguous.endswith("Lequel voulez-vous annuler ?"))
        self.assertTrue(self.manager.has_active())

        self.assertEqual(self.manager.cancel("2"), "Minuteur thé vert annulé.")
        self.assertTrue(self.handles[1].cancelled)
        self.assertFalse(self.handles[2].cancelled)

        self.manager.start(60, "œufs")
        self.assertEqual(self.manager.cancel_all(), "2 minuteurs annulés.")
        self.assertTrue(self.handles[2].cancelled)
        self.assertTrue(self.handles[3].cancelled)
        self.assertFalse(self.manager.has_active())

    def test_active_timer_limit_and_clear_all(self):
        for index in range(timers.MAX_ACTIVE_TIMERS):
            reply = self.manager.start(60, f"t{index}")
            self.assertIn("lancé", reply)

        refused = self.manager.start(60, "trop")
        self.assertIn("limite", refused)
        self.assertEqual(len(self.handles), timers.MAX_ACTIVE_TIMERS)

        self.handles[0].fire()
        self.assertTrue(self.manager.has_expired())

        self.manager.clear_all()
        self.assertFalse(self.manager.has_active())
        self.assertFalse(self.manager.has_expired())
        self.assertFalse(self.manager.due_event.is_set())
        self.assertTrue(all(handle.cancelled for handle in self.handles[1:]))
