# -*- coding: utf-8 -*-
"""Seed-varied 48kHz stereo synth bed + curated c01..c06 SFX timeline mixer."""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf
from scipy import signal

from studio_config import CHANNELS, get_ffmpeg, list_curated_sfx

SR = 48000

PROFILE_PROGRESSIONS = {
    "tech_pulse": [
        [(130.81, 196.0, 233.08, 293.66), (116.54, 174.61, 207.65, 261.63), (103.83, 155.56, 196.0, 233.08), (98.0, 146.83, 174.61, 220.0)],
        [(146.83, 220.0, 261.63, 329.63), (116.54, 174.61, 220.0, 261.63), (130.81, 196.0, 233.08, 293.66), (110.0, 164.81, 196.0, 261.63)],
    ],
    "synth_documentary": [
        [(146.83, 220.0, 261.63, 329.63), (116.54, 174.61, 220.0, 293.66), (98.0, 146.83, 174.61, 261.63), (110.0, 164.81, 220.0, 293.66)],
        [(164.81, 246.94, 293.66, 369.99), (130.81, 196.0, 246.94, 293.66), (146.83, 220.0, 277.18, 329.63), (123.47, 185.0, 220.0, 293.66)],
    ],
    "edu_ambient": [
        [(130.81, 196.0, 246.94, 329.63), (110.0, 164.81, 220.0, 293.66), (116.54, 174.61, 220.0, 261.63), (98.0, 146.83, 196.0, 293.66)],
    ],
    "warm_wonder": [
        [(174.61, 220.0, 261.63, 349.23), (130.81, 164.81, 196.0, 261.63), (146.83, 174.61, 220.0, 293.66), (116.54, 146.81, 174.61, 261.63)],
    ],
    "vedic_tanpura": [
        [(130.81, 196.0, 261.63, 392.0), (130.81, 196.0, 261.63, 329.63)],
    ],
}


def synthesize_music_bed(ch_key: str, total_dur_s: float, seed: int, out_wav: Path) -> Path:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    profile = CHANNELS[ch_key].get("bgm_profile", "synth_documentary")
    progs = PROFILE_PROGRESSIONS.get(profile, PROFILE_PROGRESSIONS["synth_documentary"])
    chords = progs[seed % len(progs)]

    n_samples = int(round(total_dur_s * SR))
    t = np.arange(n_samples, dtype=np.float64) / SR
    bar_s = 3.2 if profile == "vedic_tanpura" else 2.4
    left = np.zeros(n_samples, dtype=np.float64)
    right = np.zeros(n_samples, dtype=np.float64)

    for bi in range(int(np.ceil(total_dur_s / bar_s))):
        i0, i1 = int(bi * bar_s * SR), int(min(total_dur_s, (bi + 1) * bar_s) * SR)
        if i1 <= i0:
            continue
        tb = t[i0:i1] - (bi * bar_s)
        chord = chords[bi % len(chords)]
        seg_l, seg_r = np.zeros(len(tb)), np.zeros(len(tb))
        for j, freq in enumerate(chord):
            det = 1.0032 if (j % 2 == 0) else 0.9968
            w = 0.24 if j == 0 else 0.14
            seg_l += w * np.sin(2 * np.pi * freq * tb)
            seg_r += w * np.sin(2 * np.pi * freq * det * tb)
            if profile != "vedic_tanpura":
                seg_l += 0.04 * np.sin(2 * np.pi * freq * 2.0 * tb)
                seg_r += 0.04 * np.sin(2 * np.pi * freq * 2.0 * det * tb)
        att, rel = min(int(0.28 * SR), len(tb) // 3), min(int(0.35 * SR), len(tb) // 3)
        env = np.ones(len(tb))
        if att > 0:
            env[:att] = np.linspace(0.25, 1.0, att)
        if rel > 0:
            env[-rel:] = np.linspace(1.0, 0.25, rel)
        left[i0:i1] += seg_l * env
        right[i0:i1] += seg_r * env

    if profile in {"tech_pulse", "synth_documentary", "edu_ambient"}:
        bpm = 112 + (seed % 3) * 4
        step_s = 60.0 / bpm / 2.0
        for si in range(int(total_dur_s / step_s)):
            idx = int(si * step_s * SR)
            if idx + int(0.06 * SR) < n_samples:
                pt = np.arange(int(0.06 * SR), dtype=np.float64) / SR
                freq = chords[(si // 8) % len(chords)][0] * (1.0 if si % 2 == 0 else 0.5)
                ping = np.sin(2 * np.pi * freq * pt) * np.exp(-pt * 38.0) * (0.055 if si % 4 == 0 else 0.025)
                left[idx : idx + len(ping)] += ping * (1.0 if si % 2 == 0 else 0.65)
                right[idx : idx + len(ping)] += ping * (0.65 if si % 2 == 0 else 1.0)

    stereo = np.stack([left, right], axis=1)
    cutoff = 850.0 if profile == "vedic_tanpura" else 1150.0
    sos = signal.butter(4, cutoff / (SR / 2), btype="low", output="sos")
    stereo = signal.sosfilt(sos, stereo, axis=0)

    fi, fo = min(int(0.8 * SR), n_samples // 4), min(int(1.6 * SR), n_samples // 4)
    if fi > 0:
        stereo[:fi] *= np.linspace(0.0, 1.0, fi)[:, None]
    if fo > 0:
        stereo[-fo:] *= np.linspace(1.0, 0.0, fo)[:, None]
    stereo = (stereo / (float(np.max(np.abs(stereo))) + 1e-9)) * 0.28
    sf.write(str(out_wav), stereo.astype(np.float32), SR, subtype="PCM_16")
    return out_wav


def build_sfx_timeline(manifest: dict[str, Any], storyboard: dict[str, Any], seed: int, out_wav: Path) -> tuple[Path, list[dict[str, Any]]]:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    grouped = list_curated_sfx()
    total_dur = float(manifest["total_duration_s"])
    sb_map = {s["id"]: s for s in storyboard["scenes"]}
    events: list[dict[str, Any]] = []

    for idx, m in enumerate(manifest["scenes"]):
        sc = sb_map[m["id"]]
        start_s, dur_s = float(m["scene_start_s"]), float(m["scene_duration_s"])
        if idx == 0:
            pool = grouped.get("c06_subtle_impacts", [])
            if pool:
                events.append({"t": round(start_s + 0.12, 3), "wav": str(pool[seed % len(pool)]), "gain": 0.28, "cue": "opener_impact"})
        else:
            pool_t = grouped.get("c01_transitions", [])
            if pool_t:
                events.append({"t": round(max(0.05, start_s - 0.08), 3), "wav": str(pool_t[(seed + idx) % len(pool_t)]), "gain": 0.30, "cue": f"{m['id']}_cut"})
        pool_a = grouped.get(sc.get("sfx_category") or "c03_ui_pops", grouped.get("c03_ui_pops", []))
        if pool_a and dur_s >= 2.6:
            events.append({"t": round(start_s + min(1.35, dur_s * 0.38), 3), "wav": str(pool_a[(seed + idx * 3) % len(pool_a)]), "gain": 0.26, "cue": f"{m['id']}_{sc['primitive']}"})
        if idx == len(manifest["scenes"]) - 1:
            pool_p = grouped.get("c05_payoff_chimes", [])
            if pool_p:
                events.append({"t": round(start_s + max(0.5, dur_s * 0.55), 3), "wav": str(pool_p[seed % len(pool_p)]), "gain": 0.28, "cue": "final_payoff"})

    if not events:
        sf.write(str(out_wav), np.zeros((int(round(total_dur * SR)), 2), dtype=np.float32), SR, subtype="PCM_16")
        return out_wav, []

    inputs, fc_parts = [], []
    for i, ev in enumerate(events):
        inputs.extend(["-i", ev["wav"]])
        ms = int(round(ev["t"] * 1000))
        fc_parts.append(f"[{i}:a]aformat=sample_fmts=fltp:sample_rates={SR}:channel_layouts=stereo,volume={ev['gain']},adelay={ms}|{ms},apad=whole_dur={total_dur}[s{i}]")
    fc = ";".join(fc_parts) + f";{''.join(f'[s{i}]' for i in range(len(events)))}amix=inputs={len(events)}:normalize=0,atrim=0:{total_dur}[out]"
    subprocess.run([get_ffmpeg(), "-y", "-v", "error", *inputs, "-filter_complex", fc, "-map", "[out]", "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(out_wav)], check=True)
    return out_wav, events
