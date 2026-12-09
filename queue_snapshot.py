"""Keep production retry jobs and their validated media between Actions runners."""
import json
import shutil
import sys
from pathlib import Path

from config import OUTPUT_DIR, STATE_DIR

QUEUE = STATE_DIR / "pending_uploads.json"
SNAPSHOT = OUTPUT_DIR / "pending-snapshot"


def pack() -> None:
    SNAPSHOT.mkdir(parents=True, exist_ok=True)
    jobs = json.loads(QUEUE.read_text(encoding="utf-8")) if QUEUE.exists() else []
    for index, job in enumerate(jobs):
        for name in ("mp4", "thumbnail"):
            original = job.get(name)
            if not original:
                continue
            src = Path(original)
            if not src.is_file():
                job[name] = f"missing-{index}-{name}"
                continue
            dest = SNAPSHOT / f"job-{index}-{name}{src.suffix.lower()}"
            shutil.copy2(src, dest)
            job[name] = dest.name
        job["qc_frames"] = []
    (SNAPSHOT / "jobs.json").write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")


def restore() -> None:
    restored = OUTPUT_DIR / "restored-pending-snapshot"
    manifest = restored / "jobs.json"
    if not manifest.is_file():
        raise FileNotFoundError("Pending artifact has no job manifest")
    jobs = json.loads(manifest.read_text(encoding="utf-8"))
    for job in jobs:
        for name in ("mp4", "thumbnail"):
            if job.get(name):
                job[name] = str(restored / Path(job[name]).name)
    QUEUE.write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:] == ["pack"]:
        pack()
    elif sys.argv[1:] == ["restore"]:
        restore()
    else:
        raise SystemExit("Usage: queue_snapshot.py pack|restore")
