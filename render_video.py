# -*- coding: utf-8 -*-
"""Cross-platform 1080x1920 @ 24fps Playwright + HTML5 Canvas + FFmpeg Short renderer."""
import base64
import concurrent.futures
import html as htmllib
import json
import mimetypes
import os
import re
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

from config import ASS_FONT, CHANNELS, CUSTOM_DROPS_DIR, OUTPUT_DIR, get_chrome_exe, get_ffmpeg, get_gemini_api_key
from editorial import draw_scene, verify_render
from fetch_sources import fetch_openverse_image, fetch_stock_photo, fetch_wikimedia_image

FPS = 24

CHANNEL_ART_STYLE = {
    "ch1_t4g": "sleek futuristic tech newsroom editorial 3D art, dramatic cyan and crimson rim lighting, no text, no watermark",
    "ch2_tools4genz": "modern AI software engineering cyberpunk neon scene, emerald and cyan volumetric light, no text, no watermark",
    "ch3_edu": "vivid colorful science physics astronomy concept illustration, clean cinematic lighting, no text, no words",
    "ch4_sheru": "cute vibrant 3D Pixar-style kids adventure storybook scene, warm golden sunbeams, expressive animals, no text",
    "ch5_dharma": "sacred ancient Vedic golden temple and cosmic dawn painting, spiritual warm glow, lotus and diya light, no text",
}


def _uri(path: Path) -> str:
    media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    data = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{media_type};base64,{data}"


def _fmt_ass(sec: float) -> str:
    sec = max(0.0, sec)
    cs = int(round((sec - int(sec)) * 100))
    if cs >= 100:
        sec += 1
        cs = 0
    return f"{int(sec)//3600}:{(int(sec)//60)%60:02d}:{int(sec)%60:02d}.{cs:02d}"


def _write_ass(plan: dict, ass_path: Path, is_dharma: bool = False, landscape: bool = False) -> None:
    """Kinetic active-word ASS captions (Bold/Bounce/Sacred presets inspired by claude-shorts & Insta Reels)."""
    ch_key = plan.get("ch_key", "ch1_t4g")
    is_kids = (ch_key == "ch4_sheru") and not landscape
    prim = "&H00FEF9C3" if is_dharma else "&H00FFFFFF"
    bounce_cols = ("&H004DE1FF", "&H00E6E15C", "&H006BFF7C", "&H004DA9FF")  # Gold, Cyan, Mint, Orange in BGR
    hi_col = "&H0024BFFB" if is_dharma else "&H004DE1FF"
    px, py = (1920, 1080) if landscape else (1080, 1920)
    fsize = 44 if landscape else (68 if is_kids else 62)
    margin_v = 60 if landscape else 210
    chunk_sz = 5 if landscape else (2 if is_kids else 3)
    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {px}
PlayResY: {py}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{ASS_FONT},{fsize},{prim},{hi_col},&H00090D18,&H90090D18,-1,0,0,0,100,100,0,0,1,5.2,2.4,2,64,64,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [hdr]
    cur = 0.0
    items = plan["slides"] if landscape else plan["beats"]
    page_counter = 0
    for beat in items:
        dur = float(beat["duration"])
        raw = str(beat.get("spoken") or " ".join(beat.get("caption_lines") or [])).strip()
        words = [w for w in raw.replace("\n", " ").split() if w]
        if not words:
            cur += dur
            continue

        weights = [max(2, len(re.sub(r"[^A-Za-z0-9\u0900-\u097F]", "", w)) + 1) for w in words]
        tot_w = sum(weights)
        timed = []
        w_cur = cur
        for w, wt in zip(words, weights):
            dt = dur * (wt / tot_w)
            timed.append((w, w_cur, max(w_cur + 0.08, w_cur + dt)))
            w_cur += dt

        for idx in range(0, len(timed), chunk_sz):
            chunk = timed[idx : idx + chunk_sz]
            active_hex = bounce_cols[page_counter % len(bounce_cols)] if is_kids else hi_col
            page_counter += 1
            for active_i, (_, ev_start, ev_end) in enumerate(chunk):
                if active_i == len(chunk) - 1:
                    ev_end = chunk[-1][2]
                if is_kids:
                    pop = "{\\fscx92\\fscy92\\t(0,95,\\fscx112\\fscy112)\\t(95,180,\\fscx100\\fscy100)}" if active_i == 0 else ""
                else:
                    pop = "{\\fscx96\\fscy96\\t(0,80,\\fscx105\\fscy105)\\t(80,150,\\fscx100\\fscy100)}" if active_i == 0 else ""
                hi_scale = 117 if is_kids else 112
                rendered = []
                for wi, (wtok, _, _) in enumerate(chunk):
                    clean_w = wtok.replace("\\", "").replace("{", "").replace("}", "")
                    if wi == active_i:
                        rendered.append(f"{{\\c{active_hex}\\fscx{hi_scale}\\fscy{hi_scale}}}{clean_w}{{\\r}}")
                    else:
                        rendered.append(clean_w)
                lines.append(f"Dialogue: 0,{_fmt_ass(ev_start)},{_fmt_ass(ev_end)},Cap,,0,0,0,,{pop}{' '.join(rendered)}\n")
        cur += dur
    ass_path.write_text("".join(lines), encoding="utf-8")


def _gen_one_scene_image(
    ch_key: str,
    scene_prompt: str,
    topic_short: str,
    idx: int,
    out_path: Path,
    gemini_disabled: list[bool],
    used_urls: set[str],
    landscape: bool = False,
) -> tuple[Path | None, str | None]:
    if out_path.exists() and out_path.stat().st_size > 20_000:
        return out_path, None

    orient_txt = "Horizontal 16:9 widescreen" if landscape else "Vertical 9:16 portrait"
    pw, ph = (1280, 720) if landscape else (720, 1280)
    styled = f"{orient_txt}, {CHANNEL_ART_STYLE.get(ch_key, 'cinematic 3D digital art, no text')}: {scene_prompt}"

    # 1. Try Gemini Image Generation first when quota permits
    if not gemini_disabled[0]:
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=get_gemini_api_key(), http_options={"api_version": "v1beta", "timeout": 35000})
            for mdl in ("gemini-2.5-flash-image", "gemini-3.1-flash-image-preview", "gemini-3.1-flash-lite-image"):
                try:
                    resp = client.models.generate_content(
                        model=mdl,
                        contents=styled,
                        config=types.GenerateContentConfig(response_modalities=["IMAGE"]),
                    )
                    for part in resp.parts:
                        if getattr(part, "inline_data", None) and part.inline_data.data:
                            out_path.write_bytes(part.inline_data.data)
                            if out_path.stat().st_size > 20_000:
                                print(f"  [{ch_key}] Scene {idx+1} AI image via {mdl}")
                                return out_path, None
                except Exception as ge:
                    if "429" in str(ge) or "RESOURCE_EXHAUSTED" in str(ge):
                        gemini_disabled[0] = True
                        break
        except Exception:
            gemini_disabled[0] = True

    # 2. Pollinations Flux unique AI art (Scene 1 & Scene 3 across all channels for crisp topic fidelity)
    if idx in (0, 2):
        seed = abs(hash(f"{scene_prompt}:{idx}:{time.time_ns()}")) % 999999 + 1
        pollinations_url = (
            f"https://image.pollinations.ai/prompt/{urllib.parse.quote(styled)}"
            f"?width={pw}&height={ph}&nologo=true&seed={seed}"
        )
        for attempt in range(2):
            try:
                req = urllib.request.Request(pollinations_url, headers={"User-Agent": "T4G-Autopilot/1.0"})
                with urllib.request.urlopen(req, timeout=35) as resp:
                    data = resp.read()
                if len(data) > 20_000 and data[:3] in (b"\xff\xd8\xff", b"\x89PN"):
                    out_path.write_bytes(data)
                    print(f"  [{ch_key}] Scene {idx+1} unique AI image generated ({len(data)//1024}KB)")
                    return out_path, None
            except Exception as pe:
                print(f"  [{ch_key}] Scene {idx+1} AI gen retry {attempt+1}: {str(pe)[:70]}")
                time.sleep(1.5)

    # 3. Fetch distinct unused stock/CC photography across Pexels/Pixabay, Openverse & Wikimedia
    raw_words = [w for w in re.findall(r"[A-Za-z0-9]+", scene_prompt) if len(w) >= 3]
    topic_words = [w for w in re.findall(r"[A-Za-z0-9]+", topic_short) if len(w) >= 3]
    niche_hint = {
        "ch1_t4g": ["futuristic", "technology"],
        "ch2_tools4genz": ["software", "developer"],
        "ch3_edu": ["science", "physics"],
        "ch4_sheru": ["illustration", "storybook"],
        "ch5_dharma": ["india", "temple"],
    }.get(ch_key, [])

    q_primary = " ".join(raw_words[:3]) if len(raw_words) >= 2 else " ".join((raw_words + niche_hint)[:2])
    q_secondary = " ".join((topic_words[:2] + niche_hint[:1])) or ch_key
    q_broad = " ".join(niche_hint)
    stock_orient = "landscape" if landscape else "portrait"

    for q in dict.fromkeys([q_primary, q_secondary, q_broad]):
        saved, used_u = fetch_stock_photo(q, out_path, used_urls=used_urls, orientation=stock_orient)
        if saved:
            print(f"  [{ch_key}] Scene {idx+1} Pexels/Pixabay B-roll ({q})")
            return saved, used_u
        saved, used_u = fetch_openverse_image(q, out_path, used_urls=used_urls)
        if saved:
            print(f"  [{ch_key}] Scene {idx+1} Openverse unique photo ({q})")
            return saved, used_u
        saved, used_u = fetch_wikimedia_image(q, out_path, used_urls=used_urls)
        if saved:
            print(f"  [{ch_key}] Scene {idx+1} Wikimedia unique photo ({q})")
            return saved, used_u

    return None, None


def _pick_visuals(
    ch_key: str,
    ch_out: Path,
    count: int = 4,
    landscape: bool = False,
    *,
    allow_drops: bool = True,
    plan: dict | None = None,
    used_urls: set[str] | None = None,
    out_urls: list[str] | None = None,
) -> list[Path]:
    drops = sorted((CUSTOM_DROPS_DIR / ch_key).glob("*"))
    drops = [path for path in drops if path.suffix.lower() in {".jpg", ".png"}]
    scenes_dir = ch_out / "scenes"
    scenes_dir.mkdir(parents=True, exist_ok=True)

    # Production pipeline generates unique AI art + non-repeating stock photos per beat
    if plan and not plan.get("is_review"):
        if landscape:
            scene_prompts = [s.get("scene_prompt") or s.get("title", "") for s in plan.get("slides", [])]
        else:
            scene_prompts = plan.get("scene_prompts") or [
                f"{b.get('title_top','')} {b.get('title_accent','')}, {plan.get('topic_short','')}" for b in plan.get("beats", [])
            ]
        shared_used = set(used_urls or set())
        gemini_disabled = [False]
        panels: list[Path] = []
        vdir = CHANNELS[ch_key]["visual_dir"]
        asset_pool = sorted([p for p in vdir.glob("*.jpg") if "avatar" not in p.name.lower()] + list(vdir.glob("*.png"))) if vdir.exists() else []
        shift = abs(hash(f"{plan.get('topic_short', ch_key)}:{time.time_ns()}")) % len(asset_pool) if asset_pool else 0
        rotated_pool = (asset_pool[shift:] + asset_pool[:shift]) if asset_pool else []

        for i in range(count):
            if i < len(drops) and not landscape and allow_drops:
                panels.append(drops[i])
                continue
            target_path = scenes_dir / f"scene_{i+1}.jpg"
            pth, used_u = None, None
            try:
                sprompt = scene_prompts[i % max(1, len(scene_prompts))] if scene_prompts else plan.get("topic_short", ch_key)
                pth, used_u = _gen_one_scene_image(
                    ch_key,
                    sprompt,
                    plan.get("topic_short", ""),
                    i,
                    target_path,
                    gemini_disabled,
                    shared_used,
                    landscape=landscape,
                )
            except Exception as e:
                print(f"  [{ch_key}] Scene {i+1} visual warn: {e}")

            if pth and pth.exists():
                if used_u and out_urls is not None:
                    out_urls.append(used_u)
                panels.append(pth)
            elif rotated_pool:
                panels.append(rotated_pool[i % len(rotated_pool)])
            else:
                panel = scenes_dir / f"editorial_{i+1}.jpg"
                draw_scene(ch_key, i, panel, landscape=landscape)
                panels.append(panel)
        return panels

    # Offline / review mode: keep deterministic editorial panels
    panels = []
    for i in range(count):
        if i < len(drops) and not landscape and allow_drops:
            panels.append(drops[i])
        else:
            panel = scenes_dir / f"editorial_{i+1}.jpg"
            draw_scene(ch_key, i, panel, landscape=landscape)
            panels.append(panel)
    return panels


def _esc(val: str, maxlen: int = 80) -> str:
    return htmllib.escape(str(val or "")[:maxlen])


def _build_html(plan: dict, bg_paths: list[Path]) -> tuple[str, list[dict], float]:
    ch_key = plan["ch_key"]
    cfg = CHANNELS[ch_key]
    bounds = []
    cur = 0.0
    for b in plan["beats"]:
        d = float(b["duration"])
        bounds.append({"id": b["id"], "start": round(cur, 3), "end": round(cur + d, 3), "dur": d, "data": b})
        cur += d
    tot = round(cur, 3)

    sheru_av = cfg["visual_dir"] / "sheru_kids_avatar.jpg"
    pill_html = cfg["brand_pill"]
    if ch_key == "ch4_sheru" and sheru_av.exists():
        pill_html = f'<img src="{_uri(sheru_av)}" style="width:26px;height:26px;border-radius:50%;object-fit:cover;vertical-align:middle;margin-right:8px;"/>{cfg["brand_pill"]}'

    zooms = [
        [1.00, 1.11, -12, -10],
        [1.12, 1.01, 16, -8],
        [1.02, 1.13, -16, 10],
        [1.10, 1.02, 12, 12],
    ]
    js_beats = []
    verse = (plan.get("extra") or {}).get("verse")

    for i, bnd in enumerate(bounds):
        b = bnd["data"]
        card_cls = "card" if i % 2 == 0 else "card card-alt"
        top_html = (
            f'<div class="{card_cls}" style="border-color:{cfg["accent"]};">'
            f'<div class="kicker" style="color:{cfg["accent"]};">{_esc(b.get("kicker", ""), 38)}</div>'
            f'<div class="big-title">{_esc(b.get("title_top", ""), 32)}<br/>'
            f'<span style="color:{cfg["secondary"]};">{_esc(b.get("title_accent", ""), 34)}</span></div></div>'
        )
        mid_html = ""
        bot_html = ""
        fn_type = "none"
        fn_payload = {}

        if ch_key == "ch5_dharma" and verse:
            if i == 0:
                skt = _esc(verse["devanagari"], 140).replace("\n", "<br/>")
                iast = _esc(verse["iast"], 160).replace("\n", "<br/>")
                bot_html = f'<div class="sanskrit-box"><div class="skt">{skt}</div><div class="iast">{iast}</div></div>'
            elif i == 1:
                items = "".join(f'<div style="font-size:23px;line-height:1.45;">• {_esc(x, 110)}</div>' for x in verse["padapatha_focus"])
                mid_html = f'<div class="card" style="border-color:{cfg["accent"]};display:flex;flex-direction:column;gap:12px;">{items}</div>'
            elif i == 2:
                cards = "".join(
                    f'<div class="card" style="padding:16px 22px;border-color:rgba(251,191,36,0.48);">'
                    f'<div style="font-size:21px;font-weight:900;color:#FBBF24;">{_esc(x["tradition"], 46)}</div>'
                    f'<div style="font-size:20px;color:#F1F5F9;margin-top:4px;">{_esc(x["point"], 140)}</div></div>'
                    for x in verse["bhashyas"]
                )
                mid_html = f'<div style="display:flex;flex-direction:column;gap:12px;">{cards}</div>'
            else:
                bot_html = f'<div class="strip" style="text-align:center;border-color:{cfg["accent"]};"><div style="font-size:24px;font-weight:950;color:#FEF08A;">{_esc(b.get("strip", "SUBSCRIBE @T4G_Dharma"), 64)}</div></div>'
        else:
            # Dynamic per-beat infographic widgets (inspired by Tools4genz Insta Reels)
            if isinstance(b.get("chips"), list) and len(b["chips"]) >= 2:
                chip_divs = "".join(
                    f'<div class="mini-chip" style="border-color:{cfg["accent"] if ci % 2 == 0 else cfg["secondary"]};">'
                    f'<div class="chip-k">{_esc(ch[0], 18)}</div>'
                    f'<div class="chip-v">{_esc(ch[1], 24)}</div></div>'
                    for ci, ch in enumerate(b["chips"][:3]) if isinstance(ch, (list, tuple)) and len(ch) >= 2
                )
                if chip_divs:
                    mid_html = f'<div class="chips-row">{chip_divs}</div>'
            elif isinstance(b.get("stats"), list) and len(b["stats"]) >= 2:
                stat_divs = "".join(
                    f'<div class="stat-box" style="border-color:{cfg["accent"] if si == 0 else cfg["secondary"]};">'
                    f'<div class="stat-val" style="color:{cfg["accent"] if si == 0 else cfg["secondary"]};">{_esc(st[0], 16)}</div>'
                    f'<div class="stat-lbl">{_esc(st[1], 28)}</div></div>'
                    for si, st in enumerate(b["stats"][:2]) if isinstance(st, (list, tuple)) and len(st) >= 2
                )
                if stat_divs:
                    mid_html = f'<div class="stat-grid">{stat_divs}</div>'

            if b.get("bars"):
                bot_html = '<canvas id="cv-meter" width="876" height="118" style="width:876px;height:118px;"></canvas>'
                fn_type = "bars"
                fn_payload = {"bars": b["bars"], "accent": cfg["accent"], "secondary": cfg["secondary"]}
            elif b.get("bar_label"):
                bot_html = '<canvas id="cv-meter" width="876" height="118" style="width:876px;height:118px;"></canvas>'
                fn_type = "gauge"
                fn_payload = {
                    "label": str(b.get("bar_label", ""))[:40],
                    "value": str(b.get("bar_value", ""))[:54],
                    "pct": int(b.get("bar_pct", 80)),
                    "accent": cfg["accent"],
                }
            elif b.get("strip"):
                bot_html = f'<div class="strip" style="border-color:{cfg["accent"]};text-align:center;"><div style="font-size:31px;font-weight:800;color:#F1F5F9;">{_esc(b["strip"], 76)}</div></div>'

        examples = {
            "Passkeys Explained": ("ACCOUNT → PASSKEY", "PUBLIC KEY  /  PRIVATE KEY", "CHALLENGE  →  SIGNATURE", "PASSKEY SETTINGS"),
            "Git Bisect Regression Demo": ("PASS ... ? ... FAIL", "git bisect start", "Run the same test", "git bisect reset"),
            "Light Before Thunder": ("ONE FLASH, TWO SIGNALS", "LIGHT FIRST  /  SOUND LATER", "3 s × 340 m/s ≈ 1 km", "d ≈ v × Δt"),
            "Sheru Story Sound Design": ("CALL … ECHO", "Original → quieter repeat", "REVEAL THE WALL", "Try both timings"),
        }
        if plan.get("is_review") and plan["topic_short"] in examples:
            example = examples[plan["topic_short"]][i]
            bot_html = f'<div class="strip example">{_esc(example, 60)}</div>'

        op = 0.56 if (ch_key == "ch5_dharma" and i in (1, 2)) else 0.96
        js_beats.append({
            "id": b["id"],
            "start": bnd["start"],
            "end": (tot + 1.0) if i == 3 else bnd["end"],
            "dur": (bnd["dur"] + 1.0) if i == 3 else bnd["dur"],
            "img": f"img-b{i+1}",
            "op": op,
            "zoom": zooms[i],
            "top": top_html,
            "mid": mid_html,
            "bottom": bot_html,
            "fn_type": fn_type,
            "fn_payload": fn_payload,
        })

    footer_html = (
        f'<footer id="ref-footer">{_esc(verse["ref"], 40)} • Source in description</footer>'
        if ch_key == "ch5_dharma" and verse
        else ""
    )

    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"/>
<style>
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  html, body {{ width:1080px; height:1920px; overflow:hidden; background:#05070F; font-family:"{ASS_FONT}","Segoe UI",sans-serif; color:#FFF; }}
  .bg-layer {{ position:fixed; inset:0; z-index:0; overflow:hidden; }}
  .bg-img {{ position:absolute; inset:-4%; width:108%; height:108%; object-fit:cover; opacity:0; transform-origin:50% 48%; }}
  #bg-fx {{ position:fixed; inset:0; z-index:1; pointer-events:none; opacity:0.42; }}
  .vignette {{ position:fixed; inset:0; z-index:2; background:linear-gradient(180deg, rgba(4,6,14,0.88) 0%, rgba(4,6,14,0.40) 26%, rgba(4,6,14,0.02) 48%, rgba(4,6,14,0.08) 65%, rgba(4,6,14,0.88) 87%, rgba(4,6,14,0.96) 100%); }}
  #top-hud {{ position:fixed; top:50px; left:42px; right:42px; z-index:6; display:flex; flex-direction:column; gap:10px; }}
  .news-bar {{ display:flex; justify-content:space-between; align-items:center; padding:12px 22px; border-radius:999px; background:rgba(10,14,28,0.88); border:1.8px solid {cfg["accent"]}; }}
  .brand-pill {{ padding:7px 20px; border-radius:999px; font-weight:900; font-size:21px; letter-spacing:.04em; color:#FFF; background:{cfg["pill_bg"]}; }}
  .live-pill {{ font-size:20px; font-weight:800; letter-spacing:.04em; color:{cfg["accent"]}; display:flex; align-items:center; gap:9px; }}
  .live-dot {{ width:11px; height:11px; border-radius:50%; background:{cfg["secondary"]}; }}
  .prog-track {{ height:5px; border-radius:999px; background:rgba(255,255,255,0.14); overflow:hidden; }}
  .prog-fill {{ height:100%; width:0%; background:linear-gradient(90deg,{cfg["accent"]},{cfg["secondary"]}); }}
  #top-card {{ position:fixed; top:176px; left:58px; right:145px; z-index:5; }}
  #mid-stage {{ position:fixed; top:432px; left:58px; right:145px; z-index:5; }}
  #bottom-strip {{ position:fixed; bottom:410px; left:58px; right:145px; z-index:5; }}
  .card {{ padding:20px 26px; border-radius:22px; background:rgba(9,13,26,0.82); border:1.8px solid rgba(56,189,248,0.48); box-shadow:0 16px 42px rgba(0,0,0,0.58); }}
  .card-alt {{ border-radius:14px 24px 24px 14px; border-left:8px solid {cfg["secondary"]} !important; background:rgba(9,13,26,0.86); }}
  .kicker {{ font-size:19px; font-weight:900; letter-spacing:.08em; text-transform:uppercase; margin-bottom:6px; }}
  .big-title {{ font-size:52px; font-weight:950; line-height:1.12; color:#FFF; text-shadow:0 4px 18px rgba(0,0,0,0.75); }}
  .chips-row {{ display:flex; gap:12px; }}
  .mini-chip {{ flex:1; padding:14px 14px; border-radius:16px; background:rgba(9,13,26,0.84); border:1.8px solid {cfg["accent"]}; text-align:center; box-shadow:0 10px 28px rgba(0,0,0,0.48); }}
  .chip-k {{ font-size:18px; font-weight:900; letter-spacing:.04em; color:{cfg["accent"]}; }}
  .chip-v {{ font-size:21px; font-weight:800; color:#F8FAFC; margin-top:4px; }}
  .stat-grid {{ display:flex; gap:14px; }}
  .stat-box {{ flex:1; padding:16px 18px; border-radius:18px; background:rgba(9,13,26,0.84); border:2px solid {cfg["accent"]}; text-align:center; box-shadow:0 12px 32px rgba(0,0,0,0.5); }}
  .stat-val {{ font-size:40px; font-weight:950; line-height:1.1; }}
  .stat-lbl {{ font-size:20px; font-weight:700; color:#E2E8F0; margin-top:6px; }}
  .strip {{ padding:15px 22px; border-radius:18px; background:rgba(9,13,26,0.86); border:1.6px solid rgba(255,255,255,0.2); }}
  .example {{ font-size:34px; font-weight:800; text-align:center; border-color:{cfg["accent"]}; }}
  .sanskrit-box {{ padding:18px 22px; border-radius:20px; background:rgba(18,12,26,0.88); border:1.8px solid rgba(251,191,36,0.6); text-align:center; }}
  .skt {{ font-size:31px; font-weight:800; line-height:1.5; color:#FEF08A; }}
  .iast {{ font-size:20px; color:#FDE68A; margin-top:6px; font-style:italic; }}
  #ref-footer {{ position:fixed; bottom:28px; left:42px; right:42px; text-align:center; font-size:18px; color:#CBD5E1; z-index:6; }}
</style></head>
<body>
  <div class="bg-layer">
    <img id="img-b1" class="bg-img" src="{_uri(bg_paths[0])}"/>
    <img id="img-b2" class="bg-img" src="{_uri(bg_paths[1])}"/>
    <img id="img-b3" class="bg-img" src="{_uri(bg_paths[2])}"/>
    <img id="img-b4" class="bg-img" src="{_uri(bg_paths[3])}"/>
  </div>
  <canvas id="bg-fx" width="1080" height="1920"></canvas>
  <div class="vignette"></div>
  <header id="top-hud">
    <div class="news-bar">
      <span class="brand-pill">{pill_html}</span>
      <span class="live-pill"><span class="live-dot" id="ldot"></span><span>{_esc(plan.get("hud_tag", cfg["name"]), 22)}</span></span>
    </div>
    <div class="prog-track"><div class="prog-fill" id="pfill"></div></div>
  </header>
  <section id="top-card"></section>
  <main id="mid-stage"></main>
  <section id="bottom-strip"></section>
  {footer_html}
<script>
const BEATS = {json.dumps(js_beats, ensure_ascii=False)};
function clamp(v,a=0,b=1){{ return Math.max(a,Math.min(b,v)); }}
function easeOut(u){{ return 1 - Math.pow(1-clamp(u),3); }}

function drawParticles(gt){{
  const cv = document.getElementById('bg-fx'); if(!cv) return;
  const ctx = cv.getContext('2d');
  ctx.clearRect(0,0,1080,1920);
  ctx.fillStyle = '{cfg["accent"]}';
  for(let i=0;i<24;i++){{
    const x = ((i*137.5 + gt*24*(i%3+1)) % 1080);
    const y = ((i*293.0 - gt*18*(i%2+1) + 19200) % 1920);
    const r = 1.5 + (i % 3);
    ctx.globalAlpha = 0.25 + 0.25*Math.sin(gt*2 + i);
    ctx.beginPath(); ctx.arc(x,y,r,0,Math.PI*2); ctx.fill();
  }}
  ctx.globalAlpha = 1;
}}

function drawMeter(b, lt){{
  const cv = document.getElementById('cv-meter'); if(!cv) return;
  const ctx = cv.getContext('2d'), W=cv.width, H=cv.height;
  ctx.clearRect(0,0,W,H);
  ctx.fillStyle='rgba(8,14,26,0.92)'; ctx.strokeStyle=(b.fn_payload && b.fn_payload.accent) || '#38BDF8'; ctx.lineWidth=2;
  ctx.beginPath(); ctx.roundRect(2,2,W-4,H-4,18); ctx.fill(); ctx.stroke();
  const p = easeOut(clamp(lt/2.2));
  if(b.fn_type === 'gauge'){{
    ctx.fillStyle='#93C5FD'; ctx.font='900 19px Segoe UI'; ctx.fillText(b.fn_payload.label, 24, 34);
    ctx.fillStyle='#1E293B'; ctx.beginPath(); ctx.roundRect(24,48,W-48,24,8); ctx.fill();
    ctx.fillStyle=b.fn_payload.accent; ctx.beginPath(); ctx.roundRect(24,48,Math.round((W-48)*(b.fn_payload.pct/100)*p),24,8); ctx.fill();
    ctx.fillStyle='#FFF'; ctx.font='900 22px Consolas'; ctx.fillText(b.fn_payload.value, 24, 102);
  }} else if(b.fn_type === 'bars'){{
    const bars = b.fn_payload.bars || [];
    bars.slice(0,2).forEach((bar, idx) => {{
      const y = 26 + idx*46;
      const bw = Math.max(70, Math.round(430 * (bar[2]/100) * p));
      ctx.fillStyle = idx===0 ? b.fn_payload.accent : b.fn_payload.secondary;
      ctx.beginPath(); ctx.roundRect(24, y, bw, 30, 8); ctx.fill();
      ctx.fillStyle='#FFF'; ctx.font='800 18px Segoe UI';
      ctx.fillText(bar[0] + ': ' + bar[1], bw + 36, y + 21);
    }});
  }}
}}

window.__activeBeat = null;
window.__prevImg = null;
window.seekTo = function(gt, totalDur){{
  document.getElementById('pfill').style.width = clamp(gt/totalDur)*100 + '%';
  const ld = document.getElementById('ldot');
  if(ld) ld.style.opacity = (0.45 + 0.55*Math.abs(Math.sin(gt*5))).toFixed(2);
  const bIdx = BEATS.findIndex(x => gt >= x.start && gt < x.end);
  const b = BEATS[bIdx >= 0 ? bIdx : BEATS.length-1];
  const prevB = bIdx > 0 ? BEATS[bIdx - 1] : null;
  if(window.__activeBeat !== b.id){{
    document.getElementById('top-card').innerHTML = b.top || '';
    document.getElementById('mid-stage').innerHTML = b.mid || '';
    document.getElementById('bottom-strip').innerHTML = b.bottom || '';
    window.__prevImg = prevB ? prevB.img : null;
    window.__activeBeat = b.id;
  }}
  const lt = Math.max(0, gt - b.start);
  const p = clamp(lt / Math.max(1, b.dur));
  // Smooth 0.45s scene crossfade + card entrance pop
  const fade = prevB ? easeOut(clamp(lt / 0.45)) : 1;
  ['img-b1','img-b2','img-b3','img-b4'].forEach(id => {{
    const el = document.getElementById(id);
    if(!el) return;
    if(id === b.img) el.style.opacity = (b.op * fade).toFixed(3);
    else if(prevB && id === prevB.img && fade < 1) el.style.opacity = (prevB.op * (1 - fade)).toFixed(3);
    else el.style.opacity = 0;
  }});
  const cardIn = easeOut(clamp(lt / 0.30));
  const tc = document.getElementById('top-card');
  if(tc){{
    tc.style.opacity = cardIn.toFixed(3);
    tc.style.transform = `translateY(${{((1 - cardIn) * -18).toFixed(1)}}px)`;
  }}
  const el = document.getElementById(b.img);
  if(el){{
    const sc = b.zoom[0] + (b.zoom[1] - b.zoom[0]) * p;
    el.style.transform = `scale(${{sc.toFixed(4)}}) translate(${{(b.zoom[2]*p).toFixed(2)}}px, ${{(b.zoom[3]*p).toFixed(2)}}px)`;
  }}
  drawParticles(gt);
  drawMeter(b, lt);
}};
</script></body></html>"""
    return html, bounds, tot


def _render_worker(html_path: Path, seg_dir: Path, job: tuple, ffmpeg: str, chrome_exe: str | None) -> None:
    idx, bid, fs, fe, tot = job
    out_mp4 = seg_dir / f"seg_{idx:02d}_{bid}.mp4"
    tmp_mp4 = seg_dir / f"tmp_{idx:02d}_{bid}.mp4"
    if out_mp4.exists() and out_mp4.stat().st_size > 60_000:
        return
    with sync_playwright() as p:
        launch_kw = {"headless": True, "args": ["--no-sandbox", "--disable-dev-shm-usage"]}
        if chrome_exe:
            launch_kw["executable_path"] = chrome_exe
        b = p.chromium.launch(**launch_kw)
        ctx = b.new_context(viewport={"width": 1080, "height": 1920})
        page = ctx.new_page()
        cdp = ctx.new_cdp_session(page)
        page.set_content(html_path.read_text(encoding="utf-8"), wait_until="load")
        page.evaluate("Promise.all([...document.images].map(image => image.decode()))")
        proc = subprocess.Popen([
            ffmpeg, "-y", "-f", "image2pipe", "-vcodec", "mjpeg", "-r", str(FPS), "-i", "-",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-g", "24", str(tmp_mp4),
        ], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for fno in range(fs, fe):
            gt = fno / float(FPS)
            page.evaluate(f"window.seekTo({gt:.5f}, {tot:.5f})")
            shot = cdp.send("Page.captureScreenshot", {"format": "jpeg", "quality": 93})
            proc.stdin.write(base64.b64decode(shot["data"]))
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError(f"FFmpeg failed on {bid}")
        os.replace(tmp_mp4, out_mp4)
        b.close()


def _mix_voice_and_bgm(voice_wav: Path, tot_video: float, cfg: dict, mix_m4a: Path, ffmpeg: str) -> None:
    """Mix voice narration + auto-ducked BGM mastered to -14 LUFS broadcast standard."""
    bgm_boost = round(float(cfg["bgm_vol"]) * 1.45, 3)
    subprocess.run([
        ffmpeg, "-y", "-i", str(voice_wav), "-stream_loop", "-1", "-i", str(cfg["bgm"]),
        "-filter_complex", (
            f"[0:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.12,apad=whole_dur={tot_video:.3f},atrim=0:{tot_video:.3f},asplit=2[vsc][vmix];"
            f"[1:a]aresample=44100,aformat=channel_layouts=stereo,volume={bgm_boost},atrim=0:{tot_video:.3f},afade=t=in:st=0:d=0.5,afade=t=out:st={tot_video-0.9:.3f}:d=0.9[braw];"
            f"[braw][vsc]sidechaincompress=threshold=0.025:ratio=5:attack=25:release=320[bduck];"
            f"[vmix][bduck]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11,alimiter=limit=0.95[m]"
        ),
        "-map", "[m]", "-c:a", "aac", "-b:a", "192k", str(mix_m4a),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def render_custom_thumbnail(
    ch_key: str,
    bg_path: Path,
    out_path: Path,
    kicker: str,
    headline: str,
    aspect: str = "long",
) -> Path | None:
    """Render a crisp high-CTR branded YouTube thumbnail (< 2MB JPEG) via Playwright."""
    if out_path.exists() and out_path.stat().st_size > 15_000:
        return out_path
    cfg = CHANNELS[ch_key]
    chrome_exe = get_chrome_exe()
    w, h = (1280, 720) if aspect == "long" else (1080, 1920)
    h_size = "74px" if aspect == "long" else "86px"
    k_size = "26px" if aspect == "long" else "30px"
    pad = "56px 68px" if aspect == "long" else "110px 64px"
    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"/>
<style>
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  html,body {{ width:{w}px; height:{h}px; overflow:hidden; background:#05070F; font-family:"{ASS_FONT}","Segoe UI",sans-serif; color:#FFF; }}
  .bg {{ position:fixed; inset:0; width:100%; height:100%; object-fit:cover; filter:brightness(0.76) contrast(1.12); transform:scale(1.04); }}
  .grad {{ position:fixed; inset:0; background:linear-gradient(160deg, rgba(5,7,15,0.84) 0%, rgba(5,7,15,0.22) 48%, rgba(5,7,15,0.92) 100%); }}
  .frame {{ position:fixed; inset:18px; border-radius:26px; border:4px solid {cfg["accent"]}; box-shadow:inset 0 0 60px rgba(0,0,0,0.65); }}
  .wrap {{ position:relative; z-index:2; width:100%; height:100%; padding:{pad}; display:flex; flex-direction:column; justify-content:space-between; }}
  .top {{ display:flex; align-items:center; justify-content:space-between; }}
  .pill {{ padding:12px 28px; border-radius:999px; font-weight:950; font-size:{k_size}; background:{cfg["pill_bg"]}; letter-spacing:.05em; box-shadow:0 8px 24px rgba(0,0,0,0.5); }}
  .tag {{ padding:10px 22px; border-radius:14px; font-weight:900; font-size:{k_size}; background:rgba(15,23,42,0.88); border:2px solid {cfg["secondary"]}; color:{cfg["accent"]}; }}
  .hl {{ font-size:{h_size}; font-weight:950; line-height:1.12; text-shadow:0 6px 26px rgba(0,0,0,0.95); max-width:94%; }}
  .hl span {{ color:{cfg["accent"]}; }}
  .bar {{ height:10px; width:240px; border-radius:999px; background:linear-gradient(90deg,{cfg["accent"]},{cfg["secondary"]}); margin-top:20px; }}
</style></head><body>
  <img class="bg" src="{_uri(bg_path)}"/>
  <div class="grad"></div>
  <div class="frame"></div>
  <div class="wrap">
    <div class="top">
      <span class="pill">{_esc(cfg["brand_pill"], 28)}</span>
      <span class="tag">{_esc(kicker, 30)}</span>
    </div>
    <div>
      <div class="hl">{_esc(headline, 72)}</div>
      <div class="bar"></div>
    </div>
  </div>
</body></html>"""
    html_file = out_path.with_suffix(".html")
    html_file.write_text(html, encoding="utf-8")
    try:
        with sync_playwright() as p:
            launch_kw = {"headless": True, "args": ["--no-sandbox", "--disable-dev-shm-usage"]}
            if chrome_exe:
                launch_kw["executable_path"] = chrome_exe
            b = p.chromium.launch(**launch_kw)
            ctx = b.new_context(viewport={"width": w, "height": h})
            page = ctx.new_page()
            page.set_content(html, wait_until="load")
            page.evaluate("Promise.all([...document.images].map(image => image.decode()))")
            page.screenshot(path=str(out_path), type="jpeg", quality=90)
            b.close()
        return out_path if out_path.exists() else None
    except Exception as e:
        print(f"  [{ch_key}] Thumbnail warn: {e}")
        return None


def _try_render_with_studio_engine(
    plan: dict,
    run_tag: str,
    aspect: str,
) -> dict | None:
    """Route renders through portable repo studio_engine (works identically on GitHub Cloud & Windows)."""
    import importlib.util
    import sys

    if os.environ.get("USE_STUDIO_ENGINE", "1") == "0":
        return None
    local_repo_studio = Path(__file__).resolve().parent / "studio_engine" / "pipeline.py"
    win_ext_studio = Path(r"E:\ai-video-toolkit\studio_engine\pipeline.py")
    studio_py = local_repo_studio if local_repo_studio.exists() else win_ext_studio
    if not studio_py.exists():
        return None

    venv_py = Path(r"E:\ai-video-toolkit\.venv\Scripts\python.exe")
    has_audio_deps = all(importlib.util.find_spec(m) is not None for m in ("numpy", "scipy", "soundfile"))
    runner_py = sys.executable if has_audio_deps else (str(venv_py) if venv_py.exists() else sys.executable)

    ch_key = plan["ch_key"]
    seed_beats = plan.get("slides") if aspect == "16x9" else plan.get("beats")
    base_runs = Path(r"E:\ai-video-toolkit\studio_runs") if (os.name == "nt" and Path(r"E:\ai-video-toolkit").exists()) else (OUTPUT_DIR / "studio_runs")
    out_dir = base_runs / f"{run_tag}_{ch_key}_{aspect}"
    out_dir.mkdir(parents=True, exist_ok=True)
    seed_file = out_dir / "seed_beats.json"
    seed_file.write_text(json.dumps(seed_beats or [], indent=2, ensure_ascii=False), encoding="utf-8")

    env = dict(os.environ)
    env["PYTHONPATH"] = str(studio_py.parent) + os.pathsep + env.get("PYTHONPATH", "")
    subprocess.run(
        [
            runner_py,
            str(studio_py),
            "--channel", ch_key,
            "--format", aspect,
            "--topic", plan.get("topic_short") or plan.get("yt_title") or "Topic",
            "--context", plan.get("yt_description") or plan.get("topic_short") or "",
            "--seed-json", str(seed_file),
            "--recent-palettes-json", json.dumps(plan.get("recent_palettes") or []),
            "--recent-openers-json", json.dumps(plan.get("recent_openers") or []),
            "--out-dir", str(out_dir),
            "--dry-run",
        ],
        check=True,
        env=env,
    )
    summary = json.loads((out_dir / "studio_summary.json").read_text(encoding="utf-8"))
    return {
        "mp4": summary["final_mp4"],
        "clean_mp4": summary.get("clean_mp4"),
        "hindi_srt": summary.get("hindi_srt"),
        "hinglish_srt": summary.get("hinglish_srt"),
        "palette_id": summary.get("palette_id"),
        "opener_primitive": summary.get("opener_primitive"),
        "duration": summary["qa_report"]["duration_s"],
        "qc_frames": summary["qa_report"]["scene_frames"],
        "thumbnail": summary.get("thumbnail") or "",
        "new_visual_urls": [],
    }


def render_channel_video(plan: dict, run_tag: str, used_urls: set[str] | None = None) -> dict:
    studio_res = _try_render_with_studio_engine(plan, run_tag, "9x16")
    if studio_res is not None:
        return studio_res
    ch_key = plan["ch_key"]
    cfg = CHANNELS[ch_key]
    ffmpeg = get_ffmpeg()
    chrome_exe = get_chrome_exe()

    ch_out = OUTPUT_DIR / run_tag / ch_key
    final_mp4 = ch_out / f"{ch_key}_short.mp4"
    qc_dir = ch_out / "qc_frames"
    qc_dir.mkdir(parents=True, exist_ok=True)

    new_urls: list[str] = []
    bg_paths = _pick_visuals(
        ch_key,
        ch_out,
        allow_drops=not plan.get("is_review"),
        plan=plan,
        used_urls=used_urls,
        out_urls=new_urls,
    )
    thumb_path = render_custom_thumbnail(
        ch_key,
        bg_paths[0],
        ch_out / "thumb_short.jpg",
        plan.get("hud_tag", cfg["name"]),
        f"{plan['beats'][0].get('title_top','')} {plan['beats'][0].get('title_accent','')}".strip() or plan.get("topic_short", ""),
        aspect="short",
    )
    html, bounds, tot_speech = _build_html(plan, bg_paths)
    tot_video = round(tot_speech + 0.5, 3)

    html_path = ch_out / "stage.html"
    html_path.write_text(html, encoding="utf-8")
    ass_path = ch_out / "subs.ass"
    _write_ass(plan, ass_path, is_dharma=(ch_key == "ch5_dharma"))

    if not final_mp4.exists() or final_mp4.stat().st_size < 200_000:
        vlist = ch_out / "voice_list.txt"
        with open(vlist, "w", encoding="utf-8") as f:
            for b in plan["beats"]:
                esc_w = b["wav"].replace("\\", "/").replace("'", "'\\''")
                f.write(f"file '{esc_w}'\n")
        voice_wav = ch_out / "voice_full.wav"
        subprocess.run([ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(vlist), "-c:a", "pcm_s16le", str(voice_wav)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        mix_m4a = ch_out / "master_mix.m4a"
        _mix_voice_and_bgm(voice_wav, tot_video, cfg, mix_m4a, ffmpeg)

        seg_dir = ch_out / "segments"
        seg_dir.mkdir(parents=True, exist_ok=True)
        tot_frames = int(round(tot_video * FPS))
        jobs = []
        for idx, bnd in enumerate(bounds, 1):
            fs = int(round(bnd["start"] * FPS))
            fe = tot_frames if idx == len(bounds) else int(round(bnd["end"] * FPS))
            jobs.append((idx, bnd["id"], fs, fe, tot_video))

        workers = 2 if os.cpu_count() and os.cpu_count() <= 4 else 4
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(_render_worker, html_path, seg_dir, j, ffmpeg, chrome_exe) for j in jobs]
            for fut in futs:
                fut.result()

        ctxt = ch_out / "segs_concat.txt"
        with open(ctxt, "w", encoding="utf-8") as f:
            for idx, bnd in enumerate(bounds, 1):
                sp = str(seg_dir / f"seg_{idx:02d}_{bnd['id']}.mp4").replace("'", "'\\''")
                f.write(f"file '{sp}'\n")

        subprocess.run([
            ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(ctxt), "-i", str(mix_m4a),
            "-vf", f"ass={ass_path.name}", "-c:v", "libx264", "-preset", "faster", "-crf", "19",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest", str(final_mp4),
        ], cwd=str(ch_out), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    qc_files = []
    for idx, bnd in enumerate(bounds):
        ts = bnd["start"] + (0.6 if idx == 0 else (bnd["end"] - bnd["start"]) * 0.65)
        qpath = qc_dir / f"qc_{bnd['id']}.jpg"
        if not qpath.exists():
            subprocess.run([ffmpeg, "-y", "-ss", f"{ts:.3f}", "-i", str(final_mp4), "-frames:v", "1", "-q:v", "2", str(qpath)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        qc_files.append(str(qpath))

    verify_render(final_mp4, qc_files, ffmpeg, tot_video)
    print(f"[{ch_key}] RENDERED -> {final_mp4.name} ({final_mp4.stat().st_size/(1024*1024):.1f} MB, {tot_video:.2f}s)")
    return {
        "mp4": str(final_mp4),
        "duration": tot_video,
        "qc_frames": qc_files,
        "thumbnail": str(thumb_path) if thumb_path else "",
        "new_visual_urls": new_urls,
    }


def render_long_video(plan: dict, run_tag: str, used_urls: set[str] | None = None) -> dict:
    """Render crisp 1920x1080 @ 30fps explainer via unified Remotion Studio Engine (or slide fallback in CI)."""
    studio_res = _try_render_with_studio_engine(plan, run_tag, "16x9")
    if studio_res is not None:
        return studio_res
    ch_key = plan["ch_key"]
    cfg = CHANNELS[ch_key]
    ffmpeg = get_ffmpeg()
    chrome_exe = get_chrome_exe()

    ch_out = OUTPUT_DIR / run_tag / ch_key / "long"
    final_mp4 = ch_out / f"{ch_key}_long.mp4"
    slides_dir = ch_out / "slides_png"
    qc_dir = ch_out / "qc_frames"
    slides_dir.mkdir(parents=True, exist_ok=True)
    qc_dir.mkdir(parents=True, exist_ok=True)

    slides = plan["slides"]
    new_urls: list[str] = []
    bg_paths = _pick_visuals(
        ch_key,
        ch_out,
        count=len(slides),
        landscape=True,
        plan=plan,
        used_urls=used_urls,
        out_urls=new_urls,
    )
    lesson = plan.get("lesson") or {}
    thumb_path = render_custom_thumbnail(
        ch_key,
        bg_paths[0],
        ch_out / "thumb_long.jpg",
        plan.get("thumb_kicker") or f"{lesson.get('chapter', 'SERIES')}".strip(),
        plan.get("thumb_headline") or lesson.get("title") or plan.get("topic_short", ""),
        aspect="long",
    )

    ass_path = ch_out / "subs_long.ass"
    _write_ass(plan, ass_path, is_dharma=False, landscape=True)

    # Render each 1920x1080 slide once via headless Playwright
    slide_pngs: list[Path] = []
    with sync_playwright() as p:
        launch_kw = {"headless": True, "args": ["--no-sandbox", "--disable-dev-shm-usage"]}
        if chrome_exe:
            launch_kw["executable_path"] = chrome_exe
        b = p.chromium.launch(**launch_kw)
        ctx = b.new_context(viewport={"width": 1920, "height": 1080})
        page = ctx.new_page()

        for idx, (sl, bg) in enumerate(zip(slides, bg_paths), 1):
            spng = slides_dir / f"slide_{idx:02d}.png"
            slide_pngs.append(spng)
            if spng.exists() and spng.stat().st_size > 20_000:
                continue
            bullets_html = "".join(
                f'<div class="b-item"><span class="b-num">0{bi}</span><span>{_esc(bt, 100)}</span></div>'
                for bi, bt in enumerate(sl.get("bullets") or [], 1)
            )
            formula = sl.get("formula_box") or ""
            formula_html = f'<div class="f-box">{_esc(formula, 96)}</div>' if formula else ""
            pct = int(round((idx / len(slides)) * 100))
            shtml = f"""<!DOCTYPE html><html><head><meta charset="utf-8"/>
<style>
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  html,body {{ width:1920px; height:1080px; overflow:hidden; background:#05070F; font-family:"{ASS_FONT}","Segoe UI",sans-serif; color:#FFF; }}
  .bg {{ position:fixed; inset:0; width:100%; height:100%; object-fit:cover; filter:brightness(0.32) blur(2px); }}
  .vignette {{ position:fixed; inset:0; background:linear-gradient(125deg, rgba(6,10,22,0.92) 0%, rgba(6,10,22,0.68) 52%, rgba(6,10,22,0.94) 100%); }}
  .hud {{ position:fixed; top:38px; left:72px; right:72px; display:flex; justify-content:space-between; align-items:center; }}
  .pill {{ padding:10px 24px; border-radius:999px; font-weight:900; font-size:22px; background:{cfg["pill_bg"]}; }}
  .ch-meta {{ font-size:22px; font-weight:800; color:{cfg["accent"]}; padding:10px 22px; border-radius:999px; background:rgba(15,23,42,0.85); border:1.6px solid {cfg["accent"]}; }}
  .card {{ position:fixed; top:130px; left:72px; right:72px; bottom:138px; border-radius:28px; background:rgba(10,16,32,0.82); border:2px solid rgba(56,189,248,0.38); padding:44px 56px; display:flex; flex-direction:column; justify-content:space-between; box-shadow:0 24px 60px rgba(0,0,0,0.65); }}
  .kicker {{ font-size:21px; font-weight:900; letter-spacing:.08em; color:{cfg["accent"]}; text-transform:uppercase; margin-bottom:10px; }}
  .title {{ font-size:48px; font-weight:950; line-height:1.18; color:#FFF; margin-bottom:26px; }}
  .bullets {{ display:flex; flex-direction:column; gap:18px; }}
  .b-item {{ display:flex; align-items:flex-start; gap:18px; font-size:30px; line-height:1.38; color:#E2E8F0; background:rgba(15,23,42,0.72); padding:16px 22px; border-radius:16px; border-left:5px solid {cfg["secondary"]}; }}
  .b-num {{ font-weight:950; color:{cfg["accent"]}; min-width:44px; }}
  .f-box {{ margin-top:18px; padding:18px 28px; border-radius:16px; background:rgba(2,132,199,0.16); border:2px solid {cfg["accent"]}; font-family:Consolas,monospace; font-size:30px; font-weight:800; color:#FEF08A; text-align:center; }}
  .prog {{ position:fixed; bottom:38px; left:72px; right:72px; display:flex; align-items:center; gap:20px; }}
  .ptrack {{ flex:1; height:8px; background:rgba(255,255,255,0.14); border-radius:999px; overflow:hidden; }}
  .pfill {{ width:{pct}%; height:100%; background:linear-gradient(90deg,{cfg["accent"]},{cfg["secondary"]}); }}
  .pnum {{ font-size:20px; font-weight:800; color:#94A3B8; }}
</style></head><body>
  <img class="bg" src="{_uri(bg)}"/>
  <div class="vignette"></div>
  <div class="hud">
    <span class="pill">{_esc(cfg["brand_pill"], 28)}</span>
    <span class="ch-meta">{_esc(lesson.get("chapter", "SERIES"), 32)} • {_esc(lesson.get("part", ""), 18)}</span>
  </div>
  <div class="card">
    <div>
      <div class="kicker">{_esc(sl.get("kicker", ""), 42)}</div>
      <div class="title">{_esc(sl.get("title", ""), 66)}</div>
      <div class="bullets">{bullets_html}</div>
    </div>
    {formula_html}
  </div>
  <div class="prog"><div class="ptrack"><div class="pfill"></div></div><div class="pnum">Slide {idx} / {len(slides)}</div></div>
</body></html>"""
            hfile = slides_dir / f"slide_{idx:02d}.html"
            hfile.write_text(shtml, encoding="utf-8")
            page.set_content(shtml, wait_until="load")
            page.evaluate("Promise.all([...document.images].map(image => image.decode()))")
            page.screenshot(path=str(spng), type="png")
        b.close()

    tot_speech = round(sum(float(s["duration"]) for s in slides), 3)
    tot_video = round(tot_speech + 0.6, 3)

    if not final_mp4.exists() or final_mp4.stat().st_size < 400_000:
        vlist = ch_out / "voice_list.txt"
        with open(vlist, "w", encoding="utf-8") as f:
            for s in slides:
                esc_w = s["wav"].replace("\\", "/").replace("'", "'\\''")
                f.write(f"file '{esc_w}'\n")
        voice_wav = ch_out / "voice_full.wav"
        subprocess.run([ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(vlist), "-c:a", "pcm_s16le", str(voice_wav)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        mix_m4a = ch_out / "master_mix.m4a"
        _mix_voice_and_bgm(voice_wav, tot_video, cfg, mix_m4a, ffmpeg)

        seg_dir = ch_out / "segments"
        seg_dir.mkdir(parents=True, exist_ok=True)
        seg_files: list[Path] = []
        for idx, (sl, spng) in enumerate(zip(slides, slide_pngs), 1):
            d = float(sl["duration"]) + (0.6 if idx == len(slides) else 0.0)
            frames = max(24, int(round(d * FPS)))
            seg = seg_dir / f"seg_{idx:02d}.mp4"
            seg_files.append(seg)
            if seg.exists() and seg.stat().st_size > 60_000:
                continue
            subprocess.run([
                ffmpeg, "-y", "-loop", "1", "-i", str(spng),
                "-vf", f"scale=2040:-1,zoompan=z='min(zoom+0.00035,1.06)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1920x1080:fps={FPS},fade=t=in:st=0:d=0.3,fade=t=out:st={max(0.1,d-0.3):.2f}:d=0.3",
                "-t", f"{d:.3f}", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "12", "-pix_fmt", "yuv420p", str(seg),
            ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        ctxt = ch_out / "segs_concat.txt"
        with open(ctxt, "w", encoding="utf-8") as f:
            for sp in seg_files:
                f.write(f"file '{str(sp).replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'\n")

        subprocess.run([
            ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(ctxt), "-i", str(mix_m4a),
            "-vf", f"ass={ass_path.name}", "-c:v", "libx264", "-preset", "faster", "-crf", "20",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest", str(final_mp4),
        ], cwd=str(ch_out), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    qc_files = []
    for idx in (1, len(slides)):
        qpath = qc_dir / f"qc_long_{idx}.jpg"
        ts = min(tot_video - 1.0, 2.0 if idx == 1 else max(3.0, tot_video * 0.65))
        if not qpath.exists():
            subprocess.run([ffmpeg, "-y", "-ss", f"{ts:.2f}", "-i", str(final_mp4), "-frames:v", "1", "-q:v", "2", str(qpath)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        qc_files.append(str(qpath))

    verify_render(final_mp4, qc_files, ffmpeg, tot_video, landscape=True)
    print(f"[{ch_key}:LONG] RENDERED -> {final_mp4.name} ({final_mp4.stat().st_size/(1024*1024):.1f} MB, {tot_video:.2f}s)")
    return {
        "mp4": str(final_mp4),
        "duration": tot_video,
        "qc_frames": qc_files,
        "thumbnail": str(thumb_path) if thumb_path else "",
        "new_visual_urls": new_urls,
    }
