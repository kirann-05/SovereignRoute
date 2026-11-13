"""Choose the workbench's demo questions by running candidates through the live service.

    uv run python scripts/pick_demo_questions.py            # the real service must be running on --port

Candidates are short MMLU test questions that no collection log holds, from subjects a general audience knows.
Each is sent to the live service; the script keeps a mix that shows both behaviours (the 3B model keeps its answer,
or the question goes to the 8B model) and records what happened, so the demo list can say what to expect. The
answers are not edited: a question the models got wrong stays labelled wrong if it is kept.

Writes orchestration/static/demo_questions.json, which the workbench serves at /demo/questions.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evaluation.harness import HttpTransport, to_payload  # noqa: E402
from study.mmlu import load_split, sample_items  # noqa: E402
from study.records import done_keys  # noqa: E402

SUBJECTS = (
    "high_school_geography", "astronomy", "high_school_biology", "computer_security", "high_school_macroeconomics",
    "nutrition", "college_physics", "high_school_chemistry", "world_religions", "high_school_computer_science",
    "electrical_engineering", "global_facts",
)  # fmt: skip
OUT = ROOT / "orchestration" / "static" / "demo_questions.json"


def readable(it) -> bool:
    return len(it.question) <= 160 and all(len(c) <= 60 for c in it.choices) and "___" not in it.question


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--per-subject", type=int, default=3)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--keep", type=int, default=6, help="questions to keep for each behaviour")
    a = ap.parse_args(argv)

    used = set().union(*(done_keys(p) for p in sorted((ROOT / "runs" / "main").glob("*.jsonl"))))
    pool = [it for it in load_split(ROOT / "data" / "mmlu" / "all", "test") if (it.dataset, it.item_id) not in used]
    candidates = []
    for subject in SUBJECTS:
        mine = [it for it in pool if it.subject == subject and readable(it)]
        candidates += sample_items(mine, min(a.per_subject, len(mine)), a.seed)
    transport = HttpTransport(f"http://127.0.0.1:{a.port}")
    tried = []
    for i, it in enumerate(candidates, 1):
        t0 = time.perf_counter()
        r = transport.post("/answer", to_payload(it))
        tried.append((it, r, (time.perf_counter() - t0) * 1000))
        print(
            f"  {i}/{len(candidates)} {it.subject}: {'8B' if r['escalated'] else '3B'} "
            f"{'right' if r['answer'] == it.gold else 'wrong'}",
            flush=True,
        )

    def entry(it, r, ms) -> dict:
        return {
            "id": it.item_id, "subject": it.subject, "question": it.question, "choices": list(it.choices), "gold": it.gold,
            "expected_route": "large" if r["escalated"] else "small", "answer_when_tested": r["answer"],
            "right_when_tested": r["answer"] == it.gold, "confidence_when_tested": round(r["confidence"], 4),
        }  # fmt: skip

    kept = [t for t in tried if not t[1]["escalated"] and t[1]["answer"] == t[0].gold]
    escalated = [t for t in tried if t[1]["escalated"] and t[1]["answer"] == t[0].gold]
    wrong = [t for t in tried if t[1]["answer"] != t[0].gold]

    def spread(group: list, n: int) -> list:
        """At most one per subject first, so the list covers many subjects."""
        seen, first, rest = set(), [], []
        for t in group:
            (rest if t[0].subject in seen else first).append(t)
            seen.add(t[0].subject)
        return (first + rest)[:n]

    chosen = spread(kept, a.keep) + spread(escalated, a.keep) + spread(wrong, 1)
    with urllib.request.urlopen(f"http://127.0.0.1:{a.port}/policy", timeout=10) as resp:
        policy = json.load(resp)
    out = {
        "note": "Held-out MMLU test questions, tested on the live service with the policy below. Live answers can differ "
        "slightly from these records if the models or policy change.",
        "tested": time.strftime("%Y-%m-%d"),
        "tried": len(tried),
        "policy": {"alpha": policy["alpha"], "threshold": policy["threshold"]},
        "questions": [entry(*t) for t in chosen],
    }
    OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"tried {len(tried)}: {len(kept)} kept and right, {len(escalated)} escalated and right, {len(wrong)} wrong; "
          f"kept {len(out['questions'])} in {OUT.relative_to(ROOT)}")  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
