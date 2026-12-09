# -*- coding: utf-8 -*-
"""Fault-tolerant YouTube uploader/6AM scheduler + HTML dashboard + Windows/Telegram alerts."""
import hashlib
import html as htmllib
import json
import os
import subprocess
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from config import BASE_DIR, CHANNELS, STATE_DIR, resolve_token_path
from fetch_sources import check_internet

IST = timezone(timedelta(hours=5, minutes=30))
PENDING_FILE = STATE_DIR / "pending_uploads.json"
HISTORY_FILE = STATE_DIR / "history.json"
DASHBOARD_FILE = BASE_DIR / "dashboard.html"


SLOT_TIMES_IST = {
    "morning_7am": (7, 0),
    "noon_12pm": (12, 0),
    "evening_7pm": (19, 0),
    "tonight_10pm": (22, 0),
    "schedule_6am": (6, 0),
}


def compute_slot_publish_utc(publish_mode: str = "morning_7am") -> str:
    if publish_mode in {"immediate", "private_review"}:
        return publish_mode
    hh, mm = SLOT_TIMES_IST.get(publish_mode, (7, 0))
    now_ist = datetime.now(IST)
    target = now_ist.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if now_ist >= target - timedelta(minutes=15):
        target += timedelta(days=1)
    return target.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def compute_next_6am_ist_utc() -> str:
    return compute_slot_publish_utc("schedule_6am")


def _ensure_future_publish_at(publish_at_iso: str) -> str:
    dt = datetime.strptime(publish_at_iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    min_dt = datetime.now(timezone.utc) + timedelta(minutes=12)
    if dt < min_dt:
        return min_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    return publish_at_iso


def load_pending() -> list[dict]:
    if PENDING_FILE.exists():
        return json.loads(PENDING_FILE.read_text(encoding="utf-8"))
    return []


def save_pending(items: list[dict]) -> None:
    temp = PENDING_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
    temp.replace(PENDING_FILE)


def enqueue_pending(job: dict) -> None:
    items = [old for old in load_pending() if old.get("mp4") != job["mp4"]]
    save_pending([*items, job])


def dequeue_pending(job: dict) -> None:
    save_pending([old for old in load_pending() if old.get("mp4") != job["mp4"]])


def _find_existing_upload(yt, channel: dict, marker: str) -> str | None:
    uploads = channel.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
    if not uploads:
        raise RuntimeError("Cannot reconcile the channel upload playlist")
    items = yt.playlistItems().list(part="contentDetails", playlistId=uploads, maxResults=50).execute(num_retries=2)
    ids = [item["contentDetails"]["videoId"] for item in items.get("items", [])]
    if not ids:
        return None
    result = yt.videos().list(part="snippet", id=",".join(ids)).execute(num_retries=2)
    return next((video["id"] for video in result.get("items", []) if marker in video["snippet"].get("tags", [])), None)


def sanitize_title(title: str | None, max_length: int = 100) -> str:
    """Return a YouTube-safe title free of angle brackets, never empty, within 100-char API limit."""
    clean = str(title or "").replace("&lt;", "").replace("&gt;", "").replace("<", "").replace(">", "")
    clean = " ".join(clean.split()).strip()
    if not clean:
        return "Untitled Video"
    if len(clean) <= max_length:
        return clean
    return clean[: max_length - 3].rstrip() + "..."


def upload_one_job(job: dict, dry_run: bool = False, checkpoint=None) -> dict:
    ch_key = job["ch_key"]
    cfg = CHANNELS[ch_key]
    mp4 = Path(job["mp4"])
    plan = job["plan"]
    publish_mode = job.get("publish_mode", "schedule_6am")
    is_long = bool(job.get("is_long", False))
    safe_title = sanitize_title(plan.get("yt_title"), max_length=100)
    thumb_path = job.get("thumbnail") or ""

    if dry_run:
        return {
            "ch_key": ch_key,
            "channel": cfg["name"],
            "format": "long_16x9" if is_long else "short_9x16",
            "status": "dry_run_ok",
            "title": safe_title,
            "topic": plan.get("topic_short", ""),
            "duration": job.get("duration"),
            "mp4": str(mp4),
            "thumbnail": thumb_path,
            "qc_frames": job.get("qc_frames", []),
            "shorts_url": "(dry-run skipped upload)",
            "publishAt": job.get("publish_at", ""),
        }

    if not check_internet():
        raise ConnectionError("No internet connection for YouTube upload")

    tok_path = resolve_token_path(cfg["token_file"], cfg.get("fallback_token"))
    if not tok_path.exists():
        raise FileNotFoundError(f"OAuth token missing: {tok_path}")

    creds = Credentials.from_authorized_user_file(str(tok_path))
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        tok_path.write_text(creds.to_json(), encoding="utf-8")

    yt = build("youtube", "v3", credentials=creds)
    channels = yt.channels().list(part="snippet,contentDetails", mine=True).execute(num_retries=2).get("items", [])
    ch = next((channel for channel in channels if channel["id"] == cfg["expected_id"]), None)
    if not ch:
        raise ValueError(f"OAuth account does not match the configured {ch_key} channel")
    marker = "t4g-job-" + hashlib.sha256(job["job_key"].encode()).hexdigest()[:24] if job.get("job_key") else None

    status_body = {"selfDeclaredMadeForKids": cfg["made_for_kids"]}
    if publish_mode == "private_review":
        status_body["privacyStatus"] = "private"
        pub_at = ""
    elif publish_mode == "immediate":
        status_body["privacyStatus"] = "public"
        pub_at = "immediate"
    else:
        pub_at = _ensure_future_publish_at(job.get("publish_at") or compute_next_6am_ist_utc())
        status_body["privacyStatus"] = "private"
        status_body["publishAt"] = pub_at

    body = {
        "snippet": {
            "title": safe_title,
            "description": plan["yt_description"].replace("<", "(").replace(">", ")"),
            "tags": ([marker] if marker else []) + [
                tag[:55] for tag in plan.get("yt_tags", [cfg["name"], "Shorts" if not is_long else "Education"])
                if isinstance(tag, str) and tag.strip()
            ][:7],
            "categoryId": cfg["category_id"],
            "defaultLanguage": "hi",
            "defaultAudioLanguage": "hi",
        },
        "status": status_body,
    }
    vid = job.get("video_id")
    if not vid and marker:
        vid = _find_existing_upload(yt, ch, marker)
    if not vid:
        media = MediaFileUpload(str(mp4), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
        req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
        resp = None
        while resp is None:
            _, resp = req.next_chunk(num_retries=3)
        vid = resp["id"]
    job["video_id"] = vid
    if checkpoint:
        checkpoint(job)

    # Attach custom high-CTR thumbnail when available (silently skip if channel is not yet phone-verified for custom thumbnails)
    thumb_uploaded = False
    if thumb_path and os.path.exists(thumb_path) and os.path.getsize(thumb_path) <= 2_000_000:
        try:
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(thumb_path), mimetype="image/jpeg")).execute()
            thumb_uploaded = True
            print(f"  [{ch_key}] Custom thumbnail set for {vid}")
        except Exception as te:
            print(f"  [{ch_key}] Thumbnail attach skipped ({str(te)[:110]})")

    u_st, p_st = "uploaded", "processing"
    privacy = None
    for _ in range(10):
        videos = yt.videos().list(part="status,processingDetails", id=vid).execute(num_retries=2).get("items", [])
        if videos:
            info = videos[0]
            u_st = info["status"].get("uploadStatus", "unknown")
            p_st = info.get("processingDetails", {}).get("processingStatus", "unknown")
            privacy = info["status"].get("privacyStatus")
            if publish_mode == "private_review" and (privacy != "private" or info["status"].get("publishAt")):
                raise RuntimeError("YouTube did not confirm a private, unscheduled review upload")
            if u_st == "processed" and p_st == "succeeded":
                break
            if u_st in {"failed", "rejected", "deleted"} or p_st in {"failed", "terminated"}:
                raise ValueError(f"YouTube rejected video {vid}: {u_st}/{p_st}")
        time.sleep(8)
    else:
        raise RuntimeError(f"YouTube processing incomplete for {vid}: {u_st}/{p_st}")

    video_url = f"https://www.youtube.com/watch?v={vid}" if is_long or publish_mode == "private_review" else f"https://youtube.com/shorts/{vid}"
    return {
        "ch_key": ch_key,
        "channel": ch["snippet"]["title"].strip(),
        "format": "long_16x9" if is_long else "short_9x16",
        "status": "uploaded",
        "privacy": privacy,
        "video_id": vid,
        "shorts_url": video_url,
        "title": safe_title,
        "topic": plan.get("topic_short", ""),
        "duration": job.get("duration"),
        "mp4": str(mp4),
        "thumbnail": thumb_path,
        "thumbnail_uploaded": thumb_uploaded,
        "qc_frames": job.get("qc_frames", []),
        "publishAt": pub_at,
        "uploadStatus": u_st,
        "processingStatus": p_st,
    }


def append_history(run_summary: dict) -> list[dict]:
    hist = []
    if HISTORY_FILE.exists():
        hist = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    hist.insert(0, run_summary)
    hist = hist[:30]
    HISTORY_FILE.write_text(json.dumps(hist, indent=2, ensure_ascii=False), encoding="utf-8")
    return hist


def write_dashboard(hist: list[dict], pending: list[dict]) -> None:
    cards = []
    for run in hist[:10]:
        rows = []
        for item in run.get("items", []):
            st = item.get("status", "unknown")
            badge_col = "#10B981" if st == "uploaded" else ("#38BDF8" if st == "dry_run_ok" else "#EF4444")
            url = item.get("shorts_url", "")
            link_html = f'<a href="{htmllib.escape(url)}" target="_blank">{htmllib.escape(url)}</a>' if url.startswith("http") else htmllib.escape(url)
            thumbs = "".join(
                f'<img src="file:///{htmllib.escape(q.replace(chr(92), "/"))}" style="height:96px;border-radius:8px;border:1px solid #334155;"/>'
                for q in item.get("qc_frames", [])[:2] if os.path.exists(q)
            )
            err = f'<div style="color:#FCA5A5;font-size:12px;">{htmllib.escape(item.get("error","")[:180])}</div>' if item.get("error") else ""
            rows.append(
                f'<tr><td><strong>{htmllib.escape(item.get("channel",""))}</strong></td>'
                f'<td>{htmllib.escape(item.get("title",""))}<br/><span style="color:#94A3B8;font-size:12px;">{htmllib.escape(item.get("topic",""))} ({item.get("duration","?")}s)</span>{err}</td>'
                f'<td><span style="padding:3px 10px;border-radius:999px;background:{badge_col}22;color:{badge_col};font-weight:700;">{htmllib.escape(st)}</span><br/><span style="font-size:12px;color:#94A3B8;">{htmllib.escape(item.get("publishAt",""))}</span></td>'
                f'<td>{link_html}</td><td><div style="display:flex;gap:6px;">{thumbs}</div></td></tr>'
            )
        cards.append(
            f'<section class="run"><h3>Run: {htmllib.escape(run.get("timestamp_ist",""))} ({htmllib.escape(run.get("mode",""))})</h3>'
            f'<table><thead><tr><th>Channel</th><th>Title &amp; Topic</th><th>Status / Schedule</th><th>YouTube Link</th><th>QC Preview</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></section>'
        )

    pend_html = f'<div class="pend">Pending Catch-Up Uploads: {len(pending)}</div>' if pending else '<div class="ok-bar">All queued uploads synced cleanly (0 pending)</div>'
    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><title>T4G 5-Channel Autopilot Dashboard</title>
<style>
  body{{background:#060A14;color:#E2E8F0;font-family:"Segoe UI",sans-serif;margin:0;padding:28px;}}
  h1{{margin:0 0 6px;color:#38BDF8;}} .sub{{color:#94A3B8;margin-bottom:20px;}}
  .ok-bar{{padding:10px 16px;background:#064E3B;border:1px solid #10B981;border-radius:10px;margin-bottom:20px;color:#A7F3D0;font-weight:600;}}
  .pend{{padding:10px 16px;background:#451A03;border:1px solid #F59E0B;border-radius:10px;margin-bottom:20px;color:#FDE68A;font-weight:600;}}
  .run{{background:#0F172A;border:1px solid #1E293B;border-radius:14px;padding:18px;margin-bottom:20px;}}
  table{{width:100%;border-collapse:collapse;margin-top:10px;}} th,td{{text-align:left;padding:10px;border-bottom:1px solid #1E293B;vertical-align:top;}}
  th{{color:#94A3B8;font-size:13px;}} a{{color:#38BDF8;text-decoration:none;}} a:hover{{text-decoration:underline;}}
</style></head><body>
  <h1>T4G 5-Channel Master Autopilot Dashboard</h1>
  <div class="sub">Zero-Antigravity-Token Pipeline • Updated: {datetime.now(IST).strftime("%Y-%m-%d %H:%M IST")}</div>
  {pend_html}
  {"".join(cards)}
</body></html>"""
    DASHBOARD_FILE.write_text(html, encoding="utf-8")


def send_notifications(run_summary: dict) -> None:
    lines = [f"T4G Autopilot ({run_summary['timestamp_ist']}) [{run_summary['mode']}]"]
    for it in run_summary.get("items", []):
        lines.append(f"- {it.get('channel')}: {it.get('status')} | {it.get('shorts_url') or it.get('error','')[:80]}")
    msg = "\n".join(lines)

    # 1. GitHub Actions Step Summary
    gh_sum = os.environ.get("GITHUB_STEP_SUMMARY")
    if gh_sum:
        with open(gh_sum, "a", encoding="utf-8") as f:
            f.write("### T4G 5-Channel Daily Report\n```\n" + msg + "\n```\n")

    # 2. Optional Telegram Bot Alert
    bot_tok = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if bot_tok and chat_id:
        try:
            payload = json.dumps({"chat_id": chat_id, "text": msg}).encode("utf-8")
            req = urllib.request.Request(
                f"https://api.telegram.org/bot{bot_tok}/sendMessage",
                data=payload,
                headers={"Content-Type": "application/json"},
            )
            urllib.request.urlopen(req, timeout=10)
        except Exception as e:
            print(f"Telegram alert skip: {e}")

    # 3. Windows Desktop Toast Notification (no third-party packages required)
    if os.name == "nt":
        ok_cnt = sum(1 for x in run_summary.get("items", []) if x.get("status") in ("uploaded", "dry_run_ok"))
        tot_cnt = len(run_summary.get("items", []))
        ps = (
            "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null;"
            "$t = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
            "$nodes = $t.GetElementsByTagName('text');"
            f"$nodes.Item(0).AppendChild($t.CreateTextNode('T4G Autopilot: {ok_cnt}/{tot_cnt} Ready')) | Out-Null;"
            f"$nodes.Item(1).AppendChild($t.CreateTextNode('Mode: {run_summary['mode']} | Dashboard updated')) | Out-Null;"
            "$toast = [Windows.UI.Notifications.ToastNotification]::new($t);"
            "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Microsoft.WindowsTerminal_8wekyb3d8bbwe!App').Show($toast);"
        )
        try:
            subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=6)
        except Exception:
            pass
