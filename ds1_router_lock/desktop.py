"""Windows desktop integration: tray icon, startup entry and one running copy per user."""

import ctypes
import hashlib
import os
import sys
import threading
from ctypes import wintypes

from . import storage

_RUN_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'
_RUN_NAME = 'Mawja'


def launch_command():
    if getattr(sys, 'frozen', False):
        return f'"{sys.executable}" --minimized'
    python = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'run.py')
    return f'"{python}" "{script}" --minimized'


def set_autostart(enabled):
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, _RUN_NAME, 0, winreg.REG_SZ, launch_command())
            else:
                try:
                    winreg.DeleteValue(key, _RUN_NAME)
                except FileNotFoundError:
                    pass
        return True
    except (ImportError, OSError):
        return False


class SingleInstance:
    """The first copy owns a named event. A second copy signals it, which brings the first one's window up."""

    def __init__(self):
        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel32.CreateEventW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
        kernel32.CreateEventW.restype = wintypes.HANDLE
        kernel32.SetEvent.argtypes = [wintypes.HANDLE]
        kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        self._kernel32 = kernel32
        # Per data folder, so a copy that runs with its own folder is not mistaken for this one
        tag = hashlib.sha256(storage.DATA_DIR.lower().encode()).hexdigest()[:12]
        self._event = kernel32.CreateEventW(None, False, False, f'Local\\Mawja-{tag}')
        self.is_first = ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS

    def wake_the_other(self):
        self._kernel32.SetEvent(self._event)

    def on_wake(self, callback):
        def _wait():
            while self._kernel32.WaitForSingleObject(self._event, 0xFFFFFFFF) == 0:
                callback()

        threading.Thread(target=_wait, daemon=True).start()


class Tray:
    """Notification area icon with its own message loop, built on the WinForms that pywebview already loads."""

    def __init__(self, icon_path, title, on_open, menu):
        self._icon = None
        self._context = None
        self._ready = threading.Event()
        self._args = (icon_path, title, on_open, menu)
        try:
            import clr
            clr.AddReference('System.Windows.Forms')
            clr.AddReference('System.Drawing')
            from System.Threading import ApartmentState, Thread, ThreadStart
            thread = Thread(ThreadStart(self._run))
            thread.SetApartmentState(ApartmentState.STA)
            thread.IsBackground = True
            thread.Start()
            self._ready.wait(5)
        except Exception:
            self._icon = None  # the app works without it

    def _run(self):
        try:
            from System.Drawing import Icon, SystemIcons
            from System.Windows.Forms import (
                Application, ApplicationContext, ContextMenuStrip, MouseButtons, NotifyIcon,
            )
            icon_path, title, on_open, menu = self._args
            icon = NotifyIcon()
            icon.Icon = Icon(icon_path) if icon_path else SystemIcons.Application
            icon.Text = title
            strip = ContextMenuStrip()
            for label, action in menu:
                # The callbacks can block on the router, so keep them off this thread
                strip.Items.Add(label).Click += lambda _s, _e, run=action: threading.Thread(target=run, daemon=True).start()
            icon.ContextMenuStrip = strip
            icon.MouseClick += lambda _s, e: on_open() if e.Button == MouseButtons.Left else None
            icon.BalloonTipClicked += lambda _s, _e: on_open()
            icon.Visible = True
            self._icon = icon
            self._context = ApplicationContext()
            self._ready.set()
            Application.Run(self._context)
        except Exception:
            self._icon = None
        finally:
            self._ready.set()

    def balloon(self, title, text):
        def show(icon):
            from System.Windows.Forms import ToolTipIcon
            icon.ShowBalloonTip(5000, title, text[:250], getattr(ToolTipIcon, 'None'))

        self._safely(show)

    def set_text(self, text):
        # NotifyIcon refuses anything over 63 characters
        self._safely(lambda icon: setattr(icon, 'Text', text[:63]))

    def set_labels(self, labels):
        def rename(icon):
            for item, label in zip(icon.ContextMenuStrip.Items, labels):
                item.Text = label

        self._safely(rename)

    def set_visible(self, visible):
        self._safely(lambda icon: setattr(icon, 'Visible', visible))

    def close(self):
        self.set_visible(False)
        self._safely(lambda icon: icon.Dispose())
        if self._context is not None:
            self._context.ExitThread()

    def _safely(self, action):
        if self._icon is None:
            return
        try:
            action(self._icon)
        except Exception:
            pass
