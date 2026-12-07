"""Entry point for the Windows service (pythonservice.exe imports this file).

    python labtwin_service.py --startup auto install
    python labtwin_service.py start | stop | remove

Use installer/install.ps1 instead of running these by hand.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from agent.service import LabTwinService, main  # noqa: E402,F401

if __name__ == "__main__":
    main(os.path.join(HERE, "labtwin_service") + ".LabTwinService")
