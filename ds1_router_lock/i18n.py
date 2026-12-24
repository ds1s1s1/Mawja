"""Translations.

The English text in the code is the lookup key, gettext style. Arabic and
Spanish live in the locales package.
"""

import ctypes
import re
from urllib.parse import urlsplit

import requests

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
    if not values:
        return text
    return text.format(**{k: error_text(v) if isinstance(v, Exception) else v for k, v in values.items()})


def error_text(error):
    """What to tell the user about an exception. Network failures carry only library internals in their text."""
    text = str(error)
    # The router libraries put the text of a network failure into errors of their own
    wrapped = re.search(r"ConnectionPool\(host='([^']+)'", text)
    if not wrapped and not isinstance(error, (requests.ConnectionError, requests.Timeout, ConnectionError, TimeoutError)):
        return text
    host = wrapped[1] if wrapped else urlsplit(getattr(getattr(error, 'request', None), 'url', None) or '').hostname
    if host:
        return tr('{host} is not answering. Check the address and the connection.', host=host)
    return tr('The router is not answering. Check the address and the connection.')


def tr_noop(text):
    """Mark a string for translation. It gets translated where it is shown."""
    return text
