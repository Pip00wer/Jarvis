import ctypes
import math
import os
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from jarvis import main
from jarvis.tools import media


class VolumeTests(TestCase):
    def setUp(self):
        self.level = 60.0
        self.muted = False
        self.endpoint = Mock()
        self.endpoint.get_level.side_effect = lambda: self.level
        self.endpoint.is_muted.side_effect = lambda: self.muted
        self.endpoint.set_level.side_effect = self.set_level
        self.endpoint.set_muted.side_effect = self.set_muted
        patcher = patch.object(media, "_endpoint_volume")
        self.context = patcher.start().return_value
        self.context.__enter__.return_value = self.endpoint
        self.addCleanup(patcher.stop)

    def set_level(self, value):
        self.level = value

    def set_muted(self, value):
        self.muted = value

    def test_absolute_relative_and_fractional_volume_use_current_level(self):
        for action, value, expected in (
            ("set", 30, 30), ("change", -10, 50), ("change", 10, 70),
            ("scale", 0.5, 30), ("scale", 0.25, 15), ("scale", 0.75, 45),
            ("scale", 2, 100), ("change", -100, 0), ("change", 100, 100),
        ):
            with self.subTest(action=action, value=value):
                self.level = 60
                result = media.control_volume(action, value)
                self.assertEqual(self.level, expected)
                self.assertEqual(result, f"Volume à {expected} %.")
        self.level = 30
        self.assertEqual(media.control_volume("scale", 0.5), "Volume à 15 %.")

    def test_default_change_is_ten_and_actual_level_is_reported(self):
        self.assertEqual(media.control_volume("change"), "Volume à 70 %.")
        self.endpoint.set_level.side_effect = lambda value: self.set_level(value + 1)
        self.assertEqual(media.control_volume("set", 30), "Volume à 31 %.")

    def test_get_is_read_only_and_mute_is_not_implicitly_cleared(self):
        self.muted = True
        self.assertEqual(media.control_volume("get"), "Volume à 60 %. Le son est coupé.")
        self.endpoint.set_level.assert_not_called()
        self.assertEqual(media.control_volume("change", -10), "Volume à 50 %. Le son est coupé.")
        self.endpoint.set_muted.assert_not_called()

    def test_mute_and_unmute_are_explicit_and_checked(self):
        self.assertEqual(media.control_volume("mute"), "Son coupé.")
        self.assertTrue(self.muted)
        self.assertEqual(media.control_volume("unmute"), "Son rétabli.")
        self.assertFalse(self.muted)
        self.endpoint.set_muted.side_effect = None
        with self.assertRaisesRegex(RuntimeError, "pas appliqué"):
            media.control_volume("mute")

    def test_invalid_values_do_not_access_windows(self):
        for action, value in (
            ("invalid", 10), ([], 10), ("set", True), ("change", "10"),
            ("set", None), ("set", math.nan), ("set", math.inf), ("scale", -math.inf),
            ("set", -1), ("set", 101), ("change", -101), ("change", 101),
            ("scale", -1), ("scale", 2.1), ("mute", 0), ("get", 30),
            ("set", 10**400),
        ):
            with self.subTest(action=action, value=value), self.assertRaises(ValueError):
                media.control_volume(action, value)
        self.context.__enter__.assert_not_called()

    def test_native_error_propagates_and_context_is_closed(self):
        self.endpoint.set_level.side_effect = OSError("audio déconnecté")
        with self.assertRaisesRegex(OSError, "audio déconnecté"):
            media.control_volume("set", 30)
        self.context.__exit__.assert_called_once()


class CoreAudioTests(TestCase):
    def test_endpoint_uses_expected_scalar_and_mute_abi(self):
        pointer = ctypes.c_void_p(1)
        endpoint = media._EndpointVolume(pointer)

        def invoke(_pointer, index, _types, *args):
            if index == 9:
                args[0]._obj.value = 0.5
            elif index == 15:
                args[0]._obj.value = 1

        with patch.object(media, "_com_call", side_effect=invoke) as method:
            self.assertEqual(endpoint.get_level(), 50)
            endpoint.set_level(25)
            self.assertTrue(endpoint.is_muted())
            endpoint.set_muted(False)
        calls = method.call_args_list
        self.assertEqual([entry.args[1] for entry in calls], [9, 7, 15, 14])
        self.assertEqual(calls[1].args[3:], (0.25, None))
        self.assertEqual(calls[3].args[3:], (False, None))

    def test_hresult_failures_are_explicit(self):
        media._check_hresult(0)
        media._check_hresult(1)
        with self.assertRaises(OSError):
            media._check_hresult(-2147467259)

    def test_com_resources_release_in_reverse_order_on_success_and_failure(self):
        for failed in (False, True):
            with self.subTest(failed=failed):
                def create(*args):
                    args[-1]._obj.value = 11
                    return 0

                def invoke(_pointer, index, _types, *args):
                    args[-1]._obj.value = 22 if index == 4 else 33
                    if failed and index == 3:
                        raise OSError("activation impossible")

                released = []
                with (
                    patch.object(media.pythoncom, "CoInitializeEx") as initialize,
                    patch.object(media.pythoncom, "CoUninitialize") as uninitialize,
                    patch.object(media.ctypes, "WinDLL") as dll,
                    patch.object(media, "_com_call", side_effect=invoke),
                    patch.object(media, "_release", side_effect=lambda ptr: released.append(ptr.value)),
                ):
                    dll.return_value.CoCreateInstance.side_effect = create
                    if failed:
                        with self.assertRaisesRegex(OSError, "activation impossible"):
                            with media._endpoint_volume():
                                self.fail("Ne doit pas fournir de périphérique")
                    else:
                        with media._endpoint_volume() as endpoint:
                            self.assertEqual(endpoint.pointer.value, 33)
                    self.assertEqual(released, [33, 22, 11])
                    initialize.assert_called_once_with(media.pythoncom.COINIT_APARTMENTTHREADED)
                    uninitialize.assert_called_once()

    def test_com_initialization_failure_does_not_uninitialize_someone_elses_apartment(self):
        with (
            patch.object(media.pythoncom, "CoInitializeEx", side_effect=RuntimeError("COM")),
            patch.object(media.pythoncom, "CoUninitialize") as cleanup,
            self.assertRaisesRegex(RuntimeError, "COM"),
        ):
            with media._endpoint_volume():
                self.fail("Ne doit pas fournir de périphérique")
        cleanup.assert_not_called()


class PlaybackTests(TestCase):
    def test_access_denied_routes_once_to_shell_without_changing_action(self):
        for action in ("play", "pause", "play_pause", "next", "previous"):
            with (
                self.subTest(action=action),
                patch.object(media.win32gui, "GetForegroundWindow", return_value=42),
                patch.object(media, "_shell_window", return_value=84),
                patch.object(media.win32gui, "SendMessageTimeout",
                             side_effect=[media.pywintypes.error(
                                 5, "SendMessageTimeout", "Access denied"), None]) as send,
            ):
                self.assertIn("envoyée", media.control_playback(action))
                self.assertEqual(send.call_count, 2)
                self.assertEqual(send.call_args_list[0].args[0], 42)
                self.assertEqual(send.call_args.args, (
                    84, 0x0319, 84, media.PLAYBACK_COMMANDS[action] << 16,
                    media.win32con.SMTO_ABORTIFHUNG, 1000,
                ))

    def test_other_windows_errors_are_not_retried(self):
        with (
            patch.object(media.win32gui, "GetForegroundWindow", return_value=42),
            patch.object(media, "_shell_window") as shell,
            patch.object(media.win32gui, "SendMessageTimeout",
                         side_effect=media.pywintypes.error(
                             1460, "SendMessageTimeout", "Timeout")) as send,
            self.assertRaises(media.pywintypes.error),
        ):
            media.control_playback("next")
        send.assert_called_once()
        shell.assert_not_called()

    def test_shell_errors_do_not_report_success_or_retry(self):
        for shell_window, shell_error in (
            (42, None), (84, media.pywintypes.error(5, "SendMessageTimeout", "Access denied")),
        ):
            with (
                self.subTest(shell=shell_window),
                patch.object(media.win32gui, "GetForegroundWindow", return_value=42),
                patch.object(media, "_shell_window", return_value=shell_window),
                patch.object(media.win32gui, "SendMessageTimeout", side_effect=[
                    media.pywintypes.error(5, "SendMessageTimeout", "Access denied"), shell_error,
                ]) as send,
                self.assertRaises((RuntimeError, media.pywintypes.error)),
            ):
                media.control_playback("pause")
            self.assertEqual(send.call_count, 1 if shell_window == 42 else 2)
        with (
            patch.object(media.win32gui, "GetForegroundWindow", return_value=42),
            patch.object(media, "_shell_window", side_effect=RuntimeError("Shell indisponible")),
            patch.object(media.win32gui, "SendMessageTimeout",
                         side_effect=media.pywintypes.error(5, "SendMessageTimeout", "Access denied")),
            self.assertRaisesRegex(RuntimeError, "Shell indisponible"),
        ):
            media.control_playback("pause")

    def test_commands_are_distinct_and_not_broadcast_or_toggles_for_pause(self):
        with (
            patch.object(media.win32gui, "GetForegroundWindow", return_value=42),
            patch.object(media.win32gui, "SendMessageTimeout") as send,
        ):
            for action, code in (("play", 46), ("pause", 47), ("play_pause", 14),
                                 ("next", 11), ("previous", 12)):
                with self.subTest(action=action):
                    self.assertIn("envoyée", media.control_playback(action))
                    send.assert_called_with(
                        42, 0x0319, 42, code << 16, media.win32con.SMTO_ABORTIFHUNG, 1000,
                    )

    def test_invalid_actions_no_window_and_timeout_are_reported(self):
        with patch.object(media.win32gui, "SendMessageTimeout") as send:
            for action in (None, True, [], "delete", "stop"):
                with self.subTest(action=action), self.assertRaises(ValueError):
                    media.control_playback(action)
            with (
                patch.object(media.win32gui, "GetForegroundWindow", return_value=0),
                self.assertRaisesRegex(RuntimeError, "Aucune fenêtre"),
            ):
                media.control_playback("pause")
            send.assert_not_called()
            send.side_effect = OSError("timeout")
            with (
                patch.object(media.win32gui, "GetForegroundWindow", return_value=42),
                self.assertRaisesRegex(OSError, "timeout"),
            ):
                media.control_playback("next")


class ApplicationVolumeTests(TestCase):
    def setUp(self):
        patcher = patch.object(media, "_application_sessions")
        self.context = patcher.start().return_value
        self.sessions = []
        self.context.__enter__.return_value = self.sessions
        self.addCleanup(patcher.stop)

    def session(self, executable, level=60, muted=False):
        state = SimpleNamespace(level=level, muted=muted)
        volume = Mock()
        volume.get_level.side_effect = lambda: state.level
        volume.set_level.side_effect = lambda value: setattr(state, "level", value)
        volume.is_muted.side_effect = lambda: state.muted
        volume.set_muted.side_effect = lambda value: setattr(state, "muted", value)
        self.sessions.append(media._AudioSession(executable, volume))
        return state, volume

    def test_all_sessions_of_same_executable_are_adjusted_from_their_own_current_level(self):
        first, _ = self.session("Spotify.exe", 60)
        second, _ = self.session("spotify.EXE", 20, True)
        unrelated, untouched = self.session("chrome.exe", 80)
        with patch.object(media, "_endpoint_volume") as general:
            result = media.control_app_volume(" SPOTIFY.exe ", "scale", 0.5)
        self.assertEqual((first.level, second.level, unrelated.level), (30, 10, 80))
        self.assertTrue(second.muted)
        self.assertIn("2 session(s)", result)
        self.assertIn("30 %", result)
        self.assertIn("10 %", result)
        self.assertIn("son est coupé", result)
        untouched.set_level.assert_not_called()
        general.assert_not_called()

    def test_absolute_relative_mute_unmute_get_and_bounds_reuse_general_rules(self):
        first, volume = self.session("Discord.exe", 30)
        media.control_app_volume("discord", "set", 70)
        self.assertEqual(first.level, 70)
        media.control_app_volume("discord", "change", -10)
        self.assertEqual(first.level, 60)
        media.control_app_volume("discord", "scale", 2)
        self.assertEqual(first.level, 100)
        media.control_app_volume("discord", "change", -100)
        self.assertEqual(first.level, 0)
        media.control_app_volume("discord", "mute")
        self.assertTrue(first.muted)
        media.control_app_volume("discord", "unmute")
        self.assertFalse(first.muted)
        volume.reset_mock()
        result = media.control_app_volume("discord", "get")
        self.assertIn("0 %", result)
        volume.set_level.assert_not_called()
        volume.set_muted.assert_not_called()

    def test_exact_name_wins_over_partial_and_partial_must_be_unique(self):
        first, volume = self.session("chrome.exe")
        other, untouched = self.session("chrome-helper.exe")
        media.control_app_volume("chrome", "set", 30)
        self.assertEqual((first.level, other.level), (30, 60))
        untouched.set_level.assert_not_called()
        volume.reset_mock()
        result = media.control_app_volume("chrom", "change", -10)
        self.assertIn("Nom ambigu", result)
        self.assertIn("chrome.exe", result)
        self.assertIn("chrome-helper.exe", result)
        volume.set_level.assert_not_called()
        untouched.set_level.assert_not_called()
        media.control_app_volume("helper", "set", 25)
        self.assertEqual(other.level, 25)

    def test_missing_app_never_changes_general_or_other_apps(self):
        _, volume = self.session("chrome.exe")
        with patch.object(media, "_endpoint_volume") as general:
            result = media.control_app_volume("Spotify", "mute")
        self.assertIn("Aucune session", result)
        volume.set_muted.assert_not_called()
        general.assert_not_called()

    def test_invalid_names_or_values_do_not_enumerate_sessions(self):
        for app in ("", " ", None, True, 123, ".exe", "a" * 121,
                    r"C:\Spotify.exe", "https://spotify.com"):
            with self.subTest(app=app), self.assertRaises(ValueError):
                media.control_app_volume(app, "change", -10)
        with self.assertRaises(ValueError):
            media.control_app_volume("Spotify", "set", 101)
        self.context.__enter__.assert_not_called()

    def test_partial_failure_is_explicit_stops_batch_and_does_not_retry_or_claim_success(self):
        first, first_volume = self.session("spotify.exe")
        _, failed = self.session("spotify.exe")
        _, untouched = self.session("spotify.exe")
        failed.set_level.side_effect = OSError("session disparue")
        with self.assertRaisesRegex(RuntimeError, "session 2 sur 3.*Des sessions ont pu être modifiées"):
            media.control_app_volume("Spotify", "set", 30)
        self.assertEqual(first.level, 30)
        first_volume.set_level.assert_called_once_with(30)
        failed.set_level.assert_called_once_with(30)
        untouched.set_level.assert_not_called()
        self.context.__exit__.assert_called_once()


class SessionNativeTests(TestCase):
    def test_simple_volume_abi_differs_from_endpoint_abi(self):
        volume = media._SessionVolume(ctypes.c_void_p(1))

        def invoke(_pointer, index, _types, *args):
            if index == 4:
                args[0]._obj.value = 0.25
            elif index == 6:
                args[0]._obj.value = 1

        with patch.object(media, "_com_call", side_effect=invoke) as method:
            self.assertEqual(volume.get_level(), 25)
            volume.set_level(50)
            self.assertTrue(volume.is_muted())
            volume.set_muted(False)
        self.assertEqual([entry.args[1] for entry in method.call_args_list], [4, 3, 6, 5])
        self.assertEqual(method.call_args_list[1].args[3:], (0.5, None))

    def test_process_lookup_closes_handle_on_success_and_failure(self):
        for failed in (False, True):
            with self.subTest(failed=failed):
                def query(_handle, _flags, buffer, _size):
                    buffer.value = r"C:\Program Files\Spotify\Spotify.exe"
                    return not failed

                with (
                    patch.object(media.ctypes, "WinDLL") as dll,
                    patch.object(media.ctypes, "get_last_error", return_value=5),
                ):
                    api = dll.return_value
                    api.OpenProcess.return_value = 55
                    api.QueryFullProcessImageNameW.side_effect = query
                    api.CloseHandle.return_value = True
                    if failed:
                        with self.assertRaises(OSError):
                            media._process_executable(123)
                    else:
                        self.assertEqual(media._process_executable(123), "Spotify.exe")
                    api.OpenProcess.assert_called_once_with(0x1000, False, 123)
                    api.CloseHandle.assert_called_once_with(55)

    def test_enumeration_filters_expired_and_system_sessions_and_releases_all_interfaces(self):
        released = []
        # 0 active, 1 inactive, 2 expired, 3 system sounds.
        def invoke(pointer, index, _types, *args):
            value = pointer.value
            if value == 100 and index == 5:
                args[-1]._obj.value = 200
            elif value == 200 and index == 3:
                args[0]._obj.value = 4
            elif value == 200 and index == 4:
                args[-1]._obj.value = 300 + args[0]
            elif 300 <= value <= 303 and index == 3:
                args[0]._obj.value = 2 if value == 302 else (1 if value == 300 else 0)
            elif 300 <= value <= 303 and index == 0:
                iid = bytes(args[0]._obj)
                is_control2 = iid == bytes(media._GUID.parse("BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D"))
                args[-1]._obj.value = value + (100 if is_control2 else 200)
            elif 400 <= value <= 403 and index == 14:
                args[0]._obj.value = 0 if value == 403 else value
            else:
                self.fail(f"Appel ABI inattendu : {value}, {index}")

        with (
            patch.object(media, "_device_interface") as device,
            patch.object(media, "_com_call", side_effect=invoke),
            patch.object(media, "_process_executable", return_value="Spotify.exe") as lookup,
            patch.object(media, "_release", side_effect=lambda ptr: released.append(ptr.value)),
        ):
            device.return_value.__enter__.return_value = ctypes.c_void_p(100)
            with media._application_sessions() as sessions:
                self.assertEqual([item.executable for item in sessions], ["Spotify.exe"] * 2)
                self.assertEqual([item.volume.pointer.value for item in sessions], [500, 501])
                self.assertFalse(released)
            self.assertEqual(lookup.call_count, 2)
            self.assertEqual(set(released), {200, 300, 301, 302, 303, 400, 401, 403, 500, 501})
            self.assertEqual(released[-1], 200)

    def test_enumeration_releases_resources_when_process_access_is_denied(self):
        released = []

        def invoke(pointer, index, _types, *args):
            if pointer.value == 100:
                args[-1]._obj.value = 200
            elif pointer.value == 200:
                args[-1]._obj.value = 1 if index == 3 else 300
            elif pointer.value == 300:
                args[-1]._obj.value = 400 if index == 0 else 1
            elif pointer.value == 400:
                args[-1]._obj.value = 123

        with (
            patch.object(media, "_device_interface") as device,
            patch.object(media, "_com_call", side_effect=invoke),
            patch.object(media, "_process_executable", side_effect=ctypes.WinError(5)),
            patch.object(media, "_release", side_effect=lambda ptr: released.append(ptr.value)),
            self.assertRaises(OSError),
        ):
            device.return_value.__enter__.return_value = ctypes.c_void_p(100)
            with media._application_sessions():
                self.fail("Aucune action si une session ne peut pas être identifiée")
        self.assertEqual(released, [400, 300, 200])

    def test_actual_process_name_can_be_read_without_modification(self):
        self.assertEqual(media._process_executable(os.getpid()).casefold(), "python.exe")


class MediaOrchestrationTests(TestCase):
    def test_media_validation_rejects_unknown_extra_and_invalid_values(self):
        for name, arguments in (
            ("control_volume", {}), ("control_volume", {"action": True}),
            ("control_volume", {"action": "set"}),
            ("control_volume", {"action": "scale"}),
            ("control_volume", {"action": "set", "value": True}),
            ("control_volume", {"action": "scale", "value": 4}),
            ("control_volume", {"action": "mute", "confirmed": True}),
            ("control_playback", {"action": "pause", "app": "Spotify"}),
            ("control_playback", {"action": "launch"}),
            ("control_app_volume", {"action": "change", "value": -10}),
            ("control_app_volume", {"app_name": True, "action": "mute"}),
            ("control_app_volume", {"app_name": "Spotify", "action": "set"}),
            ("control_app_volume", {"app_name": "Spotify", "action": "scale", "value": 4}),
            ("control_app_volume", {"app_name": "Spotify", "action": "get", "extra": True}),
        ):
            with self.subTest(name=name, arguments=arguments):
                self.assertIsNotNone(main._validate_tool_call(name, arguments))
        for name, arguments in (
            ("control_volume", {"action": "change", "value": -10}),
            ("control_volume", {"action": "scale", "value": 0.5}),
            ("control_volume", {"action": "unmute"}),
            ("control_playback", {"action": "pause"}),
            ("control_app_volume", {"app_name": "Spotify", "action": "change", "value": -10}),
            ("control_app_volume", {"app_name": "Discord", "action": "mute"}),
        ):
            with self.subTest(name=name, arguments=arguments):
                self.assertIsNone(main._validate_tool_call(name, arguments))

    def test_media_results_are_direct_no_confirmation_no_retry_no_llm_rewrite(self):
        for result in ("Volume à 30 %.", OSError("audio indisponible")):
            with self.subTest(result=result):
                client = Mock()
                calls = [
                    SimpleNamespace(function=SimpleNamespace(
                        name="control_volume", arguments={"action": "scale", "value": 0.5},
                    )) for _ in range(2)
                ]
                client.chat.return_value = SimpleNamespace(
                    message=SimpleNamespace(content="", tool_calls=calls),
                )
                tool = Mock(side_effect=result if isinstance(result, Exception) else None,
                            return_value=result)
                with (
                    patch.object(main.fast_path, "match_fast_path", return_value=None),
                    patch.object(main.wake_word, "record_command", side_effect=["audio", KeyboardInterrupt]),
                    patch.object(main.stt, "audio_transcription", return_value="réduis le son de moitié"),
                    patch.object(main.stt, "record_audio") as confirmation,
                    patch.object(main, "_say") as say,
                    patch.dict(main.available_functions, {"control_volume": tool}),
                ):
                    with self.assertRaises(KeyboardInterrupt):
                        main._run(client)
                client.chat.assert_called_once()
                confirmation.assert_not_called()
                tool.assert_called_once_with(action="scale", value=0.5)
                self.assertIn("non répétée", say.call_args.args[0])
                self.assertIn(
                    "Erreur pendant l'exécution" if isinstance(result, Exception) else result,
                    say.call_args.args[0],
                )

    def test_application_volume_deduplicates_names_but_allows_distinct_apps(self):
        client = Mock()
        client.chat.return_value = SimpleNamespace(message=SimpleNamespace(content="", tool_calls=[
            SimpleNamespace(function=SimpleNamespace(name="control_app_volume", arguments={
                "app_name": name, "action": "change", "value": -10,
            })) for name in ("Spotify", " SPOTIFY.exe ", "Discord")
        ]))
        tool = Mock(return_value="Volume de l'application réglé.")
        with (
            patch.object(main.wake_word, "record_command", side_effect=["audio", KeyboardInterrupt]),
            patch.object(main.stt, "audio_transcription", return_value="baisse Spotify et Discord"),
            patch.object(main.stt, "record_audio") as confirmation,
            patch.object(main, "_say") as say,
            patch.dict(main.available_functions, {"control_app_volume": tool}),
            self.assertRaises(KeyboardInterrupt),
        ):
            main._run(client)
        self.assertEqual(tool.call_count, 2)
        tool.assert_any_call(app_name="Spotify", action="change", value=-10)
        tool.assert_any_call(app_name="Discord", action="change", value=-10)
        self.assertIn("non répétée", say.call_args.args[0])
        client.chat.assert_called_once()
        confirmation.assert_not_called()

    def test_invalid_media_call_is_not_executed_or_rephrased(self):
        client = Mock()
        tool = Mock()
        client.chat.return_value = SimpleNamespace(message=SimpleNamespace(content="", tool_calls=[
            SimpleNamespace(function=SimpleNamespace(name="control_volume",
                                                    arguments={"action": "set", "value": "fort"})),
        ]))
        with (
            patch.object(main.wake_word, "record_command", side_effect=["audio", KeyboardInterrupt]),
            patch.object(main.stt, "audio_transcription", return_value="mets le volume fort"),
            patch.object(main, "_say") as say,
            patch.dict(main.available_functions, {"control_volume": tool}),
            self.assertRaises(KeyboardInterrupt),
        ):
            main._run(client)
        tool.assert_not_called()
        client.chat.assert_called_once()
        self.assertIn("Erreur", say.call_args.args[0])
