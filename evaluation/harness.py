"""Exercise a running service from the outside: accuracy, routing and latency over held-out questions.

    uv run python -m evaluation.harness --url http://127.0.0.1:8000 --mmlu-dir data/mmlu/all --n 100 \\
        --exclude-log runs/main/S_4bit.jsonl

Questions come from MMLU's test split. `--exclude-log` drops every question that appears in a collection
log, so the policy is judged on questions it was not calibrated on.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol

from study.mmlu import load_split, sample_items
from study.records import McItem, done_keys


class TransportError(Exception):
    """The request failed (connection refused, timeout, or an HTTP error status)."""


class Transport(Protocol):
    def post(self, path: str, payload: dict) -> dict: ...


class HttpTransport:
    def __init__(self, base_url: str, timeout: float = 120.0):
        self.base_url, self.timeout = base_url.rstrip("/"), timeout

    def post(self, path: str, payload: dict) -> dict:
        req = urllib.request.Request(
            self.base_url + path, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}, method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.load(resp)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            raise TransportError(str(e)) from e


def percentile(values: Sequence[float], q: float) -> float:
    """The q-th percentile (0..100) by linear interpolation between the two nearest ranks."""
    if not values:
        raise ValueError("percentile of an empty sequence")
    if not 0 <= q <= 100:
        raise ValueError("q must be between 0 and 100")
    ordered = sorted(values)
    rank = (len(ordered) - 1) * q / 100
    lo, hi = math.floor(rank), min(math.floor(rank) + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (rank - lo)


@dataclass(frozen=True)
class EvalReport:
    n_requests: int
    n_errors: int
    accuracy: float  # final answers against gold
    escalation_rate: float
    accepted_accuracy: float | None  # accuracy of the small model on the answers it kept (None if it kept none)
    escalated_accuracy: float | None  # accuracy of the large model on the questions it was asked
    latency_ms_mean: float
    latency_ms_p50: float
    latency_ms_p95: float
    latency_ms_max: float
    mean_small_ms: float
    mean_large_ms: float | None
    estimated_speedup_vs_always_large: float | None  # mean large latency / mean cascade latency; an estimate


def to_payload(item: McItem) -> dict:
    return {"subject": item.subject, "question": item.question, "choices": list(item.choices)}


def evaluate(
    transport: Transport,
    items: Sequence[McItem],
    endpoint: str = "/answer",
    clock: Callable[[], float] = time.perf_counter,
    on_answer: Callable[[McItem, dict | None, float], None] | None = None,
) -> EvalReport:
    """Send every item, score it against its gold letter. `on_answer(item, response or None on error, ms)` sees
    each result as it arrives (for a per-question log)."""
    right, kept_right, kept, esc_right, esc, errors = 0, 0, 0, 0, 0, 0
    total_ms: list[float] = []
    small_ms: list[float] = []
    large_ms: list[float] = []
    for item in items:
        t0 = clock()
        try:
            r = transport.post(endpoint, to_payload(item))
        except TransportError:
            errors += 1
            if on_answer:
                on_answer(item, None, (clock() - t0) * 1000)
            continue
        total_ms.append((clock() - t0) * 1000)
        if on_answer:
            on_answer(item, r, total_ms[-1])
        small_ms.append(r["small"]["latency_ms"])
        correct = r["answer"] == item.gold
        right += correct
        if r["escalated"]:
            esc += 1
            esc_right += correct
            large_ms.append(r["large"]["latency_ms"])
        else:
            kept += 1
            kept_right += correct
    n = len(total_ms)
    if n == 0:
        raise RuntimeError(f"all {len(items)} requests failed; is the service running?")
    mean_total = sum(total_ms) / n
    mean_large = sum(large_ms) / len(large_ms) if large_ms else None
    return EvalReport(
        n_requests=len(items),
        n_errors=errors,
        accuracy=right / n,
        escalation_rate=esc / n,
        accepted_accuracy=kept_right / kept if kept else None,
        escalated_accuracy=esc_right / esc if esc else None,
        latency_ms_mean=mean_total,
        latency_ms_p50=percentile(total_ms, 50),
        latency_ms_p95=percentile(total_ms, 95),
        latency_ms_max=max(total_ms),
        mean_small_ms=sum(small_ms) / n,
        mean_large_ms=mean_large,
        estimated_speedup_vs_always_large=mean_large / mean_total if mean_large else None,
    )


def main(argv: Sequence[str] | None = None, transport_factory: Callable[[str], Transport] = HttpTransport) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--endpoint", default="/answer", choices=("/answer", "/agent/run"))
    ap.add_argument("--mmlu-dir", type=Path, required=True)
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--exclude-log", type=Path, nargs="*", default=[])
    ap.add_argument("--json-out", type=Path)
    a = ap.parse_args(argv)

    excluded = set().union(*(done_keys(p) for p in a.exclude_log)) if a.exclude_log else set()
    pool = [it for it in load_split(a.mmlu_dir, "test") if (it.dataset, it.item_id) not in excluded]
    items = sample_items(pool, a.n, a.seed)
    print(f"{len(items)} held-out questions ({len(excluded)} excluded) -> {a.url}{a.endpoint}")
    report = evaluate(transport_factory(a.url), items, a.endpoint)

    pct = lambda v: "n/a" if v is None else f"{v:.1%}"  # noqa: E731
    print(
        f"  accuracy {report.accuracy:.1%} | escalated {report.escalation_rate:.1%} | "
        f"small model right on {pct(report.accepted_accuracy)} of the answers it kept, "
        f"large on {pct(report.escalated_accuracy)} of the rest"
    )
    print(
        f"  latency ms: mean {report.latency_ms_mean:.0f}  p50 {report.latency_ms_p50:.0f}  "
        f"p95 {report.latency_ms_p95:.0f}  max {report.latency_ms_max:.0f}"
        f" | errors {report.n_errors}"
    )
    if report.estimated_speedup_vs_always_large is not None:
        print(f"  estimated speed-up over always asking the large model: {report.estimated_speedup_vs_always_large:.2f}x")
    if a.json_out:
        run = {
            "endpoint": a.endpoint,
            "n": len(items),
            "seed": a.seed,
            "held_out_pool": len(pool),
            "excluded_logged_questions": len(excluded),
            "date": time.strftime("%Y-%m-%d"),
        }
        a.json_out.write_text(json.dumps(asdict(report) | {"run": run}, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
