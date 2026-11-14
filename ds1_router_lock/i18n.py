"""Translations.

The English text in the code is the lookup key, gettext style. Arabic and
Spanish live in the locales package.
"""

import ctypes

from .locales import TRANSLATIONS

LANGUAGES = {
    'en': 'English',
    'ar': 'العربية',
    'es': 'Español',
}

_language = 'en'


def system_language():
    """Guess a language from the Windows display language."""
    try:
        primary = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
    except (AttributeError, OSError):
        return 'en'
    return {0x01: 'ar', 0x0A: 'es'}.get(primary, 'en')


def set_language(code):
    global _language
    _language = code if code in LANGUAGES else 'en'


def get_language():
    return _language


def tr(text, **values):
    if _language != 'en':
        text = TRANSLATIONS.get(_language, {}).get(text, text)
    return text.format(**values) if values else text


def tr_noop(text):
    """Mark a string for translation. It gets translated where it is shown."""
    return text
