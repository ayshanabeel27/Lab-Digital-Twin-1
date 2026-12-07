"""Stops two copies of the agent (service + console, or two services) from
running at once and sending every sample twice. Windows named mutex; on other
systems a lock file is used for development."""
import sys

ERROR_ALREADY_EXISTS = 183
ERROR_ACCESS_DENIED = 5


class AlreadyRunning(RuntimeError):
    pass


_held = []  # keep handles alive for the life of the process


def acquire(name: str, lock_dir=None):
    if sys.platform == "win32":
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        handle = kernel32.CreateMutexW(None, False, name)
        err = ctypes.get_last_error()
        if not handle or err == ERROR_ALREADY_EXISTS:
            if err == ERROR_ACCESS_DENIED:
                raise AlreadyRunning(f"{name}: another copy is running, or this account may not create it "
                                     "(run the console mode from an administrator prompt)")
            raise AlreadyRunning(f"{name}: another copy of the agent is already running")
        _held.append(handle)
        return
    import fcntl
    from pathlib import Path

    path = Path(lock_dir or ".") / (name.replace("\\", "_") + ".lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    f = open(path, "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        raise AlreadyRunning(f"{name}: another copy of the agent is already running") from None
    _held.append(f)
