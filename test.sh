#!/bin/bash
# Probelauf im 30-fachen Zeitraffer (ein 20-min-Spiel dauert 40 s).
cd "$(dirname "$0")"
exec python3 turnier.py --speed 30 --port 8766 "$@"
