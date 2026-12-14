# -*- coding: utf-8 -*-
"""Cross-platform configuration for T4G 5-Channel Zero-Token Shorts Autopilot."""
import os
import shutil
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
STATE_DIR = BASE_DIR / "state"
OUTPUT_DIR = BASE_DIR / "output"
CUSTOM_DROPS_DIR = BASE_DIR / "custom_drops"

for _d in (STATE_DIR, OUTPUT_DIR, CUSTOM_DROPS_DIR):
    _d.mkdir(parents=True, exist_ok=True)


def get_ffmpeg() -> str:
    env_bin = os.environ.get("FFMPEG_BIN")
    if env_bin and os.path.exists(env_bin):
        return env_bin
    win_local = r"C:\Users\alok\.gemini\antigravity\scratch\Tools4Genz_Promotion\project_files\ffmpeg.exe"
    if os.path.exists(win_local):
        return win_local
    which = shutil.which("ffmpeg")
    if which:
        return which
    raise RuntimeError("ffmpeg binary not found in FFMPEG_BIN or PATH")


def get_chrome_exe() -> str | None:
    if os.name == "nt":
        win_chrome = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
        if os.path.exists(win_chrome):
            return win_chrome
    for cand in ("google-chrome", "chromium", "chromium-browser"):
        p = shutil.which(cand)
        if p:
            return p
    return None


def get_gemini_api_key() -> str:
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if key:
        return key
    for env_path in (
        BASE_DIR / ".env",
        Path(r"C:\Users\alok\.gemini\antigravity\scratch\Tools4Genz_Promotion\.env"),
    ):
        if env_path.exists():
            for line in env_path.read_text(encoding="utf-8").splitlines():
                s = line.strip()
                if s.startswith(("GEMINI_API_KEY=", "GOOGLE_API_KEY=")):
                    return s.split("=", 1)[1].strip().strip('"').strip("'")
    raise RuntimeError("GEMINI_API_KEY not configured in environment or .env")


def resolve_token_path(token_filename: str, fallback_rel: str | None = None) -> Path:
    """Resolve YouTube OAuth token cleanly on both GitHub Actions (secrets/) and local Windows."""
    local_secrets = BASE_DIR / "secrets" / token_filename
    if local_secrets.exists():
        return local_secrets
    win_tok = Path(r"C:\Users\alok\.gemini\antigravity\scratch\Tools4Genz_Promotion") / token_filename
    if win_tok.exists():
        return win_tok
    if fallback_rel:
        fb = Path(fallback_rel)
        if fb.exists():
            return fb
    return local_secrets


ASS_FONT = "Nirmala UI" if os.name == "nt" else "Noto Sans"

CHANNELS = {
    "ch1_t4g": {
        "name": "T4G",
        "handle": "@t4g_tech_news",
        "expected_id": "UCQdBhibhVftikYq_cAmUPQw",
        "token_file": "token_t4g_news.json",
        "category_id": "28",
        "made_for_kids": False,
        "voice": "Charon",
        "atempo": 1.03,
        "tts_models": ["gemini-2.5-flash-preview-tts", "gemini-3.1-flash-tts-preview", "gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"],
        "bgm": ASSETS_DIR / "audio" / "future_bass_track.mp3",
        "bgm_vol": 0.070,
        "visual_dir": ASSETS_DIR / "visuals" / "tech",
        "accent": "#38BDF8",
        "secondary": "#EF4444",
        "brand_pill": "T4G TECH NEWS",
        "pill_bg": "linear-gradient(135deg,#2563EB,#EF4444)",
        "niche": "Breaking Tech, AI & Cybersecurity News (Hinglish)",
    },
    "ch2_tools4genz": {
        "name": "Tools4genz",
        "handle": "@tools4genz",
        "expected_id": "UCgGYg_jH1_R8RG6JpAGcSxg",
        "token_file": "token_tools4genz.json",
        "category_id": "28",
        "made_for_kids": False,
        "voice": "Puck",
        "atempo": 1.03,
        "tts_models": ["gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts", "gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"],
        "bgm": ASSETS_DIR / "audio" / "future_bass_track.mp3",
        "bgm_vol": 0.068,
        "visual_dir": ASSETS_DIR / "visuals" / "dev",
        "accent": "#10B981",
        "secondary": "#06B6D4",
        "brand_pill": "TOOLS4GENZ",
        "pill_bg": "linear-gradient(135deg,#059669,#06B6D4)",
        "long_form_enabled": False,
        "niche": "AI Developer Tools, Tech Education Series & Coding Workflows (Hinglish)",
    },
    "ch3_edu": {
        "name": "T4G Education",
        "handle": "@T4G_Education",
        "expected_id": "UC1jsdsj36-1c2KOotPNE8ug",
        "token_file": "token_social_media_trending.json",
        "category_id": "27",
        "made_for_kids": False,
        "voice": "Zephyr",
        "atempo": 1.02,
        "tts_models": ["gemini-3.8-flash-tts", "gemini-2.5-flash-preview-tts", "gemini-3.1-flash-tts-preview", "gemini-3.8-flash-lite-tts"],
        "bgm": ASSETS_DIR / "audio" / "corporate_tech_theme.mp3",
        "bgm_vol": 0.056,
        "visual_dir": ASSETS_DIR / "visuals" / "edu",
        "accent": "#38BDF8",
        "secondary": "#F97316",
        "brand_pill": "T4G EDUCATION",
        "pill_bg": "linear-gradient(135deg,#2563EB,#38BDF8)",
        "long_form_enabled": False,
        "niche": "NCERT Chapters, Einstein Laws, Atoms, Trigonometry, Physics & Math Series (Hinglish)",
    },
    "ch4_sheru": {
        "name": "T4G Kids",
        "handle": "@thesheruverse...123",
        "expected_id": "UC7rA7dgEeY0k9FtxtITmnqg",
        "token_file": "token_therichestmansheru.json",
        "fallback_token": r"C:\Users\alok\.gemini\antigravity\scratch\SheruBhai_Viral\token_sherubhai.json",
        "category_id": "1",
        "made_for_kids": False,
        "voice": "Leda",
        "atempo": 1.02,
        "tts_models": ["gemini-2.5-flash-preview-tts", "gemini-3.8-flash-tts", "gemini-3.1-flash-tts-preview", "gemini-3.8-flash-lite-tts"],
        "bgm": ASSETS_DIR / "audio" / "kids_garden_melody.wav",
        "bgm_vol": 0.140,
        "visual_dir": ASSETS_DIR / "visuals" / "sheru",
        "accent": "#FBBF24",
        "secondary": "#34D399",
        "brand_pill": "T4G KIDS",
        "pill_bg": "linear-gradient(135deg,#F59E0B,#EF4444)",
        "niche": "Engaging Family, Youth & Kids Hindi Stories (Adventure, Sci-Fi, Fables & Deeper Morals - For All Ages)",
    },
    "ch5_dharma": {
        "name": "T4G Dharma",
        "handle": "@T4G_Dharma",
        "expected_id": "UC0-FWywCmlke4jVK9NzNvHg",
        "token_file": "token_subhashchandran-21.json",
        "category_id": "27",
        "made_for_kids": False,
        "voice": "Puck",
        "atempo": 1.01,
        "tts_models": ["gemini-2.5-flash-preview-tts", "gemini-3.1-flash-tts-preview", "gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"],
        "bgm": ASSETS_DIR / "audio" / "tanpura_sa_pa_drone.wav",
        "bgm_vol": 0.075,
        "visual_dir": ASSETS_DIR / "visuals" / "dharma",
        "accent": "#FBBF24",
        "secondary": "#FB923C",
        "brand_pill": "T4G DHARMA",
        "pill_bg": "linear-gradient(135deg,#D97706,#F59E0B)",
        "niche": "Authentic Line-by-Line Rigveda Series in GenZ Language with Verified Bhashyas",
    },
}

for _k, _cfg in CHANNELS.items():
    (CUSTOM_DROPS_DIR / _k).mkdir(parents=True, exist_ok=True)
