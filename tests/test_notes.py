from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from jarvis.tools import notes


class NotesTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "Jarvis" / "notes.sqlite3"
        patcher = patch.object(notes, "NOTES_DB_PATH", self.path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_add_creates_database_and_persists_exact_content_and_utc_date(self):
        text = "L'été : café, réunion à 15 h ?\nNe pas oublier l'agenda."
        result = notes.add_note("  " + text + "  ")
        self.assertEqual(result, f"Note 1 enregistrée : {text}")
        with closing(sqlite3.connect(self.path)) as connection:
            row = connection.execute("SELECT id, content, created_at FROM notes").fetchone()
        self.assertEqual(row[:2], (1, text))
        date = datetime.fromisoformat(row[2])
        self.assertIsNotNone(date.tzinfo)
        self.assertEqual(date.utcoffset(), timedelta(0))
        self.assertIn(text, notes.get_recent_notes())

    def test_empty_database_is_reported_for_read_and_search(self):
        self.assertEqual(notes.get_recent_notes(), "Vous n'avez aucune note enregistrée.")
        self.assertEqual(notes.search_notes("café"), "Aucune note ne correspond à cette recherche.")

    def test_recent_notes_are_limited_and_ordered_newest_first(self):
        for index in range(7):
            notes.add_note(f"contenu numéro {index}")
        result = notes.get_recent_notes()
        self.assertEqual(len(result.splitlines()), notes.RESULT_LIMIT + 1)
        self.assertNotIn("contenu numéro 0", result)
        self.assertNotIn("contenu numéro 1", result)
        self.assertLess(result.index("contenu numéro 6"), result.index("contenu numéro 2"))
        self.assertIn("Note 7, du ", result)

    def test_search_is_literal_unicode_case_insensitive_and_limited(self):
        for index in range(7):
            notes.add_note(f"ÉTÉ café {index}")
        notes.add_note("autre sujet")
        result = notes.search_notes("  ete CAFE  ")
        self.assertEqual(len(result.splitlines()), notes.RESULT_LIMIT + 1)
        self.assertNotIn("autre sujet", result)
        self.assertNotIn("ÉTÉ café 0", result)
        self.assertLess(result.index("ÉTÉ café 6"), result.index("ÉTÉ café 2"))

    def test_composed_and_decomposed_accents_are_equivalent_in_search(self):
        notes.add_note("Café")
        self.assertIn("Café", notes.search_notes("Cafe\u0301"))

    def test_search_does_not_treat_sql_or_wildcards_as_instructions(self):
        text = r"100%_local\Jarvis '); DROP TABLE notes; --"
        notes.add_note(text)
        notes.add_note("100 pour cent local")
        for query in ("%", "_", "\\", "'); DROP TABLE notes; --"):
            with self.subTest(query=query):
                result = notes.search_notes(query)
                self.assertIn(text, result)
                self.assertNotIn("100 pour cent local", result)
        self.assertIn("100 pour cent local", notes.get_recent_notes())

    def test_invalid_inputs_do_not_create_database(self):
        for function, limit in (
            (notes.add_note, notes.MAX_NOTE_LENGTH),
            (notes.search_notes, notes.MAX_QUERY_LENGTH),
        ):
            for value in (None, True, 12, [], "", " \n ", "a" * (limit + 1)):
                with self.subTest(function=function.__name__, value=value):
                    with self.assertRaises(ValueError):
                        function(value)
                    self.assertFalse(self.path.exists())

    def test_exact_length_limits_are_accepted(self):
        text = "a" * notes.MAX_NOTE_LENGTH
        self.assertIn(text, notes.add_note(text))
        self.assertIn(text, notes.search_notes("a" * notes.MAX_QUERY_LENGTH))

    def test_identical_notes_in_separate_requests_are_kept(self):
        notes.add_note("penser au café")
        notes.add_note("penser au café")
        result = notes.get_recent_notes()
        self.assertIn("Note 1,", result)
        self.assertIn("Note 2,", result)

    def test_corrupted_database_is_not_replaced_or_reported_as_empty(self):
        self.path.parent.mkdir()
        data = b"not a SQLite database"
        self.path.write_bytes(data)
        for function in (notes.get_recent_notes, lambda: notes.add_note("test")):
            with self.assertRaises(sqlite3.DatabaseError):
                function()
        self.assertEqual(self.path.read_bytes(), data)

    def test_unavailable_directory_raises_instead_of_reporting_success(self):
        self.path.parent.write_text("not a directory", encoding="utf-8")
        with self.assertRaises(OSError):
            notes.add_note("test")

    def test_manage_notes_and_tasks_dispatch_and_validate_arguments(self):
        confirm = lambda _desc: True
        self.assertIn(
            "Note 1 enregistrée : acheter du café",
            notes.manage_notes("add", content="acheter du café", confirm=confirm),
        )
        self.assertIn("acheter du café", notes.manage_notes("recent", confirm=confirm))
        self.assertIn("acheter du café", notes.manage_notes("search", query="cafe", confirm=confirm))
        self.assertEqual(
            notes.manage_notes("delete", selector="1", confirm=confirm),
            "Note 1 supprimée.",
        )

        self.assertIn(
            "Tâche 1 prévue le",
            notes.manage_tasks("add", content="appeler Lucie", due_date="aujourd'hui", confirm=confirm),
        )
        self.assertIn("appeler Lucie", notes.manage_tasks("today", confirm=confirm))
        self.assertIn("appeler Lucie", notes.manage_tasks("list", offset=0, confirm=confirm))
        self.assertIn("appeler Lucie", notes.manage_tasks("for_date", due_date="aujourd'hui", confirm=confirm))
        self.assertIn("terminée", notes.manage_tasks("complete", selector="Lucie", confirm=confirm))
        self.assertIn("appeler Lucie", notes.manage_tasks("completed", offset=0, confirm=confirm))
        self.assertEqual(
            notes.manage_tasks("delete", selector="1", confirm=confirm),
            "Tâche 1 supprimée.",
        )

        for kwargs in (
            {"action": "unknown"},
            {"action": "add", "content": ""},
            {"action": "add", "content": "ok", "query": "interdit"},
            {"action": "recent", "selector": "1"},
            {"action": "search", "query": ""},
            {"action": "delete", "selector": ""},
        ):
            with self.subTest(note_kwargs=kwargs):
                with self.assertRaises(ValueError):
                    notes.validate_note_arguments(**kwargs)

        for kwargs in (
            {"action": "unknown"},
            {"action": "add", "content": "x", "due_date": "bientôt"},
            {"action": "add", "content": "x", "due_date": "demain", "offset": 5},
            {"action": "today", "offset": 5},
            {"action": "list", "offset": True},
            {"action": "list", "offset": -1},
            {"action": "for_date", "due_date": ""},
            {"action": "complete", "selector": ""},
            {"action": "delete", "selector": "", "content": "interdit"},
        ):
            with self.subTest(task_kwargs=kwargs):
                with self.assertRaises(ValueError):
                    notes.validate_task_arguments(**kwargs)
