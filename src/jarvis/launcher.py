import argparse
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time

import httpx

from jarvis.config import OLLAMA_HOST


OLLAMA_STARTUP_TIMEOUT = 10.0
OLLAMA_POLL_INTERVAL = 0.5
REPO_ROOT = Path(__file__).resolve().parents[2]
LAUNCHER_SCRIPT = REPO_ROOT / "launch_jarvis.cmd"
SHORTCUT_NAME = "Jarvis.lnk"


def _ollama_ready() -> bool:
    try:
        response = httpx.get(
            f"{OLLAMA_HOST}/api/version",
            timeout=1.0,
            trust_env=False,
            follow_redirects=False,
        )
        return response.is_success
    except (httpx.HTTPError, OSError):
        return False


def _detach_process(process: subprocess.Popen[bytes]) -> None:
    """Libère le handle Windows sans tuer le processus ni déclencher ResourceWarning."""
    state = vars(process)
    handle = state.get("_handle")
    if handle is not None and callable(getattr(handle, "Close", None)):
        handle.Close()
    if "_child_created" in state:
        process._child_created = False


def ensure_ollama(
    timeout: float = OLLAMA_STARTUP_TIMEOUT,
    poll_interval: float = OLLAMA_POLL_INTERVAL,
    stop_event: threading.Event | None = None,
) -> None:
    """Vérifie qu'Ollama répond localement, sinon lance `ollama serve` en arrière-plan."""
    if stop_event is not None and stop_event.is_set():
        return
    if _ollama_ready():
        return

    ollama_bin = shutil.which("ollama")
    if ollama_bin is None:
        raise RuntimeError(
            "Ollama est introuvable dans le PATH. "
            "Installez Ollama (https://ollama.com/) puis réessayez."
        )

    print("Ollama ne répond pas localement ; démarrage de « ollama serve »...")
    creationflags = (
        getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    )
    try:
        # shortcut: ollama serve reste volontairement actif en arrière-plan après Jarvis ;
        # ne pas l'arrêter car une autre application locale peut le partager.
        process = subprocess.Popen(
            [ollama_bin, "serve"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
        )
    except OSError as error:
        raise RuntimeError(f"Impossible de lancer « ollama serve » : {error}") from error

    exit_code: int | None = None
    try:
        deadline = time.monotonic() + timeout
        while True:
            if stop_event is not None and stop_event.is_set():
                return
            if _ollama_ready():
                print("Ollama est prêt.")
                return
            exit_code = process.poll()
            if exit_code is not None:
                raise RuntimeError(
                    f"Ollama s'est arrêté avant de répondre (code {exit_code}). "
                    "Lancez « ollama serve » manuellement pour voir l'erreur."
                )
            if time.monotonic() >= deadline:
                break
            if stop_event is not None:
                if stop_event.wait(poll_interval):
                    return
            else:
                time.sleep(poll_interval)
    finally:
        if exit_code is None:
            _detach_process(process)

    raise RuntimeError(
        f"Ollama n'a pas répondu sur {OLLAMA_HOST} après {timeout:g} s. "
        "Lancez « ollama serve » ou l'application Ollama puis réessayez."
    )


def start_menu_shortcut_path() -> Path:
    appdata = os.environ.get("APPDATA")
    if not appdata:
        raise RuntimeError("Variable Windows APPDATA introuvable.")
    return (
        Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / SHORTCUT_NAME
    )


def install_start_menu_shortcut(
    shortcut_path: Path | None = None,
    launcher_script: Path = LAUNCHER_SCRIPT,
) -> Path:
    if not launcher_script.is_file():
        raise FileNotFoundError(f"Script de lancement introuvable : {launcher_script}")

    target_path = shortcut_path or start_menu_shortcut_path()
    target_path.parent.mkdir(parents=True, exist_ok=True)

    import pywintypes
    import win32com.client

    try:
        shell = win32com.client.Dispatch("WScript.Shell")
        shortcut = shell.CreateShortCut(str(target_path))
        shortcut.Targetpath = str(launcher_script.resolve())
        shortcut.WorkingDirectory = str(launcher_script.resolve().parent)
        shortcut.Description = "Assistant vocal local Jarvis"
        shortcut.Save()
    except pywintypes.com_error as error:
        raise RuntimeError(
            f"Impossible de créer le raccourci Windows « {target_path} » : {error}"
        ) from error
    return target_path


def remove_start_menu_shortcut(shortcut_path: Path | None = None) -> bool:
    target_path = shortcut_path or start_menu_shortcut_path()
    if not target_path.is_file():
        return False
    target_path.unlink()
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Lanceur local Windows pour Jarvis et raccourci Menu Démarrer (opt-in)."
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--install-shortcut",
        action="store_true",
        help="Crée un raccourci « Jarvis » dans le Menu Démarrer Windows.",
    )
    group.add_argument(
        "--remove-shortcut",
        action="store_true",
        help="Supprime le raccourci « Jarvis » du Menu Démarrer Windows.",
    )
    group.add_argument(
        "--tray",
        action="store_true",
        help="Lance Jarvis en discret dans la barre système Windows (sans console).",
    )
    group.add_argument(
        "--console",
        action="store_true",
        help="Lance Jarvis dans la fenêtre console.",
    )
    args = parser.parse_args(argv)

    if args.tray:
        from jarvis import tray

        return tray.run_tray()

    try:
        if args.install_shortcut:
            path = install_start_menu_shortcut()
            print(f"Raccourci Menu Démarrer créé : {path}")
            return 0
        if args.remove_shortcut:
            removed = remove_start_menu_shortcut()
            if removed:
                print("Raccourci Menu Démarrer supprimé.")
            else:
                print("Aucun raccourci Menu Démarrer à supprimer.")
            return 0
        ensure_ollama()
        from jarvis import main as jarvis_main
    except KeyboardInterrupt:
        print("\nLancement de Jarvis annulé.")
        return 0
    except (RuntimeError, OSError, ValueError) as error:
        print(f"Lancement impossible : {error}")
        return 1

    return jarvis_main.main()


if __name__ == "__main__":
    raise SystemExit(main())
