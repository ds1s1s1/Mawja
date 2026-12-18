"""Windows network adapter DNS & TCP tuning (RFC 1323 timestamps preserved)."""

import subprocess


def apply_windows_dns(dns1=None, dns2=None):
    """Apply static or DHCP DNS across common Windows adapters without disabling TCP timestamps."""
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    applied = False
    for adapter in ('Wi-Fi', 'Ethernet', 'إيثرنت', 'واي فاي'):
        try:
            if dns1:
                res = subprocess.run(
                    ['netsh', 'interface', 'ip', 'set', 'dns', f'name={adapter}', 'static', str(dns1)],
                    capture_output=True, creationflags=flags, timeout=3,
                )
                if dns2:
                    subprocess.run(
                        ['netsh', 'interface', 'ip', 'add', 'dns', f'name={adapter}', str(dns2), 'index=2'],
                        capture_output=True, creationflags=flags, timeout=3,
                    )
            else:
                res = subprocess.run(
                    ['netsh', 'interface', 'ip', 'set', 'dns', f'name={adapter}', 'dhcp'],
                    capture_output=True, creationflags=flags, timeout=3,
                )
            applied = applied or (res.returncode == 0)
        except (OSError, subprocess.SubprocessError):
            pass

    for cmd in (
        ['ipconfig', '/flushdns'],
        ['netsh', 'int', 'tcp', 'set', 'global', 'autotuninglevel=normal'],
    ):
        try:
            subprocess.run(cmd, capture_output=True, creationflags=flags, timeout=3)
        except (OSError, subprocess.SubprocessError):
            pass

    return applied
