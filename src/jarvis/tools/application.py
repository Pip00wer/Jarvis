import os
import win32com.client


def find_application(app_name: str):
    """
    Cherche le chemin d'une application installée sur Windows.

    Args:
        app_name: Nom de l'application à chercher.

    Returns:
        Le chemin de l'exécutable si l'application est trouvée,
        sinon None.
    """

    app_name = app_name.lower()

    start_menu_paths = [
        os.path.join(
            os.environ["ProgramData"],
            "Microsoft",
            "Windows",
            "Start Menu",
            "Programs",
        ),
        os.path.join(
            os.environ["APPDATA"],
            "Microsoft",
            "Windows",
            "Start Menu",
            "Programs",
        ),
    ]

    shell = win32com.client.Dispatch("WScript.Shell")

    for start_menu_path in start_menu_paths:
        if not os.path.exists(start_menu_path):
            continue

        for root, _, files in os.walk(start_menu_path):
            for file in files:
                if not file.lower().endswith(".lnk"):
                    continue

                shortcut_name = os.path.splitext(file)[0].lower()

                if app_name not in shortcut_name:
                    continue

                shortcut_path = os.path.join(root, file)
                shortcut = shell.CreateShortCut(shortcut_path)

                target = shortcut.Targetpath

                if target and os.path.exists(target):
                    return target

    return None


def open_application(app_name: str) -> bool:
    """
    Ouvre une application installée sur Windows.

    Utiliser cet outil uniquement lorsque l'utilisateur
    demande explicitement d'ouvrir ou de lancer une application.

    Args:
        app_name: Nom de l'application à ouvrir, par exemple
                  Chrome, Steam, Discord ou Spotify.

    Returns:
        True si l'application a été lancée avec succès,
        sinon False.
    """

    application_path = find_application(app_name)

    if not application_path:
        return False

    try:
        os.startfile(application_path)
        return True
    except OSError:
        return False