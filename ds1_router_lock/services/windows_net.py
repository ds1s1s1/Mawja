"""Windows network adapter DNS and TCP tuning (RFC 1323 timestamps preserved)."""

import ctypes
import os
import socket
import struct
import subprocess

_FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def system_exe(name):
    """Full path of a Windows tool. By bare name Windows tries the app's own folder first, which is often Downloads."""
    return os.path.join(os.environ.get('SystemRoot') or r'C:\Windows', 'System32', f'{name}.exe')


def _run(cmd, timeout=6):
    try:
        return subprocess.run([system_exe(cmd[0]), *cmd[1:]], capture_output=True, creationflags=_FLAGS, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None


def adapter_index_towards(ip):
    """Index of the adapter Windows uses to reach this address. netsh takes it in place of the localized name."""
    try:
        index = ctypes.c_ulong()
        address = struct.unpack('<I', socket.inet_aton(ip))[0]
        failed = ctypes.windll.iphlpapi.GetBestInterface(address, ctypes.byref(index))
    except (OSError, AttributeError, TypeError):
        return None
    return None if failed else index.value


def apply_windows_dns(dns1=None, dns2=None, router_ip='192.168.1.1'):
    """Set static DNS, or go back to DHCP, on the adapter that talks to the router."""
    index = adapter_index_towards(router_ip)
    if index is None:
        return False
    target = f'name={index}'
    if dns1:
        res = _run(['netsh', 'interface', 'ipv4', 'set', 'dnsservers', target, 'static', str(dns1), 'primary'])
        if dns2 and res is not None and res.returncode == 0:
            _run(['netsh', 'interface', 'ipv4', 'add', 'dnsservers', target, str(dns2), 'index=2'])
    else:
        res = _run(['netsh', 'interface', 'ipv4', 'set', 'dnsservers', target, 'dhcp'])

    _run(['ipconfig', '/flushdns'])
    _run(['netsh', 'int', 'tcp', 'set', 'global', 'autotuninglevel=normal'])
    return res is not None and res.returncode == 0
