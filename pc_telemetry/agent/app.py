"""Builds an AgentRunner from a config file (shared by console and service modes)."""
import logging

from .buffer import Outbox
from .collector import Collector
from .config import load_config
from .logger import setup_logging
from .runner import AgentRunner
from .sender import Sender
from .session_state import SessionMonitor
from .single_instance import acquire


def build_runner(config_path=None, *, console=False, in_service=False):
    cfg = load_config(config_path)
    setup_logging(cfg.log_dir, console=console)
    acquire("Global\\LabTwinAgent", lock_dir=cfg.data_dir)
    runner = AgentRunner(
        cfg,
        collector=Collector(cfg),
        outbox=Outbox(cfg.buffer_path, cfg.max_buffered_samples),
        sender=Sender(cfg),
        session=SessionMonitor(cfg.idle_dir, in_service=in_service),
    )
    pending = runner.outbox.count()
    if pending:
        logging.getLogger("labtwin").info("%d item(s) waiting in the outbox from an earlier run", pending)
    return runner
