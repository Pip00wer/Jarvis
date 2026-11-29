from contextlib import redirect_stdout
from io import StringIO
import sys
import threading
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch

import numpy as np
import win32con
import winerror

from jarvis import main as main_module
from jarvis import tray
from jarvis.runtime import MemoryLogBuffer, RuntimeController, STATE_LABELS, TrayState
from jarvis.voice import speech_to_text as stt
from jarvis.voice import text_to_speech as tts
from jarvis.voice import wake_word


class RuntimeControllerTests(TestCase):
    def test_state_changes_notify_only_on_transition(self):
        seen = []
        controller = RuntimeController(on_state_change=seen.append)
        self.assertEqual(controller.state, TrayState.STARTING)

        controller.set_state(TrayState.STARTING)
        controller.set_state(TrayState.IDLE)
        controller.set_state(TrayState.IDLE)
        controller.set_state(TrayState.LISTENING)
        self.assertEqual(seen, [TrayState.IDLE, TrayState.LISTENING])

    def test_pause_and_resume_wait_loop(self):
        controller = RuntimeController()
        self.assertTrue(controller.toggle_paused())
        self.assertTrue(controller.is_paused())

        resumed = threading.Timer(0.03, controller.set_paused, args=(False,))
        resumed.start()
        try:
            self.assertTrue(controller.wait_while_paused(poll_interval=0.01))
        finally:
            resumed.cancel()
        self.assertFalse(controller.is_paused())

    def test_stop_unblocks_paused_wait_and_closes_registered_client(self):
        controller = RuntimeController()
        inner_client = Mock()
        ollama_client = SimpleNamespace(_client=inner_client)
        controller.register_client(ollama_client)
        controller.set_paused(True)

        stopper = threading.Timer(0.03, controller.request_stop)
        stopper.start()
        try:
            self.assertFalse(controller.wait_while_paused(poll_interval=0.01))
        finally:
            stopper.cancel()

        inner_client.close.assert_called_once_with()

    def test_wake_event_unblocks_paused_wait_without_unpausing(self):
        controller = RuntimeController()
        controller.set_paused(True)
        wake = threading.Event()

        trigger = threading.Timer(0.03, wake.set)
        trigger.start()
        try:
            self.assertTrue(controller.wait_while_paused(poll_interval=0.01, wake_event=wake))
        finally:
            trigger.cancel()

        self.assertTrue(controller.is_paused())

    def test_memory_log_buffer_is_bounded_and_normalizes_newlines(self):
        updates = []
        mirror = StringIO()
        buf = MemoryLogBuffer(max_lines=3, mirror=mirror, on_update=lambda: updates.append(1))
        buf.write("ligne 1\nligne 2\r\n")
        buf.write("ligne 3\nligne 4\npartiel")

        self.assertEqual(buf.get_text("\r\n"), "ligne 2\r\nligne 3\r\nligne 4\r\npartiel")
        self.assertEqual(len(updates), 2)
        self.assertIn("ligne 4", mirror.getvalue())
        self.assertFalse(buf.isatty())


class InterruptibleAudioTests(TestCase):
    def test_wake_word_record_command_closes_stream_on_pause_before_detection(self):
        pause_event = threading.Event()
        calls = 0

        class FakeStream:
            closed = False

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                self.closed = True

            def read(self, size):
                nonlocal calls
                calls += 1
                if calls == 2:
                    pause_event.set()
                return np.zeros((size, 1), dtype=np.int16), False

        stream = FakeStream()
        with (
            redirect_stdout(StringIO()),
            patch.object(wake_word, "_get_model", return_value=Mock()),
            patch.object(wake_word.sd, "InputStream", return_value=stream),
            patch.object(wake_word, "_detect", return_value=False),
            patch.object(wake_word.tts, "play_wake_sound") as chime,
        ):
            result = wake_word.record_command(pause_event=pause_event)

        self.assertIsNone(result)
        self.assertTrue(stream.closed)
        chime.assert_not_called()

    def test_wake_word_pause_does_not_abort_command_already_detected(self):
        pause_event = threading.Event()
        woken = []

        class FakeStream:
            closed = False

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                self.closed = True

            def read(self, size):
                return np.ones((size, 1), dtype=np.int16), False

        def on_wake():
            woken.append(True)
            pause_event.set()

        stream = FakeStream()
        with (
            redirect_stdout(StringIO()),
            patch.object(wake_word, "_get_model", return_value=Mock()),
            patch.object(wake_word.sd, "InputStream", return_value=stream),
            patch.object(wake_word, "_detect", side_effect=[True]),
            patch.object(wake_word.va, "is_speech", return_value=False),
            patch.object(wake_word.stt, "preload"),
            patch.object(wake_word.tts, "play_wake_sound"),
        ):
            result = wake_word.record_command(pause_event=pause_event, on_wake=on_wake)

        self.assertIsNotNone(result)
        self.assertEqual(woken, [True])
        self.assertTrue(stream.closed)

    def test_wake_word_stop_aborts_immediately_even_after_detection(self):
        stop_event = threading.Event()

        class FakeStream:
            closed = False

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                self.closed = True

            def read(self, size):
                return np.ones((size, 1), dtype=np.int16), False

        stream = FakeStream()
        with (
            redirect_stdout(StringIO()),
            patch.object(wake_word, "_get_model", return_value=Mock()),
            patch.object(wake_word.sd, "InputStream", return_value=stream),
            patch.object(wake_word, "_detect", side_effect=[True]),
            patch.object(wake_word.stt, "preload"),
            patch.object(wake_word.tts, "play_wake_sound"),
        ):
            result = wake_word.record_command(stop_event=stop_event, on_wake=stop_event.set)

        self.assertIsNone(result)
        self.assertTrue(stream.closed)

    def test_stt_record_audio_stops_and_closes_stream_when_stop_event_set(self):
        stop_event = threading.Event()

        class FakeStream:
            closed = False

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                self.closed = True

            def read(self, size):
                stop_event.set()
                return np.zeros((size, 1), dtype=np.int16), False

        stream = FakeStream()
        with (
            redirect_stdout(StringIO()),
            patch.object(stt.sd, "InputStream", return_value=stream),
        ):
            result = stt.record_audio(stop_event=stop_event)

        self.assertIsNone(result)
        self.assertTrue(stream.closed)

    def test_tts_speak_stops_cleanly_on_stop_event(self):
        stop_event = threading.Event()
        voice = Mock()
        voice.config.sample_rate = 22050

        def synthesize(_text, output):
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(22050)
            output.writeframes(b"\0\0" * 2205)

        voice.synthesize_wav.side_effect = synthesize
        busy_calls = 0

        def get_busy():
            nonlocal busy_calls
            busy_calls += 1
            if busy_calls >= 2:
                stop_event.set()
            return True

        with (
            patch.object(tts, "_voice", None),
            patch.object(tts, "require_files"),
            patch.object(tts.PiperVoice, "load", return_value=voice),
            patch.object(tts.pygame, "mixer") as mixer,
        ):
            mixer.get_init.return_value = (44100, -16, 2)
            mixer.music.get_busy.side_effect = get_busy
            self.assertTrue(tts.speak("Long texte", stop_event=stop_event))
            mixer.music.stop.assert_called_once()
            mixer.music.unload.assert_called_once()


class MainControllerIntegrationTests(TestCase):
    def test_main_transitions_states_and_exits_silently_on_stop(self):
        states = []
        controller = RuntimeController(on_state_change=states.append)
        client = MagicMock()
        client.__enter__.return_value = client

        def fake_record_command(stop_event=None, pause_event=None, on_wake=None):
            if on_wake is not None:
                on_wake()
            controller.request_stop()
            return None

        with (
            redirect_stdout(StringIO()),
            patch.object(main_module, "_prepare", return_value=client),
            patch.object(main_module.wake_word, "record_command", side_effect=fake_record_command),
            patch.object(main_module.tts, "speak", return_value=True) as speak,
            patch.object(main_module.tts, "close") as close_tts,
            patch.object(main_module.stt, "unload") as unload_stt,
        ):
            code = main_module.main(controller=controller)

        self.assertEqual(code, 0)
        self.assertEqual(states, [TrayState.BUSY, TrayState.IDLE, TrayState.LISTENING])
        speak.assert_called_once_with("Jarvis est prêt.", stop_event=controller.stop_event)
        close_tts.assert_called_once()
        unload_stt.assert_called_once()

    def test_main_pauses_and_resumes_without_speaking_empty_error(self):
        states = []
        controller = RuntimeController(on_state_change=states.append)
        client = MagicMock()
        client.__enter__.return_value = client
        attempts = 0

        def fake_record_command(stop_event=None, pause_event=None, on_wake=None):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                controller.set_paused(True)
                threading.Timer(0.03, controller.set_paused, args=(False,)).start()
                return None
            controller.request_stop()
            return None

        with (
            redirect_stdout(StringIO()),
            patch.object(main_module, "_prepare", return_value=client),
            patch.object(main_module.wake_word, "record_command", side_effect=fake_record_command),
            patch.object(main_module.tts, "speak", return_value=True) as speak,
            patch.object(main_module.tts, "close"),
            patch.object(main_module.stt, "unload"),
        ):
            code = main_module.main(controller=controller)

        self.assertEqual(code, 0)
        self.assertEqual(attempts, 2)
        self.assertIn(TrayState.PAUSED, states)
        speak.assert_called_once_with("Jarvis est prêt.", stop_event=controller.stop_event)

    def test_main_reports_fatal_error_to_controller(self):
        errors = []
        controller = RuntimeController(on_fatal_error=errors.append)
        with (
            redirect_stdout(StringIO()),
            patch.object(main_module, "_prepare", side_effect=RuntimeError("micro absent")),
            patch.object(main_module.tts, "close"),
            patch.object(main_module.stt, "unload"),
        ):
            code = main_module.main(controller=controller)

        self.assertEqual(code, 1)
        self.assertEqual(errors, ["micro absent"])

    def test_main_recovers_automatically_on_transient_portaudio_error(self):
        states = []
        errors = []
        controller = RuntimeController(on_state_change=states.append, on_fatal_error=errors.append)
        client = MagicMock()
        client.__enter__.return_value = client
        attempts = 0

        def fake_record_command(stop_event=None, pause_event=None, on_wake=None):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise main_module.sd.PortAudioError("casque basculé")
            controller.request_stop()
            return None

        with (
            redirect_stdout(StringIO()),
            patch.object(main_module, "_prepare", return_value=client),
            patch.object(main_module, "_refresh_audio_devices") as refresh,
            patch.object(main_module.wake_word, "record_command", side_effect=fake_record_command),
            patch.object(main_module.tts, "speak", return_value=True) as speak,
            patch.object(main_module.tts, "close"),
            patch.object(main_module.stt, "unload"),
        ):
            code = main_module.main(controller=controller)

        self.assertEqual(code, 0)
        self.assertEqual(errors, [])
        self.assertEqual(attempts, 2)
        refresh.assert_called_once_with()
        self.assertNotIn(TrayState.PAUSED, states)
        speak.assert_called_once_with("Jarvis est prêt.", stop_event=controller.stop_event)

    def test_main_pauses_on_persistent_portaudio_error_and_refreshes_on_resume(self):
        states = []
        errors = []
        controller = RuntimeController(on_state_change=states.append, on_fatal_error=errors.append)
        client = MagicMock()
        client.__enter__.return_value = client
        attempts = 0
        waited = 0

        def fake_record_command(stop_event=None, pause_event=None, on_wake=None):
            nonlocal attempts
            attempts += 1
            if attempts in (1, 2):
                raise main_module.sd.PortAudioError("micro débranché")
            controller.request_stop()
            return None

        def fake_wait_while_paused(poll_interval=0.05):
            nonlocal waited
            waited += 1
            self.assertTrue(controller.is_paused())
            controller.set_paused(False)
            return True

        output = StringIO()
        with (
            redirect_stdout(output),
            patch.object(main_module, "_prepare", return_value=client),
            patch.object(main_module, "_refresh_audio_devices") as refresh,
            patch.object(controller, "wait_while_paused", side_effect=fake_wait_while_paused),
            patch.object(main_module.wake_word, "record_command", side_effect=fake_record_command),
            patch.object(main_module.tts, "speak", return_value=True) as speak,
            patch.object(main_module.tts, "close"),
            patch.object(main_module.stt, "unload"),
        ):
            code = main_module.main(controller=controller)

        self.assertEqual(code, 0)
        self.assertEqual(errors, [])
        self.assertEqual(attempts, 3)
        self.assertEqual(waited, 1)
        self.assertEqual(refresh.call_count, 2)
        self.assertIn(TrayState.PAUSED, states)
        self.assertIn("Écoute mise en pause", output.getvalue())
        speak.assert_called_once_with("Jarvis est prêt.", stop_event=controller.stop_event)

    def test_main_announces_expired_timer_while_paused_without_opening_mic(self):
        states = []
        controller = RuntimeController(on_state_change=states.append)
        controller.set_paused(True)
        client = MagicMock()
        client.__enter__.return_value = client
        wait_calls = 0

        fake_expired = [
            main_module.timers.ExpiredTimer(timer_id=1, label="pâtes", duration_seconds=60)
        ]
        expired_pending = False

        def fake_wait_while_paused(poll_interval=0.05, wake_event=None):
            nonlocal wait_calls, expired_pending
            wait_calls += 1
            if wait_calls == 1:
                self.assertIs(wake_event, main_module.timers.due_event)
                expired_pending = True
                return True
            controller.request_stop()
            return False

        def pop_expired():
            nonlocal expired_pending
            if expired_pending:
                expired_pending = False
                return list(fake_expired)
            return []

        with (
            redirect_stdout(StringIO()),
            patch.object(main_module, "_prepare", return_value=client),
            patch.object(controller, "wait_while_paused", side_effect=fake_wait_while_paused),
            patch.object(main_module.timers, "has_active", side_effect=lambda: wait_calls == 0),
            patch.object(main_module.timers, "has_expired", side_effect=lambda: expired_pending),
            patch.object(main_module.timers, "pop_expired", side_effect=pop_expired),
            patch.object(main_module.wake_word, "record_command") as record,
            patch.object(main_module.tts, "play_timer_sound", return_value=True) as chime,
            patch.object(main_module.tts, "speak", return_value=True) as speak,
            patch.object(main_module.tts, "close"),
            patch.object(main_module.stt, "unload"),
        ):
            code = main_module.main(controller=controller)

        self.assertEqual(code, 0)
        record.assert_not_called()
        chime.assert_called_once_with(stop_event=controller.stop_event)
        spoken = [call.args[0] for call in speak.call_args_list]
        self.assertEqual(spoken, ["Jarvis est prêt.", "Le minuteur pâtes est terminé."])
        self.assertEqual(states[-1], TrayState.PAUSED)

    def test_refresh_audio_devices_terminates_then_initializes_and_guards_errors(self):
        events = []
        with (
            patch.object(main_module.sd, "_terminate", side_effect=lambda: events.append("term")),
            patch.object(main_module.sd, "_initialize", side_effect=lambda: events.append("init")),
            patch.object(main_module.tts, "reinitialize", side_effect=lambda: events.append("tts")),
        ):
            main_module._refresh_audio_devices()
        self.assertEqual(events, ["term", "init", "tts"])

        events.clear()
        with (
            redirect_stdout(StringIO()),
            patch.object(
                main_module.sd, "_terminate", side_effect=main_module.sd.PortAudioError("busy"),
            ),
            patch.object(main_module.sd, "_initialize", side_effect=lambda: events.append("init")),
            patch.object(main_module.tts, "reinitialize", side_effect=lambda: events.append("tts")),
        ):
            main_module._refresh_audio_devices()
        self.assertEqual(events, ["tts"])

        output = StringIO()
        with (
            redirect_stdout(output),
            patch.object(main_module.sd, "_terminate"),
            patch.object(main_module.sd, "_initialize"),
            patch.object(
                main_module.tts,
                "reinitialize",
                side_effect=main_module.tts.pygame.error("no speaker"),
            ),
        ):
            main_module._refresh_audio_devices()
        self.assertIn("Réinitialisation sortie audio échouée", output.getvalue())


class TrayWin32UnitTests(TestCase):
    def test_render_circle_bgra_has_expected_size_and_colors(self):
        for state in TrayState:
            self.assertIn(state, STATE_LABELS)
            self.assertIn(state, tray.STATE_COLORS)

        rgb = (46, 204, 113)
        raw = tray.render_circle_bgra(rgb, size=32)
        self.assertEqual(len(raw), 32 * 32 * 4)
        grid = np.frombuffer(raw, dtype=np.uint8).reshape(32, 32, 4)
        # Coins transparents, centre opaque dans la couleur demandée (ordre BGRA).
        self.assertEqual(int(grid[0, 0, 3]), 0)
        self.assertEqual(tuple(int(v) for v in grid[16, 16]), (113, 204, 46, 255))

    def test_single_instance_lock_acquires_and_releases_mutex(self):
        with (
            patch.object(tray.win32event, "CreateMutex", return_value=1234) as create,
            patch.object(tray.win32api, "GetLastError", return_value=0),
            patch.object(tray.win32api, "CloseHandle") as close_handle,
        ):
            with tray.SingleInstanceLock("Local\\TestMutex") as acquired:
                self.assertTrue(acquired)
            create.assert_called_once_with(None, False, "Local\\TestMutex")
            close_handle.assert_called_once_with(1234)

    def test_single_instance_lock_rejects_duplicate_and_closes_handle(self):
        with (
            patch.object(tray.win32event, "CreateMutex", return_value=5678),
            patch.object(tray.win32api, "GetLastError", return_value=winerror.ERROR_ALREADY_EXISTS),
            patch.object(tray.win32api, "CloseHandle") as close_handle,
        ):
            with tray.SingleInstanceLock("Local\\TestMutex") as acquired:
                self.assertFalse(acquired)
            close_handle.assert_called_once_with(5678)

    def test_tray_app_menu_commands_and_log_close_behavior(self):
        controller = RuntimeController()
        controller.set_state(TrayState.IDLE)
        log_buffer = MemoryLogBuffer()
        log_buffer.write("Bonjour journal\n")

        with (
            patch.object(tray.win32api, "GetModuleHandle", return_value=1),
            patch.object(tray.win32gui, "RegisterWindowMessage", return_value=49999),
        ):
            app = tray.TrayApp(controller, log_buffer)
        app._tray_hwnd = 100
        app._log_hwnd = 200
        app._edit_hwnd = 300
        app._tray_added = True
        app._icons = {state: index + 10 for index, state in enumerate(TrayState)}

        # Menu contextuel : 3 actions + 1 séparateur.
        with (
            patch.object(tray.win32gui, "CreatePopupMenu", return_value=777),
            patch.object(tray.win32gui, "AppendMenu") as append_menu,
            patch.object(tray.win32gui, "GetCursorPos", return_value=(10, 20)),
            patch.object(tray.win32gui, "SetForegroundWindow"),
            patch.object(tray.win32gui, "TrackPopupMenu"),
            patch.object(tray.win32gui, "PostMessage"),
            patch.object(tray.win32gui, "DestroyMenu") as destroy_menu,
            patch.object(tray.win32gui, "IsWindowVisible", return_value=False),
        ):
            app._show_context_menu()

        labels = [
            call.args[3]
            for call in append_menu.call_args_list
            if call.args[1] == win32con.MF_STRING
        ]
        self.assertEqual(
            labels,
            ["Mettre en pause l'écoute", "Afficher le journal", "Quitter"],
        )
        destroy_menu.assert_called_once_with(777)

        # Pause depuis le menu.
        with redirect_stdout(StringIO()):
            app._handle_command(tray.ID_TOGGLE_PAUSE)
        self.assertTrue(controller.is_paused())
        self.assertEqual(controller.state, TrayState.PAUSED)

        # Double-clic sur l'icône affiche le journal et rafraîchit le texte.
        with (
            patch.object(tray.win32gui, "IsWindowVisible", return_value=False),
            patch.object(tray.win32gui, "SetWindowText") as set_text,
            patch.object(tray.win32gui, "SendMessage"),
            patch.object(tray.win32gui, "ShowWindow") as show_window,
            patch.object(tray.win32gui, "SetForegroundWindow"),
        ):
            app._tray_wndproc(100, tray.WM_TRAY_CALLBACK, 0, win32con.WM_LBUTTONDBLCLK)
        set_text.assert_called_once_with(300, "Bonjour journal")
        show_window.assert_called_once_with(200, win32con.SW_SHOW)

        # Croix X de la fenêtre de journal = masquer uniquement (ne quitte pas Jarvis).
        with patch.object(tray.win32gui, "ShowWindow") as show_window:
            self.assertEqual(app._log_wndproc(200, win32con.WM_CLOSE, 0, 0), 0)
        show_window.assert_called_once_with(200, win32con.SW_HIDE)
        self.assertFalse(controller.stop_event.is_set())

        # Quitter depuis le menu demande l'arrêt.
        with redirect_stdout(StringIO()):
            app._handle_command(tray.ID_QUIT)
        self.assertTrue(controller.stop_event.is_set())

        # Fin du worker retire l'icône et quitte la boucle de messages.
        with (
            patch.object(tray.win32gui, "Shell_NotifyIcon") as notify_icon,
            patch.object(tray.win32gui, "ShowWindow"),
            patch.object(tray.win32gui, "PostQuitMessage") as post_quit,
        ):
            app._tray_wndproc(100, tray.WM_APP_WORKER_DONE, 0, 0)
        notify_icon.assert_called_once_with(tray.win32gui.NIM_DELETE, (100, tray.TRAY_ICON_ID))
        post_quit.assert_called_once_with(0)

        # TaskbarCreated ré-ajoute l'icône.
        with patch.object(tray.win32gui, "Shell_NotifyIcon") as notify_icon:
            app._tray_wndproc(100, 49999, 0, 0)
        self.assertEqual(notify_icon.call_args.args[0], tray.win32gui.NIM_ADD)

    def test_run_tray_blocks_duplicate_instance(self):
        fake_lock = MagicMock()
        fake_lock.__enter__.return_value = False
        with (
            patch.object(tray, "SingleInstanceLock", return_value=fake_lock),
            patch.object(tray, "show_info_dialog") as info_dialog,
            patch("jarvis.launcher.ensure_ollama") as ensure,
            patch("jarvis.main.main") as jarvis_main,
        ):
            self.assertEqual(tray.run_tray(), 0)
        info_dialog.assert_called_once()
        ensure.assert_not_called()
        jarvis_main.assert_not_called()

    def test_run_tray_runs_worker_and_restores_stdio(self):
        fake_lock = MagicMock()
        fake_lock.__enter__.return_value = True
        worker_done = threading.Event()
        fake_app = Mock()
        fake_app.notify_worker_done.side_effect = worker_done.set
        original_stdout = sys.stdout
        original_stderr = sys.stderr

        with (
            patch.object(tray, "SingleInstanceLock", return_value=fake_lock),
            patch.object(tray, "TrayApp", return_value=fake_app),
            patch.object(tray.win32gui, "PumpMessages", side_effect=lambda: worker_done.wait(2.0)),
            patch.object(tray, "show_error_dialog") as error_dialog,
            patch("jarvis.launcher.ensure_ollama") as ensure,
            patch("jarvis.main.main", return_value=0) as jarvis_main,
        ):
            code = tray.run_tray()

        self.assertEqual(code, 0)
        self.assertIs(sys.stdout, original_stdout)
        self.assertIs(sys.stderr, original_stderr)
        ensure.assert_called_once()
        jarvis_main.assert_called_once()
        fake_app.create.assert_called_once()
        fake_app.cleanup.assert_called_once()
        error_dialog.assert_not_called()

    def test_run_tray_shows_error_dialog_on_startup_failure(self):
        fake_lock = MagicMock()
        fake_lock.__enter__.return_value = True
        worker_done = threading.Event()
        fake_app = Mock()
        fake_app.notify_worker_done.side_effect = worker_done.set

        with (
            patch.object(tray, "SingleInstanceLock", return_value=fake_lock),
            patch.object(tray, "TrayApp", return_value=fake_app),
            patch.object(tray.win32gui, "PumpMessages", side_effect=lambda: worker_done.wait(2.0)),
            patch.object(tray, "show_error_dialog") as error_dialog,
            patch("jarvis.launcher.ensure_ollama", side_effect=RuntimeError("Ollama absent")),
            patch("jarvis.main.main") as jarvis_main,
        ):
            code = tray.run_tray()

        self.assertEqual(code, 1)
        jarvis_main.assert_not_called()
        error_dialog.assert_called_once_with("Ollama absent")

    def test_run_tray_shows_error_dialog_on_config_value_error(self):
        fake_lock = MagicMock()
        fake_lock.__enter__.return_value = True
        worker_done = threading.Event()
        fake_app = Mock()
        fake_app.notify_worker_done.side_effect = worker_done.set

        with (
            patch.object(tray, "SingleInstanceLock", return_value=fake_lock),
            patch.object(tray, "TrayApp", return_value=fake_app),
            patch.object(tray.win32gui, "PumpMessages", side_effect=lambda: worker_done.wait(2.0)),
            patch.object(tray, "show_error_dialog") as error_dialog,
            patch("jarvis.launcher.ensure_ollama"),
            patch("jarvis.main.main", side_effect=ValueError("JARVIS_WAKE_WORD_GAIN invalide")),
        ):
            code = tray.run_tray()

        self.assertEqual(code, 1)
        error_dialog.assert_called_once_with("JARVIS_WAKE_WORD_GAIN invalide")
