"""End-to-end evidence run: held-out questions through the running service while the egress monitor watches it.

    uv run python scripts/live_eval.py --n 100            # the service must already be running on --url

Writes runs/main/analysis/live_eval.json: the evaluation harness's report (accuracy, routing, latency) plus what
the egress monitor saw over the whole run. The workbench's Results page shows it.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evaluation import harness  # noqa: E402
from sovereignty.egress_monitor import EgressMonitor, exposed_listeners, inbound_clients, violations  # noqa: E402


def service_pid(port: int) -> int:
    out = subprocess.run(["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"], capture_output=True, text=True).stdout.split()
    if not out:
        raise SystemExit(f"nothing is listening on port {port}; start the service first")
    return int(out[0])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--endpoint", default="/answer", choices=("/answer", "/agent/run"))
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--mmlu-dir", default="data/mmlu/all")
    ap.add_argument("--out", type=Path, default=ROOT / "runs" / "main" / "analysis" / "live_eval.json")
    a = ap.parse_args(argv)

    pid = service_pid(a.port)
    monitor = EgressMonitor([pid], include_children=True)
    done, polls, peak, bad, exposed, inbound = threading.Event(), 0, 0, {}, {}, {}

    def watch() -> None:
        nonlocal polls, peak
        while True:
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

    logs = sorted(str(p) for p in (ROOT / "runs" / "main").glob("*.jsonl"))
    t0 = time.monotonic()
    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    try:
        harness.main([
            "--url", f"http://127.0.0.1:{a.port}", "--endpoint", a.endpoint, "--mmlu-dir", a.mmlu_dir,
            "--n", str(a.n), "--seed", str(a.seed), "--exclude-log", *logs, "--json-out", str(a.out),
        ])  # fmt: skip
    finally:
        done.set()
        watcher.join()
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
    report = json.loads(a.out.read_text(encoding="utf-8")) | {"egress": egress}
    a.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"egress over {egress['seconds']}s, {polls} polls: " + ("clean" if not bad else f"{len(bad)} violation(s)"))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
