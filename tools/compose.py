#!/usr/bin/env python3
"""Jingle-Baukasten: setzt Sounds, gesprochene Texte und Stille zu einer WAV zusammen.

Wird vom Turnier-Timer aufgerufen (JSON auf stdin):
  {"out": "/pfad/ziel.wav",
   "parts": [{"type": "sound",   "file": "/pfad/gong.wav"},
             {"type": "text",    "text": "Hallo", "voice": "de_DE-thorsten-high",
                                 "speaker": null, "speed": 1.0},
             {"type": "silence", "sec": 0.5}]}
"""
import json
import os
import sys

import numpy as np
import soundfile as sf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_jingles import SR, loud, normalize, write_wav  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOICE_DIR = os.path.join(ROOT, "voices")
_voices = {}


def resample(x, sr):
    if sr == SR or len(x) < 2:
        return x
    n = int(len(x) * SR / sr)
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x)


def sound(path):
    data, sr = sf.read(path, dtype="float32", always_2d=True)
    x = resample(data.mean(axis=1).astype(np.float64), sr)
    return normalize(x, 0.98) if np.max(np.abs(x)) > 0 else x


def speak(text, voice, speaker=None, speed=1.0):
    from piper_tts import PiperVoice, SynthesisConfig
    if voice not in _voices:
        path = os.path.join(VOICE_DIR, os.path.basename(voice) + ".onnx")
        if not os.path.isfile(path):
            raise ValueError(f"Stimme nicht gefunden: {voice}")
        _voices[voice] = PiperVoice.load(path)
    v = _voices[voice]
    sid = None
    if speaker not in (None, ""):
        sid = v.config.speaker_id_map.get(speaker)
    # length_scale > 1 = langsamer; speed ist „Tempo" (1 = normal)
    cfg = SynthesisConfig(speaker_id=sid, length_scale=1.0 / max(0.3, float(speed or 1.0)))
    chunks = list(v.synthesize(text, syn_config=cfg))
    if not chunks:
        return np.zeros(1)
    audio = np.concatenate([c.audio_float_array for c in chunks]).astype(np.float64)
    return loud(resample(audio, chunks[0].sample_rate))


def main():
    spec = json.load(sys.stdin)
    parts = []
    for p in spec["parts"]:
        t = p.get("type")
        if t == "sound":
            parts.append(sound(p["file"]))
        elif t == "text":
            if p.get("text", "").strip():
                parts.append(speak(p["text"], p["voice"], p.get("speaker"), p.get("speed", 1.0)))
        elif t == "silence":
            parts.append(np.zeros(int(float(p.get("sec", 0.5)) * SR)))
        else:
            raise ValueError(f"Unbekannter Baustein: {t}")
    if not parts:
        raise ValueError("Keine Bausteine")
    out = np.concatenate([np.zeros(int(0.15 * SR))] + parts + [np.zeros(int(0.3 * SR))])
    write_wav(spec["out"], normalize(out, 0.98))
    print(json.dumps({"ok": True, "seconds": round(len(out) / SR, 1)}))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)}))
        sys.exit(1)
