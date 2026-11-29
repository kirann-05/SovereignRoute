"""Build and execute notebooks/results_walkthrough.ipynb: the study's training, evaluation and test results,
run step by step so they can be shown inside VS Code.

    uv run python scripts/build_notebook.py            # write and execute (about a minute, CPU only)
    uv run python scripts/build_notebook.py --no-run   # write only

Nothing here loads a language model: every result is computed from the logs in runs/main.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import nbformat
from nbclient import NotebookClient
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "notebooks" / "results_walkthrough.ipynb"

# fmt: off
CELLS: list[tuple[str, str]] = [
    ("md", """# SovereignRoute: training, evaluation and test results

This notebook walks through the
study end to end, from the logged model outputs to the final comparison, and runs the test suite.

**What "training" means here.** The two language models (Llama 3.2 3B and Llama 3.1 8B) are pretrained open-weight
models; they are not retrained. What is trained and evaluated in this project is the **decision layer** that sits on
top of them:

1. **Calibration**: the escalation threshold is *fitted* on labelled answers of the deployed small model, then
   *evaluated* on held-out questions (sections 3 and 4).
2. **The difficulty predictor (M10)**: a classifier *trained* to predict whether the small model is right, evaluated
   on held-out questions against the model's own confidence (section 6).

Run it in VS Code with the project's `.venv` as the kernel (top right, *Select Kernel*). Every cell runs on the CPU
in seconds from the logs in `runs/main`; no model is loaded."""),
    ("code", """import json
import subprocess
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

ROOT = next(p for p in [Path.cwd(), *Path.cwd().parents] if (p / "pyproject.toml").exists())
sys.path.insert(0, str(ROOT))
RUN = ROOT / "runs" / "main"
plt.rcParams.update({"figure.dpi": 110, "axes.spines.top": False, "axes.spines.right": False})
def pct(x, d=1):
    \"\"\"Percentage with halves rounded up (63.85 -> 63.9), as in the report and slides.\"\"\"
    return str(Decimal(f"{100 * x:.6f}").quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP)) + "%"

print("project:", ROOT.name, "| logs:", sorted(p.name for p in RUN.glob("*.jsonl")))"""),
    ("md", """## 1. The data: each model run once, every answer logged

Each model configuration answered MMLU multiple-choice questions once (five-shot prompt). For every question the log
keeps the probability the model gave each option A-D. Everything below is computed from these logs."""),
    ("code", """from study.analyze import descriptive, load

LABEL = {"S_bf16": "3B, full precision (BF16)", "S_4bit": "3B, 4-bit", "L_8bit": "8B, 8-bit", "L_4bit": "8B, 4-bit"}
models = {c: load(RUN, c) for c in LABEL}
print(f"{'model':28} {'questions':>9} {'accuracy':>9} {'mean confidence':>16}")
for c, s in models.items():
    d = descriptive(s)
    print(f"{LABEL[c]:28} {d['n']:9,d} {d['accuracy']:9.1%} {d['mean_msp']:16.3f}")

print("\\nOne raw log record:")
print(json.dumps(json.loads((RUN / "S_4bit.jsonl").open().readline()), indent=1)[:600])"""),
    ("md", """## 2. The problem: the small model is over-confident

If confidence meant what it says, the points below would sit on the diagonal. They sit below it: when the 3B model
says it is 90% sure, it is right less often than that. A hand-picked threshold on this confidence carries no
guarantee, which is what the rest of the notebook fixes."""),
    ("code", """from study.analyze import ece

s = models["S_4bit"]
order = np.argsort(s.msp)
bins = np.array_split(order, 10)
conf = [s.msp[b].mean() for b in bins]
acc = [s.correct[b].mean() for b in bins]
fig, ax = plt.subplots(figsize=(4.6, 4))
ax.plot([0.25, 1], [0.25, 1], "--", color="grey", label="perfectly calibrated")
ax.plot(conf, acc, "o-", color="#0f766e", label="3B, 4-bit")
ax.set_xlabel("confidence (top answer probability)")
ax.set_ylabel("actual accuracy")
ax.set_title(f"Reliability diagram (ECE = {ece(s.msp, s.correct):.3f})")
ax.legend()
plt.show()
print(f"mean confidence {s.msp.mean():.3f} vs accuracy {s.accuracy:.3f}: over-confident by {s.msp.mean() - s.accuracy:.3f}")"""),
    ("md", """## 3. Calibration: fit the threshold on labelled answers, evaluate on held-out questions

The questions are split into a pilot part (places the candidate thresholds), a calibration part (fits the rule) and
a held-out test part (evaluates it). Four rules are fitted for a target error of **α = 0.25** with **δ = 0.10**:
a fixed threshold, the plug-in empirical rule, the isotonic rule (UCCI-inspired) and Learn-then-Test (Angelopoulos et al., 2021)."""),
    ("code", """from study.analyze import three_way_split
from study.replay.rules import EmpiricalRisk, FixedThreshold, IsotonicPlugIn, LearnThenTest, grid_from_pilot

ALPHA, DELTA = 0.25, 0.10
split = three_way_split(len(s), seed=0)
grid = grid_from_pilot(s.msp[split.pilot], top_acceptance=0.2)
cal_s, cal_c = s.msp[split.pool], s.correct[split.pool]
test_s, test_c = s.msp[split.test], s.correct[split.test]
print(f"pilot {len(split.pilot)} | calibration {len(split.pool)} | held-out test {len(split.test)} questions\\n")
print(f"{'rule':22} {'threshold':>9} {'kept by 3B':>11} {'error of kept (target 0.25)':>28}")
for rule in (FixedThreshold(0.9), EmpiricalRisk(grid), IsotonicPlugIn(grid), LearnThenTest(grid)):
    theta = rule.fit(cal_s, cal_c, ALPHA, DELTA)
    keep = test_s >= theta
    err = (~test_c[keep]).mean() if keep.any() else 0.0
    print(f"{rule.name:22} {theta:9.4f} {keep.mean():11.1%} {err:28.3f}")"""),
    ("md", """## 4. Evaluation: how often does each rule go over the target?

One calibration can be lucky. The requirement is *"error of kept answers at most α in at least 90% of calibrations"*,
so the calibration is repeated 1,000 times. Each time the questions are split afresh: a pilot places the thresholds, 300 questions drawn from
the rest calibrate the rule, and the error is measured on all of that rest, including the questions drawn. Only
Learn-then-Test is built to break α in at most 10% of the repeats. The plug-in and isotonic rules only estimate an
average error and carry no such allowance, so it is expected that they go over α often."""),
    ("code", """from study.replay.experiment import resplit
from study.replay.metrics import SelectiveOracle

items, rng = s.itemset("msp"), np.random.default_rng(1)
names = ("plug-in-empirical", "R1-isotonic", "R2-ltt")
stats_by_rule = {name: [] for name in names}
for _ in range(1000):
    pilot, rest = resplit(np.arange(len(items)), rng)
    cal = rest[rng.integers(0, len(rest), 300)]
    grid_b = grid_from_pilot(items.score[pilot], top_acceptance=0.2)
    oracle = SelectiveOracle(items.score[rest], items.correct[rest])
    for name, rule in zip(names, (EmpiricalRisk(grid_b), IsotonicPlugIn(grid_b), LearnThenTest(grid_b)), strict=True):
        stats_by_rule[name].append(oracle.stats(rule.fit(items.score[cal], items.correct[cal], ALPHA, DELTA)))
fig, ax = plt.subplots(figsize=(7, 3.2))
print(f"{'rule':22} {'went over target':>18} {'mean kept by 3B':>16}")
for name, color in zip(names, ("#9aa9ad", "#4b6b73", "#0f766e"), strict=True):
    stats = stats_by_rule[name]
    risks = np.array([st.risk for st in stats])
    print(f"{name:22} {np.mean(risks > ALPHA):18.0%} {np.mean([st.acceptance for st in stats]):16.0%}")
    ax.hist(risks, bins=30, alpha=0.6, color=color, label=name)
ax.axvline(ALPHA, color="#b91c1c", label="target 0.25")
ax.set_xlabel("error of the kept answers on held-out questions")
ax.set_ylabel("calibrations")
ax.legend()
plt.show()"""),
    ("md", """## 5. Deployment changes, and a comparison with rules based on published methods

On-premise deployments **quantize** the model and serve **different questions** than the calibration data. Neither
UCCI (Kotte, 2026) nor Conformal Cascade (Dou et al., 2026) is reproduced here. Two simpler one-pass rules, each
based on one part of them, are run next to Learn-then-Test (a published certified rule, not ours):

* **Isotonic rule (UCCI-inspired)**: an isotonic map from the highest option probability, with a limit on the
  *estimated* error of kept answers. UCCI itself uses a token-margin score and picks the cheapest threshold that meets
  a target cascade accuracy.
* **Set-size rule (one-pass, Conformal-Cascade-inspired)**: keeps an answer when exactly one option passes a
  split-conformal threshold, which is one rank more cautious than the textbook quantile. Conformal Cascade defaults to
  16 samples (it also permits a one-pass score), and its guarantee is on a different, marginal quantity.

Neither paper promises a limit on the error of kept answers; that is this project's yardstick. Calibrating on the
16-bit model and deploying at 4-bit is a scenario constructed here. Each simpler rule is also calibrated on the
deployed setting, so the effect of the calibration data can be read apart from the effect of the rule. Only
Learn-then-Test is built to go over the target in at most 10% of calibrations."""),
    ("code", """from study.compare import comparison

cmp = comparison(RUN, [0.25], 0.10, 300, 200, 2000, 0)
print(f"{'method':52} {'condition':48} {'mean error':>10} {'over target':>11} {'kept':>6}")
for r in cmp["guarantee"]:
    print(f"{r['method']:52} {r['condition']:48} {r['mean_risk']:10.3f} {r['violation']:11.0%} {r['acceptance']:6.0%}")

short = {"Isotonic": "Iso", "Set-size": "Set-size", "Learn-then-Test": "LTT"}
fig, axes = plt.subplots(2, 1, figsize=(8, 5.6), sharey=True)
for ax, shift, title in zip(axes, ("precision", "subject"), ("Model quantized (to 4-bit)", "Subjects changed (to STEM)"), strict=True):
    rows = [r for r in cmp["guarantee"] if r["condition"].startswith(shift)]
    before = [("calibrated at BF16" in r["condition"]) or ("source subjects" in r["condition"]) for r in rows]
    labels = [short[r["method"].split(" ")[0]] + "\\n" + ("before change" if b else "deployed setting") for r, b in zip(rows, before, strict=True)]
    colors = ["#0f766e" if r["method"].startswith("Learn-then-Test") else "#cbd5d1" if b else "#6b7f7c" for r, b in zip(rows, before, strict=True)]
    ax.bar(labels, [100 * r["violation"] for r in rows], color=colors)
    ax.axhline(10, color="black", linestyle="--", label="10%: Learn-then-Test's allowance")
    ax.set_title(title)
    ax.set_ylabel("% over target")
axes[0].legend()
plt.tight_layout()
plt.show()"""),
    ("code", """print(f"End to end with the 8B model, target 0.25 (average of {cmp['cascade'][0]['n_splits']} random splits, {cmp['cascade'][0]['n_test']} test questions each)\\n")
print(f"{'method':40} {'accuracy':>9} {'kept by 3B':>11} {'3B kept wrong':>14} {'compute':>8}")
for r in cmp["cascade"]:
    err = "-" if r["kept_error"] is None else pct(r["kept_error"])
    print(f"{r['method']:40} {pct(r['accuracy']):>9} {r['kept']:11.0%} {err:>14} {r['compute']:8.0%}")"""),
    ("md", """**Reading the table.** Calibrating on the deployed 4-bit model lowered kept-answer error for all three rules. On
the same 4-bit data Learn-then-Test had the lowest kept-answer error, but kept fewer answers and used more compute.
The isotonic rule and Learn-then-Test use the same score, so they differ only in where the line falls. This does not
show that Learn-then-Test beats either published system."""),
    ("md", """### Which checks can be trusted after compression?

Seven compression cases (rules in `docs/study/preregistration_2026-11-29.md`, full results in
`docs/study/results_2026-11-29.md`). `*` marks a label-free estimate that is wrong by more than chance.
Six of the nine significant errors in the four new cases come from the mixed 3/6-bit build; without it, 3 of 6.
DoC and ATC were designed for one fixed model facing new data. Here the model changes and the data stay fixed, outside
that design. That most errors follow the change in average confidence is partly built into the estimators.
"Did not break" does not mean safe: see the miss rates in the results file."""),
    ("code", """audit = json.loads((RUN / "analysis" / "quant_audit.json").read_text())["cells"]
print(f"{'case':34} {'real':>6} {'DoC':>8} {'ATC':>8} {'ATC-ent':>8}  old threshold broke")
for c in audit:
    cells = []
    for k in ("doc_msp", "atc_msp", "atc_ent"):
        e = c["estimators"][k]
        lo, hi = e["minus_truth_ci"]
        cells.append(f"{100 * e['predicted_change']:+7.1f}" + ("*" if lo > 0 or hi < 0 else " "))
    broke = sum(r["breaks"] for r in c["reuse"])
    print(f"{c['model'] + ', ' + c['dataset']:34} {100 * c['true_change']:+6.1f} {' '.join(cells)}  {broke} of {len(c['reuse'])} targets")"""),
    ("md", """## 6. Training the difficulty predictor (M10)

A classifier is **trained** to predict whether the 3B model answers correctly, from what the cascade knows before it
decides: the answer probabilities, the prompt length, the subject group and the subject's training accuracy. It is
evaluated on **held-out** questions with ROC curves, and a learning curve shows how it improves with more training
data. The question is whether training beats the model's own confidence."""),
    ("code", """from sklearn.metrics import roc_curve

from study.difficulty import learning_curve, load_dataset, train_and_evaluate

data = load_dataset(RUN, "S_4bit")
res = train_and_evaluate(data, seed=0)
print(f"trained on {res['n_train']:,} questions, evaluated on {res['n_test']:,} held-out questions")
for name, a in res["auroc"].items():
    print(f"  held-out AUROC  {name:32} {a:.3f}")

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 4))
for (name, score), color in zip(res["scores"].items(), ("#b45309", "#0f766e", "#4b6b73"), strict=True):
    fpr, tpr, _ = roc_curve(res["correct_test"], score)
    ax1.plot(fpr, tpr, color=color, label=f"{name} ({res['auroc'][name]:.3f})")
ax1.plot([0, 1], [0, 1], ":", color="grey")
ax1.set_title("ROC on held-out questions")
ax1.set_xlabel("false positive rate")
ax1.set_ylabel("true positive rate")
ax1.legend(fontsize=8)

curve = learning_curve(data, (100, 250, 500, 1000, 2000), repeats=10)
n = [r["n_train"] for r in curve]
ax2.errorbar(n, [r["auroc_mean"] for r in curve], yerr=[r["auroc_sd"] for r in curve], fmt="o-", color="#0f766e", label="trained predictor")
ax2.axhline(curve[0]["baseline_mean"], color="#b45309", linestyle="--", label="top probability (no training)")
ax2.set_xscale("log")
ax2.set_xlabel("training questions")
ax2.set_ylabel("held-out AUROC")
ax2.set_title("Learning curve")
ax2.legend(fontsize=8)
plt.tight_layout()
plt.show()"""),
    ("md", """**Reading the result.** More training data helps the predictor (AUROC rises from about 0.70 to 0.76), but it
levels off just below the model's own top probability. The design therefore keeps the top probability as its signal:
the candidate was trained, evaluated on held-out data, and rejected on the evidence. Beating it would need features
from the question text itself (for example sentence embeddings), which is future work."""),
    ("md", """## 7. Test results

The full automated test suite: unit tests for every rule and signal, statistical tests that the certified rule keeps
its promise, integration tests from logs to the running API, and the API contract. It needs no model and no GPU."""),
    ("code", """proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--no-header", "--color=no"],
                      cwd=ROOT, capture_output=True, text=True)
print(proc.stdout.strip().splitlines()[-1])
collected = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"],
                           cwd=ROOT, capture_output=True, text=True).stdout
per_file = {}
for line in collected.splitlines():
    if "::" in line:
        per_file[line.split("::")[0]] = per_file.get(line.split("::")[0], 0) + 1
print()
for f, k in sorted(per_file.items(), key=lambda x: -x[1]):
    print(f"{k:4d}  {f}")"""),
    ("md", """## 8. The service, end to end

The same decision as the web workbench (`http://localhost:8000/` when the service runs). Here it runs in-process with
the mock models, so it works on battery; with `SR_BACKEND=mlx` it uses the real 3B and 8B models. The mock gives
arbitrary answers: it only exercises the code path (classify, answer, verify, escalate, finalize), not the accuracy."""),
    ("code", """from fastapi.testclient import TestClient

from orchestration.config import Settings
from orchestration.main import create_app

question = {"subject": "high_school_geography", "question": "What is the capital of Australia?",
            "choices": ["Sydney", "Melbourne", "Canberra", "Perth"]}
with TestClient(create_app(Settings(backend="mock"))) as client:
    reply = client.post("/agent/run", json=question).json()
print({k: reply[k] for k in ("answer", "tier", "escalated", "confidence", "threshold", "domain", "trace")})"""),
]
# fmt: on


def build() -> nbformat.NotebookNode:
    nb = new_notebook()
    nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3 (.venv)", "language": "python"}
    nb.metadata["language_info"] = {"name": "python"}
    nb.cells = [new_markdown_cell(src) if kind == "md" else new_code_cell(src) for kind, src in CELLS]
    return nb


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-run", action="store_true", help="write the notebook without executing it")
    a = ap.parse_args(argv)
    nb = build()
    OUT.parent.mkdir(exist_ok=True)
    # Format the cells with the project's formatter first, so the notebook meets the same coding standard as the modules.
    nbformat.write(nb, OUT)
    subprocess.run([sys.executable, "-m", "ruff", "format", "--quiet", str(OUT)], check=True)
    nb = nbformat.read(OUT, as_version=4)
    if not a.no_run:
        NotebookClient(nb, timeout=600, kernel_name="python3", resources={"metadata": {"path": str(OUT.parent)}}).execute()
    nbformat.write(nb, OUT)
    print("wrote", OUT.relative_to(ROOT), "(executed)" if not a.no_run else "(not executed)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
