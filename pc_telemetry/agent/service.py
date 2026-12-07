"""Windows service wrapper (pywin32). Install with installer/install.ps1.

The service starts automatically at boot (before anyone logs on), runs as
LocalSystem, and receives power and session notifications from Windows:

  PBT_APMSUSPEND           -> sleep      (sent before the PC sleeps)
  PBT_APMRESUMEAUTOMATIC   -> wake
  SERVICE_CONTROL_SHUTDOWN -> shutdown   (orderly shutdown/restart only)
  WTS_SESSION_LOGON/LOGOFF/LOCK/UNLOCK -> logon/logoff/lock/unlock

A power cut or a crash sends nothing: the server notices the missing
heartbeats and marks the PC unreachable, never "shut down".

Untested outside Windows: check on one lab PC first (README).
"""
import threading

import servicemanager
import win32service
import win32serviceutil

from .app import build_runner

SERVICE_CONTROL_POWEREVENT = 0x0D
SERVICE_CONTROL_SESSIONCHANGE = 0x0E
PBT_APMSUSPEND = 0x04
PBT_APMRESUMEAUTOMATIC = 0x12
SESSION_EVENTS = {0x5: "logon", 0x6: "logoff", 0x7: "lock", 0x8: "unlock"}


class LabTwinService(win32serviceutil.ServiceFramework):
    _svc_name_ = "LabTwinAgent"
    _svc_display_name_ = "Lab Digital Twin monitoring agent"
    _svc_description_ = ("Sends CPU, memory, disk and network usage, and logged-in/idle state, to the lab's "
                         "digital twin server. Does not record keystrokes, screens or files.")

    def __init__(self, args):
        super().__init__(args)
        self.runner = None
        self._thread = None

    def GetAcceptedControls(self):
        rc = super().GetAcceptedControls()
        return (rc | win32service.SERVICE_ACCEPT_SHUTDOWN | win32service.SERVICE_ACCEPT_POWEREVENT
                | win32service.SERVICE_ACCEPT_SESSIONCHANGE)

    def SvcDoRun(self):
        try:
            self.runner = build_runner(in_service=True)
        except Exception as e:  # bad config, second copy...
            servicemanager.LogErrorMsg(f"LabTwinAgent could not start: {e}")
            raise
        servicemanager.LogInfoMsg("LabTwinAgent started")
        self.runner.run()

    def SvcStop(self):
        self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
        if self.runner:
            self.runner.stop("agent_stop")

    def SvcShutdown(self):
        if self.runner:
            self.runner.stop("shutdown")

    def SvcOtherEx(self, control, event_type, data):
        if not self.runner:
            return
        if control == SERVICE_CONTROL_POWEREVENT:
            if event_type == PBT_APMSUSPEND:
                self.runner.handle_event("sleep")
            elif event_type == PBT_APMRESUMEAUTOMATIC:
                # Off the control thread: the network may take a moment to return.
                threading.Thread(target=self.runner.handle_event, args=("wake",), daemon=True).start()
        elif control == SERVICE_CONTROL_SESSIONCHANGE and event_type in SESSION_EVENTS:
            session_id = data[0] if isinstance(data, (tuple, list)) and data else None
            if SESSION_EVENTS[event_type] in ("lock", "unlock") and not _is_console(session_id):
                return  # a remote desktop session, not the person at the PC
            self.runner.handle_event(SESSION_EVENTS[event_type], {"session_id": session_id})


def _is_console(session_id):
    from . import win_session

    info = win_session.console_session()
    return session_id is None or info is None or info["session_id"] == session_id


def main(class_string=None):
    """install / start / stop / remove. class_string points pythonservice.exe at
    labtwin_service.LabTwinService, so the agent package imports normally."""
    win32serviceutil.HandleCommandLine(LabTwinService, serviceClassString=class_string)
