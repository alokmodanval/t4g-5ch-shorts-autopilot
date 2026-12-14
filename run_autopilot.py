"""Plan, render, verify and upload the five-channel Shorts lineup."""
import argparse
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from config import BASE_DIR, CHANNELS, OUTPUT_DIR
from fetch_sources import (
    check_internet, get_next_curriculum_lesson, load_state, mark_curriculum_lesson_done, save_state,
)
from generate_content import extend_channel_curriculum, generate_channel_package, generate_long_form_package
from render_video import render_channel_video, render_long_video
from upload_and_notify import (
    append_history, compute_slot_publish_utc, dequeue_pending, enqueue_pending, load_pending,
    send_notifications, upload_one_job, write_dashboard,
)

SLOT_INDEX_MAP = {"schedule_6am": 0, "morning_7am": 0, "noon_12pm": 1, "evening_7pm": 2,
                  "tonight_10pm": 3, "immediate": 1, "private_review": 0}
IST = timezone(timedelta(hours=5, minutes=30))


def wait_for_internet(max_wait_mins: int) -> bool:
    deadline = time.monotonic() + max(0, max_wait_mins) * 60
    while not check_internet():
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return False
        print("Waiting for network before retrying uploads...")
        time.sleep(min(60, remaining))
    return True


def slot_date(now: datetime, publish_at: str) -> str:
    if publish_at in {"immediate", "private_review", ""}:
        return now.astimezone(IST).date().isoformat()
    return datetime.fromisoformat(publish_at).astimezone(IST).date().isoformat()


def record_upload(state: dict, job: dict, result: dict, now: datetime) -> None:
    ch = job["ch_key"]
    date = job.get("slot_date") or slot_date(now, job.get("publish_at", ""))
    if job.get("is_long"):
        lesson = job["plan"].get("lesson", {})
        if lesson.get("title"):
            mark_curriculum_lesson_done(ch, lesson["title"], video_id=result["video_id"], is_long=True)
        state.setdefault("last_long_date_ist", {})[ch] = date
        save_state(state)
        return
    slots = state.setdefault("last_success_slot_ist", {})
    slot = job.get("slot_key") or f"{date}:{job.get('publish_mode', 'morning_7am')}"
    done = slots.setdefault(slot, {})
    if done.get(ch) and not job.get("force"):
        return
    done[ch] = result["video_id"]
    cutoff = (now.astimezone(IST).date() - timedelta(days=10)).isoformat()
    state["last_success_slot_ist"] = {key: val for key, val in slots.items() if key[:10] >= cutoff}
    state.setdefault("last_success_date_ist", {})[ch] = date
    plan = job["plan"]
    recent = state.setdefault("recent_topics", {}).setdefault(ch, [])
    recent.insert(0, plan.get("topic_short", ""))
    del recent[60:]
    if job.get("palette_id"):
        r_pal = state.setdefault("recent_palettes", {}).setdefault(ch, [])
        r_pal.append(job["palette_id"])
        del r_pal[:-8]
    if job.get("opener_primitive"):
        r_op = state.setdefault("recent_openers", {}).setdefault(ch, [])
        r_op.append(job["opener_primitive"])
        del r_op[:-8]
    if plan.get("source_urls"):
        sources = state.setdefault("recent_sources", {}).setdefault(ch, [])
        sources[:] = list(dict.fromkeys(plan["source_urls"] + sources))[:60]
    if job.get("linked_lesson"):
        mark_curriculum_lesson_done(ch, job["linked_lesson"], video_id=result["video_id"], is_long=False)
    if ch == "ch5_dharma":
        day = int((plan.get("extra", {}).get("verse") or {}).get("day", state.get("next_dharma_day", 5)))
        complete = state.setdefault("completed_days", [])
        if day not in complete:
            complete.append(day)
        state["next_dharma_day"] = max(day+1, int(state.get("next_dharma_day", 5)))
    elif ch in {"ch3_edu", "ch4_sheru"}:
        counter = "edu_topic_index" if ch == "ch3_edu" else "sheru_topic_index"
        state[counter] = max(int(state.get(counter, 0)), int(job.get("topic_index", state.get(counter, 0)))+1)
    save_state(state)


def upload_job(job: dict, state: dict, now: datetime, *, dry_run: bool, review: bool) -> dict:
    if not dry_run and not review:
        enqueue_pending(job)
    try:
        checkpoint = None if dry_run or review else enqueue_pending
        uploaded = upload_one_job(job, dry_run=dry_run, checkpoint=checkpoint)
        if not dry_run and not review:
            record_upload(state, job, uploaded, now)
            dequeue_pending(job)
        return uploaded
    except Exception as error:
        attempts = int(job.get("attempts", 0)) + 1
        job["attempts"] = attempts
        if not dry_run and not review:
            if attempts >= 4:
                dequeue_pending(job)
            else:
                enqueue_pending(job)
        print(f"[{job['ch_key']}] {'upload' if review else 'upload or checkpoint'} error: {error}")
        return {
            "ch_key": job["ch_key"], "channel": CHANNELS[job["ch_key"]]["name"],
            "format": "long_16x9" if job.get("is_long") else "short_9x16",
            "status": "failed" if review or attempts >= 4 else "pending_retry",
            "title": job["plan"].get("yt_title"), "error": str(error), "video_id": job.get("video_id"),
        }


def process_pending_queue(state: dict, now: datetime, *, dry_run: bool = False) -> list[dict]:
    if dry_run:
        return []
    results = []
    for job in load_pending():
        if job.get("publish_mode") == "private_review":
            continue
        if not Path(job["mp4"]).is_file() and not job.get("video_id"):
            dequeue_pending(job)
            results.append({"ch_key": job["ch_key"], "channel": CHANNELS[job["ch_key"]]["name"],
                            "status": "failed", "error": "Queued render is missing, regenerate the slot",
                            "format": "long_16x9" if job.get("is_long") else "short_9x16"})
            continue
        results.append(upload_job(job, state, now, dry_run=False, review=False))
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="T4G five-channel Shorts automation")
    parser.add_argument("--dry-run", action="store_true", help="Render and verify previews without uploading")
    parser.add_argument("--catch-up-only", action="store_true")
    parser.add_argument("--channels", nargs="+", choices=list(CHANNELS), default=list(CHANNELS))
    parser.add_argument("--publish-mode", choices=list(SLOT_INDEX_MAP), default="morning_7am")
    parser.add_argument("--wait-net-mins", type=int, default=0)
    parser.add_argument("--force-today", action="store_true")
    parser.add_argument("--review-key", help="Reuse a previous private review's YouTube upload identity")
    parser.add_argument("--include-long", choices=["auto", "always", "never"], default="never")
    args = parser.parse_args()
    mode = args.publish_mode
    review = mode == "private_review"
    if review and args.catch_up_only:
        parser.error("Private review cannot use the production catch-up queue")
    if args.review_key and (not review or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,39}", args.review_key)):
        parser.error("A review key requires private_review and 1–40 letters, numbers, hyphens or underscores")

    online = wait_for_internet(args.wait_net_mins)
    now = datetime.now(IST)
    state = load_state()
    items = process_pending_queue(state, now) if online and not review and not args.dry_run else []
    target_pub = compute_slot_publish_utc(mode)
    date = slot_date(now, target_pub)
    slot = f"{date}:{mode}"
    run_tag = now.strftime("%Y-%m-%d_%H%M%S")
    run_identity = args.review_key or os.environ.get("GITHUB_RUN_ID", run_tag)
    if not args.review_key and not run_identity.isdigit() and run_identity != run_tag:
        raise ValueError("Unexpected GitHub run ID")
    if review:
        run_tag = f"review_{run_identity}"
    elif args.dry_run:
        run_tag = "dry_" + run_tag
    slot_idx = SLOT_INDEX_MAP[mode]

    if not args.catch_up_only:
        for ch in args.channels:
            if not (args.dry_run or review or args.force_today) and state.get("last_success_slot_ist", {}).get(slot, {}).get(ch):
                items.append({"ch_key": ch, "channel": CHANNELS[ch]["name"], "status": "skipped_already_done_slot"})
                continue
            if not (args.force_today or args.dry_run or review) and any(
                job["ch_key"] == ch and job.get("slot_key") == slot and not job.get("is_long") for job in load_pending()
            ):
                continue

            def make_job(plan, rendered, is_long=False, lesson=None):
                fmt = "long" if is_long else "short"
                key = f"review:{run_identity}" if review else slot
                if args.force_today and not review:
                    key += f":force:{run_identity}"
                return {
                    **rendered, "ch_key": ch, "is_long": is_long, "plan": plan, "publish_mode": mode,
                    "publish_at": target_pub, "slot_key": slot, "slot_date": date, "force": args.force_today,
                    "job_key": f"{key}:{ch}:{fmt}", "linked_lesson": lesson,
                    "topic_index": state.get("edu_topic_index" if ch == "ch3_edu" else "sheru_topic_index", 0),
                }

            print(f"\n=== Processing {ch} ({CHANNELS[ch]['name']}) [slot={mode}] ===")
            used_urls = set(state.get("used_visual_urls", []))
            linked = None
            auto_long = mode in {"morning_7am", "immediate"} and state.get("last_long_date_ist", {}).get(ch) != date
            want_long = not (review or args.dry_run) and CHANNELS[ch].get("long_form_enabled") and (
                args.include_long == "always" or (args.include_long == "auto" and auto_long)
            )
            if want_long:
                try:
                    lesson = get_next_curriculum_lesson(ch, extend_fn=extend_channel_curriculum)
                    if lesson:
                        plan = generate_long_form_package(ch, lesson, run_tag, slot_idx=slot_idx)
                        rendered = render_long_video(plan, run_tag, used_urls=used_urls)
                        if rendered.get("new_visual_urls"):
                            hist_urls = state.get("used_visual_urls", []) + rendered["new_visual_urls"]
                            state["used_visual_urls"] = hist_urls[-250:]
                            used_urls.update(rendered["new_visual_urls"])
                            save_state(state)
                        result = upload_job(make_job(plan, rendered, is_long=True), state, now, dry_run=False, review=False)
                        items.append(result)
                        if result["status"] == "uploaded":
                            linked = {
                                "title": lesson["title"], "video_id": result["video_id"],
                                "context": " ".join(slide["spoken"] for slide in plan["slides"])[:1800],
                            }
                except Exception as error:
                    print(f"[{ch}:LONG] {error}")
                    items.append({"ch_key": ch, "channel": CHANNELS[ch]["name"], "format": "long_16x9",
                                  "status": "failed", "error": str(error)})
            try:
                plan = generate_channel_package(ch, state, run_tag, skip_yt_lookup=not online,
                                                slot_idx=slot_idx, linked_long=linked, is_review=review)
                plan["recent_palettes"] = state.get("recent_palettes", {}).get(ch, [])
                plan["recent_openers"] = state.get("recent_openers", {}).get(ch, [])
                rendered = render_channel_video(plan, run_tag, used_urls=used_urls)
                if not args.dry_run and rendered.get("new_visual_urls"):
                    hist_urls = state.get("used_visual_urls", []) + rendered["new_visual_urls"]
                    state["used_visual_urls"] = hist_urls[-250:]
                    save_state(state)
                job = make_job(plan, rendered, lesson=linked["title"] if linked else None)
                items.append(upload_job(job, state, now, dry_run=args.dry_run, review=review))
            except Exception as error:
                print(f"[{ch}] {type(error).__name__}: {error}")
                items.append({"ch_key": ch, "channel": CHANNELS[ch]["name"], "format": "short_9x16",
                              "status": "failed", "error": str(error)})

    summary = {
        "timestamp_ist": datetime.now(IST).strftime("%Y-%m-%d %H:%M IST"),
        "mode": "dry_run" if args.dry_run else "catch_up_only" if args.catch_up_only else mode,
        "items": items,
    }
    report = OUTPUT_DIR / "run-report.json"
    report.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    if not review and not args.dry_run:
        history = append_history(summary)
        write_dashboard(history, load_pending())
        send_notifications(summary)
    for item in items:
        print(f"[RESULT] {item['ch_key']} {item['status']} {item.get('shorts_url') or item.get('error', '')}")
    return int(any(item["status"] in {"failed", "pending_retry"} for item in items))


if __name__ == "__main__":
    raise SystemExit(main())
