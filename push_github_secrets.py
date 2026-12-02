# -*- coding: utf-8 -*-
"""Safely upload GEMINI_API_KEY and YouTube OAuth tokens to GitHub Actions Secrets via `gh` CLI."""
import os
import subprocess
import sys
from pathlib import Path

from config import get_gemini_api_key, resolve_token_path

SECRET_MAP = {
    "TOKEN_T4G_NEWS": ("token_t4g_news.json", None),
    "TOKEN_TOOLS4GENZ": ("token_tools4genz.json", None),
    "TOKEN_T4G_EDU": ("token_social_media_trending.json", None),
    "TOKEN_SHERU": ("token_therichestmansheru.json", r"C:\Users\alok\.gemini\antigravity\scratch\SheruBhai_Viral\token_sherubhai.json"),
    "TOKEN_T4G_DHARMA": ("token_subhashchandran-21.json", None),
}


def set_secret(name: str, value: str, repo: str | None) -> None:
    cmd = ["gh", "secret", "set", name]
    if repo:
        cmd.extend(["--repo", repo])
    subprocess.run(cmd, input=value, text=True, check=True)
    print(f"  Set secret: {name}")


def main():
    repo = sys.argv[1] if len(sys.argv) > 1 else None
    set_secret("GEMINI_API_KEY", get_gemini_api_key(), repo)
    for sec_name, (fname, fb) in SECRET_MAP.items():
        p = resolve_token_path(fname, fb)
        if not p.exists():
            print(f"  WARNING missing token: {p}")
            continue
        set_secret(sec_name, p.read_text(encoding="utf-8"), repo)
    for opt in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        val = os.environ.get(opt)
        if val:
            set_secret(opt, val, repo)
    print("\nGitHub Secrets sync complete!")


if __name__ == "__main__":
    main()
