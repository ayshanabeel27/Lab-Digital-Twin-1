"""CPU temperature and fan speed.

Windows does not expose these through psutil. When LibreHardwareMonitor is
installed and running with its WMI provider, its sensors appear in the WMI
namespace root\\LibreHardwareMonitor. Without it, or on boards whose sensors
it cannot read, both values are None. Nothing is estimated, and the Raspberry
Pi's own temperature is never used for a lab PC.
"""
import logging
import sys

log = logging.getLogger("labtwin.sensors")

# Names LibreHardwareMonitor uses for the package temperature on common CPUs.
CPU_TEMP_NAMES = ("CPU Package", "Core (Tctl/Tdie)", "Core Average", "CPU Core")


class HardwareSensors:
    def __init__(self, enabled=True):
        self.enabled = enabled and sys.platform == "win32"
        self._wmi = None
        self._warned = False

    def _connect(self):
        import win32com.client  # pywin32

        return win32com.client.GetObject(r"winmgmts:\\.\root\LibreHardwareMonitor")

    def read(self):
        """Returns (cpu_temperature_c, fan_rpm), each None when unavailable."""
        if not self.enabled:
            return None, None
        try:
            if self._wmi is None:
                self._wmi = self._connect()
            rows = self._wmi.ExecQuery("SELECT Name, SensorType, Value, Identifier FROM Sensor")
            temps, fans = {}, []
            for r in rows:
                if r.SensorType == "Temperature" and "cpu" in str(r.Identifier).lower():
                    temps[r.Name] = float(r.Value)
                elif r.SensorType == "Fan" and r.Value is not None:
                    fans.append(float(r.Value))
            temp = next((round(temps[n], 1) for n in CPU_TEMP_NAMES if n in temps), None)
            # Several fans may be reported; the CPU fan cannot always be told apart,
            # so the lowest reading is used (a stopped fan shows as 0).
            fan = round(min(fans), 0) if fans else None
            return temp, fan
        except Exception as e:
            self._wmi = None
            if not self._warned:
                log.info("Hardware sensors unavailable (LibreHardwareMonitor not running?): %s", e)
                self._warned = True
            return None, None
