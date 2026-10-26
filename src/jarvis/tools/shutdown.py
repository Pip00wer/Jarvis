import re


EXIT_COMMANDS = {
    "arrête toi",
    "arrête",
    "quitte",
    "quitte jarvis",
    "au revoir",
    "à bientôt",
    "bonne nuit",
    "exit",
}


def is_exit_command(text):
    normalized_text = " ".join(
        re.sub(r"[^\w\s]", " ", text.casefold()).split()
    )

    return normalized_text in EXIT_COMMANDS
