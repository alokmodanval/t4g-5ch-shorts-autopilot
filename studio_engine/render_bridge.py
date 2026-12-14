# -*- coding: utf-8 -*-
"""Python wrapper driving portable render_bridge.mjs + Thumbnail JPG export."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from PIL import Image

from studio_config import STUDIO_ROOT


def render_remotion_visuals(storyboard: dict[str, Any], manifest: dict[str, Any], out_dir: Path) -> tuple[Path, Path | None]:
    out_dir.mkdir(parents=True, exist_ok=True)
    aspect = storyboard["aspect"]
    clean_video = out_dir / "_clean_remotion.mp4"
    # Always render a crisp thumbnail (vertical/landscape share clean 1280x720 card if requested, plus 16x9)
    thumb_png = out_dir / "thumbnail_1280x720.png"
    thumb_jpg = out_dir / "thumbnail_1280x720.jpg"

    props = {
        "aspect": aspect,
        "palette": storyboard["palette"],
        "scenes": [
            {
                "id": s["id"],
                "primitive": s["primitive"],
                "headline": s["headline"],
                "accent_mode": s["accent_mode"],
                "broll_key": s["broll_key"],
                "illustrative": s["illustrative"],
                "visual_spec": s["visual_spec"],
            }
            for s in storyboard["scenes"]
        ],
        "timings": [{"id": m["id"], "startFrame": m["startFrame"], "durationFrames": m["durationFrames"]} for m in manifest["scenes"]],
        "thumbProps": {
            "channelName": storyboard["channel_name"],
            "headline": storyboard["thumb_headline"],
            "subline": storyboard["thumb_sub"],
            "palette": storyboard["palette"],
        },
    }
    props_path = out_dir / "remotion_props.json"
    props_path.write_text(json.dumps(props, indent=2, ensure_ascii=False), encoding="utf-8")

    subprocess.run(["node", str(STUDIO_ROOT / "render_bridge.mjs"), str(props_path), str(clean_video), str(thumb_png)], check=True)
    if thumb_png.exists():
        with Image.open(thumb_png) as im:
            im.convert("RGB").save(thumb_jpg, quality=92)
        return clean_video, thumb_jpg
    return clean_video, None
