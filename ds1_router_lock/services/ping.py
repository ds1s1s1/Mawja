"""ICMP ping through the Windows API, so there is no ping.exe to start and no localized text to read."""

import ctypes
import socket
import struct
import threading
import time
from ctypes import wintypes

_IP_SUCCESS = 0
_IP_FLAG_DF = 0x2
_INVALID_HANDLE = ctypes.c_void_p(-1).value


class _Options(ctypes.Structure):
    _fields_ = [('Ttl', ctypes.c_ubyte), ('Tos', ctypes.c_ubyte), ('Flags', ctypes.c_ubyte),
                ('OptionsSize', ctypes.c_ubyte), ('OptionsData', ctypes.c_void_p)]


class _EchoReply(ctypes.Structure):
    _fields_ = [('Address', wintypes.DWORD), ('Status', wintypes.ULONG), ('RoundTripTime', wintypes.ULONG),
                ('DataSize', wintypes.USHORT), ('Reserved', wintypes.USHORT), ('Data', ctypes.c_void_p),
                ('Options', _Options)]


def _api():
    dll = ctypes.WinDLL('iphlpapi')
    dll.IcmpCreateFile.restype = wintypes.HANDLE
    dll.IcmpCloseHandle.argtypes = [wintypes.HANDLE]
    dll.IcmpSendEcho.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.WORD,
                                 ctypes.POINTER(_Options), ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD]
    dll.IcmpSendEcho.restype = wintypes.DWORD
    return dll


def ping_once(host, timeout_ms=1000, size=32, dont_fragment=False):
    """Round trip in milliseconds, or None when nothing came back."""
    try:
        address = struct.unpack('<I', socket.inet_aton(socket.gethostbyname(str(host))))[0]
        dll = _api()
        handle = dll.IcmpCreateFile()
    except (OSError, AttributeError):
        return None
    if handle in (None, _INVALID_HANDLE):
        return None
    try:
        payload = b'm' * size
        options = _Options(Ttl=128, Flags=_IP_FLAG_DF if dont_fragment else 0)
        buffer = ctypes.create_string_buffer(ctypes.sizeof(_EchoReply) + size + 64)
        start = time.perf_counter()
        replies = dll.IcmpSendEcho(handle, address, payload, size, ctypes.byref(options), buffer, len(buffer), timeout_ms)
        elapsed = (time.perf_counter() - start) * 1000
        reply = ctypes.cast(buffer, ctypes.POINTER(_EchoReply)).contents
        if not replies or reply.Status != _IP_SUCCESS:
            return None
        # RoundTripTime only has whole milliseconds, which is too coarse for jitter
        return round(min(elapsed, reply.RoundTripTime + 1.0), 1)
    finally:
        dll.IcmpCloseHandle(handle)


def ping_stats(host, count=4, gap=0.1):
    """Return (average ms, jitter ms, loss %). The first two are None when every ping was lost."""
    times = []
    for i in range(count):
        if i:
            time.sleep(gap)
        rtt = ping_once(host)
        if rtt is not None:
            times.append(rtt)
    loss = round((count - len(times)) / max(1, count) * 100)
    if not times:
        return None, None, 100
    jitter = sum(abs(b - a) for a, b in zip(times, times[1:])) / max(1, len(times) - 1)
    return round(sum(times) / len(times), 1), round(jitter, 1), loss


class LoadedPing:
    """Keeps pinging in the background while something else loads the line."""

    def __init__(self, host):
        self._host = host
        self._stop = threading.Event()
        self._times = []
        self._lost = 0
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        while not self._stop.wait(0.15):
            rtt = ping_once(self._host)
            if rtt is None:
                self._lost += 1
            else:
                self._times.append(rtt)

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *_exc):
        self._stop.set()
        self._thread.join(timeout=1.5)

    @property
    def average(self):
        return round(sum(self._times) / len(self._times), 1) if self._times else None
