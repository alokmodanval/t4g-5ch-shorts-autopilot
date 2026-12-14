# -*- coding: utf-8 -*-
"""Unified 5-Channel Studio Engine CLI + anti-repetition state tracker."""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from audio_master import finalize_exports, master_audio_2pass, render_caption_pills
from ml_runner import run_topic_experiment
from qa_gate import run_qa_gate
from render_bridge import render_remotion_visuals
from soundscape_builder import build_sfx_timeline, synthesize_music_bed
from studio_config import CHANNELS, RUNS_ROOT
from subtitle_aligner import align_storyboard_subtitles
from visual_director import plan_visual_storyboard
from voice_synthesizer import synthesize_storyboard_voiceover


def run_studio_pipeline(
    ch_key: str,
    topic: str,
    context: str,
    aspect: str = "9x16",
    seed_beats: list[dict[str, Any]] | None = None,
    playwright_capture_path: str | None = None,
    out_dir: Path | None = None,
    dry_run: bool = True,
    allow_llm_planner: bool = True,
    recent_palettes: list[str] | None = None,
    recent_openers: list[str] | None = None,
) -> dict[str, Any]:
    if ch_key not in CHANNELS:
        raise ValueError(f"Unknown channel key: {ch_key}")
    if aspect not in {"9x16", "16x9"}:
        raise ValueError(f"Invalid aspect: {aspect}")

    run_stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    if out_dir is None:
        out_dir = RUNS_ROOT / f"{run_stamp}_{ch_key}_{aspect}"
    out_dir.mkdir(parents=True, exist_ok=True)
    seed_int = int(hashlib.sha256(f"{ch_key}:{topic}:{run_stamp}".encode()).hexdigest()[:8], 16)

    measured_data = run_topic_experiment(topic, ch_key, out_dir)
    storyboard = plan_visual_storyboard(
        ch_key=ch_key, topic=topic, context=context, aspect=aspect,
        measured_data=measured_data, seed_beats=seed_beats,
        recent_palettes=recent_palettes, recent_openers=recent_openers,
        playwright_capture_path=playwright_capture_path, seed_idx=seed_int,
        allow_llm=allow_llm_planner,
    )
    (out_dir / "storyboard.json").write_text(json.dumps(storyboard, indent=2, ensure_ascii=False), encoding="utf-8")

    manifest = synthesize_storyboard_voiceover(storyboard, out_dir)
    sub_res = align_storyboard_subtitles(storyboard, manifest, out_dir)
    pills_dir = render_caption_pills(Path(sub_res["cues_json"]), out_dir / "caption_pills", aspect=aspect, extra_keywords=CHANNELS[ch_key].get("highlight_terms", []))
    bgm_wav = synthesize_music_bed(ch_key, manifest["total_duration_s"], seed_int, out_dir / "bgm_bed.wav")
    sfx_wav, sfx_events = build_sfx_timeline(manifest, storyboard, seed_int, out_dir / "sfx_bus.wav")
    master_wav = master_audio_2pass(Path(manifest["voiceover_wav"]), bgm_wav, sfx_wav, out_dir / "master_audio_14lufs.wav")
    clean_remotion_mp4, thumb_jpg = render_remotion_visuals(storyboard, manifest, out_dir)
    exports = finalize_exports(clean_remotion_mp4, master_wav, sub_res["cues"], pills_dir, storyboard, manifest, sfx_events, out_dir)
    qa_report = run_qa_gate(Path(exports["final_mp4"]), aspect=aspect, manifest=manifest, qa_dir=out_dir / "qa", enforce_kv_24mb=(aspect == "9x16"))

    summary = {
        "dry_run": dry_run, "channel": ch_key, "aspect": aspect, "out_dir": str(out_dir),
        "palette_id": storyboard["palette"]["id"], "opener_primitive": storyboard["scenes"][0]["primitive"],
        "storyboard": str(out_dir / "storyboard.json"), "final_mp4": exports["final_mp4"],
        "clean_mp4": exports["clean_mp4"], "thumbnail": str(thumb_jpg) if thumb_jpg else None,
        "hindi_srt": sub_res["hindi_srt"], "hinglish_srt": sub_res["hinglish_srt"],
        "timeline_json": exports["timeline_json"], "qa_report": qa_report,
        "title": storyboard["title"], "description": storyboard["description"], "tags": storyboard["tags"],
    }
    (out_dir / "studio_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="T4G Unified 5-Channel Studio Engine")
    parser.add_argument("--channel", required=True, choices=sorted(CHANNELS.keys()))
    parser.add_argument("--format", default="9x16", choices=["9x16", "16x9"])
    parser.add_argument("--topic", required=True)
    parser.add_argument("--context", default="")
    parser.add_argument("--seed-json", default="")
    parser.add_argument("--recent-palettes-json", default="[]")
    parser.add_argument("--recent-openers-json", default="[]")
    parser.add_argument("--out-dir", default="")
    parser.add_argument("--dry-run", action="store_true", default=True)
    parser.add_argument("--no-llm-planner", action="store_true", default=False)
    args = parser.parse_args()

    seed_beats = json.loads(Path(args.seed_json).read_text(encoding="utf-8")) if args.seed_json and Path(args.seed_json).exists() else None
    res = run_studio_pipeline(
        ch_key=args.channel, topic=args.topic, context=args.context or args.topic,
        aspect=args.format, seed_beats=seed_beats,
        recent_palettes=json.loads(args.recent_palettes_json or "[]"),
        recent_openers=json.loads(args.recent_openers_json or "[]"),
        out_dir=Path(args.out_dir) if args.out_dir else None, dry_run=args.dry_run, allow_llm_planner=not args.no_llm_planner,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
