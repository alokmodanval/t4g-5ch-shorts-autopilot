# T4G 5-Channel Zero-Token Shorts Autopilot

Automated end-to-end YouTube Shorts generator, 1080x1920 @ 24fps renderer, and IST publishing slots across all 5 channels — consuming **0 Antigravity flagship tokens** during daily runs.

## Channels Automated
1. **T4G (`ch1_t4g`)** — Breaking Tech, AI & Cyber News (`Charon`)
2. **Tools4genz (`ch2_tools4genz`)** — AI Dev Tools, CLI Agents & Open-Source (`Puck`)
3. **T4G Education (`ch3_edu`)** — JEE/NEET/NCERT Physics & Space Mysteries (`Zephyr`)
4. **T4G Kids (`ch4_sheru`)** — Hindi family storytelling and Sheru stories (`Leda`). The channel keeps its configured audience setting.
5. **T4G Dharma (`ch5_dharma`)** — Sequential Line-by-Line Rigveda Series (`Puck`, verified `state/rigveda_bank.json`)

## Quick Start (Local Windows)
- Test full render without uploading:
  `python run_autopilot.py --dry-run`
- Run catch-up queue if internet came back later:
  `python run_autopilot.py --catch-up-only`
- Register 10:00 PM Daily + 07:00 AM Catch-Up Windows Scheduled Tasks:
  `powershell -ExecutionPolicy Bypass -File setup_windows_scheduler.ps1`

## Cloud 24x7 Mode (GitHub Actions)
- Create a **private** GitHub repo and push this folder (`git init`, `gh repo create t4g-shorts-autopilot --private --source=. --push`).
- Run `python push_github_secrets.py` so `GEMINI_API_KEY` and all 5 YouTube OAuth tokens are securely saved in GitHub Secrets.
- Dispatch `.github/workflows/daily_shorts.yml` with `morning_7am`, `noon_12pm`, `evening_7pm`, `tonight_10pm`, or `immediate`. The dispatcher can also invoke these slots from its existing schedule.
- Select `private_review` to upload one curated Short per channel with private visibility and no publication date. The run summary and artifact list the results. Review mode keeps production state and retry jobs separate. To retry only failed private uploads, pass their channel keys and use the first run ID as `review_key`.
- Each production run saves its pending render jobs to an Actions artifact for the next run. Uploads are reconciled using the YouTube ID and a stable job marker. A failed or pending channel makes the workflow incomplete.
- The renderer uses original channel artwork and checks frame dimensions, contrast, media streams, duration and audio level before upload. Dharma episodes require a verified verse in the bank.

## Drop-In Custom Art (Optional)
Drop any custom 9:16 `.jpg`/`.png` images (e.g., generated on your 2nd Pro Gmail) inside `custom_drops/<channel_key>/` and the next production Short uses them in filename order, one per scene. Remaining scenes use original backgrounds.
