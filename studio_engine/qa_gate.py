# -*- coding: utf-8 -*-
"""Mandatory 4-Point Automated Broadcast QA Gate (Blocks upload if any check fails)."""
from __future__ import annotations

import json
import os
import re
import sys
import subprocess
from pathlib import Path
from typing import Any

from studio_config import REELS_KV_MAX_BYTES, TIMELINE_VIEW_PY, get_ffmpeg, get_ffprobe


def run_qa_gate(mp4_path: Path, aspect: str, manifest: dict[str, Any], qa_dir: Path, enforce_kv_24mb: bool = True) -> dict[str, Any]:
    qa_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg, ffprobe = get_ffmpeg(), get_ffprobe()
    if not mp4_path.exists():
        raise FileNotFoundError(f"QA Gate: missing {mp4_path}")
    size_bytes = mp4_path.stat().st_size

    info = json.loads(subprocess.check_output(
        [ffprobe, "-v", "error", "-show_entries", "format=duration,size:stream=codec_type,codec_name,profile,width,height,r_frame_rate,sample_rate,channels", "-of", "json", str(mp4_path)],
        text=True,
    ))
    v_stream = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), None)
    if not v_stream or not a_stream:
        raise RuntimeError("QA FAIL [ffprobe]: missing video/audio stream")

    exp_w, exp_h = (1080, 1920) if aspect == "9x16" else (1920, 1080)
    w, h = int(v_stream.get("width", 0)), int(v_stream.get("height", 0))
    if (w, h) != (exp_w, exp_h):
        raise RuntimeError(f"QA FAIL [ffprobe]: expected {exp_w}x{exp_h}, got {w}x{h}")

    num, den = (str(v_stream.get("r_frame_rate", "0/1")).split("/") + ["1"])[:2]
    fps_val = float(num) / float(den)
    if abs(fps_val - 30.0) > 0.05:
        raise RuntimeError(f"QA FAIL [ffprobe]: expected 30 FPS, got {fps_val:.2f}")
    if v_stream.get("codec_name") != "h264" or "High" not in str(v_stream.get("profile", "")):
        raise RuntimeError(f"QA FAIL [ffprobe]: expected H.264 High, got {v_stream.get('codec_name')}/{v_stream.get('profile')}")
    if a_stream.get("codec_name") != "aac" or int(a_stream.get("sample_rate", 0)) != 48000 or int(a_stream.get("channels", 0)) != 2:
        raise RuntimeError("QA FAIL [ffprobe]: expected AAC 48000Hz stereo")
    if aspect == "9x16" and enforce_kv_24mb and size_bytes > REELS_KV_MAX_BYTES:
        raise RuntimeError(f"QA FAIL [size]: MP4 exceeds 24 MB KV cap")

    ebur = subprocess.run([ffmpeg, "-hide_banner", "-i", str(mp4_path), "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True, check=True)
    m_i = re.findall(r"\bI:\s*(-?[\d.]+)\s*LUFS", ebur.stderr)
    m_tp = re.findall(r"\bPeak:\s*(-?[\d.]+)\s*dBFS", ebur.stderr)
    if not m_i or not m_tp:
        raise RuntimeError("QA FAIL [ebur128]: parse failed")
    integrated_lufs, true_peak_dbtp = float(m_i[-1]), float(m_tp[-1])
    if not (-14.5 <= integrated_lufs <= -13.5):
        raise RuntimeError(f"QA FAIL [ebur128]: {integrated_lufs} LUFS outside [-14.5, -13.5]")
    if true_peak_dbtp > -1.0:
        raise RuntimeError(f"QA FAIL [ebur128]: Peak {true_peak_dbtp} dBTP > -1.0")

    bd = subprocess.run([ffmpeg, "-hide_banner", "-i", str(mp4_path), "-vf", "blackdetect=d=0.3:pix_th=0.10", "-an", "-f", "null", "-"], capture_output=True, text=True, check=True)
    if re.findall(r"black_start:([\d.]+)", bd.stderr):
        raise RuntimeError("QA FAIL [blackdetect]: black segment detected")

    total_dur = float(info["format"]["duration"])
    contact_sheet = qa_dir / f"timeline_{mp4_path.stem}.png"
    if TIMELINE_VIEW_PY.exists():
        env = dict(os.environ)
        env["PATH"] = str(Path(ffmpeg).parent) + os.pathsep + env.get("PATH", "")
        subprocess.run([sys.executable, str(TIMELINE_VIEW_PY), str(mp4_path), "0.0", f"{max(1.0, total_dur - 0.1):.2f}", "-o", str(contact_sheet), "--n-frames", "10"], check=True, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    scene_frames: list[str] = []
    for idx, sc in enumerate(manifest.get("scenes", []), 1):
        ts = min(total_dur - 0.25, float(sc["scene_start_s"]) + min(1.4, float(sc["scene_duration_s"]) * 0.45))
        f_png = qa_dir / f"scene_{idx:02d}_{sc['primitive']}.png"
        subprocess.run([ffmpeg, "-y", "-ss", f"{max(0.1, ts):.2f}", "-i", str(mp4_path), "-frames:v", "1", str(f_png)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        scene_frames.append(str(f_png))

    report = {
        "passed": True, "mp4": str(mp4_path), "aspect": aspect, "resolution": f"{w}x{h}", "fps": round(fps_val, 3),
        "video_codec": f"{v_stream.get('codec_name')} ({v_stream.get('profile')})",
        "audio_codec": f"{a_stream.get('codec_name')} {a_stream.get('sample_rate')}Hz {a_stream.get('channels')}ch",
        "size_mb": round(size_bytes / (1024 * 1024), 2), "duration_s": round(total_dur, 3),
        "integrated_lufs": integrated_lufs, "true_peak_dbtp": true_peak_dbtp, "black_segments": 0,
        "timeline_sheet": str(contact_sheet) if contact_sheet.exists() else "", "scene_frames": scene_frames,
    }
    (qa_dir / "qa_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"[QA PASS] {mp4_path.name} | {w}x{h} @ {fps_val:.0f}fps | {integrated_lufs:.2f} LUFS / {true_peak_dbtp:.2f} dBTP | black=0 | {report['size_mb']} MB", flush=True)
    return report
