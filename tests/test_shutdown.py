from unittest import TestCase

from jarvis.tools.shutdown import is_exit_command


class ExitCommandTests(TestCase):
    def test_recognizes_complete_exit_phrases(self):
        self.assertTrue(is_exit_command("  Arrête-toi ! "))
        self.assertTrue(is_exit_command("EXIT."))
        self.assertTrue(is_exit_command("À bientôt"))

    def test_does_not_match_exit_words_inside_other_phrases(self):
        self.assertFalse(is_exit_command("N'arrête pas la musique"))
        self.assertFalse(is_exit_command("Je quitte l'application demain"))
