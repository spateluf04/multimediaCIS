"""Time full API requests through the Flask app and save the numbers to report/logs.

Run from backend/:  python tests/bench_app.py
"""

import io
import json
import platform
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from app import create_app  # noqa: E402
from carsense.controller.session_controller import SessionController  # noqa: E402

RUNS = 100
UPLOAD_RUNS = 10
MEDIA = REPO_ROOT / "media"
CLIP = MEDIA / "clips" / "squealing_1.wav"

SCENARIOS = [
    ("R1 fires, audio agrees",
     {"answers": {"sound": "squealing", "timing": ["braking"], "location": "wheels"},
      "audio": {"sound": "squealing", "similarity": 0.8}}),
    ("R5 fires, stop driving",
     {"answers": {"sound": "knocking", "timing": ["with_engine_speed"],
                  "location": "engine_lower"}}),
    ("R7 fires, R8 partial",
     {"answers": {"sound": "hissing", "location": "engine_bay", "symptom": ["running_hot"]}}),
    ("No match, uncertain",
     {"answers": {"sound": "whining", "timing": ["braking"], "location": "underneath"}}),
]


class NoOpMatcher:
    """Returns a fixed match so only the upload and ffmpeg conversion are timed."""

    def match(self, wav_path):
        return {"sound": "squealing", "similarity": 0.8}


def avg_ms(fn, runs):
    start = time.perf_counter()
    for _ in range(runs):
        fn()
    return (time.perf_counter() - start) / runs * 1000


def main() -> None:
    start = time.perf_counter()
    controller = SessionController.from_folders(REPO_ROOT / "kb", MEDIA, matcher=NoOpMatcher())
    client = create_app(controller, MEDIA).test_client()
    startup_ms = (time.perf_counter() - start) * 1000

    lines = [
        f"CarSense API timing, {datetime.now():%Y-%m-%d %H:%M}",
        f"Python {platform.python_version()}, {platform.system()} {platform.release()}, "
        f"{platform.processor() or platform.machine()}",
        f"Flask test client (no network), {RUNS} runs per request, "
        f"{UPLOAD_RUNS} for uploads",
        "",
        f"{'Request':<44}{'Avg ms':>10}",
    ]

    def row(name, ms):
        lines.append(f"{name:<44}{ms:>10.3f}")

    row("GET /api/questions", avg_ms(lambda: client.get("/api/questions"), RUNS))
    row("GET /api/clips", avg_ms(lambda: client.get("/api/clips"), RUNS))
    timings = []
    for name, body in SCENARIOS:
        client.post("/api/diagnose", json=body)
        ms = avg_ms(lambda: client.post("/api/diagnose", json=body), RUNS)
        timings.append(ms)
        row(f"POST /api/diagnose, {name}", ms)
    row("POST /api/diagnose, average", sum(timings) / len(timings))

    if shutil.which("ffmpeg"):
        data = CLIP.read_bytes()

        def send():
            r = client.post("/api/diagnose", content_type="multipart/form-data", data={
                "answers": json.dumps(SCENARIOS[0][1]["answers"]),
                "recording": (io.BytesIO(data), "noise.wav")})
            assert r.status_code == 200, r.get_json()

        row("POST /api/diagnose with 4 s recording*", avg_ms(send, UPLOAD_RUNS))
        lines.append("* upload + ffmpeg conversion to 16 kHz mono WAV; matcher stubbed out")
    else:
        lines.append("ffmpeg not installed, upload timing skipped")

    lines += ["", f"App startup (load and validate kb, build controller): {startup_ms:.2f} ms"]
    report = "\n".join(lines) + "\n"
    print(report)
    out = REPO_ROOT / "report" / "logs" / "api_timing.txt"
    out.write_text(report, encoding="utf-8")
    print(f"Saved to {out.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
