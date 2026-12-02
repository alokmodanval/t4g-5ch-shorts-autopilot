# T4G 5-Channel Zero-Token Shorts Autopilot

Automated end-to-end YouTube Shorts generator, 1080x1920 @ 24fps Playwright+Canvas renderer, and 6:00 AM IST scheduler across all 5 channels — consuming **0 Antigravity flagship tokens** during daily runs.

## Channels Automated
1. **T4G (`ch1_t4g`)** — Breaking Tech, AI & Cyber News (`Kore`)
2. **Tools4genz (`ch2_tools4genz`)** — AI Dev Tools, CLI Agents & Open-Source (`Aoede`)
3. **T4G Education (`ch3_edu`)** — JEE/NEET/NCERT Physics & Space Mysteries (`Zephyr`)
4. **The sheru verse (`ch4_sheru`)** — Hindi Kids Moral Stories starring Chhote Sheru (`Leda`, `madeForKids=True`)
5. **T4G Dharma (`ch5_dharma`)** — Sequential Line-by-Line Rigveda Series (`Despina`, verified `state/rigveda_bank.json`)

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
- Workflow `.github/workflows/daily_shorts.yml` runs daily at **03:30 AM IST (`22:00 UTC`)**, schedules all 5 channels for **06:00 AM IST**, commits updated `state/` & `dashboard.html`, and uploads QC snapshots + report artifacts.

## Drop-In Custom Art (Optional)
Drop any custom 9:16 `.jpg`/`.png` images (e.g., generated on your 2nd Pro Gmail) inside `custom_drops/<channel_key>/` and the next run automatically uses them.
