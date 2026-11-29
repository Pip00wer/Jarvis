import gc
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import threading
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

import httpx
import pywintypes

from jarvis import launcher
from jarvis.config import OLLAMA_HOST


class LauncherOllamaTests(TestCase):
    def test_returns_immediately_when_ollama_already_ready(self):
        response = SimpleNamespace(is_success=True)
        with (
            patch.object(launcher.httpx, "get", return_value=response) as get,
            patch.object(launcher.subprocess, "Popen") as popen,
        ):
            launcher.ensure_ollama()

        get.assert_called_once_with(
            f"{OLLAMA_HOST}/api/version",
            timeout=1.0,
            trust_env=False,
            follow_redirects=False,
        )
        popen.assert_not_called()

    def test_starts_ollama_serve_and_waits_until_ready(self):
        process = Mock()
        process.poll.return_value = None
        responses = [
            httpx.ConnectError("down"),
            httpx.ConnectError("starting"),
            SimpleNamespace(is_success=True),
        ]
        with (
            patch.object(launcher.httpx, "get", side_effect=responses),
            patch.object(launcher.shutil, "which", return_value=r"C:\Ollama\ollama.exe"),
            patch.object(launcher.subprocess, "Popen", return_value=process) as popen,
            patch.object(launcher.time, "sleep") as sleep,
            patch.object(launcher.time, "monotonic", side_effect=[0.0, 0.5, 1.0]),
        ):
            launcher.ensure_ollama(timeout=10.0, poll_interval=0.5)

        popen.assert_called_once()
        args, kwargs = popen.call_args
        self.assertEqual(args[0], [r"C:\Ollama\ollama.exe", "serve"])
        self.assertEqual(kwargs["stdin"], launcher.subprocess.DEVNULL)
        self.assertEqual(kwargs["stdout"], launcher.subprocess.DEVNULL)
        self.assertEqual(kwargs["stderr"], launcher.subprocess.DEVNULL)
        sleep.assert_called_once_with(0.5)

    def test_errors_clearly_when_ollama_not_installed(self):
        with (
            patch.object(launcher.httpx, "get", side_effect=httpx.ConnectError("down")),
            patch.object(launcher.shutil, "which", return_value=None),
            patch.object(launcher.subprocess, "Popen") as popen,
            self.assertRaisesRegex(RuntimeError, "introuvable"),
        ):
            launcher.ensure_ollama()
        popen.assert_not_called()

    def test_fails_fast_when_ollama_serve_exits_early(self):
        process = Mock()
        process.poll.return_value = 2
        with (
            patch.object(launcher.httpx, "get", side_effect=httpx.ConnectError("down")),
            patch.object(launcher.shutil, "which", return_value="ollama"),
            patch.object(launcher.subprocess, "Popen", return_value=process),
            patch.object(launcher.time, "sleep") as sleep,
            patch.object(launcher.time, "monotonic", side_effect=[0.0, 0.1]),
            self.assertRaisesRegex(RuntimeError, "code 2"),
        ):
            launcher.ensure_ollama(timeout=10.0, poll_interval=0.5)
        sleep.assert_not_called()

    def test_errors_on_startup_timeout(self):
        process = Mock()
        process.poll.return_value = None
        with (
            patch.object(launcher.httpx, "get", side_effect=httpx.ConnectError("down")),
            patch.object(launcher.shutil, "which", return_value="ollama"),
            patch.object(launcher.subprocess, "Popen", return_value=process),
            patch.object(launcher.time, "sleep"),
            patch.object(launcher.time, "monotonic", side_effect=[0.0, 5.0, 10.5]),
            self.assertRaisesRegex(RuntimeError, "10 s"),
        ):
            launcher.ensure_ollama(timeout=10.0, poll_interval=0.5)

    def test_wraps_popen_oserror(self):
        with (
            patch.object(launcher.httpx, "get", side_effect=httpx.ConnectError("down")),
            patch.object(launcher.shutil, "which", return_value="ollama"),
            patch.object(launcher.subprocess, "Popen", side_effect=OSError("access denied")),
            self.assertRaisesRegex(RuntimeError, "access denied"),
        ):
            launcher.ensure_ollama()

    def test_treats_non_success_http_status_as_not_ready(self):
        process = Mock()
        process.poll.return_value = None
        responses = [
            SimpleNamespace(is_success=False),
            SimpleNamespace(is_success=False),
            SimpleNamespace(is_success=True),
        ]
        with (
            patch.object(launcher.httpx, "get", side_effect=responses),
            patch.object(launcher.shutil, "which", return_value="ollama"),
            patch.object(launcher.subprocess, "Popen", return_value=process) as popen,
            patch.object(launcher.time, "sleep") as sleep,
            patch.object(launcher.time, "monotonic", side_effect=[0.0, 0.5]),
        ):
            launcher.ensure_ollama(timeout=10.0, poll_interval=0.5)

        popen.assert_called_once()
        sleep.assert_called_once_with(0.5)

    def test_reports_early_exit_after_last_sleep_instead_of_timeout(self):
        process = Mock()
        process.poll.side_effect = [None, 3]
        with (
            patch.object(launcher.httpx, "get", side_effect=httpx.ConnectError("down")),
            patch.object(launcher.shutil, "which", return_value="ollama"),
            patch.object(launcher.subprocess, "Popen", return_value=process),
            patch.object(launcher.time, "sleep") as sleep,
            patch.object(launcher.time, "monotonic", side_effect=[0.0, 9.8, 10.3]),
            self.assertRaisesRegex(RuntimeError, "code 3"),
        ):
            launcher.ensure_ollama(timeout=10.0, poll_interval=0.5)

        sleep.assert_called_once_with(0.5)

    def test_detach_process_closes_handle_without_resource_warning(self):
        fake_handle = Mock()
        fake_process = subprocess.Popen.__new__(subprocess.Popen)
        fake_process._child_created = True
        fake_process.returncode = None
        fake_process.pid = 4242
        fake_process._handle = fake_handle

        launcher._detach_process(fake_process)
        del fake_process
        gc.collect()

        fake_handle.Close.assert_called_once_with()

    def test_ensure_ollama_stops_early_when_stop_event_is_set(self):
        stop_event = threading.Event()
        process = Mock()
        process.poll.return_value = None

        def wait_and_stop(_timeout):
            stop_event.set()
            return True

        stop_event.wait = wait_and_stop
        with (
            patch.object(launcher.httpx, "get", side_effect=httpx.ConnectError("down")),
            patch.object(launcher.shutil, "which", return_value="ollama"),
            patch.object(launcher.subprocess, "Popen", return_value=process),
            patch.object(launcher.time, "monotonic", side_effect=[0.0, 0.2]),
        ):
            launcher.ensure_ollama(timeout=10.0, poll_interval=0.5, stop_event=stop_event)


class LauncherShortcutTests(TestCase):
    def test_install_and_remove_start_menu_shortcut(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            appdata = root / "appdata"
            script = root / "launch_jarvis.cmd"
            script.write_text("@echo off\n", encoding="utf-8")

            shortcut_obj = Mock()
            shell = Mock()
            shell.CreateShortCut.return_value = shortcut_obj

            with (
                patch.dict(os.environ, {"APPDATA": str(appdata)}),
                patch("win32com.client.Dispatch", return_value=shell),
            ):
                created = launcher.install_start_menu_shortcut(launcher_script=script)

            expected = (
                appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Jarvis.lnk"
            )
            self.assertEqual(created, expected)
            self.assertTrue(expected.parent.is_dir())
            shell.CreateShortCut.assert_called_once_with(str(expected))
            self.assertEqual(shortcut_obj.Targetpath, str(script.resolve()))
            self.assertEqual(shortcut_obj.WorkingDirectory, str(root.resolve()))
            shortcut_obj.Save.assert_called_once_with()

            # Simule le fichier .lnk sur disque pour vérifier la suppression.
            expected.write_bytes(b"lnk")
            with patch.dict(os.environ, {"APPDATA": str(appdata)}):
                self.assertTrue(launcher.remove_start_menu_shortcut())
                self.assertFalse(expected.exists())
                self.assertFalse(launcher.remove_start_menu_shortcut())

    def test_install_refuses_missing_launcher_script(self):
        with TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing.cmd"
            with self.assertRaises(FileNotFoundError):
                launcher.install_start_menu_shortcut(
                    shortcut_path=Path(tmp) / "Jarvis.lnk",
                    launcher_script=missing,
                )

    def test_start_menu_shortcut_path_requires_appdata(self):
        with (
            patch.dict(os.environ, {}, clear=True),
            self.assertRaisesRegex(RuntimeError, "APPDATA"),
        ):
            launcher.start_menu_shortcut_path()

    def test_install_wraps_com_error_as_runtime_error(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = root / "launch_jarvis.cmd"
            script.write_text("@echo off\n", encoding="utf-8")

            shell = Mock()
            shortcut_obj = Mock()
            shortcut_obj.Save.side_effect = pywintypes.com_error(-2147024891, "Access denied", None, None)
            shell.CreateShortCut.return_value = shortcut_obj

            with (
                patch("win32com.client.Dispatch", return_value=shell),
                self.assertRaisesRegex(RuntimeError, "Impossible de créer le raccourci Windows"),
            ):
                launcher.install_start_menu_shortcut(
                    shortcut_path=root / "Jarvis.lnk",
                    launcher_script=script,
                )


class LauncherCliTests(TestCase):
    def test_main_ensures_ollama_then_runs_jarvis(self):
        with (
            patch.object(launcher, "ensure_ollama") as ensure,
            patch("jarvis.main.main", return_value=0) as jarvis_main,
        ):
            self.assertEqual(launcher.main([]), 0)
        ensure.assert_called_once_with()
        jarvis_main.assert_called_once_with()

    def test_main_returns_1_on_ollama_error_without_starting_jarvis(self):
        with (
            patch.object(launcher, "ensure_ollama", side_effect=RuntimeError("no ollama")),
            patch("jarvis.main.main") as jarvis_main,
        ):
            self.assertEqual(launcher.main([]), 1)
        jarvis_main.assert_not_called()

    def test_main_returns_0_on_keyboard_interrupt_during_startup(self):
        with (
            patch.object(launcher, "ensure_ollama", side_effect=KeyboardInterrupt),
            patch("jarvis.main.main") as jarvis_main,
        ):
            self.assertEqual(launcher.main([]), 0)
        jarvis_main.assert_not_called()

    def test_shortcut_flags_never_start_ollama_or_jarvis(self):
        with (
            patch.object(launcher, "install_start_menu_shortcut", return_value=Path("Jarvis.lnk")) as install,
            patch.object(launcher, "remove_start_menu_shortcut", return_value=True) as remove,
            patch.object(launcher, "ensure_ollama") as ensure,
            patch("jarvis.main.main") as jarvis_main,
        ):
            self.assertEqual(launcher.main(["--install-shortcut"]), 0)
            self.assertEqual(launcher.main(["--remove-shortcut"]), 0)
        install.assert_called_once_with()
        remove.assert_called_once_with()
        ensure.assert_not_called()
        jarvis_main.assert_not_called()

    def test_shortcut_flags_return_1_on_errors_without_starting_jarvis(self):
        for flag, target, error in (
            ("--install-shortcut", "install_start_menu_shortcut", FileNotFoundError("absent")),
            ("--install-shortcut", "install_start_menu_shortcut", RuntimeError("COM error")),
            ("--remove-shortcut", "remove_start_menu_shortcut", RuntimeError("APPDATA")),
            ("--remove-shortcut", "remove_start_menu_shortcut", PermissionError("locked")),
        ):
            with self.subTest(flag=flag, error=type(error).__name__):
                with (
                    patch.object(launcher, target, side_effect=error),
                    patch.object(launcher, "ensure_ollama") as ensure,
                    patch("jarvis.main.main") as jarvis_main,
                ):
                    self.assertEqual(launcher.main([flag]), 1)
                ensure.assert_not_called()
                jarvis_main.assert_not_called()

    def test_tray_flag_delegates_to_run_tray(self):
        with (
            patch("jarvis.tray.run_tray", return_value=0) as run_tray,
            patch.object(launcher, "ensure_ollama") as ensure,
            patch("jarvis.main.main") as jarvis_main,
        ):
            self.assertEqual(launcher.main(["--tray"]), 0)
        run_tray.assert_called_once_with()
        ensure.assert_not_called()
        jarvis_main.assert_not_called()

    def test_console_flag_runs_console_flow(self):
        with (
            patch.object(launcher, "ensure_ollama") as ensure,
            patch("jarvis.main.main", return_value=0) as jarvis_main,
        ):
            self.assertEqual(launcher.main(["--console"]), 0)
        ensure.assert_called_once_with()
        jarvis_main.assert_called_once_with()

    def test_console_flag_returns_1_cleanly_on_config_value_error(self):
        import builtins

        real_import = builtins.__import__

        def fail_jarvis_main(name, globals=None, locals=None, fromlist=(), level=0):
            if name == "jarvis" and fromlist and "main" in fromlist:
                raise ValueError("JARVIS_WAKE_WORD_GAIN invalide")
            return real_import(name, globals, locals, fromlist, level)

        with (
            patch.object(launcher, "ensure_ollama") as ensure,
            patch("builtins.__import__", side_effect=fail_jarvis_main),
        ):
            self.assertEqual(launcher.main(["--console"]), 1)
        ensure.assert_called_once_with()
