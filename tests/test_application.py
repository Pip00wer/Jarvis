import os
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from jarvis.tools import application


class ApplicationTests(TestCase):
    def setUp(self):
        self.shortcuts = {}
        self.files = []
        self.shell = Mock()
        self.shell.CreateShortCut.side_effect = lambda path: self.shortcuts[path]
        patches = (
            patch.dict(os.environ, {"ProgramData": r"C:\shared", "APPDATA": r"C:\user"}),
            patch.object(application.win32com.client, "Dispatch", return_value=self.shell),
            patch.object(application.os.path, "isdir", return_value=True),
            patch.object(application.os.path, "isfile", return_value=True),
            patch.object(application.os, "walk", side_effect=self.walk),
            patch.object(application.os, "startfile"),
        )
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)

    def walk(self, directory):
        return [(directory, [], self.files)] if directory.startswith(r"C:\shared") else []

    def shortcut(self, name, target, arguments="", working_directory=""):
        filename = f"{name}.lnk"
        self.files.append(filename)
        path = os.path.join(r"C:\shared\Microsoft\Windows\Start Menu\Programs", filename)
        self.shortcuts[path] = SimpleNamespace(
            Targetpath=target, Arguments=arguments, WorkingDirectory=working_directory,
        )
        return path

    def test_exact_name_takes_priority_over_partial_names(self):
        exact = self.shortcut("Steam", r"C:\Steam\steam.exe")
        self.shortcut("Steam Support", r"C:\Steam\support.exe")
        candidate = application.find_application("  STEAM  ")
        self.assertEqual(candidate.shortcut, exact)

    def test_unique_partial_name_is_accepted(self):
        self.shortcut("Google Chrome", r"C:\Chrome\chrome.exe")
        self.assertEqual(application.find_application("chrome").name, "Google Chrome")

    def test_ambiguity_never_asks_confirmation_or_launches(self):
        self.shortcut("Chrome", r"C:\Chrome\chrome.exe")
        self.shortcut("Chrome Beta", r"C:\Beta\chrome.exe")
        confirm = Mock(return_value=True)
        with self.assertRaisesRegex(application.ApplicationLookupError, "ambigu"):
            application.open_application("chro", confirm=confirm)
        confirm.assert_not_called()
        application.os.startfile.assert_not_called()

    def test_same_name_with_different_targets_is_ambiguous(self):
        self.shortcut("Editor", r"C:\First\editor.exe")
        other = r"C:\user\Microsoft\Windows\Start Menu\Programs\Editor.lnk"
        self.shortcuts[other] = SimpleNamespace(
            Targetpath=r"C:\Second\editor.exe", Arguments="", WorkingDirectory="",
        )
        with patch.object(application.os, "walk", side_effect=lambda directory: [
            (directory, [], ["Editor.lnk"])
        ]), self.assertRaises(application.ApplicationLookupError):
            application.find_application("Editor")

    def test_equivalent_shortcuts_are_deduplicated(self):
        self.shortcut("Editor", r"C:\Editor\editor.exe")
        self.shortcut("Editor Copy", r"C:\Editor\editor.exe")
        self.assertIsInstance(application.find_application("edit"), application.Application)

    def test_different_shortcut_arguments_are_not_deduplicated(self):
        self.shortcut("Editor One", r"C:\Editor\editor.exe", "--profile=one")
        self.shortcut("Editor Two", r"C:\Editor\editor.exe", "--profile=two")
        with self.assertRaises(application.ApplicationLookupError):
            application.find_application("Editor")

    def test_launches_only_resolved_shortcut_after_confirmation(self):
        path = self.shortcut("Google Chrome", r"C:\Chrome\chrome.exe", "--profile=personal")
        events = []
        confirm = Mock(side_effect=lambda name: events.append(("confirm", name)) or True)
        application.os.startfile.side_effect = lambda shortcut: events.append(("launch", shortcut))
        result = application.open_application("chrome", confirm=confirm)
        self.assertEqual(events, [("confirm", "Google Chrome"), ("launch", path)])
        self.assertIn("lancée", result)

    def test_refusal_prevents_launch(self):
        self.shortcut("Steam", r"C:\Steam\steam.exe")
        result = application.open_application("Steam", confirm=Mock(return_value=False))
        self.assertIn("annulée", result)
        application.os.startfile.assert_not_called()

    def test_missing_confirmation_callback_cannot_launch(self):
        with self.assertRaises(TypeError):
            application.open_application("Steam")
        application.os.startfile.assert_not_called()

    def test_confirmation_failure_prevents_launch(self):
        self.shortcut("Steam", r"C:\Steam\steam.exe")
        with self.assertRaisesRegex(RuntimeError, "TTS"):
            application.open_application("Steam", confirm=Mock(side_effect=RuntimeError("TTS")))
        application.os.startfile.assert_not_called()

    def test_launch_failure_is_not_reported_as_success(self):
        self.shortcut("Steam", r"C:\Steam\steam.exe")
        application.os.startfile.side_effect = OSError("denied")
        with self.assertRaisesRegex(OSError, "denied"):
            application.open_application("Steam", confirm=Mock(return_value=True))

    def test_rejects_empty_names_paths_and_urls(self):
        for name in ("", " ", r"C:\Windows\notepad.exe", "https://example.com", "../tool"):
            with self.subTest(name=name), self.assertRaises(application.ApplicationLookupError):
                application.find_application(name)
        self.shell.CreateShortCut.assert_not_called()

    def test_missing_targets_and_non_executables_are_not_applications(self):
        for target in ("", r"C:\note.txt", r"C:\script.cmd", r"C:\script.ps1"):
            with self.subTest(target=target):
                self.files.clear()
                self.shortcut("Test", target)
                with self.assertRaises(application.ApplicationLookupError):
                    application.find_application("Test")
        self.files.clear()
        self.shortcut("Test", r"C:\missing.exe")
        with patch.object(application.os.path, "isfile", return_value=False):
            with self.assertRaises(application.ApplicationLookupError):
                application.find_application("Test")
