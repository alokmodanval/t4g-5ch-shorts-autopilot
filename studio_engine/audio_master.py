# -*- coding: utf-8 -*-
"""Broadcast Audio Master (sidechaincompress + 2-pass EBU R128 -14 LUFS) + Pill Burn-In + Mux."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

from studio_config import REELS_TARGET_SAFE_BYTES, STUDIO_ROOT, get_ffmpeg


def master_audio_2pass(voice_wav: Path, bgm_wav: Path, sfx_wav: Path, out_wav: Path) -> Path:
    ffmpeg = get_ffmpeg()
    pre_mix = out_wav.with_name(out_wav.stem + "_premix.wav")
    fc = (
        "[1:a][0:a]sidechaincompress=threshold=0.015:ratio=4.5:attack=15:release=320[ducked_bgm];"
        "[0:a][ducked_bgm][2:a]amix=inputs=3:weights=1.0 0.40 0.80:normalize=0,alimiter=limit=0.92[mix]"
    )
    subprocess.run(
        [ffmpeg, "-y", "-v", "error", "-i", str(voice_wav), "-i", str(bgm_wav), "-i", str(sfx_wav), "-filter_complex", fc, "-map", "[mix]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(pre_mix)],
        check=True,
    )
    p1 = subprocess.run([ffmpeg, "-hide_banner", "-i", str(pre_mix), "-af", "loudnorm=I=-14.0:TP=-1.4:LRA=9.0:print_format=json", "-f", "null", "-"], capture_output=True, text=True, check=True)
    m = re.search(r"\{\s*\"input_i\".*?\}", p1.stderr, re.DOTALL)
    if not m:
        raise RuntimeError("loudnorm pass 1 JSON missing")
    stats = json.loads(m.group(0))
    ln = f"loudnorm=I=-14.0:TP=-1.4:LRA=9.0:linear=true:measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:offset={stats['target_offset']}"
    subprocess.run([ffmpeg, "-y", "-v", "error", "-i", str(pre_mix), "-af", ln, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav)], check=True)
    pre_mix.unlink(missing_ok=True)
    return out_wav


def render_caption_pills(cues_json: Path, pills_dir: Path, aspect: str, extra_keywords: list[str] | None = None) -> Path:
    pills_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(["node", str(STUDIO_ROOT / "caption_renderer.mjs"), str(cues_json), str(pills_dir), aspect, ",".join(extra_keywords or [])], check=True)
    return pills_dir


def _overlay_pills_in_batches(ffmpeg: str, clean_mp4: Path, pills_dir: Path, cues: list[dict[str, Any]], aspect: str, out_video_only: Path) -> Path:
    y_pos = 1480 if aspect == "9x16" else 876
    batch_size = 24
    current_in = clean_mp4
    tmp_files: list[Path] = []
    if not cues:
        subprocess.run([ffmpeg, "-y", "-v", "error", "-i", str(clean_mp4), "-c:v", "copy", "-an", str(out_video_only)], check=True)
        return out_video_only

    for start_idx in range(0, len(cues), batch_size):
        batch = cues[start_idx : start_idx + batch_size]
        is_last = (start_idx + batch_size) >= len(cues)
        target = out_video_only if is_last else out_video_only.with_name(f"{out_video_only.stem}_b{start_idx}.mp4")
        if not is_last:
            tmp_files.append(target)

        inputs, fc_parts = ["-i", str(current_in)], []
        last_lbl, valid_i = "[0:v]", 0
        for c in batch:
            png = pills_dir / f"cue_{int(c['index']):04d}.png"
            if not png.exists():
                continue
            valid_i += 1
            inputs.extend(["-i", str(png)])
            out_lbl = "[vout]" if valid_i == len(batch) else f"[v{valid_i}]"
            fc_parts.append(f"{last_lbl}[{valid_i}:v]overlay=0:{y_pos}:enable='between(t,{float(c['start']):.3f},{float(c['end']):.3f})'{out_lbl}")
            last_lbl = out_lbl
        if not fc_parts:
            continue
        if last_lbl != "[vout]":
            fc_parts[-1] = fc_parts[-1].rsplit("[", 1)[0] + "[vout]"
        subprocess.run(
            [ffmpeg, "-y", "-v", "error", *inputs, "-filter_complex", ";".join(fc_parts), "-map", "[vout]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "14" if not is_last else "18", "-profile:v", "high", "-pix_fmt", "yuv420p", "-an", str(target)],
            check=True,
        )
        current_in = target
    for tf in tmp_files:
        tf.unlink(missing_ok=True)
    return out_video_only


def finalize_exports(clean_video_mp4: Path, master_wav: Path, cues: list[dict[str, Any]], pills_dir: Path, storyboard: dict[str, Any], manifest: dict[str, Any], sfx_events: list[dict[str, Any]], out_dir: Path) -> dict[str, Any]:
    ffmpeg = get_ffmpeg()
    aspect, slug = storyboard["aspect"], f"{storyboard['ch_key']}_{storyboard['aspect']}"
    final_mp4 = out_dir / f"01_{slug}_Final.mp4"
    clean_mux_mp4 = out_dir / f"02_{slug}_Clean.mp4" if aspect == "16x9" else None
    burned_tmp = out_dir / "_tmp_burned_video.mp4"
    _overlay_pills_in_batches(ffmpeg, clean_video_mp4, pills_dir, cues, aspect, burned_tmp)

    def _mux(video_in: Path, out_mp4: Path, crf: int = 19, ab: str = "256k") -> None:
        subprocess.run(
            [ffmpeg, "-y", "-v", "error", "-i", str(video_in), "-i", str(master_wav), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "libx264", "-preset", "fast", "-profile:v", "high", "-crf", str(crf), "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", ab, "-movflags", "+faststart", "-shortest", str(out_mp4)],
            check=True,
        )

    if aspect == "9x16":
        _mux(burned_tmp, final_mp4, crf=20, ab="192k")
        if final_mp4.stat().st_size > REELS_TARGET_SAFE_BYTES:
            _mux(burned_tmp, final_mp4, crf=24, ab="160k")
        if final_mp4.stat().st_size > REELS_TARGET_SAFE_BYTES:
            _mux(burned_tmp, final_mp4, crf=27, ab="128k")
    else:
        _mux(burned_tmp, final_mp4, crf=18, ab="256k")
        if clean_mux_mp4:
            _mux(clean_video_mp4, clean_mux_mp4, crf=18, ab="256k")

    burned_tmp.unlink(missing_ok=True)
    timeline = {
        "brand": storyboard["channel_name"], "channel_key": storyboard["ch_key"], "aspect": aspect, "fps": 30,
        "resolution": "1080x1920" if aspect == "9x16" else "1920x1080", "palette_id": storyboard["palette"]["id"],
        "duration_s": manifest["total_duration_s"], "voiceover_engines": manifest["engines_used"],
        "tracks": {"V1_Remotion": manifest["scenes"], "V2_Caption_Pills": cues, "A1_Voiceover": manifest["voiceover_wav"], "A3_SFX": sfx_events},
    }
    timeline_json = out_dir / "10_Editable_Timeline.json"
    timeline_json.write_text(json.dumps(timeline, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"final_mp4": str(final_mp4), "clean_mp4": str(clean_mux_mp4) if clean_mux_mp4 else None, "timeline_json": str(timeline_json), "size_bytes": final_mp4.stat().st_size}
