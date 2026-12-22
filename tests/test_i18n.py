"""Every string passed to tr() or tr_noop() in Python, and to t() in the web UI, needs an Arabic
and a Spanish translation, with the same {placeholders} as the English text."""

import ast
import pathlib
import re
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


UI = PACKAGE.parent / 'ui' / 'src'
JS_STRING = r"""(?:'((?:[^'\\\n]|\\.)*)'|"((?:[^"\\\n]|\\.)*)")"""


def js_text(match):
    text = next(g for g in match.groups() if g is not None)
    return re.sub(r'\\(.)', lambda m: {'n': '\n'}.get(m[1], m[1]), text)


def ui_strings():
    """Texts the UI translates: t('...') and the label tables that go through t() later."""
    found = set()
    for path in UI.rglob('*.tsx'):
        code = path.read_text(encoding='utf-8')
        found |= {js_text(m) for m in re.finditer(r'\bt\(\s*' + JS_STRING, code)}
        found |= {js_text(m) for m in re.finditer(r'\b(?:label|description|labelKey|shortKey):\s*' + JS_STRING, code)}
    # "4G RSRP" and "AR" are the same in every language
    return {text for text in found if re.search('[a-z]{2}', text)}


def ui_tables():
    code = (UI / 'i18nExtra.ts').read_text(encoding='utf-8')
    arabic, spanish = code.index('  ar: {'), code.index('  es: {')
    pair = re.compile(r'^\s+' + JS_STRING + r':\s*' + JS_STRING, re.M)
    tables = {}
    for lang, block in (('ar', code[arabic:spanish]), ('es', code[spanish:])):
        tables[lang] = {}
        for m in pair.finditer(block):
            key, value = (re.sub(r'\\(.)', lambda x: {'n': '\n'}.get(x[1], x[1]), a if a is not None else b)
                          for a, b in ((m[1], m[2]), (m[3], m[4])))
            tables[lang][key] = value
    return tables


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

    def test_every_ui_string_is_translated(self):
        strings = ui_strings()
        self.assertGreater(len(strings), 150)
        for lang, table in ui_tables().items():
            missing = sorted(strings - set(table) - set(TRANSLATIONS[lang]))
            self.assertFalse(missing, f'{lang} is missing UI translations:\n' + '\n'.join(missing))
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
