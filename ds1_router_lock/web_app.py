"""WebView2 (pywebview) desktop shell for Mawja."""

import ctypes
import io
import os
import pathlib
import sys

# Windowed PyInstaller builds have no stdout/stderr; redirect cleanly.
if sys.stdout is None:
    sys.stdout = io.StringIO()
if sys.stderr is None:
    sys.stderr = io.StringIO()

from . import __version__
from .bridge import MawjaAPI
from .constants import APP_NAME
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


def main():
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

    settings = load_settings()
    api = MawjaAPI(settings, start_background_loops=True)
    api._install_exception_hooks()

    dev_url = os.environ.get('MAWJA_DEV_URL', '').strip()
    url = dev_url or str(index_path)

    window = webview.create_window(
        title=f'{APP_NAME} {__version__}',
        url=url,
        js_api=api,
        width=1240,
        height=840,
        min_size=(1024, 720),
        background_color='#060A12',
        text_select=True,
    )
    api._attach_window(window)
    window.events.closed += lambda: api._shutdown()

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
        webview.start(**start_kwargs)
    except TypeError:
        # Older/alternate pywebview versions may not accept `icon` kwarg on start()
        start_kwargs.pop('icon', None)
        webview.start(**start_kwargs)
    except Exception:
        # Fallback if explicit edgechromium kwarg fails on an unusual host
        start_kwargs.pop('gui', None)
        start_kwargs.pop('icon', None)
        webview.start(**start_kwargs)


if __name__ == '__main__':
    main()
