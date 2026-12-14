# -*- coding: utf-8 -*-
"""AI Visual Director & 22-Primitive Storyboard Planner (anti-repetition & channel-tuned)."""
from __future__ import annotations

import json
import re
from typing import Any

from google import genai

from studio_config import CHANNELS, get_gemini_api_key, load_palette_library

ALL_PRIMITIVES = [
    "kinetic_hook",
    "odometer_caliper",
    "code_spotlight",
    "packet_flow",
    "benchmark_race",
    "attention_matrix",
    "vision_scanner",
    "nested_funnel",
    "split_vs",
    "broll_plate",
    "math_derivation",
    "dharma_mantra",
    # 5 curated MIT components (RenderComp / RVE / Quote-Shorts)
    "line_chart_anim",
    "kinetic_word_stack",
    "donut_telemetry",
    "quote_spotlight",
    "animated_checklist",
    # 5 channel-tailored procedural vector primitives
    "orbital_atom",
    "wave_interference",
    "storybook_diorama",
    "sacred_mandala",
    "git_diff_refactor",
]

SFX_CATEGORY_FOR_PRIMITIVE = {
    "kinetic_hook": "c06_subtle_impacts",
    "kinetic_word_stack": "c06_subtle_impacts",
    "odometer_caliper": "c04_data_ticks",
    "code_spotlight": "c02_tactile_clicks",
    "git_diff_refactor": "c02_tactile_clicks",
    "packet_flow": "c01_transitions",
    "benchmark_race": "c04_data_ticks",
    "line_chart_anim": "c04_data_ticks",
    "donut_telemetry": "c03_ui_pops",
    "attention_matrix": "c03_ui_pops",
    "vision_scanner": "c02_tactile_clicks",
    "nested_funnel": "c03_ui_pops",
    "animated_checklist": "c05_payoff_chimes",
    "split_vs": "c01_transitions",
    "broll_plate": "c01_transitions",
    "math_derivation": "c04_data_ticks",
    "orbital_atom": "c03_ui_pops",
    "wave_interference": "c01_transitions",
    "storybook_diorama": "c05_payoff_chimes",
    "quote_spotlight": "c06_subtle_impacts",
    "dharma_mantra": "c05_payoff_chimes",
    "sacred_mandala": "c05_payoff_chimes",
}

CHANNEL_PRIMITIVE_PREFS = {
    "ch1_t4g": [
        "kinetic_word_stack", "kinetic_hook", "vision_scanner", "packet_flow",
        "line_chart_anim", "benchmark_race", "donut_telemetry", "git_diff_refactor", "broll_plate", "split_vs",
    ],
    "ch2_tools4genz": [
        "git_diff_refactor", "code_spotlight", "packet_flow", "kinetic_hook", "attention_matrix",
        "line_chart_anim", "odometer_caliper", "benchmark_race", "animated_checklist", "broll_plate",
    ],
    "ch3_edu": [
        "orbital_atom", "math_derivation", "wave_interference", "kinetic_hook", "nested_funnel",
        "line_chart_anim", "split_vs", "animated_checklist", "odometer_caliper", "broll_plate",
    ],
    "ch4_sheru": [
        "storybook_diorama", "quote_spotlight", "kinetic_word_stack", "kinetic_hook",
        "vision_scanner", "nested_funnel", "split_vs", "animated_checklist",
    ],
    "ch5_dharma": [
        "sacred_mandala", "dharma_mantra", "quote_spotlight", "split_vs",
        "nested_funnel", "kinetic_word_stack", "animated_checklist", "broll_plate",
    ],
}

PLANNER_MODELS = ["gemini-3-flash-preview", "gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-2.5-flash"]


def _strip_bloat(text: str, max_len: int = 80) -> str:
    clean = re.sub(r"\s*//+\s*", " ", str(text or ""))
    clean = re.sub(r"\b(CHAPTER|DWG|REC ●|SLIDE \d+/?\d*|SECTION)\b", "", clean, flags=re.IGNORECASE)
    clean = " ".join(clean.split()).strip()
    if len(clean) <= max_len:
        return clean
    return clean[:max_len].rsplit(" ", 1)[0] or clean[:max_len]


def _extract_json(raw: str) -> dict[str, Any]:
    s = raw.strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", s, re.DOTALL)
    if m:
        s = m.group(1)
    else:
        i0, i1 = s.find("{"), s.rfind("}")
        if i0 != -1 and i1 != -1:
            s = s[i0 : i1 + 1]
    return json.loads(s)


def _select_palette(ch_key: str, recent_palettes: list[str] | None = None, seed_idx: int = 0) -> dict[str, Any]:
    palettes = load_palette_library()
    pool = [pid for pid in CHANNELS[ch_key]["palette_pool"] if pid in palettes] or list(palettes.keys())
    recent = set((recent_palettes or [])[-2:])
    fresh = [p for p in pool if p not in recent] or pool
    return palettes[fresh[seed_idx % len(fresh)]]


def plan_visual_storyboard(
    ch_key: str,
    topic: str,
    context: str,
    aspect: str = "9x16",
    measured_data: dict[str, Any] | None = None,
    seed_beats: list[dict[str, Any]] | None = None,
    recent_palettes: list[str] | None = None,
    recent_openers: list[str] | None = None,
    playwright_capture_path: str | None = None,
    seed_idx: int = 0,
    allow_llm: bool = True,
) -> dict[str, Any]:
    cfg = CHANNELS[ch_key]
    palette = _select_palette(ch_key, recent_palettes, seed_idx=seed_idx)
    is_long = aspect == "16x9"
    target_scenes = 7 if is_long else 4
    prefs = list(CHANNEL_PRIMITIVE_PREFS.get(ch_key, ALL_PRIMITIVES))

    # Rotate channel primitives by seed + avoid repeating recent video's opening primitive
    recent_op = set((recent_openers or [])[-2:])
    rot = seed_idx % len(prefs)
    prefs = prefs[rot:] + prefs[:rot]
    for i, p in enumerate(prefs):
        if p not in recent_op:
            prefs = prefs[i:] + prefs[:i]
            break

    blueprint: dict[str, Any] | None = None
    if allow_llm:
        try:
            client = genai.Client(api_key=get_gemini_api_key(), http_options={"api_version": "v1beta", "timeout": 60000})
            measured_hint = (
                f"REAL MEASURED PYTHON DATA (use EXACT numbers, set illustrative=false):\n{json.dumps(measured_data, ensure_ascii=False)}"
                if measured_data
                else "No live Python benchmark attached; mark charts illustrative=true ('Illustrative Example'). Never invent fake benchmark numbers."
            )
            seed_hint = (
                f"\nSOURCE CONTENT TO ADAPT:\n{json.dumps(seed_beats, ensure_ascii=False)[:2200]}"
                if seed_beats
                else ""
            )
            lang_rule = (
                "Write `tts_chunks` purely in natural Devanagari Hindi/Sanskrit so pronunciation is crisp Indian Hindi with zero English accent."
                if ch_key in {"ch4_sheru", "ch5_dharma"}
                else "Write `tts_chunks` in crisp Devanagari Hindi transliterating English tech terms phonetically, and `caption_chunks_hinglish` in crisp natural Hinglish (mixed Devanagari + key English technical terms)."
            )

            prompt = f"""You are a Documentary Motion-Graphics Director for "{cfg['name']}" ({cfg['niche']}).
Create a bespoke {aspect} video storyboard with EXACTLY {target_scenes} scenes on:
TOPIC: {topic}
CONTEXT: {context}

{measured_hint}
{seed_hint}

STRICT RULES:
1. ANTI-BLOAT MINIMALISM: NEVER use '//', top eyebrow pills, HUD corner tags, 'CHAPTER', or long paragraphs.
2. MAX 1-4 words per `headline` + 1 single crisp animated `primitive`.
3. Use DIFFERENT `primitive` types on every scene, prioritizing: {prefs}
4. {lang_rule}
   - Short (`9x16`, 4 scenes): EXACTLY 1 concise `tts_chunks` item per scene (~12-16 words per scene, ~50-66 words total so total audio is 24-40 seconds, strictly under 55s!). Keep `tts_chunks` & `caption_chunks_hinglish` arrays equal length.
   - Long (`16x9`, 7 scenes): ~45-55 spoken words per scene (~320-380 words total).

Return ONLY raw JSON:
{{
  "title": "Descriptive engaging title under 85 chars",
  "description": "High-value description",
  "tags": ["{cfg['name']}", "Hindi", "Shorts"],
  "thumb_headline": "3-5 WORD THUMBNAIL TITLE",
  "thumb_sub": "MAX 5 WORD CLARIFIER",
  "scenes": [
    {{
      "id": "scene_01",
      "primitive": "{prefs[0]}",
      "headline": "MAX 4 WORDS",
      "accent_mode": "accent|secondary|success|warning|error",
      "broll_key": "{cfg['default_broll'][0]}",
      "illustrative": true,
      "tts_chunks": ["First phrase in Devanagari."],
      "caption_chunks_hinglish": ["First crisp phrase for pill."],
      "visual_spec": {{
        "metric_from": 0, "metric_to": 94, "metric_unit": "%", "metric_label": "Key Signal",
        "stack_words": ["BUILD", "FAST", "NOW"],
        "quote_text": "Crisp memorable quote or insight.",
        "checklist_items": ["Step one clear", "Step two fast", "Step three verified"],
        "code_lines": ["const x = init();", "await verify(x);"], "highlight_line": 1,
        "diff_old": ["static_slide(text)", "edge_tts_robot()"], "diff_new": ["remotion_motion(scene)", "gemini_live_voice()"],
        "nodes": ["Trigger", "Director", "Remotion", "QA Gate"],
        "bars": [{{"label": "Before", "value": 34, "color": "muted"}}, {{"label": "After", "value": 95, "color": "accent"}}],
        "series": [{{"label": "S1", "value": 25}}, {{"label": "S2", "value": 48}}, {{"label": "S3", "value": 74}}, {{"label": "S4", "value": 96}}],
        "donut": [{{"label": "Core", "value": 55}}, {{"label": "Sync", "value": 30}}, {{"label": "SFX", "value": 15}}],
        "split_left": {{"title": "Old", "value": "Static", "items": ["Same look", "No sync"]}},
        "split_right": {{"title": "New", "value": "Dynamic", "items": ["22 motion templates", "-14 LUFS master"]}},
        "formula": "E = mc² | γ = 1/√(1-v²/c²)",
        "sanskrit_verse": "", "padapatha": ""
      }}
    }}
  ]
}}"""
            for model in PLANNER_MODELS:
                try:
                    resp = client.models.generate_content(model=model, contents=prompt)
                    if resp.text:
                        blueprint = _extract_json(resp.text)
                        break
                except Exception as exc:
                    print(f"[VisualDirector] {model} skipped: {str(exc)[:90]}")
        except Exception as outer_exc:
            print(f"[VisualDirector] LLM fallback ({str(outer_exc)[:90]})")

    if not blueprint or not isinstance(blueprint.get("scenes"), list):
        blueprint = _deterministic_fallback_storyboard(ch_key, topic, context, target_scenes, measured_data, seed_beats, prefs)

    raw_scenes = blueprint.get("scenes", [])[:target_scenes]
    while len(raw_scenes) < target_scenes:
        raw_scenes.append(dict(raw_scenes[-1]))

    sanitized_scenes: list[dict[str, Any]] = []
    used_prims: set[str] = set()
    prev_prim = None
    broll_cycle = cfg.get("default_broll", ["code_scroll"])

    for idx, sc in enumerate(raw_scenes, 1):
        prim = str(sc.get("primitive") or prefs[(idx - 1) % len(prefs)]).strip()
        # Force unique primitive per beat AND never reuse any earlier beat in a Short
        if prim not in ALL_PRIMITIVES or prim == prev_prim or (not is_long and prim in used_prims):
            candidates = [p for p in prefs if p != prev_prim and p not in used_prims] or [p for p in ALL_PRIMITIVES if p != prev_prim]
            prim = candidates[(idx - 1) % len(candidates)]
        prev_prim = prim
        used_prims.add(prim)

        tts_chunks = [str(c).strip() for c in (sc.get("tts_chunks") or []) if str(c).strip()]
        cap_chunks = [str(c).strip() for c in (sc.get("caption_chunks_hinglish") or []) if str(c).strip()]
        if not tts_chunks:
            tts_chunks = [f"{topic}।" if idx == 1 else context[:90]]
        while len(cap_chunks) < len(tts_chunks):
            cap_chunks.append(tts_chunks[len(cap_chunks)])
        cap_chunks = cap_chunks[: len(tts_chunks)]

        spec = dict(sc.get("visual_spec") or {})
        if measured_data and idx in (2, 3) and measured_data.get("metrics"):
            spec["bars"] = [
                {"label": m["label"], "value": m["value"], "color": "error" if i == 1 else ("success" if i == len(measured_data["metrics"]) - 1 else "accent")}
                for i, m in enumerate(measured_data["metrics"])
            ]
            if "delta_from" in measured_data:
                spec["metric_from"] = measured_data["delta_from"]
                spec["metric_to"] = measured_data["delta_to"]
                spec["metric_unit"] = "%"
                spec["metric_label"] = measured_data["badge"]
            is_illustrative = False
        else:
            is_illustrative = bool(sc.get("illustrative", True))

        if idx == 2 and playwright_capture_path:
            spec["capture_image"] = playwright_capture_path

        sanitized_scenes.append(
            {
                "id": f"scene_{idx:02d}",
                "primitive": prim,
                "headline": _strip_bloat(sc.get("headline") or topic, 42),
                "accent_mode": sc.get("accent_mode") if sc.get("accent_mode") in {"accent", "secondary", "success", "warning", "error"} else "accent",
                "broll_key": sc.get("broll_key") if sc.get("broll_key") in {"code_scroll", "cpu_macro", "datacenter", "fiber_optic", "robot_lab"} else broll_cycle[(idx - 1) % len(broll_cycle)],
                "illustrative": is_illustrative,
                "sfx_category": sc.get("sfx_category") or SFX_CATEGORY_FOR_PRIMITIVE.get(prim, "c01_transitions"),
                "tts_chunks": tts_chunks,
                "caption_chunks_hinglish": cap_chunks,
                "visual_spec": spec,
            }
        )

    return {
        "ch_key": ch_key,
        "channel_name": cfg["name"],
        "handle": cfg["handle"],
        "aspect": aspect,
        "palette": palette,
        "title": _strip_bloat(blueprint.get("title") or topic, 88),
        "description": _strip_bloat(blueprint.get("description") or context, 450).replace("<", "(").replace(">", ")"),
        "tags": [str(t)[:40] for t in (blueprint.get("tags") or [cfg["name"], "Hindi", "Shorts"])[:10]],
        "thumb_headline": _strip_bloat(blueprint.get("thumb_headline") or topic, 42),
        "thumb_sub": _strip_bloat(blueprint.get("thumb_sub") or cfg["name"], 38),
        "measured_data_summary": measured_data.get("badge") if measured_data else None,
        "scenes": sanitized_scenes,
    }


def _deterministic_fallback_storyboard(
    ch_key: str,
    topic: str,
    context: str,
    target_scenes: int,
    measured_data: dict[str, Any] | None,
    seed_beats: list[dict[str, Any]] | None,
    prefs: list[str],
) -> dict[str, Any]:
    cfg = CHANNELS[ch_key]
    scenes = []
    if seed_beats:
        for i in range(target_scenes):
            b = seed_beats[i % len(seed_beats)]
            spoken = str(b.get("spoken") or topic).strip()
            head = _strip_bloat(b.get("title_top") or b.get("kicker") or topic, 34) or f"Beat {i+1}"
            caps = b.get("caption_lines")
            cap_txt = str(caps[0] if isinstance(caps, list) and caps else spoken)
            scenes.append(
                {
                    "id": f"scene_{i+1:02d}",
                    "primitive": prefs[i % len(prefs)],
                    "headline": head,
                    "illustrative": measured_data is None,
                    "tts_chunks": [spoken],
                    "caption_chunks_hinglish": [cap_txt],
                    "visual_spec": {
                        "stack_words": (head.upper().split()[:4] or ["WATCH", "THIS", "NOW"]),
                        "quote_text": spoken[:110],
                        "checklist_items": [head, cap_txt[:42], f"{cfg['name']} Insight"],
                        "metric_from": 0,
                        "metric_to": 96 if measured_data is None else int(measured_data["metrics"][0]["value"]),
                        "metric_unit": "%",
                        "metric_label": "Measured Run" if measured_data else "Illustrative Example",
                        "nodes": ["Hook", "Mechanism", "Proof", "Takeaway"],
                        "formula": str(b.get("formula_box") or "v = u + at | E = mc²"),
                        "sanskrit_verse": spoken if ch_key == "ch5_dharma" else "",
                        "padapatha": cap_txt if ch_key == "ch5_dharma" else "",
                    },
                }
            )
    else:
        for i in range(target_scenes):
            scenes.append(
                {
                    "id": f"scene_{i+1:02d}",
                    "primitive": prefs[i % len(prefs)],
                    "headline": _strip_bloat(topic if i == 0 else f"Key Insight {i+1}", 30),
                    "illustrative": measured_data is None,
                    "tts_chunks": [f"{topic}।" if i == 0 else f"{context[:100]}।"],
                    "caption_chunks_hinglish": [f"{topic}" if i == 0 else context[:100]],
                    "visual_spec": {"nodes": ["Input", "Director", "Render", "QA Pass"], "stack_words": ["NEW", "SYSTEM", "LIVE"]},
                }
            )
    return {"title": f"{topic} | {cfg['name']}", "description": context or topic, "tags": [cfg["name"], "Hindi", "Shorts"], "scenes": scenes}
