"""The desktop window: its size on small screens and coming back from the tray."""

import unittest
from types import SimpleNamespace
from unittest import mock

from ds1_router_lock import web_app


class Event:
    def __init__(self):
        self.handlers = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self

    def fire(self):
        for handler in self.handlers:
            handler()


class FakeWindow:
    def __init__(self):
        self.calls = []
        names = ('closing', 'closed', 'minimized', 'maximized', 'restored', 'loaded', 'shown')
        self.events = SimpleNamespace(**{name: Event() for name in names})

    def __getattr__(self, name):
        return lambda *_: self.calls.append(name)


class WindowTests(unittest.TestCase):
    def test_the_window_fits_the_screen_it_opens_on(self):
        for room in ((1920, 1040), (1366, 720), (1280, 672), (1024, 560), (800, 600)):
            size, smallest = web_app.window_sizes(room)
            for wanted, least, available in zip(size, smallest, room):
                self.assertLessEqual(least, wanted)
                self.assertLessEqual(wanted, available)
        self.assertEqual(web_app.window_sizes((1920, 1040)), ((1240, 840), (1024, 720)))

    def opened(self):
        api = SimpleNamespace(_attach_window=lambda _w: None, _desktop_options=lambda: {'tray': True, 'close_to_tray': True},
                              _exiting=False, _shutdown=lambda: None, reattach_wan=lambda: None)
        window = FakeWindow()
        with mock.patch.object(web_app.desktop, 'Tray'):
            return api, window, web_app.connect_window(api, window, False)

    def test_opening_from_the_tray_keeps_a_maximized_window_maximized(self):
        api, window, show = self.opened()
        window.events.maximized.fire()
        show()
        self.assertEqual(window.calls, ['show'])
        window.events.minimized.fire()
        self.assertTrue(api._window_hidden)
        show()
        self.assertEqual(window.calls, ['show', 'show', 'maximize'])
        self.assertFalse(api._window_hidden)

    def test_opening_from_the_tray_brings_back_a_minimized_window(self):
        _api, window, show = self.opened()
        window.events.minimized.fire()
        show()
        self.assertEqual(window.calls, ['show', 'restore'])


if __name__ == '__main__':
    unittest.main()
