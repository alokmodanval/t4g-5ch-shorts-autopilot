# -*- coding: utf-8 -*-
"""Portable cross-platform 5-Channel Studio Config (Windows E:/ & Ubuntu GitHub Actions)."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any

STUDIO_ROOT = Path(__file__).resolve().parent
REPO_ROOT = STUDIO_ROOT.parent
ASSETS_DIR = STUDIO_ROOT / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
BROLL_DIR = ASSETS_DIR / "broll"
SFX_DIR = ASSETS_DIR / "sound_effects"
DESIGN_RECIPES_PATH = ASSETS_DIR / "_design_recipes.json"
TIMELINE_VIEW_PY = STUDIO_ROOT / "timeline_view.py"

# Keep Windows heavy caches on E:\ if available; on Linux/CI keep under workspace/cache
if os.name == "nt" and Path(r"E:\ai-video-toolkit").exists():
    CACHE_ROOT = Path(r"E:\ai-video-toolkit\cache")
    RUNS_ROOT = Path(r"E:\ai-video-toolkit\studio_runs")
else:
    CACHE_ROOT = REPO_ROOT / "output" / ".cache"
    RUNS_ROOT = REPO_ROOT / "output" / "studio_runs"

TMP_CACHE = CACHE_ROOT / "tmp"
for _d in (CACHE_ROOT, TMP_CACHE, RUNS_ROOT):
    _d.mkdir(parents=True, exist_ok=True)

os.environ.setdefault("TMP", str(TMP_CACHE))
os.environ.setdefault("TEMP", str(TMP_CACHE))
os.environ.setdefault("TMPDIR", str(TMP_CACHE))

DEFAULT_VOICE = "en-in-storyteller-11"
REELS_KV_MAX_BYTES = 24 * 1024 * 1024
REELS_TARGET_SAFE_BYTES = 22 * 1024 * 1024


def get_ffmpeg() -> str:
    env_bin = os.environ.get("FFMPEG_BIN", "").strip()
    if env_bin and os.path.exists(env_bin):
        return env_bin
    for cand in (
        r"C:\Users\alok\AppData\Local\Programs\ffmpeg\bin\ffmpeg.exe",
        r"C:\Users\alok\.gemini\antigravity\scratch\Tools4Genz_Promotion\project_files\ffmpeg.exe",
    ):
        if os.path.exists(cand):
            return cand
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise RuntimeError("ffmpeg binary not found")


def get_ffprobe() -> str:
    ff = Path(get_ffmpeg())
    fp = ff.with_name("ffprobe.exe" if ff.name.lower().endswith(".exe") else "ffprobe")
    if fp.exists():
        return str(fp)
    found = shutil.which("ffprobe")
    if found:
        return found
    raise RuntimeError("ffprobe binary not found")


def get_chrome_exe() -> str | None:
    env_c = os.environ.get("CHROME_EXECUTABLE", "").strip()
    if env_c and os.path.exists(env_c):
        return env_c
    if os.name == "nt":
        for cand in (
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        ):
            if os.path.exists(cand):
                return cand
    for cand in ("google-chrome", "chromium", "chromium-browser"):
        found = shutil.which(cand)
        if found:
            return found
    return None


def get_gemini_api_key() -> str:
    key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()
    if key:
        return key
    for env_path in (
        REPO_ROOT / ".env",
        Path(r"E:\Tools4Genz\reels-automation\.env"),
        Path(r"C:\Users\alok\.gemini\antigravity\scratch\Tools4Genz_Promotion\.env"),
    ):
        if env_path.exists():
            for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                s = line.strip()
                if s.startswith(("GEMINI_API_KEY=", "GOOGLE_API_KEY=")):
                    val = s.split("=", 1)[1].strip().strip('"').strip("'")
                    if val:
                        return val
    raise RuntimeError("GEMINI_API_KEY not found in env or .env")


def load_palette_library() -> dict[str, dict[str, Any]]:
    """Return dark documentary + d01..d10 architectural light/dark palettes."""
    palettes: dict[str, dict[str, Any]] = {
        "dark_doc": {
            "id": "dark_doc",
            "name": "Tools4GenZ Documentary Dark",
            "mode": "dark",
            "bgPrimary": "#080B14",
            "bgSecondary": "#111827",
            "cardBg": "rgba(17, 24, 39, 0.88)",
            "cardBorder": "rgba(248, 250, 252, 0.14)",
            "gridLine": "rgba(248, 250, 252, 0.045)",
            "text": "#F8FAFC",
            "textMuted": "#94A3B8",
            "accent": "#00E5FF",
            "secondary": "#8B5CF6",
            "success": "#22C55E",
            "warning": "#F59E0B",
            "error": "#FF4757",
        },
        "sacred_obsidian": {
            "id": "sacred_obsidian",
            "name": "Vedic Amber Sanctuary",
            "mode": "dark",
            "bgPrimary": "#140B06",
            "bgSecondary": "#24140A",
            "cardBg": "rgba(38, 21, 10, 0.90)",
            "cardBorder": "rgba(251, 191, 36, 0.25)",
            "gridLine": "rgba(251, 191, 36, 0.05)",
            "text": "#FFFBEB",
            "textMuted": "#FDE68A",
            "accent": "#F59E0B",
            "secondary": "#FB7185",
            "success": "#34D399",
            "warning": "#FBBF24",
            "error": "#F87171",
        },
        "kids_starlight": {
            "id": "kids_starlight",
            "name": "Storybook Twilight",
            "mode": "dark",
            "bgPrimary": "#0B162C",
            "bgSecondary": "#162A4C",
            "cardBg": "rgba(20, 38, 70, 0.88)",
            "cardBorder": "rgba(251, 191, 36, 0.24)",
            "gridLine": "rgba(255, 255, 255, 0.04)",
            "text": "#F8FAFC",
            "textMuted": "#BAE6FD",
            "accent": "#FBBF24",
            "secondary": "#34D399",
            "success": "#22C55E",
            "warning": "#FB923C",
            "error": "#FB7185",
        },
    }
    if not DESIGN_RECIPES_PATH.exists():
        return palettes

    recipes = json.loads(DESIGN_RECIPES_PATH.read_text(encoding="utf-8"))
    defaults = {
        "d01_braun_swiss_orange": ("#F3F4F7", "#FFFFFF", "#11151C", "#646B78", "#FF5500", "#0F172A", "rgba(17,21,28,0.065)"),
        "d02_vercel_blueprint_cobalt": ("#FAFAFA", "#FFFFFF", "#09090B", "#71717A", "#0055FF", "#059669", "rgba(9,9,11,0.05)"),
        "d03_warm_editorial_paper": ("#FBF8F3", "#FFFDF9", "#1C1917", "#78716C", "#D94E28", "#92400E", "rgba(28,25,23,0.055)"),
        "d04_frosted_ice_glass": ("#EEF4FA", "rgba(255,255,255,0.90)", "#0F172A", "#64748B", "#FF5A1F", "#0284C7", "rgba(15,23,42,0.06)"),
        "d05_neo_brutalist_zine": ("#F7F7F2", "#FFFFFF", "#111111", "#475569", "#059669", "#F59E0B", "rgba(17,17,17,0.10)"),
        "d06_cad_cyanotype_light": ("#F3F8FC", "#FFFFFF", "#0C2338", "#475569", "#0284C7", "#F59E0B", "rgba(2,132,199,0.09)"),
        "d07_emerald_quant_telemetry": ("#F8FAFC", "#FFFFFF", "#0F172A", "#64748B", "#059669", "#0284C7", "rgba(15,23,42,0.055)"),
        "d08_swiss_kinetic_limestone": ("#F2F2EE", "#FFFFFF", "#111111", "#6B7280", "#E62E2D", "#111111", "rgba(17,17,17,0.075)"),
        "d09_macos_ide_indigo": ("#F4F5FB", "#FFFFFF", "#1E1B4B", "#64748B", "#4F46E5", "#059669", "rgba(79,70,229,0.09)"),
    }
    for key, spec in recipes.get("directions", {}).items():
        if key not in defaults:
            continue
        bg, card, txt, muted, acc, sec, grid = defaults[key]
        palettes[key] = {
            "id": key,
            "name": spec.get("name", key),
            "mode": "light",
            "bgPrimary": bg,
            "bgSecondary": card,
            "cardBg": card,
            "cardBorder": "rgba(15, 23, 42, 0.14)",
            "gridLine": grid,
            "text": txt,
            "textMuted": muted,
            "accent": acc,
            "secondary": sec,
            "success": "#16A34A",
            "warning": "#D97706",
            "error": "#DC2626",
        }
    return palettes


def list_curated_sfx() -> dict[str, list[Path]]:
    grouped: dict[str, list[Path]] = {}
    if not SFX_DIR.exists():
        return grouped
    for wav in sorted(SFX_DIR.glob("*.wav")):
        if wav.name.startswith("._"):
            continue
        prefix = wav.name.split("__", 1)[0]
        grouped.setdefault(prefix, []).append(wav)
    return grouped


CHANNELS: dict[str, dict[str, Any]] = {
    "ch1_t4g": {
        "name": "T4G",
        "handle": "@t4g_tech_news",
        "language": "hinglish",
        "formats": ["9x16"],
        "voice": DEFAULT_VOICE,
        "voice_style": "Crisp, energetic Indian tech news narrator speaking natural Hinglish, zero robotic tone.",
        "palette_pool": ["dark_doc", "d01_braun_swiss_orange", "d02_vercel_blueprint_cobalt", "d08_swiss_kinetic_limestone"],
        "bgm_profile": "tech_pulse",
        "niche": "Breaking Tech, AI & Cybersecurity News (Hinglish)",
        "default_broll": ["datacenter", "cpu_macro", "fiber_optic"],
        "highlight_terms": ["ai", "gpu", "cpu", "chip", "security", "cloud", "model", "data", "leak", "agent"],
    },
    "ch2_tools4genz": {
        "name": "Tools4genz",
        "handle": "@tools4genz",
        "language": "hinglish",
        "formats": ["9x16", "16x9"],
        "voice": DEFAULT_VOICE,
        "voice_style": "Sharp young Indian AI developer storyteller speaking Hinglish with natural pauses.",
        "palette_pool": ["dark_doc", "d02_vercel_blueprint_cobalt", "d05_neo_brutalist_zine", "d07_emerald_quant_telemetry", "d09_macos_ide_indigo"],
        "bgm_profile": "synth_documentary",
        "niche": "AI Developer Tools, Tech Engineering & Coding Workflows (Hinglish)",
        "default_broll": ["code_scroll", "robot_lab", "cpu_macro", "datacenter"],
        "highlight_terms": ["ai", "agent", "python", "api", "git", "code", "workflow", "tools4genz", "neural", "model", "tokens"],
    },
    "ch3_edu": {
        "name": "T4G Education",
        "handle": "@T4G_Education",
        "language": "hinglish",
        "formats": ["9x16", "16x9"],
        "voice": DEFAULT_VOICE,
        "voice_style": "Enthusiastic Indian Science & Physics mentor explaining formulas intuitively in Hinglish.",
        "palette_pool": ["d06_cad_cyanotype_light", "d03_warm_editorial_paper", "dark_doc", "d04_frosted_ice_glass"],
        "bgm_profile": "edu_ambient",
        "niche": "NCERT Science, Einstein Laws, Atoms, Trigonometry, Physics & Math (Hinglish)",
        "default_broll": ["fiber_optic", "cpu_macro"],
        "highlight_terms": ["physics", "einstein", "atom", "energy", "quantum", "gravity", "trigonometry", "force", "formula", "ncert"],
    },
    "ch4_sheru": {
        "name": "T4G Kids",
        "handle": "@thesheruverse",
        "language": "hindi",
        "formats": ["9x16"],
        "voice": DEFAULT_VOICE,
        "voice_style": "Warm, expressive Indian storyteller narrating vivid adventure stories in natural conversational Hindi.",
        "palette_pool": ["kids_starlight", "d03_warm_editorial_paper", "d04_frosted_ice_glass", "d05_neo_brutalist_zine"],
        "bgm_profile": "warm_wonder",
        "niche": "Engaging Family, Youth & Kids Hindi Adventure Stories (For All Ages)",
        "default_broll": ["robot_lab"],
        "highlight_terms": ["sheru", "magic", "echo", "courage", "mystery", "secret", "adventure"],
    },
    "ch5_dharma": {
        "name": "T4G Dharma",
        "handle": "@T4G_Dharma",
        "language": "hindi",
        "formats": ["9x16"],
        "voice": DEFAULT_VOICE,
        "voice_style": "Dignified warm Indian narrator pronouncing Sanskrit Rigveda mantras reverently with modern Hindi meaning.",
        "palette_pool": ["sacred_obsidian", "d03_warm_editorial_paper", "d08_swiss_kinetic_limestone"],
        "bgm_profile": "vedic_tanpura",
        "niche": "Authentic Line-by-Line Rigveda Series in GenZ Language with Verified Bhashyas",
        "default_broll": ["fiber_optic"],
        "highlight_terms": ["rigveda", "mantra", "agni", "indra", "ashwins", "padapatha", "sayana", "dayananda", "vedic"],
    },
}
