from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch

from jarvis import fast_path
from jarvis import main as main_module
from jarvis.tools.application import ApplicationLookupError


class FastPathMatchTests(TestCase):
    def test_exact_commands_match_expected_tools_and_arguments(self):
        cases = (
            ("Quelle heure est-il ?", "get_current_time", {}),
            ("Il est quelle heure, s'il te plaît ?", "get_current_time", {}),
            ("Pause.", "control_playback", {"action": "pause"}),
            ("Mets la musique en pause !", "control_playback", {"action": "pause"}),
            ("Reprends la musique.", "control_playback", {"action": "play"}),
            ("Musique suivante", "control_playback", {"action": "next"}),
            ("Passe à la musique suivante, merci.", "control_playback", {"action": "next"}),
            ("Reviens au morceau précédent.", "control_playback", {"action": "previous"}),
            ("Baisse le son.", "control_volume", {"action": "change", "value": -10}),
            ("Monte le volume !", "control_volume", {"action": "change", "value": 10}),
            ("Coupe le son.", "control_volume", {"action": "mute"}),
            ("Rétablis le son.", "control_volume", {"action": "unmute"}),
            ("Quel est le volume actuel ?", "control_volume", {"action": "get"}),
            ("Réduis le son de moitié.", "control_volume", {"action": "scale", "value": 0.5}),
            ("Réduis le volume d'un quart.", "control_volume", {"action": "scale", "value": 0.75}),
            ("Mets le volume au quart.", "control_volume", {"action": "scale", "value": 0.25}),
            ("Double le volume.", "control_volume", {"action": "scale", "value": 2}),
            ("Mets le volume à 30 %.", "control_volume", {"action": "set", "value": 30}),
            ("Règle le son à 0 pour cent", "control_volume", {"action": "set", "value": 0}),
            ("Baisse le volume de 20.", "control_volume", {"action": "change", "value": -20}),
            ("Monte le son de 15 points", "control_volume", {"action": "change", "value": 15}),
            ("Lance un minuteur de 30 secondes.", "manage_timer", {"action": "start", "duration_seconds": 30}),
            ("Mets un minuteur de 5 minutes.", "manage_timer", {"action": "start", "duration_seconds": 300}),
            ("Démarre un minuteur de 2 heures", "manage_timer", {"action": "start", "duration_seconds": 7200}),
            ("Quels minuteurs sont en cours ?", "manage_timer", {"action": "status"}),
            ("Annule tous les minuteurs.", "manage_timer", {"action": "cancel_all"}),
        )
        for text, expected_tool, expected_args in cases:
            with self.subTest(text=text):
                self.assertEqual(fast_path.match_fast_path(text), (expected_tool, expected_args))

    def test_parameterized_timers_with_french_words_and_labels(self):
        cases = (
            ("Mets un minuteur de cinq minutes.", "manage_timer", {"action": "start", "duration_seconds": 300}),
            (
                "Lance un minuteur de vingt-cinq secondes.",
                "manage_timer",
                {"action": "start", "duration_seconds": 25},
            ),
            (
                "Démarre un minuteur d'une demi-heure.",
                "manage_timer",
                {"action": "start", "duration_seconds": 1800},
            ),
            (
                "Mets un minuteur d'un quart d'heure pour le café.",
                "manage_timer",
                {"action": "start", "duration_seconds": 900, "label": "le café"},
            ),
            (
                "Mets un minuteur de 10 minutes pour les pâtes.",
                "manage_timer",
                {"action": "start", "duration_seconds": 600, "label": "les pâtes"},
            ),
            (
                "Lance un minuteur d'une heure et demie appelé Réunion, merci.",
                "manage_timer",
                {"action": "start", "duration_seconds": 5400, "label": "Réunion"},
            ),
            (
                "Annule le minuteur des pâtes.",
                "manage_timer",
                {"action": "cancel", "label": "pâtes"},
            ),
            (
                "Supprime le minuteur numéro 1.",
                "manage_timer",
                {"action": "cancel", "label": "1"},
            ),
        )
        for text, expected_tool, expected_args in cases:
            with self.subTest(text=text):
                self.assertEqual(fast_path.match_fast_path(text), (expected_tool, expected_args))

    def test_app_volume_commands_match_expected_arguments(self):
        cases = (
            ("Baisse le son de Spotify.", "control_app_volume", {"app_name": "spotify", "action": "change", "value": -10}),
            ("Monte le son de Spotify.", "control_app_volume", {"app_name": "spotify", "action": "change", "value": 10}),
            (
                "Baisse le volume de Discord de 20.",
                "control_app_volume",
                {"app_name": "discord", "action": "change", "value": -20},
            ),
            (
                "Mets le volume de Firefox à 30 %.",
                "control_app_volume",
                {"app_name": "firefox", "action": "set", "value": 30},
            ),
            (
                "Réduis le son de Chrome de moitié.",
                "control_app_volume",
                {"app_name": "chrome", "action": "scale", "value": 0.5},
            ),
            (
                "Mets le volume de VLC au quart.",
                "control_app_volume",
                {"app_name": "vlc", "action": "scale", "value": 0.25},
            ),
            ("Coupe le son de Discord.", "control_app_volume", {"app_name": "discord", "action": "mute"}),
            ("Rétablis le son de Spotify.", "control_app_volume", {"app_name": "spotify", "action": "unmute"}),
            ("Quel est le volume de Chrome ?", "control_app_volume", {"app_name": "chrome", "action": "get"}),
            ("Baisse le son de Chrome de vin.", "control_app_volume", {"app_name": "chrome", "action": "change", "value": -20}),
        )
        for text, expected_tool, expected_args in cases:
            with self.subTest(text=text):
                self.assertEqual(fast_path.match_fast_path(text), (expected_tool, expected_args))

    def test_quick_notes_and_open_application_preserve_payload_and_case(self):
        cases = (
            ("Prends une note : pause.", "manage_notes", {"action": "add", "content": "pause."}),
            (
                "Prends une note : Acheter du café, du lait ! merci.",
                "manage_notes",
                {"action": "add", "content": "Acheter du café, du lait !"},
            ),
            (
                "Ajoute une note : Appeler Paul demain à 14h.",
                "manage_notes",
                {"action": "add", "content": "Appeler Paul demain à 14h."},
            ),
            ("Note : code 1234", "manage_notes", {"action": "add", "content": "code 1234"}),
            (
                "Prends une note, acheter du café et du pain.",
                "manage_notes",
                {"action": "add", "content": "acheter du café et du pain."},
            ),
            ("Ouvre Steam.", "open_application", {"app_name": "Steam"}),
            ("Ouvres Chrome.", "open_application", {"app_name": "Chrome"}),
            ("Lance Visual Studio Code, s'il te plaît.", "open_application", {"app_name": "Visual Studio Code"}),
            ("Démarre Bloc-notes !", "open_application", {"app_name": "Bloc-notes"}),
        )
        for text, expected_tool, expected_args in cases:
            with self.subTest(text=text):
                self.assertEqual(fast_path.match_fast_path(text), (expected_tool, expected_args))

    def test_negations_questions_and_out_of_bounds_delegate_to_llm(self):
        non_matches = (
            "",
            "   ",
            "Bonjour",
            "Quelle heure est-il à Tokyo ?",
            "Ne mets pas la musique en pause.",
            "Ne baisse pas le son.",
            "N'ouvre pas Steam.",
            "Ne prends pas de note.",
            "Explique-moi comment passer à la musique suivante.",
            "Explique-moi comment fonctionne le volume Windows.",
            "Baisse le son de Windows.",
            "Mets le volume du PC à 50 %.",
            "Baisse le son de Spotify de 150.",
            "Mets le volume de Chrome à 120 %.",
            "Coupe le son de Spotify et Discord.",
            "Passe à la musique suivante sur YouTube Music dans Chrome.",
            "Pause, j'ai une question.",
            "Mets le volume à 150 %.",
            "Baisse le volume de 0.",
            "Mets un minuteur de 0 seconde.",
            "Mets un minuteur de 25 heures.",
            "Mets un minuteur.",
            "Ne lance pas de minuteur.",
            "Ouvre Steam et Discord.",
            "Ouvre C:\\Windows\\notepad.exe",
            "Ouvre https://example.com",
            "Ouvre une application.",
            "Note bien que j'ai fini.",
            "Prends une note :",
            "Supprime toutes mes notes.",
        )
        for text in non_matches:
            with self.subTest(text=text):
                self.assertIsNone(fast_path.match_fast_path(text))

    def test_returned_arguments_dict_is_a_fresh_copy(self):
        first = fast_path.match_fast_path("Pause.")
        assert first is not None
        first[1]["action"] = "mutated"
        self.assertEqual(
            fast_path.match_fast_path("Pause."),
            ("control_playback", {"action": "pause"}),
        )


class FastPathOrchestrationTests(TestCase):
    def setUp(self):
        self.client = MagicMock()
        self.client.__enter__.return_value = self.client
        patches = (
            patch.object(main_module, "_prepare", return_value=self.client),
            patch.object(main_module.wake_word, "record_command",
                         side_effect=lambda: main_module.stt.record_audio()),
            patch.object(main_module.tts, "speak", return_value=True),
            patch.object(main_module.tts, "close"),
            patch.object(main_module.stt, "unload"),
            patch.object(main_module.stt, "record_audio", return_value="audio"),
            patch.object(main_module.stt, "audio_transcription", return_value="exit"),
        )
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_fast_path_executes_without_calling_ollama_and_formats_replies(self):
        main_module.stt.audio_transcription.side_effect = [
            "Quelle heure est-il ?",
            "Mets la musique en pause.",
            "Baisse le son.",
            "Prends une note : acheter du pain.",
            "exit",
        ]
        time_mock = Mock(return_value="14:25")
        playback_mock = Mock(return_value="Commande pause envoyée au lecteur multimédia.")
        volume_mock = Mock(return_value="Volume à 40 %.")
        notes_mock = Mock(return_value="Note 1 enregistrée : acheter du pain.")
        with patch.dict(main_module.available_functions, {
            "get_current_time": time_mock,
            "control_playback": playback_mock,
            "control_volume": volume_mock,
            "manage_notes": notes_mock,
        }):
            self.assertEqual(main_module.main(), 0)

        self.client.chat.assert_not_called()
        time_mock.assert_called_once_with()
        playback_mock.assert_called_once_with(action="pause")
        volume_mock.assert_called_once_with(action="change", value=-10)
        notes_mock.assert_called_once_with(action="add", content="acheter du pain.")
        spoken = [call.args[0] for call in main_module.tts.speak.call_args_list]
        self.assertIn("Il est 14:25.", spoken)
        self.assertIn("Commande pause envoyée.", spoken)
        self.assertIn("Volume à 40 %.", spoken)
        self.assertIn("Note enregistrée.", spoken)

    def test_fast_path_open_application_triggers_follow_up_on_ambiguity(self):
        main_module.stt.audio_transcription.side_effect = [
            "Ouvre Chrome.",
            "Google Chrome",
            "exit",
        ]
        open_mock = Mock(
            side_effect=ApplicationLookupError(
                "Nom ambigu : Chrome, Google Chrome. Aucune ouverture effectuée. Laquelle voulez-vous ouvrir ?"
            )
        )
        self.client.chat.return_value = SimpleNamespace(
            message=SimpleNamespace(content="Application « Google Chrome » lancée.", tool_calls=[])
        )
        with patch.dict(main_module.available_functions, {"open_application": open_mock}):
            self.assertEqual(main_module.main(), 0)

        open_mock.assert_called_once_with(app_name="Chrome")
        self.assertEqual(self.client.chat.call_count, 1)
        main_module.tts.speak.assert_any_call(
            "Nom ambigu : Chrome, Google Chrome. Aucune ouverture effectuée. Laquelle voulez-vous ouvrir ?"
        )

    def test_fast_path_timer_cancel_triggers_follow_up_on_ambiguity(self):
        main_module.stt.audio_transcription.side_effect = [
            "Annule le minuteur du thé.",
            "Le numéro 2.",
            "exit",
        ]
        timer_mock = Mock(
            return_value="Plusieurs minuteurs correspondent à « thé » : 1 (thé vert), 2 (thé noir). Lequel voulez-vous annuler ?"
        )
        self.client.chat.return_value = SimpleNamespace(
            message=SimpleNamespace(content="Minuteur 2 annulé.", tool_calls=[])
        )
        with patch.dict(main_module.available_functions, {"manage_timer": timer_mock}):
            self.assertEqual(main_module.main(), 0)

        timer_mock.assert_called_once_with(action="cancel", label="thé")
        self.assertEqual(self.client.chat.call_count, 1)
        main_module.tts.speak.assert_any_call(
            "Plusieurs minuteurs correspondent à « thé » : 1 (thé vert), 2 (thé noir). Lequel voulez-vous annuler ?"
        )

    def test_fast_path_does_not_intercept_follow_up_answers(self):
        main_module.stt.audio_transcription.side_effect = ["Bonjour", "Pause.", "exit"]
        self.client.chat.side_effect = [
            SimpleNamespace(message=SimpleNamespace(content="Que voulez-vous dire ?", tool_calls=[])),
            SimpleNamespace(message=SimpleNamespace(content="Bien noté.", tool_calls=[])),
        ]
        playback_mock = Mock(side_effect=AssertionError("Fast-path ne doit pas intercepter un suivi"))
        with patch.dict(main_module.available_functions, {"control_playback": playback_mock}):
            self.assertEqual(main_module.main(), 0)
        self.assertEqual(self.client.chat.call_count, 2)
        playback_mock.assert_not_called()

    def test_fast_path_tool_error_is_spoken_without_crashing(self):
        main_module.stt.audio_transcription.side_effect = ["Coupe le son.", "exit"]
        volume_mock = Mock(side_effect=RuntimeError("audio indisponible"))
        with patch.dict(main_module.available_functions, {"control_volume": volume_mock}):
            self.assertEqual(main_module.main(), 0)
        self.client.chat.assert_not_called()
        main_module.tts.speak.assert_any_call("Erreur pendant l'exécution : audio indisponible")
