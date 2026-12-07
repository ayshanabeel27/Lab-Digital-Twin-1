"""The Raspberry Pi has no battery-backed clock. After a power cut it boots with
the last saved time until NTP syncs, so readings would carry wrong timestamps.
The collector waits until systemd reports the clock synchronised."""
import logging
import shutil
import subprocess

log = logging.getLogger("labtwin.time")


def clock_synchronized() -> bool | None:
    """True/False from timedatectl, or None when it cannot be checked."""
    exe = shutil.which("timedatectl")
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "show", "-p", "NTPSynchronized", "--value"], capture_output=True, text=True,
                             timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return {"yes": True, "no": False}.get(out)
