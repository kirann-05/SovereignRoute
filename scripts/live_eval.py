"""End-to-end evidence run: questions through the running service while the egress monitor watches it.

    uv run python scripts/live_eval.py --n 100                       # MMLU test questions no collection log holds
    uv run python scripts/live_eval.py --dataset arc --n 0           # every four-option ARC-Challenge question

The service must already be running on --port. Writes the evaluation harness's report (accuracy, routing, latency)
plus what the egress monitor saw to --out, and every answer to the same name with .questions.jsonl. The
workbench's Results page shows the MMLU runs.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import threading
import time
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evaluation import harness  # noqa: E402
from sovereignty.egress_monitor import EgressMonitor, exposed_listeners, inbound_clients, violations  # noqa: E402
from study.arc import load_arc  # noqa: E402
from study.mmlu import load_split, sample_items  # noqa: E402
from study.records import done_keys  # noqa: E402


def service_pid(port: int) -> int:
    out = subprocess.run(["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"], capture_output=True, text=True).stdout.split()
    if not out:
        raise SystemExit(f"nothing is listening on port {port}; start the service first")
    return int(out[0])


def resources() -> dict:
    """One macOS reading: free memory %, swap used (MB), and any thermal warning. Missing tools give None."""

    def run(cmd: list[str]) -> str:
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout
        except (OSError, subprocess.SubprocessError):
            return ""

    free = re.search(r"free percentage: (\d+)%", run(["memory_pressure", "-Q"]))
    swap = re.search(r"used = ([\d.]+)M", run(["sysctl", "vm.swapusage"]))
    therm = run(["pmset", "-g", "therm"])
    return {
        "memory_free_pct": int(free.group(1)) if free else None,
        "swap_used_mb": float(swap.group(1)) if swap else None,
        "thermal_warning": "No performance warning level has been recorded" not in therm if therm else None,
    }


def questions(a: argparse.Namespace) -> tuple[list, dict]:
    """The items to send, and how they were chosen."""
    if a.dataset == "arc":
        pool, skipped = load_arc(a.arc_dir, subject=a.arc_subject)
        meta = {"dataset": "arc_challenge", "subject_sent": a.arc_subject, "skipped_not_four_options": skipped}
    else:
        logs = sorted((ROOT / "runs" / "main").glob("*.jsonl"))
        excluded = set().union(*(done_keys(p) for p in logs))
        pool = [it for it in load_split(a.mmlu_dir, "test") if (it.dataset, it.item_id) not in excluded]
        meta = {"dataset": "mmlu", "excluded_logged_questions": len(excluded)}
    items = pool if a.n <= 0 else sample_items(pool, min(a.n, len(pool)), a.seed)
    return items, meta | {"pool": len(pool)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--endpoint", default="/answer", choices=("/answer", "/agent/run"))
    ap.add_argument("--dataset", default="mmlu", choices=("mmlu", "arc"))
    ap.add_argument("--n", type=int, default=100, help="questions to sample; 0 or less sends the whole pool")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--mmlu-dir", default="data/mmlu/all")
    ap.add_argument("--arc-dir", default="data/arc")
    ap.add_argument("--arc-subject", default="miscellaneous")
    ap.add_argument("--out", type=Path, default=ROOT / "runs" / "main" / "analysis" / "live_eval.json")
    a = ap.parse_args(argv)

    items, meta = questions(a)
    port_url = f"http://127.0.0.1:{a.port}"
    policy = json.loads(subprocess.run(["curl", "-s", port_url + "/policy"], capture_output=True, text=True).stdout)
    pid = service_pid(a.port)
    monitor = EgressMonitor([pid], include_children=True)
    done, polls, peak, bad, exposed, inbound = threading.Event(), 0, 0, {}, {}, {}

    timeline: list[dict] = []
    t0 = time.monotonic()

    def watch() -> None:
        nonlocal polls, peak
        while True:
            if polls % 30 == 0:  # about every 30 s: memory, swap, heat and how far the run has got
                timeline.append({"t": round(time.monotonic() - t0), "answered": progress["n"]} | resources())
            conns = monitor.poll()
            polls, peak = polls + 1, max(peak, len(conns))
            for c in violations(conns):
                bad.setdefault((c.pid, c.proto, c.local, c.remote), c.describe())
            for c in exposed_listeners(conns):
                exposed.setdefault((c.pid, c.proto, c.local), c.describe())
            for c in inbound_clients(conns):
                inbound.setdefault((c.pid, c.proto, c.local, c.remote), c.describe())
            if done.wait(1.0):
                return

    per_q = a.out.with_suffix(".questions.jsonl")
    log = per_q.open("w", encoding="utf-8")
    progress = {"n": 0}

    def record(item, r, ms) -> None:
        row = {"id": item.item_id, "subject": item.subject, "gold": item.gold, "ms": round(ms, 1)}
        if r is None:
            row["error"] = True
        else:
            large = r["large"]["answer"] if r["large"] else None
            row |= {"answer": r["answer"], "escalated": r["escalated"], "confidence": round(r["confidence"], 6),
                    "small_answer": r["small"]["answer"], "large_answer": large}  # fmt: skip
        log.write(json.dumps(row) + "\n")
        log.flush()
        progress["n"] += 1
        if progress["n"] % 50 == 0:
            print(f"  {progress['n']}/{len(items)}", flush=True)

    print(f"{len(items)} {meta['dataset']} questions -> {port_url}{a.endpoint} (policy alpha {policy.get('alpha')})", flush=True)
    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    try:
        report = harness.evaluate(harness.HttpTransport(port_url), items, a.endpoint, on_answer=record)
    finally:
        done.set()
        watcher.join()
        log.close()
    egress = {
        "clean": not bad,
        "seconds": round(time.monotonic() - t0),
        "polls": polls,
        "max_sockets_open": peak,
        "violations": sorted(bad.values()),
        "exposed_listeners": sorted(exposed.values()),
        "inbound_clients": sorted(inbound.values()),
        "method": "lsof poll every second of the service process and its children for the whole run",
    }
    run = {"endpoint": a.endpoint, "n": len(items), "seed": a.seed, "date": time.strftime("%Y-%m-%d"),
           "policy_alpha": policy.get("alpha"), "policy_threshold": policy.get("threshold")} | meta  # fmt: skip
    timeline.append({"t": round(time.monotonic() - t0), "answered": progress["n"]} | resources())
    out = asdict(report) | {"run": run, "egress": egress, "resources": timeline}
    a.out.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    kept = report.accepted_accuracy
    print(
        f"accuracy {report.accuracy:.1%} | escalated {report.escalation_rate:.1%} | kept answers wrong "
        f"{'n/a' if kept is None else f'{1 - kept:.1%}'} | p50 {report.latency_ms_p50:.0f} ms p95 {report.latency_ms_p95:.0f} ms "
        f"| errors {report.n_errors} | egress {'clean' if not bad else f'{len(bad)} violation(s)'} over {egress['seconds']}s"
    )
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
