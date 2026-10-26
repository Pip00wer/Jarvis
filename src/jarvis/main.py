import ollama
import sounddevice as sd

from jarvis.tools import application, time, shutdown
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


def main():
    active = True

    messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT,
        }
    ]

    tts.speak("Jarvis est en ligne. Dites 'exit' pour quitter.")

    while active:
        try:
            wake_word.wait_for_wake_word()
        except wake_word.WakeWordError as error:
            print(f"Échec de la détection du mot d'activation : {error}")
            break
        except sd.PortAudioError as error:
            print(f"Erreur d'accès au microphone : {error}")
            break

        tts.speak("Je vous écoute.")

        try:
            audio = stt.record_audio("test")
        except stt.AudioCaptureError as error:
            print(f"Capture audio interrompue : {error}")
            tts.speak("La capture audio a échoué. Réessayons.")
            continue
        except sd.PortAudioError as error:
            print(f"Erreur d'accès au microphone : {error}")
            break

        if audio is None:
            tts.speak("Je n'ai pas entendu de commande.")
            continue

        try:
            transcript = stt.audio_transcription(audio)
        except (OSError, RuntimeError) as error:
            print(f"Erreur de reconnaissance vocale : {error}")
            tts.speak("Je n'ai pas pu reconnaître votre commande.")
            continue

        print(f"Vous : {transcript}")
        user_input = transcript.strip()

        if not user_input:
            continue

        if shutdown.is_exit_command(user_input):
            print("Jarvis : À bientôt !")
            tts.speak("À bientôt !")
            active = False
            continue

        conversation_start = len(messages)
        messages.append({
            "role": "user",
            "content": user_input,
        })

        while True:
            try:
                response = ollama.chat(
                    model="llama3.2:latest",
                    messages=messages,
                    tools=[
                        application.open_application,
                        time.get_current_time,
                    ],
                )
            except (ollama.RequestError, ollama.ResponseError) as error:
                del messages[conversation_start:]
                print(f"Erreur de communication avec Ollama : {error}")
                tts.speak(
                    "Je ne peux pas joindre le modèle pour le moment. "
                    "Vous pouvez réessayer."
                )
                break

            assistant_message = response.message
            messages.append(assistant_message)

            tool_calls = assistant_message.tool_calls

            if tool_calls:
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
            print(f"JARVIS : {answer}")
            tts.speak(answer)
            break


if __name__ == "__main__":
    main()
