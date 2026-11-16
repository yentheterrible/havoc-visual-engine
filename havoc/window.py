"""Conservative Windows foreground detection: executable AND window title must match.

Never targets Discord, browsers, Roblox Studio, or the settings window.
All geometry returned here is in Win32 physical screen pixels.
"""
import ctypes
import sys
from ctypes import wintypes

try:
    import psutil
except ImportError:
    psutil = None

if sys.platform == "win32":
    USER32 = ctypes.WinDLL("user32", use_last_error=True)
    USER32.GetForegroundWindow.restype = wintypes.HWND
    USER32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    USER32.GetWindowThreadProcessId.restype = wintypes.DWORD
    USER32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    USER32.GetWindowTextLengthW.restype = ctypes.c_int
    USER32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    USER32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    USER32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    USER32.IsIconic.argtypes = [wintypes.HWND]
    try:
        USER32.GetDpiForWindow.argtypes = [wintypes.HWND]
        USER32.GetDpiForWindow.restype = ctypes.c_uint
    except AttributeError:
        pass

SUPPORTED_EXECUTABLES = {"robloxplayerbeta.exe", "roblox.exe"}
_CACHED_PID = None
_CACHED_NAME = None


def roblox_foreground():
    """Return (x, y, w, h, dpi_scale), or None if Roblox isn't in front."""
    global _CACHED_PID, _CACHED_NAME
    if sys.platform != "win32" or psutil is None:
        return None
    hwnd = USER32.GetForegroundWindow()
    if not hwnd or USER32.IsIconic(hwnd):
        return None
    length = USER32.GetWindowTextLengthW(hwnd)
    if not length or length > 255:
        return None
    title = ctypes.create_unicode_buffer(length + 1)
    USER32.GetWindowTextW(hwnd, title, length + 1)
    if title.value.strip().casefold() != "roblox":
        return None
    pid = wintypes.DWORD()
    if not USER32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)):
        return None
    if pid.value != _CACHED_PID:
        try:
            name = psutil.Process(pid.value).name().lower()
        except (psutil.Error, OSError):
            return None
        _CACHED_PID, _CACHED_NAME = pid.value, name
    if _CACHED_NAME not in SUPPORTED_EXECUTABLES:
        return None
    rect, p = wintypes.RECT(), wintypes.POINT(0, 0)
    if not USER32.GetClientRect(hwnd, ctypes.byref(rect)) or not USER32.ClientToScreen(hwnd, ctypes.byref(p)):
        return None
    width, height = rect.right - rect.left, rect.bottom - rect.top
    if width < 200 or height < 200:
        return None
    try:
        dpi = USER32.GetDpiForWindow(hwnd)
        scale = float(dpi or 96) / 96.0
    except (AttributeError, OSError):
        scale = 1.0
    return p.x, p.y, width, height, scale
