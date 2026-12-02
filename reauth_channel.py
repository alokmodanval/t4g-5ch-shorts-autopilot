# -*- coding: utf-8 -*-
"""1-by-1 Production OAuth re-authorization helper so tokens never expire after 7 days."""
import sys
from pathlib import Path
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from config import CHANNELS, resolve_token_path

sys.stdout.reconfigure(line_buffering=True)

SECRET_FILE = Path(r"C:\Users\alok\.gemini\antigravity\scratch\Tools4Genz_Promotion\client_secret.json")
SCOPES = [
    "https://www.googleapis.com/auth/youtube",
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]


def main():
    ch_arg = sys.argv[1] if len(sys.argv) > 1 else "auto"
    if ch_arg == "auto":
        print("\nAuthorizing ANY remaining channel (auto-matching by YouTube Channel ID)...")
    else:
        cfg = CHANNELS[ch_arg]
        print(f"\nAuthorizing [{ch_arg}] -> Expected Channel: {cfg['name']} ({cfg['handle']}, ID={cfg['expected_id']})")

    flow = InstalledAppFlow.from_client_secrets_file(str(SECRET_FILE), scopes=SCOPES)
    creds = flow.run_local_server(
        port=0,
        prompt="consent",
        access_type="offline",
        open_browser=True,
        timeout_seconds=1800,
    )

    yt = build("youtube", "v3", credentials=creds)
    ch = yt.channels().list(part="snippet", mine=True).execute()["items"][0]
    actual_id = ch["id"]
    actual_title = ch["snippet"]["title"].strip()

    matched_key = None
    for k, c in CHANNELS.items():
        if c["expected_id"] == actual_id:
            matched_key = k
            break

    if ch_arg != "auto" and matched_key != ch_arg:
        cfg = CHANNELS[ch_arg]
        raise RuntimeError(
            f"WRONG CHANNEL SELECTED! Expected {cfg['name']} ({cfg['expected_id']}) but signed into {actual_title} ({actual_id}). Token NOT saved."
        )
    if not matched_key:
        raise RuntimeError(f"Unrecognized channel: {actual_title} ({actual_id})")

    cfg = CHANNELS[matched_key]
    tok_path = resolve_token_path(cfg["token_file"], cfg.get("fallback_token"))
    tok_path.parent.mkdir(parents=True, exist_ok=True)
    tok_path.write_text(creds.to_json(), encoding="utf-8")
    sec_copy = Path(__file__).resolve().parent / "secrets" / cfg["token_file"]
    sec_copy.parent.mkdir(parents=True, exist_ok=True)
    sec_copy.write_text(creds.to_json(), encoding="utf-8")

    print(f"[SAVED PERMANENT TOKEN] {matched_key} -> {actual_title} ({actual_id}) -> {tok_path}")


if __name__ == "__main__":
    main()
