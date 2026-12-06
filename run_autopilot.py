# -*- coding: utf-8 -*-
"""Main entrypoint: 5-channel zero-Antigravity-token daily Shorts generator, renderer, scheduler & catch-up queue."""
import argparse
import sys
import time
from datetime import datetime, timedelta, timezone

from config import BASE_DIR, CHANNELS
from fetch_sources import (
    check_internet,
    get_next_curriculum_lesson,
    load_state,
    mark_curriculum_lesson_done,
    save_state,
)
from generate_content import (
    extend_channel_curriculum,
    generate_channel_package,
    generate_long_form_package,
)
from render_video import render_channel_video, render_long_video
from upload_and_notify import (
    append_history,
    compute_slot_publish_utc,
    enqueue_pending,
    load_pending,
    save_pending,
    send_notifications,
    upload_one_job,
    write_dashboard,
)

SLOT_INDEX_MAP = {
    "morning_7am": 0,
    "schedule_6am": 0,
    "noon_12pm": 1,
    "evening_7pm": 2,
    "tonight_10pm": 3,
    "immediate": 1,
}

sys.stdout.reconfigure(line_buffering=True)
IST = timezone(timedelta(hours=5, minutes=30))


def wait_for_internet(max_wait_mins: int) -> bool:
    if check_internet():
        return True
    if max_wait_mins <= 0:
        return False
    deadline = time.time() + max_wait_mins * 60
    while time.time() < deadline:
        print("Internet offline — retrying in 5 minutes...")
        time.sleep(300)
        if check_internet():
            return True
    return False


def process_pending_queue(dry_run: bool = False) -> list[dict]:
    pending = load_pending()
    if not pending:
        return []
    print(f"\nProcessing {len(pending)} pending upload(s) from catch-up queue...")
    remaining = []
    results = []
    for job in pending:
        try:
            res = upload_one_job(job, dry_run=dry_run)
            results.append(res)
            print(f"  [CATCHUP OK] {job['ch_key']} -> {res.get('shorts_url')}")
        except Exception as e:
            print(f"  [CATCHUP RETRY LATER] {job['ch_key']}: {e}")
            remaining.append(job)
            results.append({"ch_key": job["ch_key"], "channel": CHANNELS[job["ch_key"]]["name"], "status": "pending_retry", "error": str(e), "mp4": job["mp4"]})
    save_pending(remaining)
    return results


def main():
    parser = argparse.ArgumentParser(description="T4G 5-Channel Zero-Token Shorts Autopilot")
    parser.add_argument("--dry-run", action="store_true", help="Plan, synthesize voice, and render MP4s + QC frames without uploading to YouTube or advancing state")
    parser.add_argument("--catch-up-only", action="store_true", help="Only process previously queued pending uploads")
    parser.add_argument("--channels", nargs="*", default=list(CHANNELS.keys()), help="Subset of channels to process")
    parser.add_argument(
        "--publish-mode",
        choices=["morning_7am", "noon_12pm", "evening_7pm", "tonight_10pm", "schedule_6am", "immediate"],
        default="morning_7am",
    )
    parser.add_argument("--wait-net-mins", type=int, default=0, help="Wait up to N minutes for internet before queueing offline")
    parser.add_argument("--force-today", action="store_true", help="Run even if channel already succeeded in this slot today (IST)")
    parser.add_argument(
        "--include-long",
        choices=["auto", "always", "never"],
        default="auto",
        help="Produce 16:9 long-form lesson + linked Short on Tools4genz & T4G Education",
    )
    args = parser.parse_args()

    online = wait_for_internet(args.wait_net_mins)
    catchup_results = process_pending_queue(dry_run=args.dry_run) if online else []

    if args.catch_up_only:
        summary = {
            "timestamp_ist": datetime.now(IST).strftime("%Y-%m-%d %H:%M IST"),
            "mode": "catch_up_only",
            "items": catchup_results,
        }
        hist = append_history(summary)
        write_dashboard(hist, load_pending())
        send_notifications(summary)
        return

    now_ist = datetime.now(IST)
    today_ist = now_ist.strftime("%Y-%m-%d")
    slot_key = f"{today_ist}:{args.publish_mode}"
    slot_idx = SLOT_INDEX_MAP.get(args.publish_mode, 0)
    run_tag = now_ist.strftime("%Y-%m-%d_%H%M")
    state = load_state()
    slots_map = state.setdefault("last_success_slot_ist", {})
    slot_done = slots_map.setdefault(slot_key, {})
    done_today = state.setdefault("last_success_date_ist", {})
    target_pub = compute_slot_publish_utc(args.publish_mode)
    items = list(catchup_results)

    for ch_key in args.channels:
        if ch_key not in CHANNELS:
            print(f"Unknown channel key: {ch_key}")
            continue
        if not args.dry_run and not args.force_today and slot_done.get(ch_key):
            print(f"\n=== Skipping {ch_key} ({CHANNELS[ch_key]['name']}) — already uploaded for {slot_key} ===")
            items.append({
                "ch_key": ch_key,
                "channel": CHANNELS[ch_key]["name"],
                "status": "skipped_already_done_slot",
            })
            continue
        print(f"\n=== Processing {ch_key} ({CHANNELS[ch_key]['name']}) [slot={args.publish_mode}] ===")
        cfg = CHANNELS[ch_key]
        used_urls = set(state.get("used_visual_urls", []))
        long_dates = state.setdefault("last_long_date_ist", {})
        want_long = False
        if cfg.get("long_form_enabled") and args.include_long != "never":
            if args.include_long == "always":
                want_long = True
            elif args.publish_mode in ("morning_7am", "immediate") and (args.dry_run or long_dates.get(ch_key) != today_ist):
                want_long = True

        linked_long = None
        if want_long:
            try:
                lesson = get_next_curriculum_lesson(ch_key, extend_fn=extend_channel_curriculum)
                if lesson:
                    print(f"  [{ch_key}:LONG] Starting curriculum lesson -> {lesson['chapter']} | {lesson['title']}")
                    long_plan = generate_long_form_package(ch_key, lesson, run_tag, slot_idx=slot_idx)
                    long_rendered = render_long_video(long_plan, run_tag, used_urls=used_urls)
                    if long_rendered.get("new_visual_urls"):
                        hist_urls = state.get("used_visual_urls", []) + long_rendered["new_visual_urls"]
                        state["used_visual_urls"] = hist_urls[-250:]
                        used_urls.update(long_rendered["new_visual_urls"])
                        save_state(state)
                    long_job = {
                        "ch_key": ch_key,
                        "is_long": True,
                        "mp4": long_rendered["mp4"],
                        "duration": long_rendered["duration"],
                        "qc_frames": long_rendered["qc_frames"],
                        "thumbnail": long_rendered.get("thumbnail", ""),
                        "plan": long_plan,
                        "publish_mode": args.publish_mode,
                        "publish_at": target_pub,
                    }
                    try:
                        long_res = upload_one_job(long_job, dry_run=args.dry_run)
                        items.append(long_res)
                        long_vid = long_res.get("video_id") or ("DRY_RUN_LONG_ID" if args.dry_run else None)
                        linked_long = {"video_id": long_vid, "title": lesson["title"]}
                        if not args.dry_run and long_res.get("video_id"):
                            long_dates[ch_key] = today_ist
                            mark_curriculum_lesson_done(ch_key, lesson["title"], video_id=long_res["video_id"], is_long=True)
                            save_state(state)
                    except Exception as lue:
                        print(f"  [{ch_key}:LONG QUEUED FOR RETRY]: {lue}")
                        enqueue_pending(long_job)
                        items.append({
                            "ch_key": ch_key,
                            "channel": cfg["name"],
                            "format": "long_16x9",
                            "status": "queued_offline",
                            "title": long_plan.get("yt_title", lesson["title"]),
                            "duration": long_rendered["duration"],
                            "mp4": long_rendered["mp4"],
                            "error": str(lue),
                        })
            except Exception as le:
                print(f"  [{ch_key}:LONG ERROR - continuing Short]: {le}")
                items.append({
                    "ch_key": ch_key,
                    "channel": cfg["name"],
                    "format": "long_16x9",
                    "status": "failed",
                    "error": str(le),
                })

        try:
            plan = generate_channel_package(
                ch_key,
                state,
                run_tag,
                skip_yt_lookup=(not online),
                slot_idx=slot_idx,
                linked_long=linked_long,
            )
            rendered = render_channel_video(plan, run_tag, used_urls=used_urls)
            if rendered.get("new_visual_urls"):
                hist_urls = state.get("used_visual_urls", []) + rendered["new_visual_urls"]
                state["used_visual_urls"] = hist_urls[-250:]
                save_state(state)
            job = {
                "ch_key": ch_key,
                "is_long": False,
                "mp4": rendered["mp4"],
                "duration": rendered["duration"],
                "qc_frames": rendered["qc_frames"],
                "thumbnail": rendered.get("thumbnail", ""),
                "plan": plan,
                "publish_mode": args.publish_mode,
                "publish_at": target_pub,
            }
            try:
                res = upload_one_job(job, dry_run=args.dry_run)
                items.append(res)
                if not args.dry_run:
                    # Advance sequential counters & slot deduplication log after live success
                    slot_done[ch_key] = datetime.now(IST).strftime("%H:%M IST")
                    # Keep only last 10 days of slot records so state file stays compact
                    cutoff = (now_ist - timedelta(days=10)).strftime("%Y-%m-%d")
                    state["last_success_slot_ist"] = {k: v for k, v in slots_map.items() if k[:10] >= cutoff}
                    done_today[ch_key] = today_ist
                    rec = state.setdefault("recent_topics", {}).setdefault(ch_key, [])
                    rec.insert(0, plan.get("topic_short", ""))
                    state["recent_topics"][ch_key] = rec[:60]
                    if linked_long and res.get("video_id"):
                        mark_curriculum_lesson_done(ch_key, linked_long["title"], video_id=res["video_id"], is_long=False)
                    if ch_key == "ch5_dharma":
                        day_done = int(state.get("next_dharma_day", 5))
                        state.setdefault("completed_days", []).append(day_done)
                        state["next_dharma_day"] = day_done + 1
                    elif ch_key == "ch3_edu":
                        state["edu_topic_index"] = int(state.get("edu_topic_index", 0)) + 1
                    elif ch_key == "ch4_sheru":
                        state["sheru_topic_index"] = int(state.get("sheru_topic_index", 0)) + 1
                    save_state(state)
            except Exception as ue:
                print(f"  [QUEUED FOR RETRY] {ch_key}: {ue}")
                enqueue_pending(job)
                items.append({
                    "ch_key": ch_key,
                    "channel": CHANNELS[ch_key]["name"],
                    "status": "queued_offline",
                    "title": plan["yt_title"],
                    "topic": plan.get("topic_short", ""),
                    "duration": rendered["duration"],
                    "mp4": rendered["mp4"],
                    "qc_frames": rendered["qc_frames"],
                    "error": str(ue),
                })
        except Exception as e:
            print(f"  [CHANNEL ERROR] {ch_key}: {e}")
            items.append({
                "ch_key": ch_key,
                "channel": CHANNELS[ch_key]["name"],
                "status": "failed",
                "error": str(e),
            })

    summary = {
        "timestamp_ist": datetime.now(IST).strftime("%Y-%m-%d %H:%M IST"),
        "mode": "dry_run" if args.dry_run else args.publish_mode,
        "items": items,
    }
    hist = append_history(summary)
    write_dashboard(hist, load_pending())
    send_notifications(summary)
    print(f"\nDONE! Dashboard -> {BASE_DIR / 'dashboard.html'}")


if __name__ == "__main__":
    main()
