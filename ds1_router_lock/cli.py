"""Command line for scripts and the Windows Task Scheduler: python run.py status, lock, auto, reboot..."""

import argparse
import ctypes
import json
import os
import re
import sys

from .bridge import MawjaAPI
from .i18n import tr
from .signal_utils import band_mask

COMMANDS = ('status', 'lock', 'auto', 'reattach', 'reboot', 'speedtest', 'profiles')


def _grandparent_pid():
    info = (ctypes.c_void_p * 6)()  # PROCESS_BASIC_INFORMATION, the last field is the parent's id
    kernel32 = ctypes.WinDLL('kernel32')
    kernel32.OpenProcess.restype = ctypes.c_void_p
    parent = ctypes.c_void_p(kernel32.OpenProcess(0x1000, False, os.getppid()))
    ctypes.windll.ntdll.NtQueryInformationProcess(parent, 0, info, ctypes.sizeof(info), None)
    kernel32.CloseHandle(parent)
    return info[5] or 0


def _use_parent_console():
    """The packaged exe is a window program, so it has to ask for the console it was started from.
    With the output sent to a file or a pipe it gets that as usual."""
    if sys.__stdout__ is not None:  # sys.stdout has a stand-in by now
        return
    try:
        # The one-file exe runs as a child of its own unpacker, which has no console either
        attach = ctypes.windll.kernel32.AttachConsole
        if attach(-1) or attach(ctypes.c_uint32(_grandparent_pid())):
            sys.stdout = sys.stderr = open('CONOUT$', 'w', encoding='utf-8', buffering=1)
    except (AttributeError, OSError):
        pass


def parse_bands(words):
    """['B3', 'n78'] -> ([3], [78])"""
    lte, nr = [], []
    for word in ' '.join(words).replace('+', ' ').replace(',', ' ').split():
        match = re.fullmatch(r'([bn])(\d{1,3})', word.lower())
        if not match:
            raise SystemExit(tr('Unknown band: {band}. Write them like B3 B1 n78.', band=word))
        (lte if match[1] == 'b' else nr).append(int(match[2]))
    return lte, nr


def main(argv):
    _use_parent_console()
    parser = argparse.ArgumentParser(prog='mawja', description='Control the router from the command line.')
    parser.add_argument('command', choices=COMMANDS)
    parser.add_argument('bands', nargs='*', help='for lock: B3 B1 n78')
    parser.add_argument('--profile', help='saved profile to use (the last one by default)')
    parser.add_argument('--json', action='store_true', help='print the result as JSON')
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')

    api = MawjaAPI(start_background_loops=False, sync_tasks=True)
    if args.command == 'profiles':
        for name, p in api._profiles.items():
            print(f"{name}\t{p['model']}\t{p['ip']}")
        return 0

    bands = parse_bands(args.bands)
    if args.command == 'lock' and not any(bands):
        parser.error('lock needs at least one band, for example: lock B3 n78')
    name = args.profile or api._active_profile_name
    profile = api._profiles.get(name)
    if not profile or not profile.get('password'):
        print(tr('Profile not found.') if not profile else tr('This profile has no saved password. Connect once in the app.'),
              file=sys.stderr)
        return 2

    first_log, failures = len(api._logs), api._failures
    try:
        api.connect(profile['model'], profile['ip'], profile['password'], name)
        if not api._active_engine:
            print(api._logs[-1]['text'], file=sys.stderr)
            return 1
        result = {
            'status': lambda: {'ok': True},
            'lock': lambda: api.apply_custom_bands(*bands),
            'auto': api.reset_bands,
            'reattach': api.reattach_wan,
            'reboot': api.reboot,
            'speedtest': api.run_speedtest,
        }[args.command]()
        sig = api._last_signal or {}
        data = {'bands': sig.get('band_disp'), 'lock': api._lock_label(), 'rsrp_4g': sig.get('rsrp_str'),
                'sinr_4g': sig.get('sinr_str'), 'rsrp_5g': sig.get('rsrp_5g'), 'sinr_5g': sig.get('sinr_5g'),
                'pci': sig.get('pci'), 'earfcn': sig.get('earfcn'), **sig.get('cell', {})}
        wanted = {'lte_hex': f'{band_mask(bands[0]):X}', 'nr_bands': bands[1]}  # nothing for auto
        failed = not result['ok'] or api._failures > failures
        # Safe-Lock may have gone back to the old bands
        failed = failed or (args.command in ('lock', 'auto') and not api._same_lock(wanted))
        if args.command == 'speedtest' and not failed:
            data.update(api._db.speedtests(name, limit=1)[0])
        if args.json:
            print(json.dumps(data, ensure_ascii=False))
        else:
            for entry in api._logs[first_log:]:
                print(f"[{entry['ts']}] {entry['text']}")
            if args.command != 'reboot':
                print('\n'.join(f'{k}: {v}' for k, v in data.items() if v not in (None, '')))
        return 1 if failed else 0
    finally:
        api._shutdown()
