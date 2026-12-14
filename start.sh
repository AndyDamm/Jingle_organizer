#!/bin/bash
# Startet den Turnier-Timer und verhindert Standby/Deckel-Zu-Suspend, solange er läuft.
# Der Timer beendet sich selbst, wenn der Browser-Tab geschlossen wird.
# Ohne Terminal (z.B. per Doppelklick) landen die Meldungen in turnier.log.
# Zusätzliche Argumente werden durchgereicht, z.B.:  ./start.sh --fresh
cd "$(dirname "$0")"
if [ ! -t 1 ]; then exec >>turnier.log 2>&1; echo "=== $(date) ==="; fi
if command -v systemd-inhibit >/dev/null; then
  exec systemd-inhibit --what=sleep:idle:handle-lid-switch --who="Turnier-Timer" \
       --why="Frisbee-Turnier läuft" python3 turnier.py "$@"
fi
exec python3 turnier.py "$@"
