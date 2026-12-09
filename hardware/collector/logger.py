import logging
import logging.handlers
from pathlib import Path


def setup_logging(log_dir: Path, console: bool = True):
    log_dir.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger("labtwin")
    root.setLevel(logging.INFO)
    root.handlers.clear()
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    fh = logging.handlers.RotatingFileHandler(log_dir / "collector.log", maxBytes=2_000_000, backupCount=5,
                                              encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)
    if console:  # under systemd this goes to the journal
        ch = logging.StreamHandler()
        ch.setFormatter(fmt)
        root.addHandler(ch)
