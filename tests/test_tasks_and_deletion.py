from contextlib import closing
from datetime import date
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from jarvis.tools import notes


class TasksAndDeletionTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "notes.sqlite3"
        for patcher in (
            patch.object(notes, "NOTES_DB_PATH", self.path),
            patch.object(notes, "local_today", return_value=date(2026, 10, 27)),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def count(self, table):
        with closing(sqlite3.connect(self.path)) as connection:
            return connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]

    def test_existing_notes_database_is_preserved_when_tasks_are_created(self):
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute(
                "CREATE TABLE notes (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "content TEXT NOT NULL, created_at TEXT NOT NULL)"
            )
            connection.execute(
                "INSERT INTO notes(content, created_at) VALUES (?, ?)",
                ("ancienne note", "2026-10-01T10:00:00+00:00"),
            )
        result = notes.add_task("Appeler Lucie", "demain")
        self.assertIn("28/10/2026", result)
        self.assertIn("ancienne note", notes.get_recent_notes())
        self.assertEqual(self.count("tasks"), 1)

    def test_local_relative_dates_and_weekdays_are_resolved_without_llm_calculation(self):
        for text, expected in (
            ("aujourd’hui", date(2026, 10, 27)), ("demain", date(2026, 10, 28)),
            ("après-demain", date(2026, 10, 29)), ("mardi", date(2026, 10, 27)),
            ("lundi", date(2026, 11, 2)), ("31/12/2026", date(2026, 12, 31)),
            ("2026-12-31", date(2026, 12, 31)),
        ):
            with self.subTest(text=text):
                self.assertEqual(notes.resolve_due_date(text), expected)
        with patch.object(notes, "local_today", return_value=date(2026, 12, 31)):
            self.assertEqual(notes.resolve_due_date("demain"), date(2027, 1, 1))

    def test_invalid_dates_and_content_do_not_write(self):
        for content, due in (("", "demain"), ("test", ""), ("test", "31/02/2026"),
                             ("test", "bientôt"), ("test", True), ("test", "2026-1-2"),
                             ("a" * 1001, "demain")):
            with self.subTest(content=content, due=due), self.assertRaises(ValueError):
                notes.add_task(content, due)
        self.assertFalse(self.path.exists())

    def test_due_date_must_match_source_expression_not_another_word(self):
        self.assertTrue(notes.contains_due_date("Prévu aujourd’hui.", "aujourd'hui"))
        self.assertFalse(notes.contains_due_date("après demain", "demain"))
        self.assertFalse(notes.contains_due_date("après-demain", "demain"))
        self.assertFalse(notes.contains_due_date("le lendemain", "demain"))

    def test_day_periods_are_today_even_after_the_period_has_passed(self):
        for expression in (
            "ce matin", "cet après-midi", "cet après midi", "cette après-midi",
            "cette après midi", "ce soir", "CE MATIN",
        ):
            with self.subTest(expression=expression):
                self.assertEqual(notes.resolve_due_date(expression), date(2026, 10, 27))
                request = f"Ajoute une tâche pour {expression} : appeler Lucie"
                self.assertTrue(notes.contains_due_date(request, expression))
                self.assertTrue(notes.contains_due_date(request, "aujourd'hui"))
                self.assertIn("27/10/2026", notes.add_task("appeler Lucie", expression))
        for expression in ("demain matin", "hier soir", "lundi après-midi"):
            self.assertFalse(notes.contains_due_date(expression, "aujourd'hui"))

    def test_selector_rejects_non_text_and_fake_confirmation_arguments(self):
        for selector in (True, 1, None, "", "a" * 201):
            with self.subTest(selector=selector), self.assertRaises(ValueError):
                notes.delete_note(selector, confirm=lambda _: True)
        self.assertFalse(self.path.exists())

    def test_today_and_overdue_are_separate_and_exclude_future_and_free_notes(self):
        notes.add_note("à faire aujourd'hui mais note libre")
        notes.add_task("tâche future", "demain")
        notes.add_task("tâche en retard", "26/10/2026")
        notes.add_task("tâche du jour", "aujourd'hui")
        result = notes.get_today_tasks()
        current, overdue = result.split("En retard :")
        self.assertIn("tâche du jour", current)
        self.assertNotIn("tâche en retard", current)
        self.assertIn("tâche en retard", overdue)
        self.assertNotIn("future", result)
        self.assertNotIn("note libre", result)
        with patch.object(notes, "local_today", return_value=date(2026, 10, 28)):
            self.assertIn("tâche future", notes.get_today_tasks().split("En retard :")[0])

    def test_empty_today_and_more_than_five_are_explicit_and_pages_are_accessible(self):
        self.assertEqual(notes.get_today_tasks(), "Aujourd'hui :\nAucune tâche.\nEn retard :\nAucune tâche.")
        for index in range(7):
            notes.add_task(f"tâche {index}", "aujourd'hui")
        result = notes.get_today_tasks()
        self.assertIn("D'autres tâches existent", result)
        self.assertNotIn("tâche 5", result)
        self.assertIn("décalage 5", notes.get_tasks())
        self.assertIn("tâche 5", notes.get_tasks(5))
        self.assertIn("tâche 6", notes.get_tasks(5))
        self.assertNotIn("tâche 0", notes.get_tasks(5))
        self.assertIn("Aucune tâche", notes.get_tasks(10))

    def test_list_future_tasks_and_validation_of_paging(self):
        notes.add_task("futur", "demain")
        self.assertIn("futur", notes.get_tasks())
        for offset in (-1, True, 1.5, "5", 100001):
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                notes.get_tasks(offset)

    def test_consultation_by_date_excludes_other_days_and_resolves_supported_dates(self):
        notes.add_task("ancien retard", "26/10/2026")
        notes.add_task("programme du jour", "aujourd'hui")
        notes.add_task("appeler Lucie", "demain")
        notes.add_task("courses du lundi", "lundi")
        for expression, expected in (
            ("demain", "appeler Lucie"), ("28/10/2026", "appeler Lucie"),
            ("2026-10-28", "appeler Lucie"), ("lundi", "courses du lundi"),
            ("ce matin", "programme du jour"),
        ):
            with self.subTest(expression=expression):
                result = notes.get_tasks_for_date(expression)
                self.assertIn(expected, result)
                self.assertNotIn("ancien retard", result)
        self.assertIn("Aucune tâche", notes.get_tasks_for_date("après-demain"))
        with patch.object(notes, "local_today", return_value=date(2026, 10, 28)):
            self.assertNotIn("appeler Lucie", notes.get_tasks_for_date("demain"))

    def test_date_consultation_pagination_keeps_date_and_announces_more_results(self):
        for index in range(7):
            notes.add_task(f"action {index}", "demain")
        notes.add_task("ne pas lire", "aujourd'hui")
        first = notes.get_tasks_for_date("demain")
        second = notes.get_tasks_for_date("demain", 5)
        self.assertIn("du 28/10/2026", first)
        self.assertIn("décalage 5", first)
        self.assertNotIn("action 5", first)
        self.assertIn("action 5", second)
        self.assertIn("action 6", second)
        self.assertNotIn("ne pas lire", first + second)
        for value in (True, "", "bientôt"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                notes.get_tasks_for_date(value)
        for offset in (True, -1, "5"):
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                notes.get_tasks_for_date("demain", offset)

    def test_note_and_task_with_same_id_are_deleted_independently_only_after_confirmation(self):
        notes.add_note("penser au café")
        notes.add_task("acheter du lait", "demain")
        confirm = Mock(return_value=True)
        self.assertEqual(notes.delete_note("1", confirm=confirm), "Note 1 supprimée.")
        confirm.assert_called_once_with("Note 1 : penser au café")
        self.assertEqual(self.count("notes"), 0)
        self.assertEqual(self.count("tasks"), 1)
        confirm.reset_mock()
        self.assertEqual(notes.delete_task("1", confirm=confirm), "Tâche 1 supprimée.")
        self.assertIn("28/10/2026", confirm.call_args.args[0])

    def test_refusal_does_not_delete_and_confirmation_has_no_open_transaction(self):
        notes.add_note("café")

        def refuse(_description):
            self.assertEqual(self.count("notes"), 1)
            notes.add_task("autre écriture pendant écoute", "demain")
            return False

        self.assertIn("annulée", notes.delete_note("cafe", confirm=refuse))
        self.assertEqual(self.count("notes"), 1)

    def test_ambiguity_and_missing_element_never_ask_confirmation(self):
        notes.add_note("café du matin")
        notes.add_note("café du soir")
        confirm = Mock(return_value=True)
        result = notes.delete_note("CAFE", confirm=confirm)
        self.assertIn("Plusieurs correspondances", result)
        self.assertIn("Note 1", result)
        self.assertIn("Note 2", result)
        self.assertIn("Aucune", notes.delete_note("999", confirm=confirm))
        confirm.assert_not_called()
        self.assertEqual(self.count("notes"), 2)

    def test_sql_wildcards_are_literals_for_deletion(self):
        notes.add_note("100% café")
        notes.add_note("autre")
        self.assertIn("supprimée", notes.delete_note("%", confirm=lambda _: True))
        self.assertEqual(self.count("notes"), 1)

    def test_change_during_confirmation_prevents_deleting_new_content(self):
        notes.add_task("ancien contenu", "demain")

        def confirm(_):
            with closing(sqlite3.connect(self.path)) as connection, connection:
                connection.execute("UPDATE tasks SET due_date = '2026-11-01' WHERE id = 1")
            return True

        self.assertIn("modifiée", notes.delete_task("1", confirm=confirm))
        self.assertEqual(self.count("tasks"), 1)

    def test_interruption_and_confirmation_errors_preserve_data(self):
        notes.add_note("à garder")
        for error in (KeyboardInterrupt(), RuntimeError("écoute interrompue")):
            with self.subTest(error=type(error).__name__), self.assertRaises(type(error)):
                notes.delete_note("1", confirm=Mock(side_effect=error))
            self.assertEqual(self.count("notes"), 1)

    def test_storage_errors_are_not_reported_as_empty_or_deleted(self):
        self.path.write_bytes(b"corrupted database")
        for operation in (notes.get_today_tasks, notes.get_tasks,
                          lambda: notes.delete_note("1", confirm=lambda _: True)):
            with self.assertRaises(sqlite3.DatabaseError):
                operation()
