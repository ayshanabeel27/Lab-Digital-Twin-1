"""Windows-only ctypes bindings (wtsapi32, user32). Imported only on Windows.

Untested outside Windows: verify on one lab PC with the procedure in
pc_telemetry/README.md before deploying to all PCs.
"""
import ctypes
from ctypes import wintypes

wtsapi32 = ctypes.WinDLL("wtsapi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)

WTS_CURRENT_SERVER_HANDLE = None
WTSUserName = 5
WTSSessionInfoEx = 25
NO_SESSION = 0xFFFFFFFF
WTS_SESSIONSTATE_LOCK = 0  # reversed on Windows 7 / Server 2008 R2 (Microsoft docs); Win10/11 assumed


class WTSINFOEX_LEVEL1_W(ctypes.Structure):
    _fields_ = [
        ("SessionId", wintypes.ULONG),
        ("SessionState", ctypes.c_int),
        ("SessionFlags", wintypes.LONG),
        ("WinStationName", wintypes.WCHAR * 33),
        ("UserName", wintypes.WCHAR * 21),
        ("DomainName", wintypes.WCHAR * 18),
        ("LogonTime", ctypes.c_longlong),
        ("ConnectTime", ctypes.c_longlong),
        ("DisconnectTime", ctypes.c_longlong),
        ("LastInputTime", ctypes.c_longlong),
        ("CurrentTime", ctypes.c_longlong),
        ("IncomingBytes", wintypes.DWORD),
        ("OutgoingBytes", wintypes.DWORD),
        ("IncomingFrames", wintypes.DWORD),
        ("OutgoingFrames", wintypes.DWORD),
        ("IncomingCompressedBytes", wintypes.DWORD),
        ("OutgoingCompressedBytes", wintypes.DWORD),
    ]


class WTSINFOEXW(ctypes.Structure):
    _fields_ = [("Level", wintypes.DWORD), ("Data", WTSINFOEX_LEVEL1_W)]


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


wtsapi32.WTSQuerySessionInformationW.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.DWORD)]
wtsapi32.WTSQuerySessionInformationW.restype = wintypes.BOOL
wtsapi32.WTSFreeMemory.argtypes = [ctypes.c_void_p]
kernel32.WTSGetActiveConsoleSessionId.restype = wintypes.DWORD


def _query(session_id, info_class):
    buf = ctypes.c_void_p()
    size = wintypes.DWORD()
    if not wtsapi32.WTSQuerySessionInformationW(WTS_CURRENT_SERVER_HANDLE, session_id, info_class,
                                                ctypes.byref(buf), ctypes.byref(size)):
        return None, 0
    return buf, size.value


def console_session():
    """Active console session: id, user name, locked flag, idle from LastInputTime."""
    sid = kernel32.WTSGetActiveConsoleSessionId()
    if sid == NO_SESSION:
        return None
    buf, _ = _query(sid, WTSUserName)
    user = ""
    if buf:
        user = ctypes.wstring_at(buf.value)
        wtsapi32.WTSFreeMemory(buf)
    locked, idle = False, None
    buf, size = _query(sid, WTSSessionInfoEx)
    if buf:
        try:
            if size >= ctypes.sizeof(WTSINFOEXW):
                info = WTSINFOEXW.from_address(buf.value).Data
                locked = info.SessionFlags == WTS_SESSIONSTATE_LOCK
                if info.LastInputTime and info.CurrentTime >= info.LastInputTime:
                    idle = (info.CurrentTime - info.LastInputTime) / 1e7  # 100 ns units
        finally:
            wtsapi32.WTSFreeMemory(buf)
    return {"session_id": sid, "user": user, "locked": locked, "last_input_idle_s": idle}


def own_idle_seconds():
    """Idle time of the calling process's own session (helper / console mode)."""
    lii = LASTINPUTINFO(cbSize=ctypes.sizeof(LASTINPUTINFO))
    if not user32.GetLastInputInfo(ctypes.byref(lii)):
        return None
    tick = kernel32.GetTickCount() & 0xFFFFFFFF
    return ((tick - lii.dwTime) & 0xFFFFFFFF) / 1000.0


def own_session_id():
    sid = wintypes.DWORD()
    kernel32.ProcessIdToSessionId(kernel32.GetCurrentProcessId(), ctypes.byref(sid))
    return sid.value
