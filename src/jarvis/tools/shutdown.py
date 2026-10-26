def is_exit_command(text):
    text = text.lower().strip()

    commands = [
        "arrête toi",
        "arrête-toi",
        "arrête",
        "quitte",
        "quitte jarvis",
        "au revoir",
        "à bientôt",
        "bonne nuit",
        "exit"
    ]

    return any(command in text for command in commands)