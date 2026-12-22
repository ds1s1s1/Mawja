"""Point the app at a throwaway data folder before anything imports ds1_router_lock.storage,
so running the tests never touches the real profiles and settings."""

import atexit
import os
import shutil
import tempfile

_DATA = tempfile.mkdtemp(prefix='mawja-tests-')
os.environ['APPDATA'] = _DATA
os.environ['USERPROFILE'] = _DATA
atexit.register(shutil.rmtree, _DATA, ignore_errors=True)
