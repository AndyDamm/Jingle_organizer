#!/usr/bin/env python3
"""Erzeugt die Turnier-Jingles (Synth-Sounds + deutsche Ansagen) als WAV.

Aufruf:  .venv/bin/python tools/make_jingles.py
Texte/Sounds anpassen: einfach die Liste JINGLES unten ändern und neu ausführen.
Benötigt: numpy + piper-tts (in .venv installiert), Stimme in voices/.
"""
import os
import sys
import wave

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "jingles")
VOICE = os.path.join(ROOT, "voices", "de_DE-thorsten-high.onnx")
SR = 44100

# --------------------------------------------------------------------------
# Was erzeugt wird. sound: horn | horn2 | gong | fanfare | ding | beeps | none
# --------------------------------------------------------------------------
JINGLES = [
    # Dateiname,              Sound,     Ansage (None = nur Sound)
    ("spiel_start.wav",       "fanfare", "Die Spiele beginnen. Viel Spaß und Spirit of the Game!"),
    ("noch_10_min.wav",       "gong",    "Noch zehn Minuten Spielzeit."),
    ("noch_5_min.wav",        "gong",    "Noch fünf Minuten Spielzeit."),
    ("noch_4_min.wav",        "gong",    "Noch vier Minuten Spielzeit."),
    ("noch_3_min.wav",        "gong",    "Noch drei Minuten Spielzeit."),
    ("noch_2_min.wav",        "gong",    "Noch zwei Minuten Spielzeit."),
    ("noch_1_min.wav",        "gong",    "Noch eine Minute."),
    ("spielende.wav",         "horn2",   "Spielende! Die Zeit ist um."),
    ("cap.wav",               "horn2",   "Cap! Der laufende Punkt wird noch zu Ende gespielt."),
    ("pause_start.wav",       "ding",    "Pause! Bitte Ergebnisse melden und Spirit-Bögen ausfüllen."),
    ("pause_ende_1min.wav",   "gong",    "Die Pause endet in einer Minute. Bitte auf die Felder!"),
    ("pause_ende_2min.wav",   "gong",    "Die Pause endet in zwei Minuten."),
    ("mittagspause.wav",      "ding",    "Mittagspause! Guten Appetit."),
    ("mittag_ende_5min.wav",  "gong",    "Die Mittagspause endet in fünf Minuten. Bitte langsam aufwärmen!"),
    ("turnier_ende.wav",      "fanfare", "Das war das letzte Spiel. Vielen Dank an alle Teams!"),
    # reine Sounds, ohne Sprache
    ("horn.wav",              "horn",    None),
    ("horn_doppelt.wav",      "horn2",   None),
    ("gong.wav",              "gong",    None),
    ("fanfare.wav",           "fanfare", None),
    ("countdown_10s.wav",     "beeps",   None),
]


# ------------------------------- Synthese ----------------------------------
def env_adsr(n, a=0.01, d=0.05, s=0.8, r=0.1):
    a, d, r = int(a * SR), int(d * SR), int(r * SR)
    sus = max(n - a - d - r, 0)
    e = np.concatenate([
        np.linspace(0, 1, a, endpoint=False),
        np.linspace(1, s, d, endpoint=False),
        np.full(sus, s),
        np.linspace(s, 0, r),
    ])
    return e[:n] if len(e) >= n else np.pad(e, (0, n - len(e)))


def brass(freq, dur, bright=12):
    """Blechbläser-artiger Ton: bandbegrenzter Sägezahn + leichtes Vibrato."""
    t = np.arange(int(dur * SR)) / SR
    vib = 1 + 0.004 * np.sin(2 * np.pi * 5.5 * t)
    phase = 2 * np.pi * freq * np.cumsum(vib) / SR
    sig = sum(np.sin(k * phase) / k for k in range(1, bright + 1))
    return sig * env_adsr(len(t), a=0.03, d=0.08, s=0.75, r=0.12)


def horn(dur=1.1):
    """Druckluft-Horn: verstimmter Akkord, sehr obertonreich."""
    sig = sum(brass(f, dur, bright=25) for f in (311.1, 392.0, 466.2, 313.0))
    return np.tanh(sig * 0.6)


def bell(freq, dur=2.2):
    """Glocke/Gong-Ton: Sinus-Partials mit exponentiellem Abklingen."""
    t = np.arange(int(dur * SR)) / SR
    parts = [(1, 1.0, 1.6), (2.0, 0.5, 2.5), (3.0, 0.25, 3.5), (4.2, 0.12, 5.0)]
    sig = sum(a * np.sin(2 * np.pi * freq * m * t) * np.exp(-k * t) for m, a, k in parts)
    return sig * np.minimum(1, t / 0.005)


def gong():
    """Dreiklang-Gong wie am Bahnhof (G - E - C)."""
    out = np.zeros(int(3.2 * SR))
    for i, f in enumerate((783.99, 659.25, 523.25)):
        b = bell(f)
        s = int(i * 0.45 * SR)
        out[s:s + len(b)] += b[: len(out) - s]
    return out


def ding():
    out = np.zeros(int(2.6 * SR))
    for i, f in enumerate((659.25, 987.77)):
        b = bell(f)
        s = int(i * 0.3 * SR)
        out[s:s + len(b)] += b[: len(out) - s]
    return out


def fanfare():
    notes = [(523.25, 0.16), (523.25, 0.16), (523.25, 0.16), (659.25, 0.5),
             (783.99, 0.18), (659.25, 0.18), (1046.5, 0.9)]
    parts = []
    for f, d in notes:
        tone = brass(f, d, bright=10) + 0.5 * brass(f / 2, d, bright=8)
        parts += [tone, np.zeros(int(0.02 * SR))]
    return np.tanh(np.concatenate(parts) * 0.7)


def beeps():
    """10-Sekunden-Countdown: 9 kurze Pieps, am Ende ein langer."""
    out = []
    for i in range(10):
        long = i == 9
        d = 0.9 if long else 0.15
        t = np.arange(int(d * SR)) / SR
        f = 1320 if long else 880
        b = np.sin(2 * np.pi * f * t) * env_adsr(len(t), 0.005, 0.02, 0.9, 0.03)
        out.append(b)
        if not long:
            out.append(np.zeros(int(0.85 * SR)))
    return np.concatenate(out)


SOUNDS = {
    "horn": lambda: horn(1.4),
    "horn2": lambda: np.concatenate([horn(0.7), np.zeros(int(0.25 * SR)), horn(1.3)]),
    "gong": gong,
    "ding": ding,
    "fanfare": fanfare,
    "beeps": beeps,
    "none": lambda: np.zeros(1),
}


# ------------------------------- Sprache -----------------------------------
_voice = None


def speak(text):
    global _voice
    from piper_tts import PiperVoice, SynthesisConfig
    if _voice is None:
        _voice = PiperVoice.load(VOICE)
    cfg = SynthesisConfig(length_scale=1.05)  # minimal langsamer = verständlicher über PA
    chunks = list(_voice.synthesize(text, syn_config=cfg))
    sr = chunks[0].sample_rate
    audio = np.concatenate([c.audio_float_array for c in chunks])
    # auf 44.1 kHz bringen
    n_out = int(len(audio) * SR / sr)
    return np.interp(np.linspace(0, len(audio) - 1, n_out), np.arange(len(audio)), audio)


def normalize(x, peak=0.89):
    m = np.max(np.abs(x)) or 1
    return x / m * peak


def loud(x, target_rms=0.30, drive=1.6):
    """Laut machen wie Pop-Musik: auf Ziel-Lautheit bringen + weicher Limiter.
    (Spotify ist stark komprimiert – ein nur spitzen-normalisierter Jingle wirkt daneben leise.)"""
    active = x[np.abs(x) > 0.02 * (np.max(np.abs(x)) or 1)]
    rms = np.sqrt(np.mean(active ** 2)) if len(active) else 1
    y = np.tanh(x / rms * target_rms * drive) / np.tanh(drive)
    return normalize(y, 0.98)


def write_wav(path, x):
    data = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())


def main():
    os.makedirs(OUT, exist_ok=True)
    only = set(sys.argv[1:])
    for name, sound, text in JINGLES:
        if only and name not in only:
            continue
        parts = [np.zeros(int(0.15 * SR)), loud(SOUNDS[sound]()) * 0.9]
        if text:
            parts += [np.zeros(int(0.25 * SR)), loud(speak(text))]
        parts.append(np.zeros(int(0.3 * SR)))
        write_wav(os.path.join(OUT, name), np.concatenate(parts))
        print(f"  ✓ {name:24s} {text or '(' + sound + ')'}")


if __name__ == "__main__":
    main()
