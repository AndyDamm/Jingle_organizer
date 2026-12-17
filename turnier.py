#!/usr/bin/env python3
"""Frisbee-Turnier-Timer: Spiel/Pause im Loop, Ansagen aus slots/, Spotify-Ducking.

Start:   ./start.sh            (oder: python3 turnier.py)
Test:    ./test.sh             (Zeitraffer)
Bedienung im Browser: http://localhost:8765
Nur Python-Standardbibliothek + pw-play + pactl.
"""
import argparse
import datetime as dt
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
JINGLE_DIR = os.path.join(ROOT, "jingles")   # Soundboard
SLOT_DIR = os.path.join(ROOT, "slots")       # Ansagen im Ablauf
SETTINGS = os.path.join(ROOT, "settings.json")
VOICE_DIR = os.path.join(ROOT, "voices")
CACHE_DIR = os.path.join(ROOT, ".cache")
VENV_PY = os.path.join(ROOT, ".venv", "bin", "python")
VOICE_NAMES = {   # Anzeigenamen der Piper-Stimmen
    "de_DE-thorsten-high": "Thorsten (Deutsch, männlich, beste Qualität)",
    "de_DE-thorsten_emotional-medium": "Thorsten emotional (Deutsch, mit Stimmung)",
    "de_DE-karlsson-low": "Karlsson (Deutsch, männlich)",
    "de_DE-kerstin-low": "Kerstin (Deutsch, weiblich)",
    "de_DE-ramona-low": "Ramona (Deutsch, weiblich)",
    "en_GB-alan-medium": "Alan (Englisch UK, männlich)",
    "en_US-lessac-medium": "Lessac (Englisch US, weiblich)",
}
SPEAKER_NAMES = {"amused": "belustigt", "angry": "wütend", "disgusted": "angewidert", "drunk": "betrunken",
                 "neutral": "neutral", "sleepy": "verschlafen", "surprised": "überrascht", "whisper": "flüsternd"}
STATE = os.path.join(ROOT, ".state.json")
AUDIO_EXT = (".mp3", ".wav", ".ogg", ".oga", ".flac", ".opus")
MIN_JINGLE_VOLUME, MAX_JINGLE_VOLUME = 75, 150  # % – Jingles sind praktisch nie leiser als die Musik
LATE_TOLERANCE = 15  # reale Sekunden: verpasste Ansagen nur so lange nachholen
MAX_UPLOAD = 60 * 1024 * 1024

VERSION = 10 # muss zu ui.html passen (erkennt ein noch laufendes altes Programm)

PHASES = ["Spiel", "Pause", "Mittag", "Ende"]  # Ende = nach dem letzten Spiel (nur mit Rundenzahl)
DEFAULT_SLOTS = [  # anchor: start = Minuten nach Beginn, end = Minuten vor Ende
    {"id": "spiel_start",       "name": "Spiel Start",           "phase": "Spiel",  "anchor": "start", "min": 0},
    {"id": "vorwarnung_1",      "name": "Noch 3 Min",            "phase": "Spiel",  "anchor": "end",   "min": 3},
    {"id": "vorwarnung_2",      "name": "Noch 1 Min",            "phase": "Spiel",  "anchor": "end",   "min": 1},
    {"id": "spiel_ende",        "name": "Spiel Ende",            "phase": "Spiel",  "anchor": "end",   "min": 0},
    {"id": "pause_start",       "name": "Pause Start",           "phase": "Pause",  "anchor": "start", "min": 0},
    {"id": "pause_vorwarnung",  "name": "Pause endet in 1 Min",  "phase": "Pause",  "anchor": "end",   "min": 1},
    {"id": "mittag_start",      "name": "Mittagspause Start",    "phase": "Mittag", "anchor": "start", "min": 0},
    {"id": "mittag_vorwarnung", "name": "Mittag endet in 5 Min", "phase": "Mittag", "anchor": "end",   "min": 5},
    {"id": "turnier_ende",      "name": "Turnierende",           "phase": "Ende",   "anchor": "start", "min": 0},
]
SCHEMA = 7  # Version des Einstellungsformats
# Standard-Datei je Standard-Kachel (aus jingles/), wird beim ersten Start bzw. „Standard wiederherstellen“ kopiert
DEFAULT_FILES = {
    "spiel_start": "spiel_start.wav", "vorwarnung_1": "noch_3_min.wav", "vorwarnung_2": "noch_1_min.wav",
    "spiel_ende": "spielende.wav", "pause_start": "pause_start.wav", "pause_vorwarnung": "pause_ende_1min.wav",
    "mittag_start": "mittagspause.wav", "mittag_vorwarnung": "mittag_ende_5min.wav", "turnier_ende": "turnier_ende.wav",
}


def install_default_slot_files(only_missing=True):
    os.makedirs(SLOT_DIR, exist_ok=True)
    for sid, fn in DEFAULT_FILES.items():
        src = os.path.join(JINGLE_DIR, fn)
        if os.path.isfile(src) and not (only_missing and slot_file(sid)):
            clear_slot(sid)
            shutil.copy(src, os.path.join(SLOT_DIR, sid + ".wav"))
            set_slot_source(sid, fn)
# alte Dateinamen aus Version 2 → neue Slot-Namen
SLOT_RENAMES = {"noch_5_min": "vorwarnung_1", "noch_1_min": "vorwarnung_2", "pause_ende_1min": "pause_vorwarnung"}

DEFAULTS = {
    "game_min": 20, "pause_min": 5, "rounds": 0, "start_time": "",
    "lunch_after": 0, "lunch_min": 45,
    "jingle_volume": 100, "duck_percent": 15, "duck_mode": "duck", "fade_ms": 700,
    "slots": DEFAULT_SLOTS,
    "schema": 7,
}


def fmt_min(m):
    m = float(m)
    return f"{m:g}".replace(".", ",")


def slot_sort_key(x):
    return (PHASES.index(x["phase"]) if x["phase"] in PHASES else 9,
            0 if x["anchor"] == "start" else 1, x["min"] if x["anchor"] == "start" else -x["min"])


def migrate_slots():
    for f in os.listdir(SLOT_DIR):
        base, ext = os.path.splitext(f)
        if base in SLOT_RENAMES:
            new = SLOT_RENAMES[base]
            if not any(os.path.splitext(g)[0] == new for g in os.listdir(SLOT_DIR)):
                os.rename(os.path.join(SLOT_DIR, f), os.path.join(SLOT_DIR, new + ext))


LOG = []
UI_HTML = b""
LIFE = {"poll": 0.0, "bye": None, "quit": False}  # letzter Abruf der Oberfläche / Zeitpunkt des Schließens
BYE_GRACE = 4                      # Sekunden: bei Neuladen der Seite nicht beenden


def log(msg):
    line = f"{dt.datetime.now():%H:%M:%S}  {msg}"
    print(line, flush=True)
    LOG.append(line)
    del LOG[:-40]


def safe_name(name):
    base = os.path.basename(urllib.parse.unquote(name or "")).strip()
    base = re.sub(r"[^\w\-. ()]+", "_", base)
    if not base or base.startswith(".") or not base.lower().endswith(AUDIO_EXT):
        raise ValueError(f"Keine Audiodatei: {name!r} (erlaubt: {', '.join(AUDIO_EXT)})")
    return base


def slot_file(slot):
    """Aktuelle Datei eines Slots (beliebige Endung), sonst None."""
    if not os.path.isdir(SLOT_DIR):
        return None
    hits = [f for f in os.listdir(SLOT_DIR)
            if os.path.splitext(f)[0] == slot and f.lower().endswith(AUDIO_EXT)]
    if not hits:
        return None
    return max(hits, key=lambda f: os.path.getmtime(os.path.join(SLOT_DIR, f)))


SLOT_NAMES = os.path.join(SLOT_DIR, ".namen.json")  # Kachel-ID → Name der Originaldatei


def slot_sources():
    try:
        with open(SLOT_NAMES, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def set_slot_source(slot, name):
    d = slot_sources()
    if name:
        d[slot] = name
    else:
        d.pop(slot, None)
    os.makedirs(SLOT_DIR, exist_ok=True)
    with open(SLOT_NAMES + ".part", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(SLOT_NAMES + ".part", SLOT_NAMES)


def backfill_slot_sources():
    """Ältere Kacheln kennen ihren Originalnamen nicht: per Dateiinhalt im Soundboard suchen."""
    import hashlib
    known = slot_sources()
    todo = {}
    for f in os.listdir(SLOT_DIR) if os.path.isdir(SLOT_DIR) else []:
        sid = os.path.splitext(f)[0]
        if f.lower().endswith(AUDIO_EXT) and sid not in known:
            todo[sid] = f
    if not todo:
        return

    def digest(path):
        with open(path, "rb") as fh:
            return hashlib.sha1(fh.read()).hexdigest()
    board = {}
    for j in os.listdir(JINGLE_DIR):
        if j.lower().endswith(AUDIO_EXT):
            board.setdefault(digest(os.path.join(JINGLE_DIR, j)), j)
    for sid, f in todo.items():
        hit = board.get(digest(os.path.join(SLOT_DIR, f)))
        if hit:
            set_slot_source(sid, hit)


def clear_slot(slot):
    for f in os.listdir(SLOT_DIR):
        if os.path.splitext(f)[0] == slot:
            os.remove(os.path.join(SLOT_DIR, f))
    set_slot_source(slot, None)


# =============================== Uhr =======================================
class Clock:
    """Virtuelle Uhr (für Testläufe beschleunigbar)."""

    def __init__(self, speed=1.0, sim_start=None):
        self.speed = speed
        self.real0 = time.time()
        self.virt0 = sim_start if sim_start is not None else self.real0

    def now(self):
        return self.virt0 + (time.time() - self.real0) * self.speed


def parse_hhmm(s, ref):
    h, m = map(int, s.strip().split(":"))
    d = dt.datetime.fromtimestamp(ref).replace(hour=h, minute=m, second=0, microsecond=0)
    return d.timestamp()


def parse_dur(s):
    """'5:00' -> 300, '12' -> 720 (Minuten), '0:30' -> 30"""
    s = str(s).strip().replace(",", ".")
    if ":" in s:
        m, sec = s.split(":")
        return int(m) * 60 + int(sec)
    return int(float(s) * 60)


def fmt_clock(ts):
    return dt.datetime.fromtimestamp(ts).strftime("%H:%M") if ts else "–"


def fmt_dur(s):
    s = int(round(s))
    return f"{s // 60}:{s % 60:02d}"


# =============================== Audio =====================================
def sink_inputs():
    out = subprocess.run(["pactl", "-f", "json", "list", "sink-inputs"],
                         capture_output=True, text=True, timeout=3).stdout
    return json.loads(out or "[]")


def set_sink_volume(idx, pct):
    subprocess.run(["pactl", "set-sink-input-volume", str(idx), f"{int(round(pct))}%"],
                   capture_output=True, timeout=3)


class Spotify:
    _cache = (0, (None, None))

    @classmethod
    def cached(cls):
        if time.time() - cls._cache[0] > 1.5:
            cls._cache = (time.time(), cls.sink_input())
        return cls._cache[1]

    @staticmethod
    def sink_input():
        try:
            for si in sink_inputs():
                p = si.get("properties", {})
                names = " ".join(str(p.get(k, "")) for k in
                                 ("application.name", "application.process.binary")).lower()
                if "spotify" in names:
                    vols = [int(v["value_percent"].rstrip("%")) for v in si["volume"].values()]
                    return si["index"], max(vols) if vols else 100
        except Exception as e:  # noqa
            log(f"pactl-Fehler: {e}")
        return None, None

    @staticmethod
    def mpris(method, *args):
        return subprocess.run(
            ["gdbus", "call", "--session", "--dest", "org.mpris.MediaPlayer2.spotify",
             "--object-path", "/org/mpris/MediaPlayer2", "--method", method, *args],
            capture_output=True, text=True, timeout=3)

    @classmethod
    def is_playing(cls):
        r = cls.mpris("org.freedesktop.DBus.Properties.Get", "org.mpris.MediaPlayer2.Player", "PlaybackStatus")
        return "Playing" in r.stdout


class Player(threading.Thread):
    APP = "Turnier-Jingle"

    def __init__(self, settings, mute=False):
        super().__init__(daemon=True)
        self.q = queue.Queue()
        self.s = settings
        self.mute = mute
        self.proc = None
        self.current = None
        self.token = None        # Ducking-Zustand während Jingles

    def play(self, path):
        if not path or not os.path.isfile(path):
            log(f"⚠ Datei fehlt: {path}")
            return
        self.q.put(path)

    def stop(self):
        while True:
            try:
                self.q.get_nowait()
            except queue.Empty:
                break
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()

    def live_volume(self, wait=0.0):
        """Jingle-Lautstärke über die App-Lautstärke setzen (wie das Spotify-Ducking).
        pw-play --volume wird von PipeWire teils ignoriert – pactl wirkt zuverlässig, auch > 100 %."""
        if self.mute:
            return
        deadline = time.time() + wait
        while True:
            if not (self.proc and self.proc.poll() is None):
                return
            try:
                hits = [si for si in sink_inputs() if si["properties"].get("application.name") == self.APP]
            except Exception:
                hits = []
            for si in hits:
                set_sink_volume(si["index"], self.s["jingle_volume"])
            if hits or time.time() > deadline:
                if not hits and wait:
                    log("⚠ Jingle-Stream nicht gefunden – Lautstärke nicht gesetzt")
                return
            time.sleep(0.02)

    # --- Ducking -----------------------------------------------------------
    def _fade(self, idx, a, b):
        ms = self.s.get("fade_ms", 700)
        steps = max(1, ms // 50)
        for i in range(1, steps + 1):
            set_sink_volume(idx, a + (b - a) * i / steps)
            time.sleep(ms / steps / 1000)

    def _duck(self):
        if self.mute:
            return
        mode = self.s.get("duck_mode", "duck")
        if mode == "duck":
            idx, vol = Spotify.sink_input()
            if idx is not None:
                target = min(vol, self.s["duck_percent"])
                self.token = {"mode": "duck", "idx": idx, "restore": vol}
                self._fade(idx, vol, target)
        elif mode == "pause" and Spotify.is_playing():
            Spotify.mpris("org.mpris.MediaPlayer2.Player.Pause")
            self.token = {"mode": "pause"}
            time.sleep(0.3)

    def _unduck(self):
        t = self.token
        if not t:
            return
        if t["mode"] == "duck":
            idx, cur = Spotify.sink_input()
            if idx == t["idx"]:
                self._fade(idx, cur, t["restore"])
        else:
            Spotify.mpris("org.mpris.MediaPlayer2.Player.Play")
        self.token = None

    def shutdown(self):
        """Beim Beenden: Jingle stoppen und Spotify wieder auf normale Lautstärke."""
        self.stop()
        t = self.token
        if t and t["mode"] == "duck":
            set_sink_volume(t["idx"], t["restore"])
        elif t and t["mode"] == "pause":
            Spotify.mpris("org.mpris.MediaPlayer2.Player.Play")
        self.token = None

    def set_music_volume(self, pct):
        """Spotify-Grundlautstärke. Während eines Jingles: erst danach anwenden."""
        t = self.token
        if t and t["mode"] == "duck":
            t["restore"] = pct
            return
        idx, _ = Spotify.sink_input()
        if idx is not None:
            set_sink_volume(idx, pct)
            Spotify._cache = (0, (None, None))

    def run(self):
        while True:
            path = self.q.get()
            self._duck()
            while path:
                self.current = os.path.basename(path)
                log(f"♪ {self.current}")
                if self.mute:
                    args = ["sleep", "0.5"]
                else:
                    args = ["pw-play", "-P", json.dumps({"application.name": self.APP,
                                                         "media.name": self.current}), path]
                try:
                    self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                    self.live_volume(wait=1.5)
                    _, err = self.proc.communicate()
                    if self.proc.returncode not in (0, -15) and err:
                        log(f"⚠ Abspielfehler: {err.decode(errors='replace').strip()[:200]}")
                except Exception as e:
                    log(f"⚠ Abspielfehler: {e}")
                self.current = None
                try:  # direkt folgende Jingles ohne Zurückfaden abspielen
                    path = self.q.get(timeout=0.4)
                except queue.Empty:
                    path = None
            self._unduck()


# =============================== Ablauf ====================================
class Engine:
    """Loop Spiel → Pause → Spiel … (endlos oder begrenzt auf N Runden)."""

    def __init__(self, settings, clock, player):
        self.s, self.clock, self.player = settings, clock, player
        self.lock = threading.RLock()
        self.phase = "idle"  # idle | wait | run | done
        self.idx = 0         # 0 = Spiel 1, 1 = Pause 1, 2 = Spiel 2 …
        self.start = self.end = self.wait_until = self.paused_at = None
        self.fired = []

    # --- Ablauf-Struktur ---------------------------------------------------
    def kind(self, i):
        tot = self.total()
        if tot is not None and i == tot:
            return "Ende"
        if i % 2 == 0:
            return "Spiel"
        la = int(self.s.get("lunch_after") or 0)
        return "Mittag" if la > 0 and (i + 1) // 2 == la else "Pause"

    def label(self, i):
        k = self.kind(i)
        return {"Mittag": "Mittagspause", "Ende": "Turnierende"}.get(k) or f"{k} {i // 2 + 1}"

    def total(self):
        r = int(self.s.get("rounds") or 0)
        return 2 * r - 1 if r > 0 else None  # keine Pause nach dem letzten Spiel

    def dur(self, i):
        if self.kind(i) == "Ende":  # so lange, bis die letzte Ende-Ansage gestartet ist
            mins = [x["min"] for x in self.slots() if x["phase"] == "Ende"]
            return max(mins + [0]) * 60 + 5
        key = {"Spiel": "game_min", "Pause": "pause_min", "Mittag": "lunch_min"}[self.kind(i)]
        return float(self.s[key]) * 60

    def slots(self):
        return self.s["slots"]

    def slot(self, sid):
        for x in self.slots():
            if x["id"] == sid:
                return x
        raise ValueError("Unbekannte Ansage")

    def events(self, i):
        return [x for x in self.slots() if x["phase"] == self.kind(i)]

    @staticmethod
    def ev_sec(ev):
        return float(ev["min"]) * 60

    def ev_time(self, ev):
        return self.start + self.ev_sec(ev) if ev["anchor"] == "start" else self.end - self.ev_sec(ev)

    def too_short(self, ev, dur):
        """Zeitpunkt liegt außerhalb des Blocks (z.B. 'noch 5 min' bei 3-min-Spiel) → weglassen."""
        sec = self.ev_sec(ev)
        return sec > 0 and sec >= dur and ev["phase"] != "Ende"

    def start_pin(self, ref):
        st = (self.s.get("start_time") or "").strip()
        return parse_hhmm(st, ref) if st else None

    # --- Persistenz --------------------------------------------------------
    KEYS = ("phase", "idx", "start", "end", "wait_until", "paused_at", "fired")

    def save(self):
        st = {k: getattr(self, k) for k in self.KEYS}
        st["date"] = dt.date.today().isoformat()
        st["version"] = VERSION
        with open(STATE, "w") as f:
            json.dump(st, f)

    def restore(self):
        try:
            with open(STATE) as f:
                st = json.load(f)
        except (OSError, ValueError):
            return False
        if (st.get("date") != dt.date.today().isoformat() or st.get("version") not in (3, 7, 9, VERSION)
                or st.get("phase") not in ("run", "wait")):
            return False
        for k in self.KEYS:
            setattr(self, k, st.get(k))
        self.fired = list(self.fired or [])
        log(f"Zustand wiederhergestellt: {self.label(self.idx)}")
        return True

    # --- Steuerung ---------------------------------------------------------
    def go_to(self, i, t, force=False):
        self.paused_at = None
        tot = self.total()
        if tot is not None and i > tot:
            self.phase, self.idx = "done", i
            log("Turnier beendet 🎉")
            self.save()
            return
        self.idx = i
        pin = self.start_pin(t) if i == 0 else None
        if not force and pin and pin > t + 1:
            self.phase, self.wait_until = "wait", pin
            log(f"Warte bis {fmt_clock(pin)} auf {self.label(0)}")
        else:
            self.phase, self.start, self.end = "run", t, t + self.dur(i)
            self.fired = []
            log(f"▶ {self.label(i)} ({fmt_dur(self.dur(i))} min)")
        self.save()
        self.tick()

    def arm(self):
        """Wartet auf die Startzeit, falls eine gesetzt ist und der Timer noch nicht läuft."""
        now = self.clock.now()
        pin = self.start_pin(now)
        if self.phase == "idle" and pin and pin > now:
            self.go_to(0, now)
        elif self.phase == "wait" and not pin:
            self.phase = "idle"
            log("Startzeit entfernt – manuell starten")
        elif self.phase == "wait":
            self.wait_until = pin

    def tick(self):
        with self.lock:
            now = self.clock.now()
            if self.paused_at is not None:
                return
            if self.phase == "wait" and now >= self.wait_until:
                self.go_to(0, self.wait_until, force=True)
                return
            if self.phase != "run":
                return
            dur = self.end - self.start
            for ev in self.events(self.idx):
                if ev["id"] in self.fired or self.too_short(ev, dur):
                    continue
                t = self.ev_time(ev)
                if t <= now:
                    self.fired.append(ev["id"])
                    f = slot_file(ev["id"])
                    if f and (now - t) / self.clock.speed <= LATE_TOLERANCE:
                        self.player.play(os.path.join(SLOT_DIR, f))
                    elif f:
                        log(f"übersprungen (verpasst): {ev['name']}")
                    self.save()
            if now >= self.end:
                self.go_to(self.idx + 1, self.end, force=True)

    def command(self, c, arg=None):
        with self.lock:
            now = self.clock.now()
            if c == "start_now":
                self.go_to(0 if self.phase in ("idle", "done", "wait") else self.idx, now, force=True)
            elif c == "pause":
                if self.phase in ("run", "wait") and self.paused_at is None:
                    self.paused_at = now
                    log("⏸ angehalten")
            elif c == "resume":
                if self.paused_at is not None:
                    d = now - self.paused_at
                    if self.phase == "run":
                        self.start += d
                        self.end += d
                    self.paused_at = None
                    log("▶ fortgesetzt")
            elif c == "add":
                if self.phase == "run":
                    self.end += float(arg)
                    log(f"Zeit {'+' if float(arg) > 0 else ''}{float(arg) / 60:g} min")
            elif c == "set_remaining":
                if self.phase == "run":
                    ref = self.paused_at if self.paused_at is not None else now
                    self.end = ref + parse_dur(arg)
                    # Vorwarnungen, die jetzt wieder in der Zukunft liegen, neu scharf machen
                    self.fired = [x["id"] for x in self.events(self.idx)
                                  if x["id"] in self.fired and self.ev_time(x) <= ref]
                    log(f"Restzeit auf {fmt_dur(self.end - ref)} gestellt")
            elif c == "next":
                self.go_to(self.idx + 1, now, force=True)
            elif c == "goto":
                self.go_to(int(arg), now, force=True)
            elif c == "reset":
                self.phase, self.idx, self.paused_at = "idle", 0, None
                log("Zurückgesetzt")
                self.save()
                self.arm()
            elif c == "settings":
                self.update_settings(arg)
            elif c == "activate":            # Ablauf übernehmen und ggf. auf Startzeit warten
                if self.phase == "done" or arg.get("restart"):
                    if self.phase in ("run", "wait"):
                        log("Zurückgesetzt (neu ab Startzeit)")
                    self.phase, self.idx, self.paused_at = "idle", 0, None
                    self.save()
                self.update_settings(arg)
                self.arm()
                log("✔ Ablauf aktiviert")
            elif c == "music_volume":
                self.player.set_music_volume(int(arg))
            elif c == "play":
                self.player.play(os.path.join(JINGLE_DIR, safe_name(arg)))
            elif c == "play_slot":
                f = slot_file(arg)
                if f:
                    self.player.play(os.path.join(SLOT_DIR, f))
            elif c == "stop_audio":
                self.player.stop()
            elif c == "slot_assign":          # Soundboard-Datei in einen Slot kopieren
                slot, name = arg["slot"], safe_name(arg["jingle"])
                sl = self.slot(slot)
                src = os.path.join(JINGLE_DIR, name)
                if not os.path.isfile(src):
                    raise ValueError(f"Nicht im Soundboard: {name}")
                clear_slot(slot)
                shutil.copy(src, os.path.join(SLOT_DIR, slot + os.path.splitext(name)[1].lower()))
                set_slot_source(slot, name)
                log(f"{sl['name']} ← {name}")
            elif c == "slot_clear":
                sl = self.slot(arg)
                clear_slot(arg)
                log(f"{sl['name']}: Datei entfernt (keine Ansage)")
            elif c == "slot_update":
                sl = self.slot(arg["id"])
                sl.update(self.clean_slot(arg, sl))
                save_settings(self.s)
            elif c == "slot_add":
                new = self.clean_slot(arg, {"name": "Neue Ansage", "phase": "Spiel", "anchor": "end", "min": 2})
                base = re.sub(r"[^a-z0-9]+", "_", new["name"].lower()).strip("_")[:30] or "ansage"
                sid, n = base, 2
                while any(x["id"] == sid for x in self.slots()) or slot_file(sid):
                    sid, n = f"{base}_{n}", n + 1
                self.slots().append({"id": sid, **new})
                save_settings(self.s)
                log(f"Ansage angelegt: {new['name']}")
            elif c == "slot_delete":
                sl = self.slot(arg)
                self.s["slots"] = [x for x in self.slots() if x["id"] != arg]
                clear_slot(arg)
                save_settings(self.s)
                log(f"Ansage gelöscht: {sl['name']}")
            elif c == "slots_reset":
                self.s["slots"] = json.loads(json.dumps(DEFAULT_SLOTS))
                save_settings(self.s)
                install_default_slot_files(only_missing=False)
                log("Ansagen auf Standard zurückgesetzt")
            elif c == "delete_jingle":
                os.remove(os.path.join(JINGLE_DIR, safe_name(arg)))
                log(f"Aus Soundboard gelöscht: {arg}")
            else:
                raise ValueError(f"Unbekannter Befehl: {c}")
            if self.phase != "idle":
                self.save()

    @staticmethod
    def clean_slot(arg, base):
        out = {}
        if "name" in arg:
            out["name"] = str(arg["name"]).strip()[:60] or base.get("name", "Ansage")
        if "phase" in arg:
            if arg["phase"] not in PHASES:
                raise ValueError("Phase muss Spiel, Pause oder Mittag sein")
            out["phase"] = arg["phase"]
        if "anchor" in arg:
            if arg["anchor"] not in ("start", "end"):
                raise ValueError("Zeitpunkt muss 'start' oder 'end' sein")
            out["anchor"] = arg["anchor"]
        if out.get("phase", base.get("phase")) == "Ende":
            out["anchor"] = "start"  # nach dem Turnierende gibt es kein „vor Ende"
        if "min" in arg:
            m = float(str(arg["min"]).replace(",", ".") or 0)
            if not 0 <= m <= 300:
                raise ValueError("Minuten müssen zwischen 0 und 300 liegen")
            out["min"] = m
        return {**{k: base[k] for k in ("name", "phase", "anchor", "min") if k in base}, **out}

    def update_settings(self, new):
        clean = {}
        for k, v in new.items():
            if k not in DEFAULTS or k == "slots":
                continue
            if k in ("game_min", "pause_min", "lunch_min"):
                v = float(str(v).replace(",", "."))
                if not 0 <= v <= 300:
                    raise ValueError("Minuten müssen zwischen 0 und 300 liegen")
                if v < 0.1:
                    raise ValueError("Spiel-, Pausen- und Mittagsdauer müssen größer als 0 sein")
            elif k in ("rounds", "jingle_volume", "duck_percent", "fade_ms", "lunch_after"):
                v = max(0, int(round(float(v))))
                if k == "jingle_volume":
                    v = max(MIN_JINGLE_VOLUME, min(v, MAX_JINGLE_VOLUME))
            elif k == "start_time":
                v = (v or "").strip()
                if v:
                    parse_hhmm(v, time.time())
            clean[k] = v
        self.s.update(clean)
        save_settings(self.s)
        if "jingle_volume" in clean:
            self.player.live_volume()
        if "start_time" in clean:
            self.arm()
        if any(k in clean for k in ("game_min", "pause_min", "rounds", "start_time", "lunch_after", "lunch_min")):
            log("Einstellung: " + ", ".join(f"{k}={v}" for k, v in clean.items()))

    # --- Zeitplan-Prognose -------------------------------------------------
    def _plan(self, now, shift):
        tot = self.total()
        plan, t = [], None
        first = max(0, self.idx - 2) if self.phase in ("run", "wait") else 0
        if self.phase == "done":
            first = max(0, self.idx - 6)
        last = first + 16 if tot is None else min(tot, first + 40)
        for i in range(first, last):
            if self.phase == "done" or (self.phase in ("run", "wait") and i < self.idx):
                st, s, e = "done", None, None
            elif i == self.idx and self.phase == "run":
                st, s, e = "run", self.start + shift, self.end + shift
            else:
                if t is None:
                    pin = self.start_pin(now)
                    t = (self.wait_until if self.phase == "wait"
                         else pin if self.phase == "idle" and pin and pin > now else now)
                s, e = t, t + self.dur(i)
                st = "wait" if self.phase == "wait" and i == 0 else "todo"
            t = e or t
            plan.append({"i": i, "label": self.label(i), "kind": self.kind(i), "status": st,
                         "start": fmt_clock(s), "end": fmt_clock(e)})
        t_end = None
        if tot is not None and self.phase != "done":
            if self.phase == "run" and self.kind(self.idx) == "Ende":
                t_end = self.start
            elif self.phase == "run":
                t_end = self.end + shift + sum(self.dur(i) for i in range(self.idx + 1, tot))
            else:
                pin = self.start_pin(now)
                t0 = self.wait_until if self.phase == "wait" else (pin if pin and pin > now else now)
                t_end = t0 + sum(self.dur(i) for i in range(tot))
        return plan, t_end

    def preview(self, draft):
        """Zeitplan so berechnen, als wäre der Entwurf schon aktiv (ohne etwas zu ändern)."""
        with self.lock:
            now = self.clock.now()
            ref = self.paused_at if self.paused_at is not None else now
            old, old_wait = self.s, self.wait_until
            old_run = (self.phase, self.idx, self.paused_at)
            tmp = dict(old)
            for k in ("game_min", "pause_min", "rounds", "start_time", "lunch_after", "lunch_min"):
                if k in draft:
                    tmp[k] = draft[k]
            tmp["lunch_after"] = int(float(tmp.get("lunch_after") or 0))
            tmp["lunch_min"] = float(str(tmp.get("lunch_min") or 45).replace(",", "."))
            tmp["game_min"] = float(str(tmp["game_min"]).replace(",", "."))
            tmp["pause_min"] = float(str(tmp["pause_min"]).replace(",", "."))
            tmp["rounds"] = int(float(tmp["rounds"] or 0))
            if tmp["game_min"] <= 0 or tmp["pause_min"] <= 0:
                raise ValueError("Spiel- und Pausendauer müssen größer als 0 sein")
            try:
                self.s = tmp
                if draft.get("restart"):     # Vorschau „zurücksetzen und neu ab Startzeit"
                    self.phase, self.idx, self.paused_at = "idle", 0, None
                    ref = now
                if self.phase == "wait" and tmp.get("start_time"):
                    self.wait_until = self.start_pin(now)
                plan, t_end = self._plan(now, now - ref)
                pin = self.start_pin(now)
            finally:
                self.s, self.wait_until = old, old_wait
                self.phase, self.idx, self.paused_at = old_run
            return {"plan": plan, "tournament_end": fmt_clock(t_end) if t_end else None,
                    "start_in_past": bool(pin and pin <= now
                                          and (self.phase in ("idle", "done") or draft.get("restart")))}

    # --- Zustand für die Oberfläche ----------------------------------------
    def snapshot(self):
        with self.lock:
            now = self.clock.now()
            ref = self.paused_at if self.paused_at is not None else now
            shift = now - ref  # beim Anhalten verschiebt sich das Ende
            cur, upcoming = None, []
            if self.phase == "run":
                dur = self.end - self.start
                cur = {"label": self.label(self.idx), "kind": self.kind(self.idx),
                       "duration": dur, "remaining": max(0, self.end - ref),
                       "elapsed": ref - self.start, "end": fmt_clock(self.end + shift)}
                for ev in self.events(self.idx):
                    if ev["id"] not in self.fired and slot_file(ev["id"]) and not self.too_short(ev, dur):
                        upcoming.append({"name": ev["name"], "in": self.ev_time(ev) - ref})
            elif self.phase == "wait":
                cur = {"label": "Warten auf Start", "kind": "Warten", "duration": None,
                       "remaining": max(0, self.wait_until - ref), "end": fmt_clock(self.wait_until)}

            plan, t_end = self._plan(now, shift)
            tot = self.total()

            sp_idx, sp_vol = Spotify.cached()
            tok = self.player.token
            music = tok["restore"] if tok and tok.get("mode") == "duck" else sp_vol
            src = slot_sources()
            return {
                "clock": dt.datetime.fromtimestamp(now).strftime("%H:%M:%S"),
                "phase": self.phase, "paused": self.paused_at is not None, "idx": self.idx,
                "current": cur, "upcoming": sorted(upcoming, key=lambda x: x["in"]),
                "next_label": self.label(self.idx + 1) if tot is None or self.idx + 1 <= tot else None,
                "plan": plan, "tournament_end": fmt_clock(t_end) if t_end else None,
                "total": tot, "log": LOG[-14:], "speed": self.clock.speed,
                "playing": self.player.current, "queue": self.player.q.qsize(),
                "jingles": sorted((f for f in os.listdir(JINGLE_DIR) if f.lower().endswith(AUDIO_EXT)),
                                  key=str.lower),
                "slots": [{**x, "file": slot_file(x["id"]), "source": src.get(x["id"])}
                          for x in sorted(self.slots(), key=slot_sort_key)],
                "version": VERSION,
                "settings": self.s,
                "spotify": {"found": sp_idx is not None, "volume": music, "ducked": bool(tok)},
            }


# =============================== Jingle-Baukasten ==========================
def list_voices():
    out = []
    for f in sorted(os.listdir(VOICE_DIR)) if os.path.isdir(VOICE_DIR) else []:
        if not f.endswith(".onnx") or not os.path.exists(os.path.join(VOICE_DIR, f + ".json")):
            continue
        vid = f[:-5]
        try:
            with open(os.path.join(VOICE_DIR, f + ".json")) as fh:
                spk = list((json.load(fh).get("speaker_id_map") or {}).keys())
        except (OSError, ValueError):
            spk = []
        out.append({"id": vid, "name": VOICE_NAMES.get(vid, vid),
                    "speakers": [{"id": k, "name": SPEAKER_NAMES.get(k, k)} for k in spk]})
    out.sort(key=lambda v: (v["id"] != "de_DE-thorsten-high", not v["id"].startswith("de"), v["name"]))
    return out


def compose(engine, body):
    parts = []
    for p in body.get("parts", []):
        t = p.get("type")
        if t == "sound":
            parts.append({"type": "sound", "file": os.path.join(JINGLE_DIR, safe_name(p.get("file")))})
        elif t == "text":
            parts.append({"type": "text", "text": str(p.get("text", ""))[:2000],
                          "voice": os.path.basename(str(p.get("voice", ""))),
                          "speaker": p.get("speaker") or None, "speed": float(p.get("speed") or 1)})
        elif t == "silence":
            parts.append({"type": "silence", "sec": min(30.0, max(0.0, float(p.get("sec") or 0)))})
    if not parts:
        raise ValueError("Der Baukasten ist leer")
    if body.get("preview"):
        os.makedirs(CACHE_DIR, exist_ok=True)
        out = os.path.join(CACHE_DIR, "vorhören.wav")
    else:
        base = re.sub(r"[^\w\-. ()]+", "_", str(body.get("name") or "").strip()).strip(". ")
        if not base:
            raise ValueError("Bitte einen Namen für den Jingle eingeben")
        out = os.path.join(JINGLE_DIR, base + ".wav")
        n = 2
        while os.path.exists(out):
            out = os.path.join(JINGLE_DIR, f"{base} ({n}).wav")
            n += 1
    if not os.path.exists(VENV_PY):
        raise ValueError("Sprachsynthese nicht installiert (.venv fehlt)")
    r = subprocess.run([VENV_PY, os.path.join(ROOT, "tools", "compose.py")],
                       input=json.dumps({"out": out, "parts": parts}), capture_output=True, text=True, timeout=300)
    try:
        res = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        res = {"ok": False, "error": (r.stderr or "unbekannter Fehler").strip()[-300:]}
    if not res.get("ok"):
        raise ValueError("Erzeugen fehlgeschlagen: " + res.get("error", ""))
    name = os.path.basename(out)
    if body.get("preview"):
        engine.player.play(out)
    else:
        log(f"Jingle erzeugt: {name} ({res['seconds']} s)")
        slot = body.get("slot")
        if slot:
            engine.command("slot_assign", {"slot": slot, "jingle": name})
    return {"ok": True, "name": name, "seconds": res["seconds"]}


# =============================== Web =======================================
class Handler(BaseHTTPRequestHandler):
    engine = None

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send(200, UI_HTML, "text/html; charset=utf-8")
        elif self.path == "/api/voices":
            self._send(200, json.dumps(list_voices()))
        elif self.path == "/api/state":
            LIFE["poll"] = time.time()
            try:
                self._send(200, json.dumps(self.engine.snapshot()))
            except Exception as e:
                log(f"⚠ Statusfehler: {e}")
                self._send(500, json.dumps({"error": str(e)}))
        else:
            self._send(404, "{}")

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        n = int(self.headers.get("Content-Length", 0))
        try:
            if u.path == "/api/cmd":
                body = json.loads(self.rfile.read(n) or "{}")
                self.engine.command(body.get("cmd"), body.get("arg"))
            elif u.path == "/api/preview":
                body = json.loads(self.rfile.read(n) or "{}")
                return self._send(200, json.dumps(self.engine.preview(body)))
            elif u.path == "/api/compose":
                body = json.loads(self.rfile.read(n) or "{}")
                return self._send(200, json.dumps(compose(self.engine, body)))
            elif u.path == "/api/jslog":         # JavaScript-Fehler der Oberfläche protokollieren
                log("⚠ Oberfläche: " + self.rfile.read(min(n, 2000)).decode(errors="replace"))
            elif u.path == "/api/bye":          # Browser-Tab wurde geschlossen
                self.rfile.read(n)
                LIFE["bye"] = time.time()
            elif u.path == "/api/quit":         # Knopf „Timer beenden"
                self.rfile.read(n)
                LIFE["quit"] = True
            elif u.path == "/api/upload":
                self.upload(urllib.parse.parse_qs(u.query), n)
            else:
                return self._send(404, "{}")
            self._send(200, '{"ok":true}')
        except Exception as e:
            log(f"⚠ {e}")
            self._send(400, json.dumps({"ok": False, "error": str(e)}))

    def upload(self, q, n):
        if n > MAX_UPLOAD:
            raise ValueError("Datei zu groß (max. 60 MB)")
        name = safe_name(q.get("name", [""])[0])
        data = self.rfile.read(n)
        slot = q.get("slot", [""])[0]
        if slot:
            self.engine.slot(slot)
            clear_slot(slot)
            dest = os.path.join(SLOT_DIR, slot + os.path.splitext(name)[1].lower())
        else:
            dest = os.path.join(JINGLE_DIR, name)
        with open(dest + ".part", "wb") as f:
            f.write(data)
        os.replace(dest + ".part", dest)
        if slot:
            set_slot_source(slot, name)
        log(f"Hochgeladen: {name} → {'Slot ' + slot if slot else 'Soundboard'}")


# =============================== Start =====================================
def load_settings():
    s = json.loads(json.dumps(DEFAULTS))
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            old = json.load(f)
    except (OSError, ValueError):
        return s
    if "slots" not in old:  # Version ≤ 5: feste Ansagen mit warn*_min → frei definierbare Ansagen
        for x in s["slots"]:
            key = {"vorwarnung_1": "warn1_min", "vorwarnung_2": "warn2_min",
                   "pause_vorwarnung": "pause_warn_min"}.get(x["id"])
            if key and key in old:
                x["min"] = float(old[key])
                x["name"] = (f"Noch {fmt_min(x['min'])} Min" if x["phase"] == "Spiel"
                             else f"Pause endet in {fmt_min(x['min'])} Min")
    s.update({k: v for k, v in old.items() if k in DEFAULTS})
    if int(old.get("schema", 0)) < 7 and not any(x["phase"] == "Ende" for x in s["slots"]):
        s["slots"].append(dict(DEFAULT_SLOTS[-1]))  # neue Phase „Ende“ einmalig ergänzen
    s["jingle_volume"] = max(MIN_JINGLE_VOLUME, min(MAX_JINGLE_VOLUME, int(round(float(s.get("jingle_volume") or 0)))))
    s["schema"] = SCHEMA
    return s


def save_settings(s):
    with open(SETTINGS, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=2, ensure_ascii=False)


def main():
    global STATE
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--speed", type=float, default=1.0, help="Zeitraffer für Tests, z.B. 30")
    ap.add_argument("--sim-start", help="simulierte Startuhrzeit HH:MM (nur zum Testen)")
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--fresh", action="store_true", help="gespeicherten Zustand ignorieren")
    ap.add_argument("--mute", action="store_true", help="keine Audioausgabe (nur protokollieren)")
    a = ap.parse_args()

    os.makedirs(JINGLE_DIR, exist_ok=True)
    first_run = not os.path.isdir(SLOT_DIR)
    os.makedirs(SLOT_DIR, exist_ok=True)
    migrate_slots()
    if first_run:
        install_default_slot_files()
    backfill_slot_sources()
    test = a.speed != 1 or bool(a.sim_start)
    if test:
        STATE = os.path.join(ROOT, ".state-test.json")
    if (a.fresh or test) and os.path.exists(STATE):
        os.remove(STATE)

    global UI_HTML
    with open(os.path.join(ROOT, "ui.html"), "rb") as f:   # einmal laden: Oberfläche passt immer zum Programm
        UI_HTML = f.read()
    settings = load_settings()
    if not os.path.exists(SETTINGS):
        save_settings(settings)
    clock = Clock(a.speed, parse_hhmm(a.sim_start, time.time()) if a.sim_start else None)
    player = Player(settings, mute=a.mute)
    player.start()
    eng = Engine(settings, clock, player)
    if not eng.restore():
        eng.arm()

    def loop():
        while True:
            try:
                eng.tick()
            except Exception as e:
                log(f"⚠ Fehler im Timer: {e}")
            time.sleep(0.2)

    url = f"http://127.0.0.1:{a.port}"
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    except OSError:
        print(f"Port {a.port} ist belegt – läuft der Timer schon? Öffne {url}")
        if not a.no_browser:
            webbrowser.open(url)
        sys.exit(1)
    threading.Thread(target=loop, daemon=True).start()
    Handler.engine = eng
    log(f"Turnier-Timer läuft: {url}" + (f"  (Zeitraffer x{a.speed:g})" if test else ""))
    if not a.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    def watchdog():
        while True:
            time.sleep(0.5)
            bye = LIFE["bye"]
            if LIFE["quit"] or (bye and time.time() - bye > BYE_GRACE and LIFE["poll"] < bye):
                log("Weboberfläche geschlossen – Timer wird beendet")
                srv.shutdown()
                return

    threading.Thread(target=watchdog, daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        player.shutdown()
        print("Beendet.")


if __name__ == "__main__":
    main()
