import httpx
import ollama
import sounddevice as sd

from jarvis.config import (
    MAX_HISTORY_TURNS, MAX_RESPONSE_TOKENS, MAX_TOOL_ROUNDS,
    OLLAMA_HOST, OLLAMA_MODEL, PIPER_CONFIG, PIPER_MODEL,
    WHISPER_FILES, WHISPER_MODEL, require_files,
)
from jarvis.tools import application, time, shutdown
from jarvis.voice import INFERENCE_ERRORS
from jarvis.voice import speech_to_text as stt
from jarvis.voice import text_to_speech as tts
from jarvis.voice import wake_word


available_functions = {
    "open_application": application.open_application,
    "get_current_time": time.get_current_time,
}

SYSTEM_PROMPT = (
    "Tu es JARVIS, un assistant personnel sur Windows. "
    "Réponds de manière concise et naturelle en français. "
    "Tu disposes de plusieurs outils. "
    "N'utilise un outil que lorsqu'il est réellement nécessaire "
    "pour accomplir la demande de l'utilisateur. "
    "Pour les questions générales, les conversations et les demandes "
    "d'information que tu peux traiter toi-même, réponds directement "
    "sans outil. "
    "N'invente jamais de nom d'outil ou de fonction. "
    "N'utilise que les outils qui te sont fournis."
)


def _prepare() -> ollama.Client:
    require_files((
        PIPER_MODEL, PIPER_CONFIG, wake_word.WAKEWORD_PATH,
        *(WHISPER_MODEL / name for name in WHISPER_FILES),
    ))
    sd.check_input_settings(channels=1, dtype="int16", samplerate=stt.RATE)
    sd.check_input_settings(channels=1, dtype="float32", samplerate=wake_word.RATE)
    # Le SDK installé ignore les champs remote_* de /api/show.
    response = httpx.post(
        f"{OLLAMA_HOST}/api/show", json={"model": OLLAMA_MODEL},
        timeout=60, trust_env=False, follow_redirects=False,
    )
    response.raise_for_status()
    info = response.json()
    if not isinstance(info, dict):
        raise RuntimeError("Réponse de diagnostic Ollama invalide.")
    details = info.get("details")
    if (info.get("remote_host") or info.get("remote_model")
            or not isinstance(details, dict) or details.get("format") != "gguf"):
        raise RuntimeError("Ollama doit utiliser un modèle GGUF local, sans relais distant.")
    wake_word._get_model()
    stt._get_model()
    tts.initialize()
    return ollama.Client(
        host=OLLAMA_HOST, timeout=60, trust_env=False, follow_redirects=False,
    )


def _say(text: str) -> None:
    if not tts.speak(text):
        raise tts.TextToSpeechError(f"Réponse non prononcée : {text}")


def main() -> int:
    try:
        with _prepare() as client:
            _run(client)
    except KeyboardInterrupt:
        print("\nArrêt de Jarvis demandé au clavier.")
    except (OSError, ValueError, KeyError, RuntimeError, ConnectionError,
            httpx.TransportError, httpx.HTTPStatusError,
            ollama.RequestError, ollama.ResponseError,
            sd.PortAudioError, *INFERENCE_ERRORS) as error:
        print(f"Jarvis arrêté : {error}")
        return 1
    finally:
        tts.close()
    return 0


def _run(client: ollama.Client) -> None:
    active = True

    messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT,
        }
    ]

    _say("Jarvis est prêt, en local. Dites 'exit' pour quitter.")

    while active:
        wake_word.wait_for_wake_word()

        _say("Je vous écoute.")

        try:
            audio = stt.record_audio()
        except stt.AudioCaptureError as error:
            print(f"Capture audio interrompue : {error}")
            _say("La capture audio a échoué. Réessayons.")
            continue
        if audio is None:
            _say("Je n'ai pas entendu de commande.")
            continue

        try:
            transcript = stt.audio_transcription(audio)
        except (OSError, RuntimeError) as error:
            print(f"Erreur de reconnaissance vocale : {error}")
            _say("Je n'ai pas pu reconnaître votre commande.")
            continue

        print(f"Vous : {transcript}")
        user_input = transcript.strip()

        if not user_input:
            continue

        if shutdown.is_exit_command(user_input):
            print("Jarvis : À bientôt !")
            _say("À bientôt !")
            active = False
            continue

        conversation_start = len(messages)
        messages.append({
            "role": "user",
            "content": user_input,
        })
        turn_starts = [
            index for index, message in enumerate(messages)
            if isinstance(message, dict) and message.get("role") == "user"
        ]
        if len(turn_starts) > MAX_HISTORY_TURNS:
            del messages[1:turn_starts[-MAX_HISTORY_TURNS]]
            conversation_start = len(messages) - 1

        tool_rounds = 0
        action_attempted = False

        while True:
            try:
                response = client.chat(
                    model=OLLAMA_MODEL,
                    messages=messages,
                    options={"num_predict": MAX_RESPONSE_TOKENS},
                    tools=[
                        application.open_application,
                        time.get_current_time,
                    ],
                )
            except (ollama.RequestError, ollama.ResponseError,
                    ConnectionError, httpx.TransportError) as error:
                if action_attempted:
                    failure_message = (
                        "La communication avec le modèle a échoué après un appel "
                        "d'outil. Une action a peut-être déjà été effectuée ; "
                        "je ne la relance pas automatiquement."
                    )
                    messages.append({"role": "assistant", "content": failure_message})
                else:
                    del messages[conversation_start:]
                    failure_message = (
                        "Je ne peux pas joindre le modèle pour le moment. "
                        "Vous pouvez réessayer."
                    )
                print(f"Erreur de communication avec Ollama : {error}")
                _say(failure_message)
                break

            assistant_message = response.message
            messages.append(assistant_message)

            tool_calls = assistant_message.tool_calls

            if tool_calls:
                if tool_rounds >= MAX_TOOL_ROUNDS:
                    for tool_call in tool_calls:
                        messages.append({
                            "role": "tool",
                            "name": tool_call.function.name,
                            "content": "Erreur : limite d'appels d'outils atteinte ; non exécuté.",
                        })
                    limit_message = (
                        "La limite d'appels d'outils est atteinte. "
                        "J'arrête le traitement de cette demande."
                    )
                    messages.append({"role": "assistant", "content": limit_message})
                    print(f"JARVIS : {limit_message}")
                    _say(limit_message)
                    break
                tool_rounds += 1
                for tool_call in tool_calls:
                    function_name = tool_call.function.name
                    arguments = tool_call.function.arguments

                    if function_name not in available_functions:
                        result = f"Erreur : outil inconnu '{function_name}'."
                    else:
                        print(
                            f"Appel de {function_name} "
                            f"avec les arguments {arguments}"
                        )

                        try:
                            action_attempted = True
                            result = available_functions[function_name](
                                **arguments
                            )
                        except Exception as error:
                            result = f"Erreur pendant l'exécution : {error}"

                    messages.append({
                        "role": "tool",
                        "name": function_name,
                        "content": str(result),
                    })

                # Retourner vers Ollama avec les résultats des outils.
                continue

            answer = assistant_message.content
            if not answer or not answer.strip():
                failure_message = (
                    "Le modèle n'a renvoyé aucune réponse exploitable. "
                    "Vous pouvez reformuler."
                )
                messages.pop()
                messages.append({"role": "assistant", "content": failure_message})
                print(f"Erreur Ollama : {failure_message}")
                _say(failure_message)
                break
            print(f"JARVIS : {answer}")
            _say(answer)
            break


if __name__ == "__main__":
    raise SystemExit(main())
