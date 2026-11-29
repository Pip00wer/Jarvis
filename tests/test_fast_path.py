from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch

from jarvis import fast_path
from jarvis import main as main_module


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

    def test_negations_app_targets_questions_and_out_of_bounds_delegate_to_llm(self):
        non_matches = (
            "",
            "   ",
            "Bonjour",
            "Quelle heure est-il à Tokyo ?",
            "Ne mets pas la musique en pause.",
            "Ne baisse pas le son.",
            "Explique-moi comment passer à la musique suivante.",
            "Explique-moi comment fonctionne le volume Windows.",
            "Baisse le son de Spotify.",
            "Monte le son de Spotify.",
            "Mets le volume de Firefox à 30 %.",
            "Coupe le son de Discord.",
            "Rétablis le son de Spotify.",
            "Quel est le volume de Chrome ?",
            "Passe à la musique suivante sur YouTube Music dans Chrome.",
            "Pause, j'ai une question.",
            "Mets le volume à 150 %.",
            "Baisse le volume de 0.",
            "Mets un minuteur de 10 minutes pour les pâtes.",
            "Mets un minuteur de 0 seconde.",
            "Mets un minuteur de 25 heures.",
            "Mets un minuteur.",
            "Ne lance pas de minuteur.",
            "Ouvre Steam.",
            "Prends une note : pause.",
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
            "exit",
        ]
        time_mock = Mock(return_value="14:25")
        playback_mock = Mock(return_value="Commande pause envoyée au lecteur multimédia.")
        volume_mock = Mock(return_value="Volume à 40 %.")
        with patch.dict(main_module.available_functions, {
            "get_current_time": time_mock,
            "control_playback": playback_mock,
            "control_volume": volume_mock,
        }):
            self.assertEqual(main_module.main(), 0)

        self.client.chat.assert_not_called()
        time_mock.assert_called_once_with()
        playback_mock.assert_called_once_with(action="pause")
        volume_mock.assert_called_once_with(action="change", value=-10)
        spoken = [call.args[0] for call in main_module.tts.speak.call_args_list]
        self.assertIn("Il est 14:25.", spoken)
        self.assertIn("Commande pause envoyée.", spoken)
        self.assertIn("Volume à 40 %.", spoken)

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
