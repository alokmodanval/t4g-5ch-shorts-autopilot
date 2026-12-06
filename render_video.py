# -*- coding: utf-8 -*-
"""Cross-platform 1080x1920 @ 24fps Playwright + HTML5 Canvas + FFmpeg Short renderer."""
import base64
import concurrent.futures
import html as htmllib
import json
import os
import random
import re
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

from config import ASS_FONT, CHANNELS, CUSTOM_DROPS_DIR, OUTPUT_DIR, get_chrome_exe, get_ffmpeg, get_gemini_api_key
from fetch_sources import fetch_wikimedia_image

FPS = 24


def _uri(path: Path) -> str:
    return "file:///" + str(path.resolve()).replace("\\", "/")


def _fmt_ass(sec: float) -> str:
    sec = max(0.0, sec)
    cs = int(round((sec - int(sec)) * 100))
    if cs >= 100:
        sec += 1
        cs = 0
    return f"{int(sec)//3600}:{(int(sec)//60)%60:02d}:{int(sec)%60:02d}.{cs:02d}"


def _write_ass(plan: dict, ass_path: Path, is_dharma: bool = False) -> None:
    prim = "&H00FEF9C3" if is_dharma else "&H00FFFFFF"
    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{ASS_FONT},52,{prim},&H0000FFFF,&H00090D18,&HC0090D18,-1,0,0,0,100,100,0,0,1,5.0,2.0,2,54,54,188,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [hdr]
    cur = 0.0
    for beat in plan["beats"]:
        dur = float(beat["duration"])
        caps = beat.get("caption_lines") or [beat["spoken"][:34]]
        weights = [max(1, len(c)) for c in caps]
        tot_w = sum(weights)
        b_cur = cur
        for c, w in zip(caps, weights):
            dt = dur * (w / tot_w)
            clean = str(c).replace("{", "").replace("}", "")[:42]
            lines.append(f"Dialogue: 0,{_fmt_ass(b_cur)},{_fmt_ass(b_cur + dt)},Cap,,0,0,0,,{clean}\n")
            b_cur += dt
        cur += dur
    ass_path.write_text("".join(lines), encoding="utf-8")


CHANNEL_ART_STYLE = {
    "ch1_t4g": "sleek futuristic tech newsroom editorial 3D art, dramatic blue and red lighting, no text, no watermark",
    "ch2_tools4genz": "modern AI software engineering cyberpunk neon illustration, emerald and cyan glow, no text, no watermark",
    "ch3_edu": "vivid colorful science and physics concept illustration, clean cinematic lighting, no text, no words",
    "ch4_sheru": "cute vibrant 3D Pixar-style kids storybook animation, warm golden lighting, expressive animals, no text",
    "ch5_dharma": "sacred ancient Vedic golden temple and cosmic dawn painting, spiritual warm glow, no text, no letters",
}


def _gen_one_scene_image(ch_key: str, scene_prompt: str, idx: int, out_path: Path, gemini_disabled: list[bool]) -> Path | None:
    if out_path.exists() and out_path.stat().st_size > 20_000:
        return out_path

    styled = f"Vertical 9:16 portrait, {CHANNEL_ART_STYLE.get(ch_key, 'cinematic 3D digital art, no text')}: {scene_prompt}"

    # 1. Try Gemini Image Generation first (when Gemini image quota is active on account)
    if not gemini_disabled[0]:
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=get_gemini_api_key(), http_options={"api_version": "v1beta"})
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
                                return out_path
                except Exception as ge:
                    if "429" in str(ge) or "RESOURCE_EXHAUSTED" in str(ge):
                        gemini_disabled[0] = True
                        break
        except Exception:
            gemini_disabled[0] = True

    # 2. Unlimited free Flux AI image generator (Pollinations) -> 1 unique AI hero image per video (avoids multi-burst 402), Wikimedia fills scenes 2-4!
    if idx == 0:
        seed = abs(hash(f"{scene_prompt}:{idx}:{time.time_ns()}")) % 999999 + 1
        pollinations_url = (
            f"https://image.pollinations.ai/prompt/{urllib.parse.quote(styled)}"
            f"?width=720&height=1280&nologo=true&seed={seed}"
        )
        for attempt in range(2):
            try:
                req = urllib.request.Request(pollinations_url, headers={"User-Agent": "T4G-Autopilot/1.0"})
                with urllib.request.urlopen(req, timeout=35) as resp:
                    data = resp.read()
                if len(data) > 20_000 and data[:3] in (b"\xff\xd8\xff", b"\x89PN"):
                    out_path.write_bytes(data)
                    print(f"  [{ch_key}] Scene {idx+1} unique AI image generated ({len(data)//1024}KB)")
                    return out_path
            except Exception as pe:
                print(f"  [{ch_key}] Scene {idx+1} AI gen retry {attempt+1}: {str(pe)[:70]}")
                time.sleep(2.0)

    # 3. Distinct Wikimedia Commons topic image per scene (different keyword slice per beat)
    words = re.findall(r"[A-Za-z0-9]+", scene_prompt)
    wiki_q = " ".join(words[idx % max(1, len(words) - 2):][:4]) or ch_key
    wiki = fetch_wikimedia_image(wiki_q, out_path)
    if wiki and wiki.exists() and wiki.stat().st_size > 20_000:
        return wiki
    return None


def _pick_visuals(ch_key: str, plan: dict, ch_out: Path) -> list[Path]:
    cfg = CHANNELS[ch_key]
    drops = sorted(list((CUSTOM_DROPS_DIR / ch_key).glob("*.jpg")) + list((CUSTOM_DROPS_DIR / ch_key).glob("*.png")))
    if drops:
        return [drops[i % len(drops)] for i in range(4)]

    vdir = cfg["visual_dir"]
    pool = sorted([p for p in vdir.glob("*.jpg") if "avatar" not in p.name.lower()] + list(vdir.glob("*.png")))
    assert pool, f"No visual assets in {vdir}"
    shift = abs(hash(plan.get("topic_short", ch_key))) % len(pool)
    rotated = pool[shift:] + pool[:shift]

    scenes_dir = ch_out / "scenes"
    scenes_dir.mkdir(parents=True, exist_ok=True)
    scene_prompts = plan.get("scene_prompts") or [
        f"{b.get('title_top','')} {b.get('title_accent','')}, {plan.get('topic_short','')}" for b in plan["beats"]
    ]

    gemini_disabled = [False]
    results: list[Path | None] = [None, None, None, None]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futs = {
            ex.submit(
                _gen_one_scene_image,
                ch_key,
                scene_prompts[i % len(scene_prompts)],
                i,
                scenes_dir / f"scene_{i+1}.jpg",
                gemini_disabled,
            ): i
            for i in range(4)
        }
        for fut in concurrent.futures.as_completed(futs):
            idx = futs[fut]
            try:
                results[idx] = fut.result()
            except Exception:
                results[idx] = None

    return [results[i] if results[i] else rotated[i % len(rotated)] for i in range(4)]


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

    zooms = [[1.00, 1.08, -8, -8], [1.08, 1.01, 8, -6], [1.01, 1.09, -10, 6], [1.07, 1.00, 6, 8]]
    js_beats = []
    verse = (plan.get("extra") or {}).get("verse")

    for i, bnd in enumerate(bounds):
        b = bnd["data"]
        top_html = (
            f'<div class="card" style="border-color:{cfg["accent"]};">'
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
        elif ch_key == "ch3_edu" and b.get("bars"):
            bot_html = '<canvas id="cv-meter" width="996" height="118" style="width:996px;height:118px;"></canvas>'
            fn_type = "bars"
            fn_payload = {"bars": b["bars"], "accent": cfg["accent"], "secondary": cfg["secondary"]}
        elif ch_key in ("ch1_t4g", "ch2_tools4genz") and b.get("bar_label"):
            bot_html = '<canvas id="cv-meter" width="996" height="118" style="width:996px;height:118px;"></canvas>'
            fn_type = "gauge"
            fn_payload = {
                "label": str(b.get("bar_label", ""))[:42],
                "value": str(b.get("bar_value", ""))[:58],
                "pct": int(b.get("bar_pct", 80)),
                "accent": cfg["accent"],
            }
        elif b.get("strip"):
            bot_html = f'<div class="strip" style="border-color:{cfg["accent"]};text-align:center;"><div style="font-size:23px;font-weight:800;color:#F1F5F9;">{_esc(b["strip"], 76)}</div></div>'

        op = 0.48 if (ch_key == "ch5_dharma" and i in (1, 2)) else 0.94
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
        f'<footer id="ref-footer">Verified Ref: {_esc(verse["ref"], 40)} • Sāyaṇa, Dayananda &amp; Vedic Scholarship</footer>'
        if ch_key == "ch5_dharma" and verse
        else ""
    )

    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"/>
<style>
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  html, body {{ width:1080px; height:1920px; overflow:hidden; background:#05070F; font-family:"{ASS_FONT}","Segoe UI",sans-serif; color:#FFF; }}
  .bg-layer {{ position:fixed; inset:0; z-index:0; overflow:hidden; }}
  .bg-img {{ position:absolute; inset:-4%; width:108%; height:108%; object-fit:cover; opacity:0; transform-origin:50% 48%; }}
  #bg-fx {{ position:fixed; inset:0; z-index:1; pointer-events:none; opacity:0.55; }}
  .vignette {{ position:fixed; inset:0; z-index:2; background:linear-gradient(180deg, rgba(4,6,14,0.88) 0%, rgba(4,6,14,0.22) 22%, rgba(4,6,14,0.06) 50%, rgba(4,6,14,0.36) 72%, rgba(4,6,14,0.95) 92%); }}
  #top-hud {{ position:fixed; top:50px; left:42px; right:42px; z-index:6; display:flex; flex-direction:column; gap:10px; }}
  .news-bar {{ display:flex; justify-content:space-between; align-items:center; padding:12px 22px; border-radius:999px; background:rgba(10,14,28,0.88); border:1.8px solid {cfg["accent"]}; }}
  .brand-pill {{ padding:7px 20px; border-radius:999px; font-weight:900; font-size:21px; letter-spacing:.04em; color:#FFF; background:{cfg["pill_bg"]}; }}
  .live-pill {{ font-size:20px; font-weight:800; letter-spacing:.04em; color:{cfg["accent"]}; display:flex; align-items:center; gap:9px; }}
  .live-dot {{ width:11px; height:11px; border-radius:50%; background:{cfg["secondary"]}; }}
  .prog-track {{ height:5px; border-radius:999px; background:rgba(255,255,255,0.14); overflow:hidden; }}
  .prog-fill {{ height:100%; width:0%; background:linear-gradient(90deg,{cfg["accent"]},{cfg["secondary"]}); }}
  #top-card {{ position:fixed; top:174px; left:42px; right:42px; z-index:5; }}
  #mid-stage {{ position:fixed; top:385px; left:42px; right:42px; z-index:5; }}
  #bottom-strip {{ position:fixed; bottom:326px; left:42px; right:42px; z-index:5; }}
  .card {{ padding:20px 26px; border-radius:22px; background:rgba(9,13,26,0.86); border:1.8px solid rgba(56,189,248,0.48); box-shadow:0 16px 42px rgba(0,0,0,0.62); }}
  .kicker {{ font-size:19px; font-weight:900; letter-spacing:.08em; text-transform:uppercase; margin-bottom:6px; }}
  .big-title {{ font-size:40px; font-weight:950; line-height:1.14; color:#FFF; }}
  .strip {{ padding:16px 24px; border-radius:18px; background:rgba(9,13,26,0.88); border:1.6px solid rgba(255,255,255,0.2); }}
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
  ctx.fillStyle='rgba(8,14,26,0.92)'; ctx.strokeStyle=b.fn_payload.accent || '#38BDF8'; ctx.lineWidth=2;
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
      const bw = Math.max(70, Math.round(520 * (bar[2]/100) * p));
      ctx.fillStyle = idx===0 ? b.fn_payload.accent : b.fn_payload.secondary;
      ctx.beginPath(); ctx.roundRect(24, y, bw, 30, 8); ctx.fill();
      ctx.fillStyle='#FFF'; ctx.font='800 18px Segoe UI';
      ctx.fillText(bar[0] + ': ' + bar[1], bw + 38, y + 21);
    }});
  }}
}}

window.__activeBeat = null;
window.seekTo = function(gt, totalDur){{
  document.getElementById('pfill').style.width = clamp(gt/totalDur)*100 + '%';
  const ld = document.getElementById('ldot');
  if(ld) ld.style.opacity = (0.45 + 0.55*Math.abs(Math.sin(gt*5))).toFixed(2);
  const b = BEATS.find(x => gt >= x.start && gt < x.end) || BEATS[BEATS.length-1];
  if(window.__activeBeat !== b.id){{
    document.getElementById('top-card').innerHTML = b.top || '';
    document.getElementById('mid-stage').innerHTML = b.mid || '';
    document.getElementById('bottom-strip').innerHTML = b.bottom || '';
    ['img-b1','img-b2','img-b3','img-b4'].forEach(id => {{
      const el = document.getElementById(id);
      if(el) el.style.opacity = (id === b.img) ? b.op : 0;
    }});
    window.__activeBeat = b.id;
  }}
  const lt = Math.max(0, gt - b.start);
  const p = clamp(lt / Math.max(1, b.dur));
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
        page.goto("file:///" + str(html_path.resolve()).replace("\\", "/"), wait_until="load")
        page.evaluate("Promise.all([...document.images].map(i => i.decode().catch(()=>{})))")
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


def render_channel_video(plan: dict, run_tag: str) -> dict:
    ch_key = plan["ch_key"]
    cfg = CHANNELS[ch_key]
    ffmpeg = get_ffmpeg()
    chrome_exe = get_chrome_exe()

    ch_out = OUTPUT_DIR / run_tag / ch_key
    final_mp4 = ch_out / f"{ch_key}_short.mp4"
    qc_dir = ch_out / "qc_frames"
    qc_dir.mkdir(parents=True, exist_ok=True)

    bg_paths = _pick_visuals(ch_key, plan, ch_out)
    html, bounds, tot_speech = _build_html(plan, bg_paths)
    tot_video = round(tot_speech + 0.5, 3)

    html_path = ch_out / "stage.html"
    html_path.write_text(html, encoding="utf-8")
    ass_path = ch_out / "subs.ass"
    _write_ass(plan, ass_path, is_dharma=(ch_key == "ch5_dharma"))

    if not final_mp4.exists() or final_mp4.stat().st_size < 200_000:
        # Mix voice + BGM
        vlist = ch_out / "voice_list.txt"
        with open(vlist, "w", encoding="utf-8") as f:
            for b in plan["beats"]:
                esc_w = b["wav"].replace("\\", "/").replace("'", "'\\''")
                f.write(f"file '{esc_w}'\n")
        voice_wav = ch_out / "voice_full.wav"
        subprocess.run([ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(vlist), "-c:a", "pcm_s16le", str(voice_wav)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        mix_m4a = ch_out / "master_mix.m4a"
        subprocess.run([
            ffmpeg, "-y", "-i", str(voice_wav), "-stream_loop", "-1", "-i", str(cfg["bgm"]),
            "-filter_complex", (
                f"[0:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.12,apad=whole_dur={tot_video:.3f},atrim=0:{tot_video:.3f}[v];"
                f"[1:a]aresample=44100,aformat=channel_layouts=stereo,volume={cfg['bgm_vol']},atrim=0:{tot_video:.3f},afade=t=out:st={tot_video-0.9:.3f}:d=0.9[b];"
                f"[v][b]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[m]"
            ),
            "-map", "[m]", "-c:a", "aac", "-b:a", "192k", str(mix_m4a),
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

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
            "-vf", f"ass={ass_path.name}", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest", str(final_mp4),
        ], cwd=str(ch_out), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    qc_files = []
    for bnd in bounds:
        ts = bnd["start"] + (bnd["end"] - bnd["start"]) * 0.65
        qpath = qc_dir / f"qc_{bnd['id']}.jpg"
        if not qpath.exists():
            subprocess.run([ffmpeg, "-y", "-ss", f"{ts:.3f}", "-i", str(final_mp4), "-frames:v", "1", "-q:v", "2", str(qpath)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        qc_files.append(str(qpath))

    print(f"[{ch_key}] RENDERED -> {final_mp4.name} ({final_mp4.stat().st_size/(1024*1024):.1f} MB, {tot_video:.2f}s)")
    return {"mp4": str(final_mp4), "duration": tot_video, "qc_frames": qc_files}
