from collections.abc import Callable
from dataclasses import dataclass
import os

import win32com.client


@dataclass(frozen=True)
class Application:
    name: str
    shortcut: str
    target: str
    arguments: str
    working_directory: str


class ApplicationLookupError(ValueError):
    pass


def normalize_name(name: str) -> str:
    return " ".join(name.casefold().split())


def find_application(app_name: str) -> Application:
    query = normalize_name(app_name)
    if not query or any(character in app_name for character in "\\/:"):
        raise ApplicationLookupError("Indiquez un nom d'application, pas un chemin ou une URL.")

    start_menu_paths = [
        os.path.join(
            os.environ["ProgramData"], "Microsoft", "Windows",
            "Start Menu", "Programs",
        ),
        os.path.join(
            os.environ["APPDATA"], "Microsoft", "Windows",
            "Start Menu", "Programs",
        ),
    ]
    shell = win32com.client.Dispatch("WScript.Shell")
    candidates: list[Application] = []
    for start_menu_path in start_menu_paths:
        if not os.path.isdir(start_menu_path):
            continue
        for root, _, files in os.walk(start_menu_path):
            for filename in sorted(files):
                name, extension = os.path.splitext(filename)
                if extension.casefold() != ".lnk" or query not in normalize_name(name):
                    continue
                path = os.path.join(root, filename)
                shortcut = shell.CreateShortCut(path)
                target = shortcut.Targetpath
                if (not target or not os.path.isfile(target)
                        or os.path.splitext(target)[1].casefold() != ".exe"):
                    continue
                candidates.append(Application(
                    name=name, shortcut=path, target=target,
                    arguments=shortcut.Arguments,
                    working_directory=shortcut.WorkingDirectory,
                ))

    exact = [candidate for candidate in candidates if normalize_name(candidate.name) == query]
    matches = exact or candidates
    unique = {
        (os.path.normcase(candidate.target), candidate.arguments,
         os.path.normcase(candidate.working_directory)): candidate
        for candidate in matches
    }
    if not unique:
        raise ApplicationLookupError(f"Aucune application exécutable trouvée pour « {app_name} ».")
    if len(unique) > 1:
        names = ", ".join(sorted({candidate.name for candidate in unique.values()}))
        raise ApplicationLookupError(
            f"Nom ambigu : {names}. Aucune ouverture effectuée. "
            "Laquelle voulez-vous ouvrir ?"
        )
    return next(iter(unique.values()))


def open_application(app_name: str, *, confirm: Callable[[str], bool]) -> str:
    """Résout une application puis exige une autorisation avant son lancement."""
    candidate = find_application(app_name)
    if not confirm(candidate.name):
        return f"Ouverture de « {candidate.name} » annulée : confirmation absente ou refusée."
    # Lancer le raccourci conserve les arguments et le répertoire de travail Windows.
    os.startfile(candidate.shortcut)
    return f"Application « {candidate.name} » lancée."
