import ctypes
from ctypes import wintypes
import sys
import threading

import numpy as np
import pywintypes
import win32api
import win32con
import win32event
import win32gui
import winerror

from jarvis.runtime import MemoryLogBuffer, RuntimeController, STATE_LABELS, TrayState


MUTEX_NAME = "Local\\JarvisAssistantSingleInstance"
TRAY_ICON_ID = 1

WM_TRAY_CALLBACK = win32con.WM_APP + 1
WM_APP_STATE_UPDATE = win32con.WM_APP + 2
WM_APP_WORKER_DONE = win32con.WM_APP + 3
WM_APP_LOG_UPDATE = win32con.WM_APP + 4

ID_TOGGLE_PAUSE = 1001
ID_TOGGLE_LOG = 1002
ID_QUIT = 1003

EM_SETSEL = 0x00B1
EM_SCROLLCARET = 0x00B7
DIB_RGB_COLORS = 0
BI_RGB = 0

STATE_COLORS: dict[TrayState, tuple[int, int, int]] = {
    TrayState.STARTING: (180, 188, 198),
    TrayState.IDLE: (46, 204, 113),
    TrayState.LISTENING: (52, 152, 219),
    TrayState.BUSY: (243, 156, 18),
    TrayState.PAUSED: (220, 76, 76),
}


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class _BITMAPINFO(ctypes.Structure):
    _fields_ = [
        ("bmiHeader", _BITMAPINFOHEADER),
        ("bmiColors", wintypes.DWORD * 3),
    ]


class _ICONINFO(ctypes.Structure):
    _fields_ = [
        ("fIcon", wintypes.BOOL),
        ("xHotspot", wintypes.DWORD),
        ("yHotspot", wintypes.DWORD),
        ("hbmMask", wintypes.HBITMAP),
        ("hbmColor", wintypes.HBITMAP),
    ]


def _configure_win32_gdi():
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    user32 = ctypes.WinDLL("user32", use_last_error=True)

    gdi32.CreateDIBSection.argtypes = [
        wintypes.HDC,
        ctypes.POINTER(_BITMAPINFO),
        wintypes.UINT,
        ctypes.POINTER(ctypes.c_void_p),
        wintypes.HANDLE,
        wintypes.DWORD,
    ]
    gdi32.CreateDIBSection.restype = wintypes.HBITMAP

    gdi32.CreateBitmap.argtypes = [
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
        wintypes.UINT,
        ctypes.c_void_p,
    ]
    gdi32.CreateBitmap.restype = wintypes.HBITMAP

    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteObject.restype = wintypes.BOOL

    user32.CreateIconIndirect.argtypes = [ctypes.POINTER(_ICONINFO)]
    user32.CreateIconIndirect.restype = wintypes.HICON

    user32.DestroyIcon.argtypes = [wintypes.HICON]
    user32.DestroyIcon.restype = wintypes.BOOL

    return gdi32, user32


def render_circle_bgra(rgb: tuple[int, int, int], size: int = 32) -> bytes:
    """Génère une pastille ronde anti-aliasée en BGRA prémultiplié pour l'icône tray."""
    r, g, b = rgb
    coords = np.arange(size, dtype=np.float32)
    yy, xx = np.meshgrid(coords, coords, indexing="ij")
    center = (size - 1) / 2.0
    dist = np.sqrt((xx - center) ** 2 + (yy - center) ** 2)

    outer_radius = size * 0.43
    inner_radius = size * 0.37

    outer_alpha = np.clip(outer_radius + 0.6 - dist, 0.0, 1.0)
    fill_mix = np.clip(inner_radius + 0.6 - dist, 0.0, 1.0)

    border_r, border_g, border_b = (28, 32, 38)
    out_r = fill_mix * r + (1.0 - fill_mix) * border_r
    out_g = fill_mix * g + (1.0 - fill_mix) * border_g
    out_b = fill_mix * b + (1.0 - fill_mix) * border_b

    bgra = np.zeros((size, size, 4), dtype=np.uint8)
    bgra[:, :, 0] = np.clip(np.round(out_b * outer_alpha), 0, 255).astype(np.uint8)
    bgra[:, :, 1] = np.clip(np.round(out_g * outer_alpha), 0, 255).astype(np.uint8)
    bgra[:, :, 2] = np.clip(np.round(out_r * outer_alpha), 0, 255).astype(np.uint8)
    bgra[:, :, 3] = np.clip(np.round(outer_alpha * 255.0), 0, 255).astype(np.uint8)
    return bgra.tobytes()


def create_circle_icon(rgb: tuple[int, int, int], size: int = 32) -> int:
    """Crée un HICON Win32 en mémoire (à libérer avec destroy_icon)."""
    gdi32, user32 = _configure_win32_gdi()
    pixels = render_circle_bgra(rgb, size=size)

    bmi = _BITMAPINFO()
    bmi.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
    bmi.bmiHeader.biWidth = size
    bmi.bmiHeader.biHeight = -size
    bmi.bmiHeader.biPlanes = 1
    bmi.bmiHeader.biBitCount = 32
    bmi.bmiHeader.biCompression = BI_RGB

    bits_ptr = ctypes.c_void_p()
    color_bmp = gdi32.CreateDIBSection(
        None, ctypes.byref(bmi), DIB_RGB_COLORS, ctypes.byref(bits_ptr), None, 0,
    )
    if not color_bmp or not bits_ptr.value:
        raise RuntimeError("Impossible de créer le bitmap d'icône Windows.")

    mask_bmp = None
    try:
        ctypes.memmove(bits_ptr.value, pixels, len(pixels))
        mask_bmp = gdi32.CreateBitmap(size, size, 1, 1, None)
        if not mask_bmp:
            raise RuntimeError("Impossible de créer le masque d'icône Windows.")
        icon_info = _ICONINFO(
            fIcon=True,
            xHotspot=0,
            yHotspot=0,
            hbmMask=mask_bmp,
            hbmColor=color_bmp,
        )
        hicon = user32.CreateIconIndirect(ctypes.byref(icon_info))
        if not hicon:
            raise RuntimeError("Impossible de créer l'icône Windows.")
        return int(hicon)
    finally:
        if mask_bmp:
            gdi32.DeleteObject(mask_bmp)
        gdi32.DeleteObject(color_bmp)


def destroy_icon(hicon: int) -> None:
    if hicon:
        _, user32 = _configure_win32_gdi()
        user32.DestroyIcon(hicon)


class SingleInstanceLock:
    """Empêche l'exécution simultanée de deux instances Jarvis en mode tray."""

    def __init__(self, name: str = MUTEX_NAME) -> None:
        self.name = name
        self._handle = None
        self.acquired = False

    def __enter__(self) -> bool:
        handle = win32event.CreateMutex(None, False, self.name)
        if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
            if handle:
                win32api.CloseHandle(handle)
            self._handle = None
            self.acquired = False
            return False
        self._handle = handle
        self.acquired = True
        return True

    def __exit__(self, *_args) -> None:
        if self._handle:
            try:
                win32api.CloseHandle(self._handle)
            finally:
                self._handle = None
                self.acquired = False


def show_info_dialog(message: str, title: str = "Jarvis") -> None:
    win32api.MessageBox(0, message, title, win32con.MB_OK | win32con.MB_ICONINFORMATION)


def show_error_dialog(message: str, title: str = "Jarvis — Erreur") -> None:
    win32api.MessageBox(0, message, title, win32con.MB_OK | win32con.MB_ICONERROR)


class TrayApp:
    """Icône barre système Windows, menu minimal et fenêtre de journal en mémoire."""

    def __init__(
        self,
        controller: RuntimeController,
        log_buffer: MemoryLogBuffer,
    ) -> None:
        self.controller = controller
        self.log_buffer = log_buffer
        self._hinstance = win32api.GetModuleHandle(None)
        self._icons: dict[TrayState, int] = {}
        self._tray_hwnd: int = 0
        self._log_hwnd: int = 0
        self._edit_hwnd: int = 0
        self._font_handle = None
        self._tray_class_atom = None
        self._log_class_atom = None
        self._tray_added = False
        self._taskbar_created_msg = win32gui.RegisterWindowMessage("TaskbarCreated")
        self._log_update_lock = threading.Lock()
        self._log_update_pending = False

    def create(self) -> None:
        for state, rgb in STATE_COLORS.items():
            self._icons[state] = create_circle_icon(rgb)

        tray_wc = win32gui.WNDCLASS()
        tray_wc.hInstance = self._hinstance
        tray_wc.lpszClassName = f"JarvisTrayWindow_{id(self)}"
        tray_wc.lpfnWndProc = self._tray_wndproc
        self._tray_class_atom = win32gui.RegisterClass(tray_wc)
        self._tray_hwnd = win32gui.CreateWindow(
            self._tray_class_atom,
            "Jarvis",
            0,
            0, 0, 0, 0,
            0, 0, self._hinstance, None,
        )

        log_wc = win32gui.WNDCLASS()
        log_wc.hInstance = self._hinstance
        log_wc.lpszClassName = f"JarvisLogWindow_{id(self)}"
        log_wc.lpfnWndProc = self._log_wndproc
        log_wc.hCursor = win32gui.LoadCursor(0, win32con.IDC_ARROW)
        log_wc.hbrBackground = win32con.COLOR_WINDOW + 1
        self._log_class_atom = win32gui.RegisterClass(log_wc)
        self._log_hwnd = win32gui.CreateWindow(
            self._log_class_atom,
            "Jarvis — Journal (en mémoire)",
            win32con.WS_OVERLAPPEDWINDOW,
            win32con.CW_USEDEFAULT,
            win32con.CW_USEDEFAULT,
            740,
            440,
            0, 0, self._hinstance, None,
        )
        self._edit_hwnd = win32gui.CreateWindow(
            "EDIT",
            "",
            (
                win32con.WS_CHILD
                | win32con.WS_VISIBLE
                | win32con.WS_VSCROLL
                | win32con.WS_HSCROLL
                | win32con.ES_LEFT
                | win32con.ES_MULTILINE
                | win32con.ES_AUTOVSCROLL
                | win32con.ES_AUTOHSCROLL
                | win32con.ES_READONLY
            ),
            0, 0, 720, 400,
            self._log_hwnd, 0, self._hinstance, None,
        )
        logfont = win32gui.LOGFONT()
        logfont.lfFaceName = "Consolas"
        logfont.lfHeight = -15
        self._font_handle = win32gui.CreateFontIndirect(logfont)
        win32gui.SendMessage(self._edit_hwnd, win32con.WM_SETFONT, self._font_handle, True)
        left, top, right, bottom = win32gui.GetClientRect(self._log_hwnd)
        win32gui.MoveWindow(self._edit_hwnd, 0, 0, right - left, bottom - top, True)

        self._add_tray_icon(self.controller.state)

    def _tray_nid(self, state: TrayState):
        icon = self._icons[state]
        tip = STATE_LABELS[state][:127]
        flags = win32gui.NIF_ICON | win32gui.NIF_MESSAGE | win32gui.NIF_TIP
        return (self._tray_hwnd, TRAY_ICON_ID, flags, WM_TRAY_CALLBACK, icon, tip)

    def _add_tray_icon(self, state: TrayState) -> None:
        if not self._tray_hwnd:
            return
        win32gui.Shell_NotifyIcon(win32gui.NIM_ADD, self._tray_nid(state))
        self._tray_added = True

    def _update_tray_icon(self, state: TrayState) -> None:
        if not self._tray_hwnd or not self._tray_added:
            return
        try:
            win32gui.Shell_NotifyIcon(win32gui.NIM_MODIFY, self._tray_nid(state))
        except pywintypes.error:
            pass

    def _remove_tray_icon(self) -> None:
        if self._tray_hwnd and self._tray_added:
            try:
                win32gui.Shell_NotifyIcon(
                    win32gui.NIM_DELETE, (self._tray_hwnd, TRAY_ICON_ID),
                )
            except pywintypes.error:
                pass
            self._tray_added = False

    def notify_state_change(self, _state: TrayState) -> None:
        if self._tray_hwnd:
            try:
                win32gui.PostMessage(self._tray_hwnd, WM_APP_STATE_UPDATE, 0, 0)
            except pywintypes.error:
                pass

    def notify_log_update(self) -> None:
        if not self._tray_hwnd:
            return
        with self._log_update_lock:
            if self._log_update_pending:
                return
            self._log_update_pending = True
        try:
            win32gui.PostMessage(self._tray_hwnd, WM_APP_LOG_UPDATE, 0, 0)
        except pywintypes.error:
            with self._log_update_lock:
                self._log_update_pending = False

    def notify_worker_done(self) -> None:
        if self._tray_hwnd:
            try:
                win32gui.PostMessage(self._tray_hwnd, WM_APP_WORKER_DONE, 0, 0)
            except pywintypes.error:
                pass

    def _is_log_visible(self) -> bool:
        return bool(self._log_hwnd and win32gui.IsWindowVisible(self._log_hwnd))

    def _refresh_log_text(self) -> None:
        if not self._edit_hwnd:
            return
        text = self.log_buffer.get_text("\r\n")
        win32gui.SetWindowText(self._edit_hwnd, text)
        length = len(text)
        win32gui.SendMessage(self._edit_hwnd, EM_SETSEL, length, length)
        win32gui.SendMessage(self._edit_hwnd, EM_SCROLLCARET, 0, 0)

    def toggle_log_window(self) -> None:
        if not self._log_hwnd:
            return
        if self._is_log_visible():
            win32gui.ShowWindow(self._log_hwnd, win32con.SW_HIDE)
        else:
            self._refresh_log_text()
            win32gui.ShowWindow(self._log_hwnd, win32con.SW_SHOW)
            try:
                win32gui.SetForegroundWindow(self._log_hwnd)
            except pywintypes.error:
                pass

    def _show_context_menu(self) -> None:
        menu = win32gui.CreatePopupMenu()
        try:
            pause_label = (
                "Reprendre l'écoute" if self.controller.is_paused() else "Mettre en pause l'écoute"
            )
            log_label = (
                "Masquer le journal" if self._is_log_visible() else "Afficher le journal"
            )
            win32gui.AppendMenu(menu, win32con.MF_STRING, ID_TOGGLE_PAUSE, pause_label)
            win32gui.AppendMenu(menu, win32con.MF_STRING, ID_TOGGLE_LOG, log_label)
            win32gui.AppendMenu(menu, win32con.MF_SEPARATOR, 0, "")
            win32gui.AppendMenu(menu, win32con.MF_STRING, ID_QUIT, "Quitter")

            pos = win32gui.GetCursorPos()
            try:
                win32gui.SetForegroundWindow(self._tray_hwnd)
            except pywintypes.error:
                pass
            win32gui.TrackPopupMenu(
                menu,
                win32con.TPM_LEFTALIGN | win32con.TPM_BOTTOMALIGN | win32con.TPM_RIGHTBUTTON,
                pos[0],
                pos[1],
                0,
                self._tray_hwnd,
                None,
            )
            win32gui.PostMessage(self._tray_hwnd, win32con.WM_NULL, 0, 0)
        finally:
            win32gui.DestroyMenu(menu)

    def _handle_command(self, command_id: int) -> None:
        if command_id == ID_TOGGLE_PAUSE:
            paused = self.controller.toggle_paused()
            if paused and self.controller.state == TrayState.IDLE:
                self.controller.set_state(TrayState.PAUSED)
            print("Écoute mise en pause." if paused else "Reprise de l'écoute.")
        elif command_id == ID_TOGGLE_LOG:
            self.toggle_log_window()
        elif command_id == ID_QUIT:
            print("Arrêt de Jarvis demandé depuis la barre système.")
            self.controller.request_stop()

    def _tray_wndproc(self, hwnd, msg, wparam, lparam):
        if msg == self._taskbar_created_msg:
            self._add_tray_icon(self.controller.state)
            return 0
        if msg == WM_TRAY_CALLBACK:
            if lparam == win32con.WM_LBUTTONDBLCLK:
                self.toggle_log_window()
                return 0
            if lparam in (win32con.WM_RBUTTONUP, win32con.WM_CONTEXTMENU):
                self._show_context_menu()
                return 0
            return 0
        if msg == win32con.WM_COMMAND:
            self._handle_command(win32api.LOWORD(wparam))
            return 0
        if msg == WM_APP_STATE_UPDATE:
            self._update_tray_icon(self.controller.state)
            return 0
        if msg == WM_APP_LOG_UPDATE:
            with self._log_update_lock:
                self._log_update_pending = False
            if self._is_log_visible():
                self._refresh_log_text()
            return 0
        if msg == WM_APP_WORKER_DONE:
            self._remove_tray_icon()
            if self._log_hwnd:
                win32gui.ShowWindow(self._log_hwnd, win32con.SW_HIDE)
            win32gui.PostQuitMessage(0)
            return 0
        if msg == win32con.WM_DESTROY:
            self._remove_tray_icon()
            win32gui.PostQuitMessage(0)
            return 0
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

    def _log_wndproc(self, hwnd, msg, wparam, lparam):
        if msg == win32con.WM_SIZE and self._edit_hwnd:
            width = win32api.LOWORD(lparam)
            height = win32api.HIWORD(lparam)
            win32gui.MoveWindow(self._edit_hwnd, 0, 0, width, height, True)
            return 0
        if msg == win32con.WM_CLOSE:
            # Fermer la fenêtre de journal la masque simplement sans quitter Jarvis.
            win32gui.ShowWindow(hwnd, win32con.SW_HIDE)
            return 0
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

    def cleanup(self) -> None:
        self._remove_tray_icon()
        if self._log_hwnd:
            try:
                win32gui.DestroyWindow(self._log_hwnd)
            except pywintypes.error:
                pass
            self._log_hwnd = 0
            self._edit_hwnd = 0
        if self._tray_hwnd:
            try:
                win32gui.DestroyWindow(self._tray_hwnd)
            except pywintypes.error:
                pass
            self._tray_hwnd = 0
        if self._font_handle:
            try:
                win32gui.DeleteObject(self._font_handle)
            except pywintypes.error:
                pass
            self._font_handle = None
        for hicon in self._icons.values():
            destroy_icon(hicon)
        self._icons.clear()
        if self._log_class_atom is not None:
            try:
                win32gui.UnregisterClass(self._log_class_atom, self._hinstance)
            except pywintypes.error:
                pass
            self._log_class_atom = None
        if self._tray_class_atom is not None:
            try:
                win32gui.UnregisterClass(self._tray_class_atom, self._hinstance)
            except pywintypes.error:
                pass
            self._tray_class_atom = None


def run_tray() -> int:
    """Lance Jarvis en mode barre système (sans console persistante)."""
    with SingleInstanceLock() as acquired:
        if not acquired:
            show_info_dialog("Jarvis est déjà en cours d'exécution dans la barre système.")
            return 0

        fatal_error: str | None = None
        exit_code = 0

        def record_fatal(message: str) -> None:
            nonlocal fatal_error
            if fatal_error is None:
                fatal_error = message

        controller = RuntimeController(on_fatal_error=record_fatal)
        original_stdout = sys.stdout
        original_stderr = sys.stderr
        log_buffer = MemoryLogBuffer(mirror=original_stdout)
        app = TrayApp(controller, log_buffer)
        controller.on_state_change = app.notify_state_change
        log_buffer.on_update = app.notify_log_update

        sys.stdout = log_buffer
        sys.stderr = log_buffer
        worker: threading.Thread | None = None
        user_requested_stop = False
        try:
            app.create()

            def run_worker() -> None:
                nonlocal exit_code
                try:
                    from jarvis import launcher
                    from jarvis import main as jarvis_main

                    launcher.ensure_ollama(stop_event=controller.stop_event)
                    if controller.stop_event.is_set():
                        exit_code = 0
                        return
                    exit_code = jarvis_main.main(controller=controller)
                except KeyboardInterrupt:
                    exit_code = 0
                except (RuntimeError, OSError, ValueError) as error:
                    if controller.stop_event.is_set():
                        exit_code = 0
                    else:
                        print(f"Lancement impossible : {error}")
                        record_fatal(str(error))
                        exit_code = 1
                except Exception as error:
                    if controller.stop_event.is_set():
                        exit_code = 0
                    else:
                        print(f"Erreur inattendue : {error}")
                        record_fatal(str(error))
                        exit_code = 1
                finally:
                    app.notify_worker_done()

            worker = threading.Thread(target=run_worker, name="jarvis-worker", daemon=True)
            worker.start()
            win32gui.PumpMessages()
        except Exception as error:
            record_fatal(f"Impossible d'initialiser la barre système : {error}")
            exit_code = 1
        finally:
            user_requested_stop = controller.stop_event.is_set()
            controller.request_stop()
            if worker is not None:
                worker.join(timeout=5.0)
            app.cleanup()
            sys.stdout = original_stdout
            sys.stderr = original_stderr

        if fatal_error and not user_requested_stop:
            show_error_dialog(fatal_error)

        return exit_code
