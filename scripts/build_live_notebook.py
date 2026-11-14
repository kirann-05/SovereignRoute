"""Build notebooks/live_checks.ipynb: short cells to run live in VS Code, in front of an examiner.

    uv run python scripts/build_live_notebook.py          # write, execute to verify, then save WITHOUT outputs
    uv run python scripts/build_live_notebook.py --keep   # keep the outputs (for checking only)

Every cell runs in seconds on the real logs. The first cell prints the date, time and code version, so the outputs
are visibly produced on the spot, and the settings it defines (target error, random seed, repeats) can be changed
and the notebook re-run: the numbers change accordingly. It is saved empty on purpose: nothing is pre-computed.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

import nbformat
from nbclient import NotebookClient
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "notebooks" / "live_checks.ipynb"

# fmt: off
CELLS: list[tuple[str, str]] = [
    ("md", """# SovereignRoute: live checks

Run each cell with **Shift + Enter** (kernel: the project's `.venv`). Nothing is saved in this notebook: every number
below is computed now, from the logged model answers in `runs/main` and, in the last cells, from the code and the
running service. Change the settings in the first cell and run everything again (**Run All**) to see the numbers move."""),
    ("code", """# Settings: change any of these and press Run All.
ALPHA = 0.15     # target: at most this share of the answers the 3B model keeps may be wrong
DELTA = 0.10     # allowed chance that a calibration misses the target
SEED = 7         # which random split of the questions to use
REPEATS = 500    # how many fresh calibrations to test the promise on

import datetime
import platform
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = next(p for p in [Path.cwd(), *Path.cwd().parents] if (p / "pyproject.toml").exists())
sys.path.insert(0, str(ROOT))
RUN = ROOT / "runs" / "main"
commit = subprocess.run(["git", "log", "-1", "--format=%h %ad", "--date=format:%d %b %H:%M"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
print("run at      ", datetime.datetime.now().strftime("%d %b %Y, %H:%M:%S"))
print("machine     ", platform.machine(), platform.mac_ver()[0] or platform.platform(), "| Python", platform.python_version())
print("code version", commit)
print(f"settings     ALPHA={ALPHA}  DELTA={DELTA}  SEED={SEED}  REPEATS={REPEATS}")"""),
    ("md", "## 1. The logged answers\nEach model answered MMLU questions once; the log keeps the probability it gave each option."),
    ("code", """from study.analyze import load

s = load(RUN, "S_4bit")          # the 3B model, 4-bit, as deployed
print(f"3B model: {len(s):,} logged questions, accuracy {s.accuracy:.1%}")
rng = np.random.default_rng(SEED)
for i in rng.choice(len(s), 3, replace=False):
    print(f"  {s.subject[i]:28} confidence {s.msp[i]:.2f}   {'right' if s.correct[i] else 'wrong'}")"""),
    ("md", "## 2. The problem: confidence overstates accuracy"),
    ("code", """order = np.argsort(s.msp)
print(f"{'confidence band':>18} {'avg confidence':>15} {'actual accuracy':>16}")
for chunk in np.array_split(order, 5):
    lo, hi = s.msp[chunk].min(), s.msp[chunk].max()
    print(f"{lo:8.2f} to {hi:5.2f} {s.msp[chunk].mean():15.1%} {s.correct[chunk].mean():16.1%}")
print(f"\\noverall: {s.msp.mean():.1%} confident, {s.accuracy:.1%} right")"""),
    ("md", "## 3. Calibrate the threshold (fit on one part, test on questions it never saw)"),
    ("code", """from study.analyze import three_way_split
from study.replay.rules import EmpiricalRisk, FixedThreshold, LearnThenTest, grid_from_pilot

split = three_way_split(len(s), seed=SEED)
grid = grid_from_pilot(s.msp[split.pilot], top_acceptance=0.2)
print(f"calibration {len(split.pool)} questions | held-out test {len(split.test)} questions\\n")
print(f"{'rule':20} {'threshold':>9} {'3B keeps':>9} {'kept answers wrong':>19}  target {ALPHA:.0%}")
for rule in (FixedThreshold(0.9), EmpiricalRisk(grid), LearnThenTest(grid)):
    theta = rule.fit(s.msp[split.pool], s.correct[split.pool], ALPHA, DELTA)
    keep = s.msp[split.test] >= theta
    err = (~s.correct[split.test][keep]).mean() if keep.any() else 0.0
    print(f"{rule.name:20} {theta:9.4f} {keep.mean():9.1%} {err:19.1%}")"""),
    ("md", """## 4. Does the promise hold? Recalibrate many times on fresh samples
Each repeat calibrates on 300 random questions and checks the kept answers on all the other questions. The promise:
the error stays within ALPHA in at least 1 - DELTA of the repeats. With a finite number of repeats the measured share
wobbles by about two standard errors either side, printed below."""),
    ("code", """import time

rest = np.concatenate([split.pool, split.test])  # everything except the pilot part that placed the thresholds
rng = np.random.default_rng(SEED)
t0 = time.perf_counter()
broke = {"plug-in-empirical": 0, "R2-ltt": 0}
for _ in range(REPEATS):
    order = rng.permutation(rest)
    cal, check = order[:300], order[300:]
    for rule in (EmpiricalRisk(grid), LearnThenTest(grid)):
        keep = s.msp[check] >= rule.fit(s.msp[cal], s.correct[cal], ALPHA, DELTA)
        risk = (~s.correct[check][keep]).mean() if keep.any() else 0.0
        broke[rule.name] += risk > ALPHA
wobble = 2 * np.sqrt(DELTA * (1 - DELTA) / REPEATS)
for name, k in broke.items():
    print(f"{name:20} broke the {ALPHA:.0%} target in {k / REPEATS:5.1%} of {REPEATS} calibrations")
print(f"allowed: {DELTA:.0%}, give or take {wobble:.1%} from using {REPEATS} repeats   ({time.perf_counter() - t0:.1f} s)")"""),
    ("md", "## 5. The cascade end to end: 3B first, 8B only when the policy says so (10 random splits)"),
    ("code", """from study.compare import align_probs, load_probs, throughput

small, large = align_probs(load_probs(RUN, "S_4bit"), load_probs(RUN, "L_4bit"))
t_s, t_l = 1 / throughput(RUN, "S_4bit"), 1 / throughput(RUN, "L_4bit")
rows = []
for k in range(10):
    sp = three_way_split(len(small), seed=SEED + k)
    cal = small.take(sp.pool)
    theta = LearnThenTest(grid_from_pilot(small.p1[sp.pilot], top_acceptance=0.2)).fit(cal.p1, cal.correct, ALPHA, DELTA)
    t = sp.test
    keep = small.p1[t] >= theta
    rows.append((small.correct[t].mean(), large.correct[t].mean(), np.where(keep, small.correct[t], large.correct[t]).mean(),
                 keep.mean(), (~small.correct[t][keep]).mean() if keep.any() else 0.0, (t_s + (1 - keep.mean()) * t_l) / t_l))
r = np.array(rows)
print(f"{len(sp.test)} test questions per split; mean over 10 splits (lowest to highest)\\n")
for i, name in enumerate(("3B alone", "8B alone", "cascade", "3B keeps", "kept answers wrong")):
    print(f"  {name:20} {r[:, i].mean():6.1%}   ({r[:, i].min():.1%} to {r[:, i].max():.1%})")
print(f"  {'compute vs 8B':20} {r[:, 5].mean():6.2f}x")"""),
    ("md", "## 6. Train the difficulty predictor and score it on held-out questions"),
    ("code", """from study.difficulty import load_dataset, train_and_evaluate

t0 = time.perf_counter()
res = train_and_evaluate(load_dataset(RUN, "S_4bit"), seed=SEED)
print(f"trained on {res['n_train']:,} questions, tested on {res['n_test']:,} held-out questions ({time.perf_counter() - t0:.1f} s)")
for name, a in res["auroc"].items():
    print(f"  held-out AUROC  {name:32} {a:.3f}")"""),
    ("md", "## 7. Run tests now"),
    ("code", """tests = ["tests/test_rules.py", "tests/test_api.py", "tests/test_prefix_cache.py", "tests/test_live_summary.py", "tests/test_arc.py"]
proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--no-header", "--color=no", *tests],
                      cwd=ROOT, capture_output=True, text=True)
print(proc.stdout.strip().splitlines()[-1])
print("(the full suite: run `uv run pytest` in the terminal)")"""),
    ("md", "## 8. Ask the service (the real models if it is running, otherwise the mock in-process)\nEdit the question and run the cell again."),
    ("code", """import json
import urllib.request

QUESTION = {"subject": "miscellaneous", "question": "What is the capital of India?",
            "choices": ["Mumbai", "New Delhi", "Kolkata", "Chennai"]}

def ask(question):
    req = urllib.request.Request("http://127.0.0.1:8000/agent/run", data=json.dumps(question).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r), "live service, real models"

try:
    reply, where = ask(QUESTION)
except OSError:
    from fastapi.testclient import TestClient

    from orchestration.config import Settings
    from orchestration.main import create_app
    with TestClient(create_app(Settings(backend="mock"))) as c:
        reply, where = c.post("/agent/run", json=QUESTION).json(), "mock models in-process (start the service for real answers)"
print(where)
print(f"answer {reply['answer']}) {QUESTION['choices']['ABCD'.index(reply['answer'])]}")
print(f"3B confidence {reply['confidence']:.1%} vs threshold {reply['threshold']:.1%} -> {'escalated to the 8B' if reply['escalated'] else 'kept by the 3B'}")
print("workflow", " -> ".join(reply["trace"]), f"| {reply['latency_ms']:.0f} ms")"""),
    ("code", """from sovereignty.egress_monitor import EgressMonitor, violations

pids = subprocess.run(["lsof", "-nP", "-iTCP:8000", "-sTCP:LISTEN", "-t"], capture_output=True, text=True).stdout.split()
if pids:
    conns = EgressMonitor([int(pids[0])], include_children=True).poll()
    out = violations(conns)
    print(f"service process {pids[0]}: {len(conns)} sockets, {len(out)} connections to another machine")
    for c in out:
        print("  ", c.describe())
else:
    print("the service is not running; start it to check its network connections")"""),
]
# fmt: on


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keep", action="store_true", help="keep the outputs instead of clearing them after the check run")
    a = ap.parse_args(argv)
    nb = new_notebook()
    nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3 (.venv)", "language": "python"}
    nb.metadata["language_info"] = {"name": "python"}
    nb.cells = [new_markdown_cell(src) if kind == "md" else new_code_cell(src) for kind, src in CELLS]
    nbformat.write(nb, OUT)
    subprocess.run([sys.executable, "-m", "ruff", "format", "--quiet", str(OUT)], check=True)
    nb = nbformat.read(OUT, as_version=4)
    t0 = time.perf_counter()
    NotebookClient(nb, timeout=300, kernel_name="python3", resources={"metadata": {"path": str(OUT.parent)}}).execute()
    took = time.perf_counter() - t0
    if not a.keep:
        for cell in nb.cells:
            if cell.cell_type == "code":
                cell.outputs, cell.execution_count = [], None
    nbformat.write(nb, OUT)
    print(f"wrote {OUT.relative_to(ROOT)}: executed cleanly in {took:.0f} s, saved {'with' if a.keep else 'without'} outputs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
