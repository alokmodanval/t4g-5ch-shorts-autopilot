import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import queue_snapshot
import upload_and_notify as uploader
from config import CHANNELS
from editorial import review_plan
from fetch_sources import get_next_dharma_verse
from generate_content import _build_prompt, _normalize_plan, _source_brief
from render_video import _build_html, _pick_visuals, _write_ass
from run_autopilot import process_pending_queue, slot_date


class PipelineTests(unittest.TestCase):
    def test_curated_review_plans_render_all_beats(self):
        for channel in CHANNELS:
            with self.subTest(channel=channel), tempfile.TemporaryDirectory() as root:
                verse = get_next_dharma_verse({"next_dharma_day": 19}) if channel == "ch5_dharma" else None
                plan = _normalize_plan(review_plan(channel, verse))
                plan.update(ch_key=channel, is_review=True, extra={"verse": verse} if verse else {})
                for beat in plan["beats"]:
                    beat["duration"] = 5
                panels = _pick_visuals(channel, Path(root), allow_drops=False)
                html, bounds, duration = _build_html(plan, panels)
                self.assertEqual((len(bounds), duration), (4, 20))
                self.assertIn("data:image/jpeg;base64,", html)

    def test_dharma_lookup_validates_verified_verses(self):
        self.assertEqual(get_next_dharma_verse({"next_dharma_day": 19})["ref"], "Rigveda 1.3.1")
        self.assertEqual(get_next_dharma_verse({"next_dharma_day": 30})["ref"], "Rigveda 1.3.12")
        for day in range(19, 103):
            self.assertTrue(get_next_dharma_verse({"next_dharma_day": day})["sources"])
        self.assertEqual(get_next_dharma_verse({"next_dharma_day": 102})["ref"], "Rigveda 1.10.12")
        with self.assertRaisesRegex(ValueError, "Verified Rigveda entry unavailable"):
            get_next_dharma_verse({"next_dharma_day": 10_000})

    def test_private_review_and_retry_reuse_youtube_id(self):
        channel = "ch4_sheru"
        yt = MagicMock()
        yt.channels().list().execute.return_value = {
            "items": [{"id": CHANNELS[channel]["expected_id"], "snippet": {"title": "T4G Kids"}}]
        }
        yt.videos().insert().next_chunk.return_value = (None, {"id": "review-id"})
        yt.videos().list().execute.return_value = {"items": [{
            "status": {"uploadStatus": "processed", "privacyStatus": "private"},
            "processingDetails": {"processingStatus": "succeeded"},
        }]}
        job = {"ch_key": channel, "mp4": "ignored.mp4", "publish_mode": "private_review",
               "job_key": "review:test:short", "plan": {"yt_title": "Review title", "yt_description": "Review"}}
        checkpoint = MagicMock()
        with tempfile.TemporaryDirectory() as root:
            token = Path(root) / "token.json"
            token.touch()
            with (patch.object(uploader, "resolve_token_path", return_value=token),
                  patch.object(uploader, "check_internet", return_value=True),
                  patch.object(uploader, "Credentials") as credentials,
                  patch.object(uploader, "build", return_value=yt),
                  patch.object(uploader, "MediaFileUpload"),
                  patch.object(uploader, "_find_existing_upload", return_value=None)):
                credentials.from_authorized_user_file.return_value.expired = False
                yt.reset_mock()
                first = uploader.upload_one_job(job, checkpoint=checkpoint)
                second = uploader.upload_one_job(job)
        self.assertEqual((first["privacy"], first["publishAt"], second["video_id"]), ("private", "", "review-id"))
        self.assertEqual(yt.videos().insert.call_count, 1)
        body = yt.videos().insert.call_args.kwargs["body"]
        self.assertEqual(body["status"], {"selfDeclaredMadeForKids": False, "privacyStatus": "private"})
        checkpoint.assert_called_once()

    def test_dry_run_does_not_even_read_production_queue(self):
        with patch("run_autopilot.load_pending") as pending:
            self.assertEqual(process_pending_queue({}, datetime.now(timezone.utc), dry_run=True), [])
        pending.assert_not_called()

    def test_slot_dedupe_uses_target_ist_date(self):
        before_midnight = datetime(2026, 12, 9, 17, tzinfo=timezone.utc)
        self.assertEqual(slot_date(before_midnight, "2026-12-10T01:30:00Z"), "2026-12-10")

    def test_source_selection_skips_stale_and_covered_stories(self):
        now = 1_850_000_000
        articles = [
            {"title": "Old device launch", "url": "https://example.com/old", "published_at": now - 600_000},
            {"title": "One nearly identical story", "url": "https://example.com/repeat", "published_at": now - 900},
            {"title": "New approved announcement", "url": "https://example.com/candidate", "published_at": now - 1000},
        ]
        with patch("generate_content.time.time", return_value=now):
            self.assertEqual(_source_brief(articles, ["One nearly identical story"], 4), articles[-1])

    def test_companion_uses_lesson_brief_without_fetching_news(self):
        with patch("generate_content.fetch_dev_tools_candidates") as feeds:
            prompt, _ = _build_prompt("ch2_tools4genz", {}, [], {"title": "Lesson A", "context": "Example B"})
        feeds.assert_not_called()
        self.assertIn("Lesson A", prompt)
        self.assertIn("Example B", prompt)

    def test_retry_archive_restores_relative_paths(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            queue_path = root / "queue.json"
            video = root / "render.mp4"
            video.write_bytes(b"example video")
            queue_path.write_text(json.dumps([{"mp4": str(video), "video_id": "known"}]), encoding="utf-8")
            snapshot = root / "packed"
            with (patch.object(queue_snapshot, "QUEUE", queue_path),
                  patch.object(queue_snapshot, "SNAPSHOT", snapshot),
                  patch.object(queue_snapshot, "OUTPUT_DIR", root)):
                queue_snapshot.pack()
                snapshot.rename(root / "restored-pending-snapshot")
                original = queue_path.read_text()
                queue_path.unlink()
                queue_snapshot.restore()
            self.assertNotEqual(original, queue_path.read_text())
            self.assertIn('"video_id": "known"', queue_path.read_text())
            self.assertEqual((root / "restored-pending-snapshot/job-0-mp4.mp4").read_bytes(), b"example video")

    def test_dynamic_widgets_and_kinetic_captions(self):
        with tempfile.TemporaryDirectory() as root:
            out = Path(root)
            plan = {
                "ch_key": "ch2_tools4genz",
                "topic_short": "AI Coding Agents",
                "hud_tag": "AI DEV",
                "beats": [
                    {"id": "b1", "kicker": "HOOK", "title_top": "AGENTS", "title_accent": "LIVE", "spoken": "AI agents ab khud code likhte hain.", "duration": 4.0, "chips": [["CODEX", "CLI"], ["CLAUDE", "Skills"]]},
                    {"id": "b2", "kicker": "BENCHMARK", "title_top": "SPEED", "title_accent": "UP", "spoken": "Speed aur accuracy dono better hui hai.", "duration": 4.0, "bar_label": "SCORE", "bar_value": "96%", "bar_pct": 96},
                    {"id": "b3", "kicker": "STATS", "title_top": "SCALE", "title_accent": "GROWTH", "spoken": "Developers daily deploy kar rahe hain.", "duration": 4.0, "stats": [["10x", "Faster"], ["0", "Setup"]]},
                    {"id": "b4", "kicker": "CTA", "title_top": "SUBSCRIBE", "title_accent": "NOW", "spoken": "Tools4genz ko abhi subscribe karein.", "duration": 4.0, "strip": "TOOLS4GENZ.COM"},
                ],
            }
            panels = _pick_visuals("ch2_tools4genz", out, allow_drops=False)
            html, bounds, duration = _build_html(plan, panels)
            self.assertEqual((len(bounds), duration), (4, 16.0))
            self.assertIn("chips-row", html)
            self.assertIn("stat-grid", html)
            self.assertIn("cv-meter", html)
            ass_path = out / "caps.ass"
            _write_ass(plan, ass_path)
            ass_text = ass_path.read_text(encoding="utf-8")
            self.assertIn("\\fscx", ass_text)

    def test_studio_engine_22_primitives_and_shorts_only_config(self):
        import sys
        studio_dir = Path(__file__).resolve().parent.parent / "studio_engine"
        self.assertTrue((studio_dir / "pipeline.py").is_file())
        self.assertEqual(len(list((studio_dir / "assets" / "fonts").glob("*.ttf"))), 12)
        self.assertEqual(len(list((studio_dir / "assets" / "broll").glob("*.mp4"))), 5)
        self.assertEqual(len(list((studio_dir / "assets" / "sound_effects").glob("c*.wav"))), 24)
        for ch_key, cfg in CHANNELS.items():
            self.assertFalse(cfg.get("long_form_enabled", False), f"{ch_key} should be Shorts-only for now")
        sys.path.insert(0, str(studio_dir))
        try:
            from visual_director import ALL_PRIMITIVES, plan_visual_storyboard
            self.assertEqual(len(ALL_PRIMITIVES), 22)
            sb1 = plan_visual_storyboard("ch5_dharma", "Rigveda 1.3.1 // Test", "Verified Bhashya", aspect="9x16", allow_llm=False, seed_idx=0)
            sb2 = plan_visual_storyboard("ch5_dharma", "Rigveda 1.3.2 Test", "Next Mantra", aspect="9x16", allow_llm=False, recent_palettes=[sb1["palette"]["id"]], recent_openers=[sb1["scenes"][0]["primitive"]], seed_idx=1)
            self.assertNotIn("//", sb1["scenes"][0]["headline"])
            self.assertNotEqual(sb1["scenes"][0]["primitive"], sb2["scenes"][0]["primitive"])
            self.assertNotEqual(sb1["palette"]["id"], sb2["palette"]["id"])
        finally:
            if str(studio_dir) in sys.path:
                sys.path.remove(str(studio_dir))


if __name__ == "__main__":
    unittest.main()
