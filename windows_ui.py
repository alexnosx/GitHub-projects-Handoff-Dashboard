import ctypes
from ctypes import wintypes


class MonitorInfo(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD),
        ("monitor", wintypes.RECT),
        ("work_area", wintypes.RECT),
        ("flags", wintypes.DWORD),
    ]


def enable_dpi_awareness():
    # Tk must see the real monitor pixels before it creates any windows.
    set_context = ctypes.windll.user32.SetProcessDpiAwarenessContext
    set_context.argtypes = [ctypes.c_void_p]
    set_context(ctypes.c_void_p(-4))  # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2


def window_dpi(window):
    get_dpi = ctypes.windll.user32.GetDpiForWindow
    get_dpi.argtypes = [wintypes.HWND]
    return get_dpi(wintypes.HWND(int(window.wm_frame(), 16)))


def identify_application():
    set_id = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID
    set_id.argtypes = [wintypes.LPCWSTR]
    set_id("ThursdaySoftware.ProjectsDashboard")


def set_caption_colors(window, background, foreground):
    handle = wintypes.HWND(int(window.wm_frame(), 16))
    for attribute, color in ((35, background), (36, foreground)):
        # DWM caption and text colors use a COLORREF in 0x00BBGGRR format.
        value = wintypes.DWORD(int.from_bytes(bytes.fromhex(color[1:]), "little"))
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            handle, attribute, ctypes.byref(value), ctypes.sizeof(value),
        )


def show_dialog_below(dialog, anchor, above=False):
    dialog.update_idletasks()
    left = anchor.winfo_rootx()
    top = anchor.winfo_rooty()
    right = left + anchor.winfo_width()
    bottom = top + anchor.winfo_height()
    width = dialog.winfo_reqwidth()
    x, y = right - width, bottom + 4

    user32 = ctypes.windll.user32
    monitor_from_point = user32.MonitorFromPoint
    monitor_from_point.argtypes = [wintypes.POINT, wintypes.DWORD]
    monitor_from_point.restype = wintypes.HANDLE
    user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MonitorInfo)]
    info = MonitorInfo(size=ctypes.sizeof(MonitorInfo))
    monitor = monitor_from_point(wintypes.POINT((left + right) // 2, (top + bottom) // 2), 2)
    if user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        area = info.work_area
        # Include room for the native title bar and frame.
        height = dialog.winfo_reqheight() + round(dialog.winfo_fpixels("0.4i"))
        x = max(area.left, min(x, area.right - width))
        if above or y + height > area.bottom:
            y = max(area.top, top - height - 4)

    dialog.geometry(f"+{x}+{y}")
    dialog.deiconify()
