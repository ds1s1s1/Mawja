"""Every string passed to tr() or tr_noop() needs an Arabic and a Spanish
translation, with the same {placeholders} as the English text."""

import ast
import pathlib
import string
import unittest

from ds1_router_lock import i18n
from ds1_router_lock.locales import TRANSLATIONS

PACKAGE = pathlib.Path(__file__).resolve().parent.parent / 'ds1_router_lock'


def source_strings():
    found = {}
    for path in PACKAGE.rglob('*.py'):
        if 'locales' in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id in ('tr', 'tr_noop') and node.args
                    and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                found.setdefault(node.args[0].value, f'{path.name}:{node.lineno}')
    return found


def placeholders(text):
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


class TranslationTests(unittest.TestCase):
    def test_every_string_is_translated(self):
        strings = source_strings()
        self.assertGreater(len(strings), 100)
        for lang, table in TRANSLATIONS.items():
            missing = [f'{where}: {text!r}' for text, where in strings.items() if text not in table]
            self.assertFalse(missing, f'{lang} is missing translations:\n' + '\n'.join(missing))

    def test_no_leftover_translations(self):
        strings = source_strings()
        for lang, table in TRANSLATIONS.items():
            unused = sorted(set(table) - set(strings))
            self.assertFalse(unused, f'{lang} has entries the code no longer uses: {unused}')

    def test_placeholders_match(self):
        for lang, table in TRANSLATIONS.items():
            for source, translated in table.items():
                self.assertEqual(placeholders(source), placeholders(translated), f'{lang}: {source!r}')

    def test_tr_formats_and_falls_back(self):
        try:
            i18n.set_language('es')
            self.assertEqual(i18n.tr('Profile saved: {name}', name='Casa'), 'Perfil guardado: Casa')
            self.assertEqual(i18n.tr('not a known string'), 'not a known string')
            i18n.set_language('xx')
            self.assertEqual(i18n.get_language(), 'en')
        finally:
            i18n.set_language('en')


if __name__ == '__main__':
    unittest.main()
