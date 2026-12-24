"""WebView2 (pywebview) desktop shell for Mawja."""

import ctypes
import io
import os
import pathlib
import sys
from ctypes import wintypes

# Windowed PyInstaller builds have no stdout/stderr, and speedtest-cli needs them just to be imported.
sys.stdout = sys.stdout or io.StringIO()
sys.stderr = sys.stderr or io.StringIO()

from . import __version__, cli, desktop
from .bridge import MawjaAPI
from .constants import APP_NAME
from .i18n import tr
from .storage import load_settings


def resolve_web_index():
    """Return absolute path to built React index.html in both source and PyInstaller _MEIPASS."""
    meipass = getattr(sys, '_MEIPASS', None)
    candidates = []
    if meipass:
        candidates.append(pathlib.Path(meipass) / 'ds1_router_lock' / 'web_dist' / 'index.html')
        candidates.append(pathlib.Path(meipass) / 'web_dist' / 'index.html')
    pkg_dir = pathlib.Path(__file__).resolve().parent
    candidates.append(pkg_dir / 'web_dist' / 'index.html')
    for path in candidates:
        if path.is_file():
            return path
    return candidates[-1]


def resolve_icon_path():
    meipass = getattr(sys, '_MEIPASS', None)
    if meipass:
        p = pathlib.Path(meipass) / 'assets' / 'icon.ico'
        if p.is_file():
            return str(p)
    p = pathlib.Path(__file__).resolve().parent.parent / 'assets' / 'icon.ico'
    return str(p) if p.is_file() else None


def _show_native_error(title, message):
    try:
        ctypes.windll.user32.MessageBoxW(0, str(message), str(title), 0x10)
    except Exception:
        print(f'{title}: {message}', file=sys.stderr)


def window_sizes(work_area):
    """Starting and smallest size. A 1366x768 screen, or 1080p at 150%, has less room than the window would like."""
    fit = lambda *wanted: tuple(min(size, room) for size, room in zip(wanted, work_area))
    return fit(1240, 840), fit(1024, 720)


def _work_area():
    """Screen space without the taskbar, in the unscaled pixels pywebview takes."""
    try:
        user32, area = ctypes.windll.user32, wintypes.RECT()
        if user32.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0):  # SPI_GETWORKAREA
            scale = user32.GetDpiForSystem() / 96
            return int((area.right - area.left) / scale), int((area.bottom - area.top) / scale)
    except (AttributeError, OSError, ZeroDivisionError):
        pass
    return 1920, 1040


def tray_labels():
    return [tr('Open Mawja'), tr('Reconnect to the tower'), tr('Exit')]


def connect_window(api, window, start_hidden):
    """Tray, notifications and close-to-tray for the main window."""
    api._attach_window(window)
    api._window_hidden = start_hidden
    state = {'now': 'restored', 'big': False}

    def show():
        window.show()
        if state['now'] == 'minimized':
            (window.maximize if state['big'] else window.restore)()
        api._window_hidden = False

    def leave():
        api._exiting = True
        window.destroy()

    def on_closing():
        options = api._desktop_options()
        windows_shuts_down = ctypes.windll.user32.GetSystemMetrics(0x2000)  # SM_SHUTTINGDOWN
        if options['close_to_tray'] and api._tray and not api._exiting and not windows_shuts_down:
            window.hide()
            api._window_hidden = True
            return False
        return True

    def changed(now):
        state['now'] = now
        if now != 'minimized':
            state['big'] = now == 'maximized'
        api._window_hidden = now == 'minimized'

    window.events.closing += on_closing
    window.events.minimized += lambda: changed('minimized')
    window.events.maximized += lambda: changed('maximized')
    window.events.restored += lambda: changed('restored')
    window.events.closed += lambda: api._shutdown()

    actions = [show, lambda: api.reattach_wan(), leave]
    api._tray = desktop.Tray(resolve_icon_path(), APP_NAME, show, list(zip(tray_labels(), actions)))
    api._tray_labels = tray_labels
    options = api._desktop_options()
    api._tray.set_visible(options['tray'] or options['close_to_tray'] or start_hidden)
    return show


def main():
    args = sys.argv[1:]
    if args and args[0] in (*cli.COMMANDS, '-h', '--help'):
        sys.exit(cli.main(args))
    start_hidden = '--minimized' in args

    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('mawja.routerlock')
    except Exception:
        pass

    index_path = resolve_web_index()
    if not index_path.is_file():
        _show_native_error(
            APP_NAME,
            f'Frontend assets not found at:\n{index_path}\n\nRun "npm run build" inside ui/ first.',
        )
        sys.exit(1)

    try:
        import webview
    except ImportError as exc:
        _show_native_error(
            APP_NAME,
            f'pywebview is not installed ({exc}).\nInstall with: pip install pywebview',
        )
        sys.exit(1)

    instance = desktop.SingleInstance()
    if not instance.is_first:
        instance.wake_the_other()
        return

    settings = load_settings()
    api = MawjaAPI(settings, start_background_loops=True)
    api._install_exception_hooks()

    # Windows and shutil.which look for programs in the folder the app was started from, which is often Downloads
    os.environ['NoDefaultCurrentDirectoryInExePath'] = '1'

    dev_url = os.environ.get('MAWJA_DEV_URL', '').strip()
    url = dev_url or str(index_path)

    size, min_size = window_sizes(_work_area())
    window = webview.create_window(
        title=f'{APP_NAME} {__version__}',
        url=url,
        js_api=api,
        width=size[0],
        height=size[1],
        min_size=min_size,
        background_color='#060A12',
        text_select=True,
        hidden=start_hidden,
    )
    instance.on_wake(connect_window(api, window, start_hidden))

    icon = resolve_icon_path()
    # http_server=True serves built Vite ES modules over loopback HTTP (avoids file:// CORS blocks)
    start_kwargs = {
        'gui': 'edgechromium',
        'http_server': not bool(dev_url),
        'debug': bool(os.environ.get('MAWJA_DEBUG')),
    }
    if icon:
        start_kwargs['icon'] = icon
    try:
        webview.start(api._auto_connect, **start_kwargs)
    finally:
        # The window is gone. Let a running scan put the bands back and log out before leaving.
        api._shutdown()


if __name__ == '__main__':
    main()
