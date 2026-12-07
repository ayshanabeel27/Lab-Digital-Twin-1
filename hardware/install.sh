#!/usr/bin/env bash
# Installs the sensor collector on the Raspberry Pi as a systemd service.
#   sudo ./install.sh            (run from the hardware/ folder)
# Edit /etc/labtwin-collector/config.json afterwards, then:
#   sudo systemctl restart labtwin-collector
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Run with sudo." >&2; exit 1; }
HERE="$(cd "$(dirname "$0")" && pwd)"
APP=/opt/labtwin-collector
DATA=/var/lib/labtwin-collector
CONF=/etc/labtwin-collector

id labtwin &>/dev/null || useradd --system --home "$DATA" --shell /usr/sbin/nologin labtwin
usermod -aG dialout labtwin
getent group gpio >/dev/null && usermod -aG gpio labtwin

install -d -o root -g root "$APP"
rm -rf "$APP/collector"
cp -r "$HERE/collector" "$HERE/requirements.txt" "$APP/"
[[ -x "$APP/venv/bin/python" ]] || python3 -m venv "$APP/venv"
"$APP/venv/bin/pip" install --quiet -r "$APP/requirements.txt"

install -d -o labtwin -g labtwin -m 750 "$DATA" "$DATA/logs"
install -d -o root -g labtwin -m 750 "$CONF"
if [[ ! -f "$CONF/config.json" ]]; then
  install -o root -g labtwin -m 640 "$HERE/config.example.json" "$CONF/config.json"
  echo "Created $CONF/config.json: put in the API key, the DHT22 pin and the meter ports."
fi

install -m 644 "$HERE/systemd/labtwin-collector.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable labtwin-collector >/dev/null
if grep -q PASTE "$CONF/config.json"; then
  echo "Service enabled but not started: finish $CONF/config.json, then: sudo systemctl start labtwin-collector"
else
  systemctl restart labtwin-collector
  echo "Started. Logs: journalctl -u labtwin-collector -f"
fi
