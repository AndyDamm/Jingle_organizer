#!/bin/bash
# Einrichtung des Turnier-Timers.
#
#   ./setup.sh                 Grundausstattung (Timer + Sprachsynthese mit Stimme „Thorsten")
#   ./setup.sh --alle-stimmen  zusätzlich 6 weitere Stimmen (ca. 400 MB)
#   ./setup.sh --ohne-sprache  nur der Timer, ohne Jingle-Baukasten (kein Download)
#
# Kann jederzeit erneut ausgeführt werden.
set -e
cd "$(dirname "$0")"
ROOT="$PWD"
ALL=0; NOTTS=0
for a in "$@"; do
  case "$a" in
    --alle-stimmen) ALL=1 ;;
    --ohne-sprache) NOTTS=1 ;;
    -h|--help) sed -n 2,8p "$0"; exit 0 ;;
  esac
done

ok()   { echo "  ✓ $*"; }
warn() { echo "  ⚠ $*"; }
fail() { echo "  ✗ $*"; MISSING=1; }

echo "== Voraussetzungen prüfen"
MISSING=0
command -v python3 >/dev/null && ok "python3 $(python3 -c 'import sys;print(sys.version.split()[0])')" || fail "python3 fehlt  →  sudo apt install python3"
command -v pw-play >/dev/null && ok "pw-play (PipeWire)" || fail "pw-play fehlt  →  sudo apt install pipewire-bin"
command -v pactl >/dev/null && ok "pactl" || fail "pactl fehlt  →  sudo apt install pulseaudio-utils"
if command -v pactl >/dev/null && ! pactl -f json info >/dev/null 2>&1; then
  fail "pactl ist zu alt (JSON-Ausgabe wird benötigt, ab Version 16)"
fi
command -v gdbus >/dev/null && ok "gdbus (Spotify pausieren)" || warn "gdbus fehlt: Modus „Musik pausieren“ geht nicht (libglib2.0-bin)"
command -v systemd-inhibit >/dev/null && ok "systemd-inhibit (kein Standby)" || warn "systemd-inhibit fehlt: Standby bitte selbst abschalten"
[ "$MISSING" = 1 ] && { echo; echo "Bitte die fehlenden Pakete installieren und setup.sh erneut starten."; exit 1; }

if [ "$NOTTS" = 0 ]; then
  echo "== Sprachsynthese (für den Jingle-Baukasten)"
  python3 -m venv --help >/dev/null 2>&1 || { echo "  ✗ python3-venv fehlt  →  sudo apt install python3-venv"; exit 1; }
  # Ein verschobener Projektordner macht die venv-Hilfsskripte ungültig → dann neu anlegen
  if [ -x .venv/bin/python ] && ! grep -q "$ROOT/.venv" .venv/pyvenv.cfg 2>/dev/null; then
    echo "  Projektordner wurde verschoben, Sprachsynthese wird neu eingerichtet"; rm -rf .venv
  fi
  [ -x .venv/bin/python ] || python3 -m venv .venv
  .venv/bin/python -m pip install -q --upgrade pip >/dev/null
  .venv/bin/python -m pip install -q piper-tts soundfile numpy
  ok "piper-tts, soundfile, numpy installiert"

  echo "== Stimmen laden"
  mkdir -p voices
  BASE=https://huggingface.co/rhasspy/piper-voices/resolve/main
  VOICES="de/de_DE/thorsten/high/de_DE-thorsten-high"
  if [ "$ALL" = 1 ]; then
    VOICES="$VOICES de/de_DE/thorsten_emotional/medium/de_DE-thorsten_emotional-medium
            de/de_DE/karlsson/low/de_DE-karlsson-low de/de_DE/kerstin/low/de_DE-kerstin-low
            de/de_DE/ramona/low/de_DE-ramona-low en/en_GB/alan/medium/en_GB-alan-medium
            en/en_US/lessac/medium/en_US-lessac-medium"
  fi
  for v in $VOICES; do
    n=$(basename "$v")
    for e in onnx onnx.json; do
      if [ ! -s "voices/$n.$e" ]; then
        curl -fsSL -o "voices/$n.$e.part" "$BASE/$v.$e" && mv "voices/$n.$e.part" "voices/$n.$e"
      fi
    done
    ok "$n"
  done
fi

echo "== Starter anlegen"
chmod +x start.sh test.sh turnier.py tools/*.py
DESKTOP="$ROOT/Turnier-Timer.desktop"
cat > "$DESKTOP" <<EOF
[Desktop Entry]
Type=Application
Name=Turnier-Timer
Comment=Frisbee-Turnier: Spielzeit, Pausen und Ansagen
Exec="$ROOT/start.sh"
Path=$ROOT
Terminal=false
Icon=appointment-soon
Categories=AudioVideo;Utility;
EOF
chmod +x "$DESKTOP"
mkdir -p "$HOME/.local/share/applications"
cp "$DESKTOP" "$HOME/.local/share/applications/turnier-timer.desktop"
ok "Startmenü-Eintrag „Turnier-Timer“ und $DESKTOP"

echo
echo "Fertig. Starten mit:  ./start.sh   (oder „Turnier-Timer“ im Startmenü)"
