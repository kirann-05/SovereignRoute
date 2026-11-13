"""Summarize a live run's per-question log (scripts/live_eval.py writes *.questions.jsonl) with 95% intervals.

    uv run python -m evaluation.live_summary runs/main/analysis/live_arc_alpha015.questions.jsonl

A hundred-question run is one sample of a long-run promise; the Wilson interval says how far it can be trusted.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    """95% Wilson score interval for k successes in n trials (None when n is 0)."""
    if n == 0:
        return None
    p, d = k / n, 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, centre - half), min(1.0, centre + half)


def summarize(path: Path | str) -> dict:
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    ok = [r for r in rows if not r.get("error")]
    kept = [r for r in ok if not r["escalated"]]
    esc = [r for r in ok if r["escalated"]]
    right = sum(r["answer"] == r["gold"] for r in ok)
    kept_wrong = sum(r["answer"] != r["gold"] for r in kept)
    small_right = sum(r["small_answer"] == r["gold"] for r in ok)
    large_right = sum(r["large_answer"] == r["gold"] for r in esc)

    def share(k: int, n: int) -> dict:
        ci = wilson(k, n)
        return {"k": k, "n": n, "rate": k / n if n else None, "ci95": list(ci) if ci else None}

    return {
        "questions": len(rows),
        "errors": len(rows) - len(ok),
        "accuracy": share(right, len(ok)),
        "small_alone_accuracy": share(small_right, len(ok)),
        "kept_error": share(kept_wrong, len(kept)),
        "escalated": share(len(esc), len(ok)),
        "large_accuracy_on_escalated": share(large_right, len(esc)),
    }


def _fmt(x: dict) -> str:
    return "n/a" if x["rate"] is None else f"{x['rate']:.1%} [{x['ci95'][0]:.1%}, {x['ci95'][1]:.1%}]"


def main(argv: list[str] | None = None) -> int:
    for p in argv if argv is not None else sys.argv[1:]:
        s = summarize(p)
        print(f"{p}: {s['questions']} questions, {s['errors']} errors")
        print(
            f"  accuracy {_fmt(s['accuracy'])} | 3B alone {_fmt(s['small_alone_accuracy'])} | "
            f"kept answers wrong {_fmt(s['kept_error'])}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
