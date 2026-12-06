# -*- coding: utf-8 -*-
"""Live free-source fetchers (RSS, HN, Dev.to, Wikimedia) + verified Rigveda & EDU banks."""
import json
import os
import random
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from googleapiclient.discovery import build
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

from config import CHANNELS, STATE_DIR, resolve_token_path

STATE_FILE = STATE_DIR / "series_state.json"
RIGVEDA_BANK_FILE = STATE_DIR / "rigveda_bank.json"

EDU_CURATED_TOPICS = [
    {
        "topic": "Lightning Flash vs Thunder Sound Delay",
        "img_query": "lightning thunderstorm sky",
        "fact": "Light travels at ~3 x 10^8 m/s while sound travels in air at ~343 m/s (at 20 C); every 3 seconds gap ~ 1 km distance.",
        "formula": "d = v_sound x delta_t (v ≈ 343 m/s)",
        "bars": [("Light Speed", "300,000 km/s", 100), ("Sound Speed", "0.343 km/s", 12)],
        "exam": "NCERT Class 9 & 11 Waves",
    },
    {
        "topic": "Why Ice Floats on Water (Anomalous Expansion)",
        "img_query": "iceberg ocean water",
        "fact": "Hydrogen bonding forms an open hexagonal crystal lattice below 4 C; ice density (~0.917 g/cm3) is ~9% less than liquid water (1.00 g/cm3).",
        "formula": "Buoyant Fraction = rho_ice / rho_water ≈ 91.7%",
        "bars": [("Liquid Water (4 C)", "1.000 g/cm3", 92), ("Solid Ice (0 C)", "0.917 g/cm3", 84)],
        "exam": "NCERT Thermal Properties / JEE",
    },
    {
        "topic": "Total Internal Reflection in Optical Fiber & Diamonds",
        "img_query": "optical fiber light glowing",
        "fact": "When light travels from denser to rarer medium above critical angle theta_c (sin theta_c = n2/n1), 100% reflects inside with near-zero loss; diamond n ≈ 2.42 gives theta_c ≈ 24.4 deg.",
        "formula": "sin(theta_c) = 1 / n (Diamond ≈ 24.4°)",
        "bars": [("Water (n=1.33)", "48.8° Critical", 85), ("Diamond (n=2.42)", "24.4° Critical", 42)],
        "exam": "NCERT Class 12 Ray Optics / NEET",
    },
    {
        "topic": "Why Pressure Cooker Cooks Faster at High Altitude",
        "img_query": "boiling water steam kitchen",
        "fact": "Sealed steam raises pressure inside above 1 atm, pushing water boiling point from 100 C up to ~121 C so chemical cooking reactions accelerate exponentially.",
        "formula": "Higher Vapor Pressure => Boiling Point ~121°C",
        "bars": [("Mountain Open Pot", "~85°C Boil", 55), ("Pressure Cooker", "~121°C Boil", 95)],
        "exam": "JEE Thermodynamics / Clausius-Clapeyron",
    },
    {
        "topic": "Why Stars Twinkle But Planets Do Not",
        "img_query": "milky way starry night sky",
        "fact": "Stars act as distant point sources of light distorted rapidly by shifting atmospheric refractive index layers; planets subtend wider angular disks so distortions average out.",
        "formula": "Point Source + Atmospheric Refraction => Scintillation",
        "bars": [("Star (Point Disk)", "Sharp Intensity Flip", 92), ("Planet (Extended Disk)", "Averaged Steady Light", 28)],
        "exam": "NCERT Class 10 Human Eye & Optics",
    },
]

SHERU_MORAL_THEMES = [
    ("Tara Aur Rocky Robot Ki Chaand Yatra (Space Wonder)", "Curious little Tara builds a cardboard-and-starlight mini rocket with Rocky Robot to learn why the moon changes shapes and how sharing curiosity makes big dreams fly."),
    ("Chhote Sheru Aur Guddu Bandar Ka Sabr (Jungle Adventure)", "Guddu impatiently plucks unripe mangoes while Chhote Sheru cares for the tree until sweet golden mangoes ripen for everyone."),
    ("Tinku Kachhua Aur Chalak Lomdi Ki Paheli (Clever Fable)", "A sly fox tries to trick forest friends over the river bridge, until calm Tinku Kachhua solves the riddle using smart observation instead of panic."),
    ("Cheeku Tota Aur Jugnuon Ka Khoya Raasta (Bedtime Magic)", "Little Cheeku loses his nest path at dusk, and gentle fireflies guide him home safely while teaching why darkness helps stars and nature rest."),
    ("Golu Haathi Ka Jadoo Beej Aur Baarish (Eco Mystery)", "Golu Haathi wonders where giant banyan trees come from; Chintu squirrel shows how one tiny seed plus patience, soil, and raindrops grows a whole forest."),
    ("Meenu Billi Aur Ghumte Taaron Ka Sawaal (Science Mystery)", "Meenu Billi stays puzzled why shadows shrink at noon and grow long at evening, until friends act out a playful torch-and-ball earth spin game."),
    ("Rocky Robot Aur Paani Bachao Mission (Teamwork & Kindness)", "When the meadow pond runs low in summer, Rocky Robot, Chhote Sheru, and Golu Haathi team up to fix leaking stones and save every drop."),
]


def check_internet(timeout: float = 6.0) -> bool:
    for url in ("https://www.google.com/generate_204", "https://api.github.com/zen", "https://www.googleapis.com/discovery/v1/apis"):
        try:
            req = urllib.request.Request(url, method="GET", headers={"User-Agent": "T4G-Autopilot/1.0"})
            with urllib.request.urlopen(req, timeout=timeout):
                return True
        except urllib.error.HTTPError:
            # Any HTTP status from remote server proves network connectivity works
            return True
        except Exception:
            continue
    return False


def _fetch_json(url: str, timeout: float = 10.0):
    req = urllib.request.Request(url, headers={"User-Agent": "T4G-Autopilot/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _fetch_rss(url: str, limit: int = 8, timeout: float = 10.0) -> list[dict]:
    req = urllib.request.Request(url, headers={"User-Agent": "T4G-Autopilot/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    root = ET.fromstring(raw)
    items = []
    for item in root.findall(".//item")[:limit]:
        title = (item.findtext("title") or "").strip()
        desc = (item.findtext("description") or "").strip()
        link = (item.findtext("link") or "").strip()
        # Strip basic HTML tags from RSS summary
        import re
        desc = re.sub(r"<[^>]+>", " ", desc)
        desc = re.sub(r"\s+", " ", desc).strip()[:320]
        if title:
            items.append({"title": title, "summary": desc, "url": link})
    return items


def fetch_tech_news_candidates() -> list[dict]:
    """Fetch live breaking AI/tech/cyber news from free public feeds (no API key needed)."""
    out = []
    feeds = [
        "https://techcrunch.com/category/artificial-intelligence/feed/",
        "https://feeds.arstechnica.com/arstechnica/technology-lab",
        "https://thehackernews.com/feeds/posts/default?alt=rss",
    ]
    for url in feeds:
        try:
            out.extend(_fetch_rss(url, limit=8))
        except Exception as e:
            print(f"  RSS skip ({url}): {e}")
    # Also fetch top Hacker News stories
    try:
        ids = _fetch_json("https://hacker-news.firebaseio.com/v0/topstories.json")[:18]
        for sid in ids[:12]:
            st = _fetch_json(f"https://hacker-news.firebaseio.com/v0/item/{sid}.json")
            if st and st.get("title"):
                out.append({"title": st["title"], "summary": f"HN score {st.get('score', 0)}", "url": st.get("url", "")})
    except Exception as e:
        print(f"  HN skip: {e}")
    return out


def fetch_dev_tools_candidates() -> list[dict]:
    """Fetch live developer tools, CLI, LLM harnesses, and GitHub/Dev.to releases."""
    out = []
    try:
        articles = _fetch_json("https://dev.to/api/articles?tag=ai&top=3&per_page=15")
        for a in articles:
            out.append({"title": a.get("title", ""), "summary": a.get("description", "")[:280], "url": a.get("url", "")})
    except Exception as e:
        print(f"  Dev.to skip: {e}")
    try:
        ids = _fetch_json("https://hacker-news.firebaseio.com/v0/showstories.json")[:16]
        for sid in ids[:12]:
            st = _fetch_json(f"https://hacker-news.firebaseio.com/v0/item/{sid}.json")
            if st and st.get("title"):
                out.append({"title": st["title"], "summary": f"Show HN ({st.get('score', 0)} pts)", "url": st.get("url", "")})
    except Exception as e:
        print(f"  Show HN skip: {e}")
    return out


def fetch_recent_yt_titles(ch_key: str) -> list[str]:
    """Fetch recent uploaded titles directly from YouTube channel so nothing ever repeats."""
    cfg = CHANNELS[ch_key]
    tok_path = resolve_token_path(cfg["token_file"], cfg.get("fallback_token"))
    if not tok_path.exists():
        return []
    try:
        creds = Credentials.from_authorized_user_file(str(tok_path))
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            tok_path.write_text(creds.to_json(), encoding="utf-8")
        yt = build("youtube", "v3", credentials=creds)
        ch = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]
        pl = ch["contentDetails"]["relatedPlaylists"]["uploads"]
        items = yt.playlistItems().list(part="snippet", playlistId=pl, maxResults=45).execute().get("items", [])
        return [it["snippet"]["title"] for it in items]
    except Exception as e:
        print(f"  YT history skip ({ch_key}): {e}")
        return []


def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"next_dharma_day": 5, "completed_days": [1, 2, 3, 4], "edu_topic_index": 0, "sheru_topic_index": 0, "recent_topics": {}}


def save_state(state: dict) -> None:
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def get_next_dharma_verse(state: dict) -> dict:
    bank = json.loads(RIGVEDA_BANK_FILE.read_text(encoding="utf-8"))
    day = int(state.get("next_dharma_day", 5))
    for entry in bank:
        if entry["day"] == day:
            return entry
    # Day 19+: automatically step sequentially into Rigveda Mandala 1 Sukta 3+ without ever repeating past verses
    offset = max(1, day - 18)
    sukta = 3 + ((offset - 1) // 9)
    mantra = ((offset - 1) % 9) + 1
    return {
        "day": day,
        "ref": f"Rigveda 1.{sukta}.{mantra}",
        "rishi": "Madhucchandas Vaishvamitra",
        "devata": "Aśvins / Indra / Viśvedevas (Vedic Tradition)",
        "chhandas": "Gayatri / Vedic Meter",
        "dynamic": True,
    }


def _download_valid_image(url: str, dest_path: Path, timeout: float = 14.0) -> Path | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "T4G-Autopilot/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
        if len(data) >= 22_000 and data[:3] in (b"\xff\xd8\xff", b"\x89PN"):
            dest_path.write_bytes(data)
            return dest_path
    except Exception:
        pass
    return None


def fetch_wikimedia_image(query: str, dest_path: Path, used_urls: set[str] | None = None) -> tuple[Path | None, str | None]:
    """Download an unused high-res CC image from Wikimedia Commons API (no key required)."""
    used = used_urls if used_urls is not None else set()
    try:
        q = urllib.parse.quote(query)
        url = f"https://commons.wikimedia.org/w/api.php?action=query&generator=search&gsrnamespace=6&gsrsearch={q}&gsrlimit=20&prop=imageinfo&iiprop=url|mime|size&format=json"
        data = _fetch_json(url, timeout=8.0)
        pages = list((data.get("query") or {}).get("pages", {}).values())
        for p in pages:
            info = (p.get("imageinfo") or [{}])[0]
            mime = info.get("mime", "")
            w, h = info.get("width", 0), info.get("height", 0)
            img_url = info.get("url", "")
            if mime in ("image/jpeg", "image/png") and w >= 640 and h >= 480 and img_url and img_url not in used:
                saved = _download_valid_image(img_url, dest_path)
                if saved:
                    used.add(img_url)
                    return saved, img_url
    except Exception:
        pass
    return None, None


def fetch_openverse_image(query: str, dest_path: Path, used_urls: set[str] | None = None) -> tuple[Path | None, str | None]:
    """Download an unused high-res CC image from Openverse public API (no key required)."""
    used = used_urls if used_urls is not None else set()
    try:
        q = urllib.parse.quote(query)
        url = f"https://api.openverse.org/v1/images/?q={q}&page_size=20"
        data = _fetch_json(url, timeout=10.0)
        for item in data.get("results") or []:
            img_url = item.get("url") or ""
            w, h = int(item.get("width") or 0), int(item.get("height") or 0)
            if not img_url or img_url in used:
                continue
            if w and h and (w < 500 or h < 500):
                continue
            saved = _download_valid_image(img_url, dest_path)
            if saved:
                used.add(img_url)
                return saved, img_url
    except Exception:
        pass
    return None, None


def fetch_stock_photo(query: str, dest_path: Path, used_urls: set[str] | None = None) -> tuple[Path | None, str | None]:
    """Optional free portrait stock B-roll photo via Pexels / Pixabay when API keys are configured."""
    used = used_urls if used_urls is not None else set()
    pexels_key = os.environ.get("PEXELS_API_KEY", "").strip()
    if pexels_key:
        try:
            q = urllib.parse.quote(query)
            req = urllib.request.Request(
                f"https://api.pexels.com/v1/search?query={q}&orientation=portrait&per_page=8",
                headers={"Authorization": pexels_key, "User-Agent": "T4G-Autopilot/1.0"},
            )
            with urllib.request.urlopen(req, timeout=10.0) as r:
                data = json.loads(r.read().decode("utf-8"))
            for ph in data.get("photos") or []:
                img_url = (ph.get("src") or {}).get("large2x") or (ph.get("src") or {}).get("large") or ""
                if img_url and img_url not in used:
                    saved = _download_valid_image(img_url, dest_path)
                    if saved:
                        used.add(img_url)
                        return saved, img_url
        except Exception:
            pass
    pixabay_key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if pixabay_key:
        try:
            q = urllib.parse.quote(query)
            data = _fetch_json(
                f"https://pixabay.com/api/?key={urllib.parse.quote(pixabay_key)}&q={q}&image_type=photo&orientation=vertical&safesearch=true&per_page=8",
                timeout=10.0,
            )
            for hit in data.get("hits") or []:
                img_url = hit.get("largeImageURL") or hit.get("webformatURL") or ""
                if img_url and img_url not in used:
                    saved = _download_valid_image(img_url, dest_path)
                    if saved:
                        used.add(img_url)
                        return saved, img_url
        except Exception:
            pass
    return None, None
