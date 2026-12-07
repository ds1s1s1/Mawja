"""Offline unit tests for Mawja v6.1.0 rebrand, animations, log cap, readonly selectors, and shortcuts."""

import ast
import pathlib
import unittest
from types import SimpleNamespace
from unittest import mock

import ds1_router_lock
from ds1_router_lock import app as app_mod
from ds1_router_lock import constants


class MawjaPolishAndAnimationTests(unittest.TestCase):
    def test_rebrand_version_and_palette(self):
        self.assertEqual(ds1_router_lock.__version__, '6.1.0')
        self.assertEqual(constants.APP_NAME, 'Mawja')
        self.assertEqual(constants.COLOR_BG, '#080C14')
        self.assertEqual(constants.COLOR_CARD, '#101726')
        self.assertEqual(constants.COLOR_CARD_ALT, '#151F32')
        self.assertEqual(constants.COLOR_BORDER, '#1E2C44')

    def test_animation_color_lerp_and_meter_easing(self):
        self.assertEqual(app_mod._lerp_hex('#000000', '#FFFFFF', 0.0), '#000000')
        self.assertEqual(app_mod._lerp_hex('#000000', '#FFFFFF', 1.0), '#ffffff')
        mid = app_mod._lerp_hex('#000000', '#64C832', 0.5)
        self.assertEqual(mid, '#326419')

        nxt, done = app_mod._ease_step(0.0, 1.0)
        self.assertFalse(done)
        self.assertGreater(nxt, 0.0)
        self.assertLess(nxt, 1.0)

        snapped, done2 = app_mod._ease_step(0.998, 1.0)
        self.assertTrue(done2)
        self.assertEqual(snapped, 1.0)

    def test_every_combobox_in_app_is_readonly(self):
        app_path = pathlib.Path(__file__).resolve().parent.parent / 'ds1_router_lock' / 'app.py'
        tree = ast.parse(app_path.read_text(encoding='utf-8'))
        combo_calls = []
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == 'CTkComboBox'):
                kw = {k.arg: k.value for k in node.keywords if k.arg}
                combo_calls.append((node.lineno, kw.get('state')))
        self.assertGreaterEqual(len(combo_calls), 7)
        for lineno, state_node in combo_calls:
            self.assertIsInstance(state_node, ast.Constant, f'CTkComboBox at line {lineno} missing state="readonly"')
            self.assertEqual(state_node.value, 'readonly', f'CTkComboBox at line {lineno} is not readonly')

    def test_log_box_capped_at_500_lines(self):
        stub = app_mod.RouterLockApp.__new__(app_mod.RouterLockApp)
        lines = []

        class FakeLogBox:
            def insert(self, _where, text):
                lines.append(text)

            def index(self, _idx):
                return f'{len(lines) + 1}.0'

            def delete(self, _start, end_idx):
                n = int(end_idx.split('.')[0]) - 1
                del lines[:n]

            def see(self, _where):
                pass

        stub.log_box = FakeLogBox()
        stub.after = lambda _ms, fn: fn()

        for i in range(app_mod.MAX_LOG_LINES + 25):
            stub.log(f'line {i}')

        self.assertLessEqual(len(lines), app_mod.MAX_LOG_LINES)
        self.assertIn(f'line {app_mod.MAX_LOG_LINES + 24}', lines[-1])

    def test_task_busy_disables_and_reenables_task_buttons(self):
        stub = app_mod.RouterLockApp.__new__(app_mod.RouterLockApp)
        b1, b2 = mock.MagicMock(), mock.MagicMock()
        busy_lbl = mock.MagicMock()
        stub._task_buttons = [b1, b2]
        stub.lbl_busy_status = busy_lbl
        stub.ui_call = lambda fn, *a, **kw: fn(*a, **kw)

        stub._set_task_busy(True, 'Locking bands...')
        self.assertTrue(stub.is_running_task)
        b1.configure.assert_called_with(state='disabled')
        b2.configure.assert_called_with(state='disabled')
        self.assertTrue(busy_lbl.configure.called)

        stub._set_task_busy(False)
        self.assertFalse(stub.is_running_task)
        b1.configure.assert_called_with(state='normal')
        b2.configure.assert_called_with(state='normal')

    def test_arabic_layout_ctrl_shortcuts_a_c_v_x_and_readonly_guard(self):
        stub = app_mod.RouterLockApp.__new__(app_mod.RouterLockApp)
        clip = {'v': 'pasted-text'}
        stub.clipboard_get = lambda: clip['v']
        stub.clipboard_clear = lambda: clip.update(v='')
        stub.clipboard_append = lambda s: clip.update(v=s)

        entry = mock.MagicMock()
        entry.cget.return_value = 'normal'
        entry.selection_get.return_value = 'hello'

        # Ctrl+A in Arabic layout (keycode 65, non-Latin keysym)
        self.assertEqual(stub._handle_global_ctrl_shortcuts(SimpleNamespace(widget=entry, keycode=65, keysym='Arabic_sheen')), 'break')
        entry.select_range.assert_called_with(0, 'end')

        # Ctrl+C in Arabic layout (keycode 67)
        self.assertEqual(stub._handle_global_ctrl_shortcuts(SimpleNamespace(widget=entry, keycode=67, keysym='Arabic_hamzaonyeh')), 'break')
        self.assertEqual(clip['v'], 'hello')

        # Ctrl+X in Arabic layout (keycode 88)
        self.assertEqual(stub._handle_global_ctrl_shortcuts(SimpleNamespace(widget=entry, keycode=88, keysym='Arabic_hamza')), 'break')
        entry.delete.assert_called_with('sel.first', 'sel.last')

        # Ctrl+V in Arabic layout (keycode 86)
        clip['v'] = 'new-pwd'
        self.assertEqual(stub._handle_global_ctrl_shortcuts(SimpleNamespace(widget=entry, keycode=86, keysym='Arabic_ra')), 'break')
        entry.insert.assert_called_with('insert', 'new-pwd')

        # Read-only widget must ignore paste/cut mutation
        ro_entry = mock.MagicMock()
        ro_entry.cget.return_value = 'readonly'
        self.assertEqual(stub._handle_global_ctrl_shortcuts(SimpleNamespace(widget=ro_entry, keycode=86, keysym='Arabic_ra')), 'break')
        ro_entry.insert.assert_not_called()


if __name__ == '__main__':
    unittest.main()
