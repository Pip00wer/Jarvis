from collections.abc import Generator
from contextlib import ExitStack, contextmanager
import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import math
from pathlib import PureWindowsPath
from uuid import UUID

import pythoncom
import pywintypes
import win32con
import win32gui


VOLUME_ACTIONS = {"set", "change", "scale", "mute", "unmute", "get"}
PLAYBACK_COMMANDS = {"play": 46, "pause": 47, "play_pause": 14, "next": 11, "previous": 12}


class _GUID(ctypes.Structure):
    _fields_ = [
        ("data1", wintypes.DWORD), ("data2", wintypes.WORD),
        ("data3", wintypes.WORD), ("data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def parse(cls, value: str) -> "_GUID":
        return cls.from_buffer_copy(UUID(value).bytes_le)


def _check_hresult(result: int) -> None:
    if result < 0:
        raise ctypes.WinError(result)


def _com_call(pointer: ctypes.c_void_p, index: int, argtypes: tuple, *arguments) -> None:
    # Interfaces Core Audio non Automation : ABI COM du SDK Windows.
    table = ctypes.cast(pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    method = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)(table[index])
    _check_hresult(method(pointer, *arguments))


def _release(pointer: ctypes.c_void_p) -> None:
    if pointer.value:
        table = ctypes.cast(pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)(table[2])(pointer)


class _EndpointVolume:
    _get_level_index = 9
    _set_level_index = 7
    _get_mute_index = 15
    _set_mute_index = 14

    def __init__(self, pointer: ctypes.c_void_p):
        self.pointer = pointer

    def get_level(self) -> float:
        level = ctypes.c_float()
        _com_call(self.pointer, self._get_level_index, (ctypes.POINTER(ctypes.c_float),), ctypes.byref(level))
        return level.value * 100

    def set_level(self, percent: float) -> None:
        _com_call(self.pointer, self._set_level_index, (ctypes.c_float, ctypes.c_void_p), percent / 100, None)

    def is_muted(self) -> bool:
        muted = wintypes.BOOL()
        _com_call(self.pointer, self._get_mute_index, (ctypes.POINTER(wintypes.BOOL),), ctypes.byref(muted))
        return bool(muted.value)

    def set_muted(self, muted: bool) -> None:
        _com_call(self.pointer, self._set_mute_index, (wintypes.BOOL, ctypes.c_void_p), muted, None)


class _SessionVolume(_EndpointVolume):
    _get_level_index = 4
    _set_level_index = 3
    _get_mute_index = 6
    _set_mute_index = 5


@dataclass(frozen=True)
class _AudioSession:
    executable: str
    volume: _SessionVolume


@contextmanager
def _endpoint_volume() -> Generator[_EndpointVolume]:
    with _device_interface("5CDF2C82-841E-4546-9722-0CF74078229A") as pointer:
        yield _EndpointVolume(pointer)


@contextmanager
def _device_interface(interface_id: str) -> Generator[ctypes.c_void_p]:
    pythoncom.CoInitializeEx(pythoncom.COINIT_APARTMENTTHREADED)
    enumerator, device, endpoint = (ctypes.c_void_p() for _ in range(3))
    try:
        ole32 = ctypes.WinDLL("ole32")
        create = ole32.CoCreateInstance
        create.argtypes = (
            ctypes.POINTER(_GUID), ctypes.c_void_p, wintypes.DWORD,
            ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p),
        )
        create.restype = ctypes.c_long
        clsid = _GUID.parse("BCDE0395-E52F-467C-8E3D-C4579291692E")
        iid = _GUID.parse("A95664D2-9614-4F35-A746-DE8DB63617E6")
        _check_hresult(create(ctypes.byref(clsid), None, 1, ctypes.byref(iid), ctypes.byref(enumerator)))
        # IMMDeviceEnumerator::GetDefaultAudioEndpoint(eRender, eMultimedia).
        _com_call(enumerator, 4, (ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)),
                  0, 1, ctypes.byref(device))
        volume_iid = _GUID.parse(interface_id)
        _com_call(device, 3, (
            ctypes.POINTER(_GUID), wintypes.DWORD, ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_void_p),
        ), ctypes.byref(volume_iid), 23, None, ctypes.byref(endpoint))
        yield endpoint
    finally:
        _release(endpoint)
        _release(device)
        _release(enumerator)
        pythoncom.CoUninitialize()


def _process_executable(pid: int) -> str:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    open_process = kernel32.OpenProcess
    open_process.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    open_process.restype = wintypes.HANDLE
    query = kernel32.QueryFullProcessImageNameW
    query.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
    query.restype = wintypes.BOOL
    close = kernel32.CloseHandle
    close.argtypes = (wintypes.HANDLE,)
    close.restype = wintypes.BOOL
    handle = open_process(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        buffer = ctypes.create_unicode_buffer(32768)
        size = wintypes.DWORD(len(buffer))
        if not query(handle, 0, buffer, ctypes.byref(size)):
            raise ctypes.WinError(ctypes.get_last_error())
        return PureWindowsPath(buffer.value).name
    finally:
        if not close(handle):
            raise ctypes.WinError(ctypes.get_last_error())


def _query_interface(pointer: ctypes.c_void_p, interface_id: str, stack: ExitStack) -> ctypes.c_void_p:
    result = ctypes.c_void_p()
    stack.callback(_release, result)
    iid = _GUID.parse(interface_id)
    _com_call(pointer, 0, (ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p)),
              ctypes.byref(iid), ctypes.byref(result))
    return result


@contextmanager
def _application_sessions() -> Generator[list[_AudioSession]]:
    with (
        _device_interface("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F") as manager,
        ExitStack() as stack,
    ):
        enumerator = ctypes.c_void_p()
        stack.callback(_release, enumerator)
        _com_call(manager, 5, (ctypes.POINTER(ctypes.c_void_p),), ctypes.byref(enumerator))
        count = ctypes.c_int()
        _com_call(enumerator, 3, (ctypes.POINTER(ctypes.c_int),), ctypes.byref(count))
        sessions = []
        for index in range(count.value):
            control = ctypes.c_void_p()
            stack.callback(_release, control)
            _com_call(enumerator, 4, (ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)),
                      index, ctypes.byref(control))
            state = ctypes.c_int()
            _com_call(control, 3, (ctypes.POINTER(ctypes.c_int),), ctypes.byref(state))
            if state.value == 2:  # AudioSessionStateExpired
                continue
            control2 = _query_interface(control, "BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D", stack)
            pid = wintypes.DWORD()
            _com_call(control2, 14, (ctypes.POINTER(wintypes.DWORD),), ctypes.byref(pid))
            if pid.value == 0:  # Session des sons système, pas une application.
                continue
            try:
                executable = _process_executable(pid.value)
            except OSError as error:
                if error.winerror not in (87, 1168):
                    raise
                print(f"Session audio ignorée : processus {pid.value} disparu : {error}")
                continue
            volume = _query_interface(control, "87CE5498-68D6-44E5-9215-6DA47EF883D8", stack)
            sessions.append(_AudioSession(executable, _SessionVolume(volume)))
        yield sessions


def validate_volume(action: object, value: object = 10) -> None:
    if not isinstance(action, str) or action not in VOLUME_ACTIONS:
        raise ValueError("Action de volume inconnue.")
    if type(value) not in (int, float) or (type(value) is float and not math.isfinite(value)):
        raise ValueError("Le volume doit être un nombre fini, pas un booléen.")
    minimum, maximum = {
        "set": (0, 100), "change": (-100, 100), "scale": (0, 2),
        "mute": (10, 10), "unmute": (10, 10), "get": (10, 10),
    }[action]
    if not minimum <= value <= maximum:
        raise ValueError(f"Pour {action}, la valeur doit être comprise entre {minimum} et {maximum}.")


def control_volume(action: str, value: float = 10) -> str:
    """
    Contrôle le volume général Windows, sur demande explicite et sans confirmation.

    Args:
        action: set pour un pourcentage absolu ; change pour ajouter/retirer des
            points (baisse simple : -10, hausse simple : 10) ; scale pour multiplier
            le volume actuel (moitié : 0.5, quart : 0.25, double : 2) ;
            mute/unmute pour couper/rétablir le son ; get pour lire le niveau.
        value: set entre 0 et 100 ; change entre -100 et 100 ; scale entre 0 et 2.
            Pour mute, unmute et get, omettre value. Le résultat est borné à 0–100.
            Changer le niveau ne désactive pas le mode muet.
    """
    validate_volume(action, value)
    with _endpoint_volume() as endpoint:
        return _apply_volume(endpoint, action, value)


def _apply_volume(endpoint: _EndpointVolume, action: str, value: float) -> str:
    if action in {"mute", "unmute"}:
        endpoint.set_muted(action == "mute")
        muted = endpoint.is_muted()
        if muted != (action == "mute"):
            raise RuntimeError("Windows n'a pas appliqué le changement du mode muet.")
        return "Son coupé." if muted else "Son rétabli."
    current = endpoint.get_level()
    if action != "get":
        target = {"set": value, "change": current + value, "scale": current * value}[action]
        endpoint.set_level(max(0, min(100, target)))
        current = endpoint.get_level()
    muted = endpoint.is_muted()
    return f"Volume à {current:.0f} %." + (" Le son est coupé." if muted else "")


def normalize_app_name(value: object) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 120:
        raise ValueError("Indiquez un nom d'application non vide de 120 caractères maximum.")
    if any(character in value for character in "\\/:"):
        raise ValueError("Indiquez un nom d'application, pas un chemin ou une URL.")
    name = " ".join(value.strip().casefold().removesuffix(".exe").split())
    if not name:
        raise ValueError("Le nom d'application est vide.")
    return name


def control_app_volume(app_name: str, action: str, value: float = 10) -> str:
    """
    Règle ou consulte le volume d'une application, sans modifier le volume général.

    Args:
        app_name: Nom de l'exécutable demandé, par exemple Spotify, Discord,
            Firefox, chrome ou msedge, sans chemin. Toutes ses sessions sur
            la sortie Windows par défaut sont traitées, pas un onglet précis.
        action: set pour un niveau absolu, change pour varier en points (-10
            pour baisse simple, 10 pour hausse), scale pour multiplier le
            niveau actuel (moitié 0.5, quart 0.25, réduction d'un quart 0.75,
            double 2), mute, unmute ou get. Sans confirmation.
        value: set entre 0 et 100, change entre -100 et 100, scale entre 0 et 2.
            Omettre pour mute/unmute/get. Bornes 0–100 et mode muet indépendant.
    """
    query = normalize_app_name(app_name)
    validate_volume(action, value)
    with _application_sessions() as sessions:
        groups: dict[str, list[_AudioSession]] = {}
        for session in sessions:
            groups.setdefault(normalize_app_name(session.executable), []).append(session)
        matches = [query] if query in groups else [name for name in groups if query in name]
        if not matches:
            return (
                f"Aucune session audio disponible pour « {app_name.strip()} » sur la sortie "
                "Windows par défaut. Aucun réglage effectué ; faites jouer du son dans cette application."
            )
        if len(matches) > 1:
            names = ", ".join(sorted(groups[name][0].executable for name in matches))
            return f"Nom ambigu : {names}. Aucun réglage effectué. Précisez l'application."
        selected = groups[matches[0]]
        results = []
        for index, session in enumerate(selected, start=1):
            try:
                result = _apply_volume(session.volume, action, value)
            except (OSError, RuntimeError) as error:
                raise RuntimeError(
                    f"Réglage de {session.executable} interrompu à la session {index} "
                    f"sur {len(selected)} : {error}. Des sessions ont pu être modifiées ; "
                    "aucune nouvelle tentative automatique."
                ) from error
            results.append(f"Session {index} : {result}")
        return f"{selected[0].executable}, {len(selected)} session(s). " + " ".join(results)


def _shell_window() -> int:
    get_shell = ctypes.WinDLL("user32", use_last_error=True).GetShellWindow
    get_shell.argtypes = []
    get_shell.restype = wintypes.HWND
    window = get_shell()
    if not window:
        raise RuntimeError("Shell Windows indisponible pour la commande multimédia.")
    return window


def control_playback(action: str) -> str:
    """
    Envoie une commande multimédia Windows au lecteur géré par Windows, sans confirmation.

    Args:
        action: play pour reprendre, pause pour mettre en pause (pas une bascule),
            play_pause pour basculer seulement si explicitement demandé,
            next pour le morceau suivant, previous pour le précédent.
            Ne choisit ni chanson ni application et ne lance pas un lecteur.
    """
    if not isinstance(action, str) or action not in PLAYBACK_COMMANDS:
        raise ValueError("Commande de lecture inconnue.")
    window = win32gui.GetForegroundWindow()
    if not window:
        raise RuntimeError("Aucune fenêtre disponible pour transmettre la commande multimédia.")
    # Les commandes non traitées remontent au shell Windows via DefWindowProc.
    try:
        win32gui.SendMessageTimeout(
            window, 0x0319, window, PLAYBACK_COMMANDS[action] << 16,
            win32con.SMTO_ABORTIFHUNG, 1000,
        )
    except pywintypes.error as error:
        if error.winerror != 5:
            raise
        # Un refus d'accès garantit que la première cible n'a pas reçu le message.
        print("Commande multimédia bloquée par la fenêtre active ; envoi au shell Windows.")
        shell = _shell_window()
        if shell == window:
            raise RuntimeError("Accès refusé au shell Windows ; commande non envoyée.") from error
        win32gui.SendMessageTimeout(
            shell, 0x0319, shell, PLAYBACK_COMMANDS[action] << 16,
            win32con.SMTO_ABORTIFHUNG, 1000,
        )
    labels = {
        "play": "reprise", "pause": "pause", "play_pause": "lecture/pause",
        "next": "morceau suivant", "previous": "morceau précédent",
    }
    return f"Commande {labels[action]} envoyée au lecteur multimédia."
