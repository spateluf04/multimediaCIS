"""Leave-one-out accuracy of the AudioMatcher over the 27 reference clips.

Each clip in turn is held out and matched against the other 26. Saves the
accuracy per sound type, the confusion matrix and timings to
report/logs/audio_eval.txt.

Run from backend/:  python tests/eval_audio.py
"""

import json
import platform
import sys
import time
from datetime import datetime
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from carsense.audio.audio_analyzer import AudioAnalyzer  # noqa: E402
from carsense.audio.audio_clip import AudioClip  # noqa: E402
from carsense.audio.audio_matcher import AudioMatcher  # noqa: E402

CLIPS_JSON = REPO_ROOT / "media" / "clips" / "clips.json"
OUT = REPO_ROOT / "report" / "logs" / "audio_eval.txt"


def evaluate() -> dict:
    entries = json.loads(CLIPS_JSON.read_text(encoding="utf-8"))
    analyzer = AudioAnalyzer()
    refs, analyze_ms = [], []
    for c in entries:
        clip = AudioClip.load(REPO_ROOT / "media" / c["file"], c["id"], c["sound_type"])
        start = time.perf_counter()
        refs.append((c["id"], c["sound_type"], analyzer.analyze(clip)))
        analyze_ms.append((time.perf_counter() - start) * 1000)

    sounds = list(dict.fromkeys(c["sound_type"] for c in entries))
    confusion = {s: {t: 0 for t in sounds} for s in sounds}
    rows, top3, match_ms = [], 0, []
    for i, (clip_id, sound, features) in enumerate(refs):
        matcher = AudioMatcher(refs[:i] + refs[i + 1:], analyzer)
        start = time.perf_counter()
        ranked = matcher.rank(features)
        match_ms.append((time.perf_counter() - start) * 1000)
        guess = ranked[0]
        confusion[sound][guess["sound"]] += 1
        top3 += sound in [r["sound"] for r in ranked[:3]]
        rows.append((clip_id, sound, guess["sound"], guess["clip"], guess["similarity"]))
    return {"sounds": sounds, "confusion": confusion, "rows": rows, "top3": top3,
            "analyze_ms": analyze_ms, "match_ms": match_ms, "n": len(refs)}


def report(r: dict) -> str:
    sounds, conf, n = r["sounds"], r["confusion"], r["n"]
    correct = sum(conf[s][s] for s in sounds)
    lines = [
        f"CarSense audio matcher, leave-one-out evaluation, {datetime.now():%Y-%m-%d %H:%M}",
        f"Python {platform.python_version()}, {platform.system()} {platform.release()}",
        f"{n} reference clips, {len(sounds)} sound types; each clip matched against the "
        f"other {n - 1}",
        "",
        f"Overall accuracy: {correct}/{n} = {correct / n:.0%}  "
        f"(chance = {1 / len(sounds):.0%})",
        f"Correct sound in top 3: {r['top3']}/{n} = {r['top3'] / n:.0%}",
        "",
        f"{'Sound type':<12}{'Correct':>8}{'Total':>7}{'Accuracy':>10}",
    ]
    for s in sounds:
        total = sum(conf[s].values())
        lines.append(f"{s:<12}{conf[s][s]:>8}{total:>7}{conf[s][s] / total:>10.0%}")
    lines += ["", "Confusion matrix (rows = true sound, columns = matched sound)", ""]
    short = [s[:5] for s in sounds]
    lines.append(f"{'':<12}" + "".join(f"{h:>7}" for h in short))
    for s in sounds:
        lines.append(f"{s:<12}" + "".join(f"{conf[s][t]:>7}" for t in sounds))
    lines += ["", f"{'Clip':<13}{'True':<11}{'Matched':<11}{'Nearest clip':<14}Similarity"]
    for clip_id, sound, guess, near, sim in r["rows"]:
        mark = "" if sound == guess else "  x"
        lines.append(f"{clip_id:<13}{sound:<11}{guess:<11}{near:<14}{sim:.3f}{mark}")
    a, m = r["analyze_ms"], r["match_ms"]
    lines += [
        "",
        f"Feature extraction: {sum(a) / len(a):.1f} ms per 4-5 s clip on average",
        f"Matching against {n - 1} clips: {sum(m) / len(m):.2f} ms on average",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    text = report(evaluate())
    print(text)
    OUT.write_text(text, encoding="utf-8")
    print(f"Saved to {OUT.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
