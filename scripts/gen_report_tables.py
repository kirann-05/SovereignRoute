"""Generate the tables the report includes, from data and code, so no number in it is typed by hand.

    uv run python scripts/gen_report_tables.py                    # decision matrices, module status, real-data tables
    uv run python scripts/gen_report_tables.py --refresh-metrics  # first rerun the tests with coverage

Writes report/generated/*.tex. The decision matrices live in this file: edit a score here and the totals,
the winner and the sensitivity column follow.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "report" / "generated"
DATA = ROOT / "report" / "data"


def tex(text: str) -> str:
    """Escape the characters LaTeX treats specially."""
    for old, new in (("\\", r"\textbackslash{}"), ("_", r"\_"), ("%", r"\%"), ("&", r"\&"), ("#", r"\#")):
        text = text.replace(old, new)
    return text


# ----------------------------------------------------------------------------------------- decision matrices


@dataclass(frozen=True)
class Criterion:
    name: str
    short: str
    weight: float


@dataclass(frozen=True)
class Matrix:
    label: str
    title: str
    criteria: tuple[Criterion, ...]
    scores: dict[str, tuple[int, ...]]  # alternative -> one 1-5 score per criterion
    note: str = ""

    def weighted(self, name: str) -> float:
        return sum(c.weight * s for c, s in zip(self.criteria, self.scores[name], strict=True))

    def equal(self, name: str) -> float:
        return sum(self.scores[name]) / len(self.criteria)

    def winner(self) -> str:
        return max(self.scores, key=self.weighted)


C = Criterion
MATRICES: tuple[Matrix, ...] = (
    Matrix(
        "engine",
        "Inference engine for an Apple Silicon laptop that must expose full answer-letter probabilities",
        (
            C("Performance on the target hardware", "Perf.", 0.25),
            C("Access to full output probabilities", "Probs", 0.20),
            C("Reliability", "Reliab.", 0.15),
            C("Maintainability and ecosystem", "Maint.", 0.15),
            C("Sovereignty fit (offline, no telemetry)", "Sovereign", 0.15),
            C("Scalability to larger hardware", "Scale", 0.10),
        ),
        {
            "MLX (mlx-lm)": (5, 5, 4, 4, 5, 2),
            "llama.cpp": (4, 3, 4, 3, 5, 4),
            "Ollama": (4, 2, 4, 5, 4, 3),
            "vLLM": (1, 4, 4, 4, 4, 5),
            "Transformers on MPS": (2, 5, 3, 4, 4, 3),
        },
        "vLLM scores 1 on performance because it targets NVIDIA GPUs and cannot use the Apple GPU of the target machine.",
    ),
    Matrix(
        "rule",
        "Deferral rule: how the escalation threshold is chosen",
        (
            C("Statistical guarantee on accepted answers", "Guarantee", 0.30),
            C("Label efficiency", "Labels", 0.15),
            C("Simplicity", "Simple", 0.15),
            C("Works for any confidence signal", "Generality", 0.15),
            C("Evidence in the literature", "Evidence", 0.10),
            C("Cost at serving time", "Serve cost", 0.15),
        ),
        {
            "Fixed threshold (R0)": (1, 5, 5, 5, 3, 5),
            "Plug-in empirical risk": (1, 3, 5, 5, 2, 5),
            "Isotonic calibration (R1)": (2, 3, 3, 5, 4, 5),
            "Conformal set size": (4, 3, 3, 2, 4, 2),
            "Learn-then-Test (R2)": (5, 2, 3, 5, 4, 5),
        },
        "With equal weights R2 and the fixed threshold tie: the choice rests on how much the guarantee matters, "
        "which is the central requirement of the project (NFR-1).",
    ),
    Matrix(
        "web",
        "Web framework for the service interface",
        (
            C("Performance overhead", "Perf.", 0.15),
            C("Request validation and contract", "Contract", 0.25),
            C("Automatic documentation", "Docs", 0.20),
            C("Learning curve and footprint", "Footprint", 0.15),
            C("Ecosystem and testing support", "Ecosystem", 0.15),
            C("Fit with a threaded model backend", "Threading", 0.10),
        ),
        {
            "FastAPI": (4, 5, 5, 4, 4, 4),
            "Flask": (3, 2, 2, 5, 5, 3),
            "Django REST Framework": (3, 4, 3, 2, 4, 3),
            "gRPC (Python)": (5, 5, 3, 2, 3, 4),
        },
    ),
    Matrix(
        "workflow",
        "Control flow for the agent workflow",
        (
            C("Clarity and traceability of the steps", "Clarity", 0.25),
            C("Testability", "Testable", 0.20),
            C("Dependency footprint and offline operation", "Footprint", 0.20),
            C("Extensibility", "Extend", 0.20),
            C("Maturity and support", "Maturity", 0.15),
        ),
        {
            "LangGraph": (5, 4, 3, 5, 4),
            "Plain Python state machine": (3, 5, 5, 3, 5),
            "LangChain AgentExecutor": (2, 3, 2, 3, 4),
            "Temporal or Prefect": (4, 3, 1, 4, 4),
        },
        "The margin over plain Python is small, which is why the plain cascade is kept as a baseline "
        "and a test requires both to reach the same decisions.",
    ),
    Matrix(
        "logs",
        "Storage format for the collection logs",
        (
            C("Crash safety and appendability", "Crash safe", 0.30),
            C("Human readability and diffing", "Readable", 0.20),
            C("Ease of analysis", "Analysis", 0.15),
            C("Size and speed at this scale", "Size", 0.15),
            C("Schema validation", "Schema", 0.20),
        ),
        {
            "JSON Lines": (5, 5, 4, 3, 4),
            "SQLite": (4, 2, 4, 4, 4),
            "Parquet": (2, 1, 5, 5, 4),
            "CSV": (3, 4, 4, 3, 1),
        },
    ),
    Matrix(
        "monitor",
        "Technique for checking that the service makes no outside connection",
        (
            C("Coverage (short connections, DNS)", "Coverage", 0.25),
            C("Works without administrator rights", "No root", 0.20),
            C("Ease of automation and testing", "Automate", 0.20),
            C("Reliability on macOS", "Reliab.", 0.15),
            C("Strength of the evidence", "Evidence", 0.20),
        ),
        {
            "lsof polling": (2, 5, 5, 4, 3),
            "psutil": (2, 2, 4, 3, 3),
            "nettop": (3, 4, 2, 3, 3),
            "tcpdump capture": (5, 1, 3, 4, 5),
            "pf default-deny firewall": (5, 1, 2, 4, 4),
        },
        "The two leaders are complementary, so the design uses both: lsof polling for continuous automated checks "
        "and a tcpdump capture as ground truth on the final run.",
    ),
)


def matrix_tex(m: Matrix) -> str:
    cols = "l" + "c" * len(m.criteria) + "rr"
    head = " & ".join(rf"\shortstack{{{tex(c.short)}\\\scriptsize {c.weight:.2f}}}" for c in m.criteria)
    lines = [
        r"\begin{table}[ht]",
        r"\centering\small",
        rf"\caption{{Decision matrix: {tex(m.title)}. Scores run from 1 (poor) to 5 (excellent); weights are in small type.}}",
        rf"\label{{tab:dm-{m.label}}}",
        r"\resizebox{\ifdim\width>\linewidth\linewidth\else\width\fi}{!}{%",
        rf"\begin{{tabular}}{{{cols}}}",
        r"\toprule",
        rf"Alternative & {head} & \shortstack{{Weighted\\total}} & \shortstack{{Equal\\weights}} \\",
        r"\midrule",
    ]
    best = m.winner()
    for name, scores in m.scores.items():
        row = " & ".join(str(s) for s in scores)
        total, equal = f"{m.weighted(name):.2f}", f"{m.equal(name):.2f}"
        if name == best:
            name, total = rf"\textbf{{{tex(name)}}}", rf"\textbf{{{total}}}"
        else:
            name = tex(name)
        lines.append(rf"{name} & {row} & {total} & {equal} \\")
    lines += [r"\bottomrule", r"\end{tabular}%", r"}"]
    legend = "; ".join(f"{tex(c.short)}: {tex(c.name.lower())}" for c in m.criteria)
    lines.append(rf"\par\smallskip{{\footnotesize Criteria: {legend}.{(' ' + tex(m.note)) if m.note else ''}}}")
    lines.append(r"\end{table}")
    return "\n".join(lines)


# ----------------------------------------------------------------------------------------- module status

MODULES = (
    ("M1", "API facade", ["orchestration/main.py", "orchestration/schemas.py", "orchestration/config.py"], ["test_api.py"]),
    ("M2", "Cascade router", ["orchestration/router.py"], ["test_router.py"]),
    (
        "M3",
        "Deferral policy and calibration",
        [
            "orchestration/policy.py",
            "orchestration/calibrate.py",
            "study/replay/rules.py",
            "study/replay/metrics.py",
            "study/replay/experiment.py",
        ],
        ["test_policy.py", "test_calibrate_cli.py", "test_rules.py", "test_ltt_validity.py"],
    ),
    (
        "M4",
        "Model backends",
        ["orchestration/backend.py", "study/engines.py", "study/mlx_engine.py"],
        ["test_backend.py"],
    ),
    ("M5", "Agent workflow (LangGraph)", ["orchestration/graph_agent.py"], ["test_router.py"]),
    (
        "M6",
        "Study pipeline",
        [
            "study/collect.py",
            "study/records.py",
            "study/prompts.py",
            "study/mmlu.py",
            "study/signals.py",
            "study/analyze.py",
            "study/verify_model.py",
            "study/synthetic.py",
        ],
        [
            "test_collect.py",
            "test_records.py",
            "test_prompts.py",
            "test_mmlu.py",
            "test_signals.py",
            "test_analyze.py",
            "test_verify_model.py",
            "test_synthetic.py",
        ],
    ),
    ("M7", "Sovereignty monitor", ["sovereignty/egress_monitor.py"], ["test_egress_monitor.py"]),
    ("M8", "Evaluation harness", ["evaluation/harness.py"], ["test_harness.py"]),
)
PLANNED = (("M9", "Packaging (Docker)"), ("M10", "Trained difficulty predictor"))


def sloc(path: Path) -> int:
    """Source lines: not blank and not a comment line."""
    return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip() and not line.strip().startswith("#"))


def refresh_metrics() -> dict:
    DATA.mkdir(parents=True, exist_ok=True)
    cov_json = DATA / "coverage.json"
    run = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--cov=orchestration", "--cov=sovereignty",
         "--cov=evaluation", "--cov=study", f"--cov-report=json:{cov_json}"],
        cwd=ROOT, capture_output=True, text=True, timeout=1200,
    )  # fmt: skip
    summary = re.search(r"(\d+) passed", run.stdout)
    if run.returncode != 0 or not summary:
        raise RuntimeError("the tests failed; fix them before generating the report\n" + run.stdout[-2000:])
    collected = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    ).stdout
    tests_by_file: dict[str, int] = {}
    for line in collected.splitlines():
        if line.startswith("tests/") and "::" in line:
            name = line.split("::")[0].removeprefix("tests/")
            tests_by_file[name] = tests_by_file.get(name, 0) + 1
    cov = json.loads(cov_json.read_text())
    files = {
        f: {"statements": d["summary"]["num_statements"], "covered": d["summary"]["covered_lines"]}
        for f, d in cov["files"].items()
    }
    metrics = {
        "created": datetime.now().isoformat(timespec="seconds"), "tests_passed": int(summary.group(1)),
        "coverage_percent": round(cov["totals"]["percent_covered"], 1), "files": files, "tests_by_file": tests_by_file,
    }  # fmt: skip
    (DATA / "metrics.json").write_text(json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    cov_json.unlink()
    return metrics


def load_metrics() -> dict:
    path = DATA / "metrics.json"
    if not path.exists():
        raise FileNotFoundError("report/data/metrics.json is missing; run with --refresh-metrics")
    return json.loads(path.read_text())


def modules_tex(metrics: dict) -> str:
    rows, total_sloc, total_tests, impl_sloc = [], 0, 0, 0
    cov_stm = cov_hit = 0
    for mid, name, files, tests in MODULES:
        lines = sum(sloc(ROOT / f) for f in files)
        n_tests = sum(metrics["tests_by_file"].get(t, 0) for t in tests)
        stm = sum(metrics["files"].get(f, {}).get("statements", 0) for f in files)
        hit = sum(metrics["files"].get(f, {}).get("covered", 0) for f in files)
        cov_stm, cov_hit = cov_stm + stm, cov_hit + hit
        pct = f"{100 * hit / stm:.0f}\\%" if stm else "n/a"
        short = ", ".join(tex(Path(f).name) for f in files[:2]) + (f" +{len(files) - 2}" if len(files) > 2 else "")
        rows.append(rf"{mid} & {tex(name)} & \texttt{{{short}}} & {lines} & {n_tests} & {pct} & built \\")
        total_sloc += lines
        total_tests += n_tests
        impl_sloc += lines
    for mid, name in PLANNED:
        rows.append(rf"{mid} & {tex(name)} & --- & --- & --- & --- & planned \\")
    done = len(MODULES)
    total = done + len(PLANNED)
    pct_all = f"{100 * cov_hit / cov_stm:.0f}\\%" if cov_stm else "n/a"
    return "\n".join(
        [
            r"\begin{table}[ht]",
            r"\centering\small",
            r"\caption{Status of the designed modules. Source lines exclude blank and comment lines. "
            r"A test can cover more than one module, so the test column is not additive.}",
            r"\label{tab:modules}",
            r"\begin{tabular}{lL{3.2cm}L{3.3cm}rrrl}",
            r"\toprule",
            r"ID & Module & Main files & \shortstack{Source\\lines} & Tests & Coverage & Status \\",
            r"\midrule",
            *rows,
            r"\midrule",
            rf"\multicolumn{{3}}{{l}}{{Implemented: {done} of {total} modules ({100 * done // total}\%)}} & {impl_sloc} & "
            rf"{metrics['tests_passed']} & {pct_all} & \\",
            r"\bottomrule",
            r"\end{tabular}",
            r"\end{table}",
            rf"\newcommand{{\testsPassed}}{{{metrics['tests_passed']}}}",
            rf"\newcommand{{\coveragePercent}}{{{metrics['coverage_percent']:.0f}\%}}",
            rf"\newcommand{{\moduleCoverage}}{{{pct_all}}}",
            rf"\newcommand{{\modulesDone}}{{{done}}}",
            rf"\newcommand{{\modulesTotal}}{{{total}}}",
            rf"\newcommand{{\slocImplemented}}{{{impl_sloc}}}",
        ]
    )


# ----------------------------------------------------------------------------------------- real data


def realdata_tex() -> str:
    sys.path.insert(0, str(ROOT))
    import numpy as np

    from study.analyze import descriptive, load, make_rules, risk_coverage
    from study.replay.experiment import resplit, summarise
    from study.replay.metrics import SelectiveOracle
    from study.replay.rules import grid_from_pilot

    run = ROOT / "runs" / "main"
    s = load(run, "S_4bit")
    d = descriptive(s)
    out = [
        rf"\newcommand{{\realN}}{{{d['n']:,}}}".replace(",", r"\,"),
        rf"\newcommand{{\realAccuracy}}{{{100 * d['accuracy']:.1f}\%}}",
        rf"\newcommand{{\realMeanConfidence}}{{{d['mean_msp']:.3f}}}",
        rf"\newcommand{{\realOverconfidence}}{{{d['overconfidence']:.3f}}}",
        rf"\newcommand{{\realECE}}{{{d['ece_msp']:.3f}}}",
        rf"\newcommand{{\realAUROC}}{{{d['auroc_msp']:.3f}}}",
        rf"\newcommand{{\realValidMass}}{{{d['valid_mass_min']:.3f}}}",
    ]
    levels = [round(0.05 * k, 2) for k in range(1, 21)]
    rc = risk_coverage(s, "msp", levels)
    for label, idx in (("Quarter", 4), ("Half", 9)):
        out.append(rf"\newcommand{{\realRiskAt{label}}}{{{100 * rc[idx]['risk']:.0f}\%}}")
    out.append(rf"\newcommand{{\realErrorAll}}{{{100 * (1 - d['accuracy']):.0f}\%}}")
    coords = " ".join(f"({r['coverage']:.3f},{r['risk']:.4f})" for r in rc)
    plot = "\n".join(
        [
            r"\begin{tikzpicture}",
            r"\begin{axis}[width=0.78\linewidth,height=6.2cm,xlabel={Share of questions the small model answers itself},"
            r"ylabel={Error rate among those answers},xmin=0,xmax=1,ymin=0,ymax=0.5,grid=both,grid style={gray!25},"
            r"every axis plot/.append style={thick}]",
            rf"\addplot[blue,mark=*,mark size=1.4pt] coordinates {{{coords}}};",
            r"\addplot[red,dashed,domain=0:1] {" + f"{1 - d['accuracy']:.4f}" + r"};",
            r"\node[font=\footnotesize,red,anchor=south west] at (axis cs:0.02,"
            + f"{1 - d['accuracy'] + 0.01:.3f}"
            + r") {no deferral};",
            r"\end{axis}",
            r"\end{tikzpicture}",
        ]
    )
    (OUT / "riskcov_plot.tex").write_text(plot + "\n", encoding="utf-8")  # reused by the slides
    out.append(
        "\n".join(
            [
                r"\begin{figure}[ht]",
                r"\centering",
                r"\input{generated/riskcov_plot}",
                rf"\caption{{Risk--coverage curve of the 3B 4-bit model on {d['n']} real MMLU questions "
                r"(confidence = highest answer probability). The more selective the model is, the fewer of its answers "
                r"are wrong; the dashed line is the error rate if it answered everything.}",
                r"\label{fig:riskcov}",
                r"\end{figure}",
            ]
        )
    )

    groups = []
    for g in ("stem", "humanities", "social_sciences", "other"):
        mask = s.group == g
        sub = s.select(mask)
        groups.append(rf"{tex(g)} & {len(sub)} & {100 * sub.accuracy:.1f}\% & {sub.msp.mean():.3f} \\")
    out.append(
        "\n".join(
            [
                r"\begin{table}[ht]",
                r"\centering\small",
                rf"\caption{{The 3B 4-bit model by subject group ({d['n']} questions).}}",
                r"\label{tab:groups}",
                r"\begin{tabular}{lrrr}",
                r"\toprule",
                r"Group & Questions & Accuracy & Mean confidence \\",
                r"\midrule",
                *groups,
                r"\bottomrule",
                r"\end{tabular}",
                r"\end{table}",
            ]
        )
    )

    items = s.itemset("msp")
    rows = []
    alpha, delta, n_cal, draws = 0.25, 0.10, 800, 2000
    names = [r.name for r in make_rules(np.array([0.0]), 0.9)]
    got = {name: [] for name in names}
    rng = np.random.default_rng(1)
    for _ in range(draws):  # a fresh split every repetition (study/replay/experiment.py)
        pilot, pop = resplit(np.arange(len(items)), rng)
        cal = pop[rng.integers(0, len(pop), n_cal)]
        oracle = SelectiveOracle(items.score[pop], items.correct[pop])
        for rule in make_rules(grid_from_pilot(items.score[pilot], top_acceptance=0.2), 0.9):
            got[rule.name].append(oracle.stats(rule.fit(items.score[cal], items.correct[cal], alpha, delta)))
    n_test = len(pop)
    macro_names = {"R0-fixed": "Fixed", "plug-in-empirical": "Plugin", "R1-isotonic": "Iso", "R2-ltt": "Ltt"}
    for rule_name in names:
        r = summarise(got[rule_name], alpha)
        rows.append(rf"{tex(rule_name)} & {r.gvr:.2f} & {r.mean_acceptance:.2f} & {r.mean_risk:.3f} \\")
        name = macro_names[rule_name]
        out.append(rf"\newcommand{{\realViol{name}}}{{{100 * r.gvr:.0f}\%}}")
        out.append(rf"\newcommand{{\realKept{name}}}{{{100 * r.mean_acceptance:.0f}\%}}")
    out.append(rf"\newcommand{{\realDraws}}{{{draws}}}")
    out.append(
        "\n".join(
            [
                r"\begin{table}[ht]",
                r"\centering\small",
                rf"\caption{{Does each rule keep its promise on real data with no shift? Target error rate $\alpha={alpha}$, "
                rf"allowed miss probability $\delta={delta}$; {draws} repetitions, each with a fresh split: {n_cal} "
                rf"calibration questions drawn from the {n_test} questions on which the error is measured.}}",
                r"\label{tab:realguarantee}",
                r"\begin{tabular}{lrrr}",
                r"\toprule",
                r"Rule & \shortstack{Violation rate\\(promised $\le\delta$)} & \shortstack{Share kept\\by small model} "
                r"& \shortstack{Mean error\\of kept answers} \\",
                r"\midrule",
                *rows,
                r"\bottomrule",
                r"\end{tabular}",
                r"\end{table}",
            ]
        )
    )
    return "\n\n".join(out)


TEST_DESCRIPTIONS = {
    "test_rules.py": "Hand-checkable cases of every deferral rule and the threshold grid",
    "test_ltt_validity.py": "Statistics: the certified rule keeps its promise, plug-in rules do not, a shift breaks it",
    "test_synthetic.py": "The synthetic data generator reproduces the effects it is used to test",
    "test_records.py": "Log record validation, resumable log repair, atomic writes",
    "test_prompts.py": "Exact prompt text; the query ends exactly where the answer token begins",
    "test_mmlu.py": "Dataset loader, 57-subject group table, nested stratified sampler",
    "test_signals.py": "Confidence signals, correctness, alignment across configurations",
    "test_collect.py": "Collector: resume, crash recovery, pause, duty cycle, mock-to-replay chain",
    "test_analyze.py": "Precision-transfer, subject-shift and label-budget tables",
    "test_verify_model.py": "Model integrity check: missing, truncated and corrupted files",
    "test_policy.py": "Policy object, repository, calibration, safe failure",
    "test_calibrate_cli.py": "The calibration command line",
    "test_backend.py": "Adapter, factory, subject handling, thread confinement",
    "test_router.py": "Cascade logic; workflow makes the same decisions as the cascade",
    "test_api.py": "Every endpoint, validation, error codes, policy loading, generated contract",
    "test_harness.py": "Percentiles, metrics, failure handling, end-to-end against the app",
    "test_egress_monitor.py": "Parser, loopback rules, allow-list, process tree, a live loopback connection",
    "test_setup_tools.py": "Checksum refusal, safe archive extraction, tool checks",
    "test_models_lock.py": "Model revision pinning",
    "test_archive.py": "Project packaging and verification, detecting changed files",
}


def tests_tex(metrics: dict) -> str:
    rows = [
        rf"\code{{{name}}} & {n} & {tex(TEST_DESCRIPTIONS.get(name, ''))} \\"
        for name, n in sorted(metrics["tests_by_file"].items())
    ]
    return "\n".join(
        [
            r"\begingroup\small",
            r"\begin{longtable}{L{4.9cm}rL{8.0cm}}",
            r"\caption{Automated tests by file.}\label{tab:tests}\\",
            r"\toprule",
            r"Test file & Tests & What it checks \\",
            r"\midrule",
            r"\endfirsthead",
            r"\toprule",
            r"Test file & Tests & What it checks \\",
            r"\midrule",
            r"\endhead",
            *rows,
            r"\midrule",
            rf"Total & {sum(metrics['tests_by_file'].values())} & \\",
            r"\bottomrule",
            r"\end{longtable}",
            r"\endgroup",
        ]
    )


def count_classes_and_test_lines() -> tuple[int, int]:
    import ast

    classes = 0
    for pkg in ("orchestration", "sovereignty", "evaluation", "study"):
        for path in (ROOT / pkg).rglob("*.py"):
            classes += sum(isinstance(n, ast.ClassDef) for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))))
    return classes, sum(sloc(p) for p in (ROOT / "tests").glob("*.py"))


def split_macros(text: str) -> tuple[str, str]:
    """Separate the \\newcommand lines (which belong in the preamble) from the tables and figures (the body)."""
    lines = text.splitlines()
    return "\n".join(ln for ln in lines if ln.startswith(r"\newcommand")), "\n".join(
        ln for ln in lines if not ln.startswith(r"\newcommand")
    ).strip()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--refresh-metrics", action="store_true", help="rerun the tests with coverage first")
    a = ap.parse_args(argv)

    OUT.mkdir(parents=True, exist_ok=True)
    metrics = refresh_metrics() if a.refresh_metrics else load_metrics()
    classes, test_lines = count_classes_and_test_lines()
    mod_macros, mod_body = split_macros(modules_tex(metrics))
    real_macros, real_body = split_macros(realdata_tex())
    extra = rf"\newcommand{{\classCount}}{{{classes}}}" + "\n" + rf"\newcommand{{\testSloc}}{{{test_lines}}}"
    (OUT / "macros.tex").write_text("\n".join([mod_macros, real_macros, extra]) + "\n", encoding="utf-8")
    (OUT / "modules.tex").write_text(mod_body + "\n", encoding="utf-8")
    (OUT / "realdata.tex").write_text(real_body + "\n", encoding="utf-8")
    (OUT / "tests.tex").write_text(tests_tex(metrics) + "\n", encoding="utf-8")
    (OUT / "decisions.tex").write_text("\n\n".join(matrix_tex(m) for m in MATRICES) + "\n", encoding="utf-8")
    for m in MATRICES:
        print(f"  {m.label:9} chosen: {m.winner()} ({m.weighted(m.winner()):.2f})")
    print(
        f"  tests {metrics['tests_passed']}, coverage {metrics['coverage_percent']}%, classes {classes}, test lines {test_lines}"
    )
    print(f"  wrote {OUT.relative_to(ROOT)}/ (macros, modules, tests, realdata, decisions)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
