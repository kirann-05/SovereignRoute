"""Draw the two result charts for the Review 2 PowerPoint deck as PNGs.

Images rather than native charts because Keynote drops native PowerPoint charts on import, and the deck
must show the same thing in Keynote, PowerPoint and Google Slides. Numbers come from the generated report
files, so the charts always match the report.

    uv run --with matplotlib python slides/make_charts.py
"""

import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
GEN = ROOT / "report" / "generated"
OUT = ROOT / "slides" / "figures"

TEAL, RED, GREY, INK = "#0F766E", "#B91C1C", "#4B6B73", "#1B2A2F"


def macros() -> dict[str, str]:
    out = {}
    for line in (GEN / "macros.tex").read_text().splitlines():
        m = re.match(r"\\newcommand\{\\(\w+)\}\{(.*)\}$", line)
        if m:
            out[m[1]] = m[2].replace("\\%", "%").replace("\\,", ",")
    return out


def style(ax) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GREY)
    ax.tick_params(colors=GREY, labelsize=12)
    ax.yaxis.grid(True, color="#E2E8E7", linewidth=0.8)
    ax.set_axisbelow(True)


def risk_coverage() -> None:
    pts = [tuple(map(float, p)) for p in re.findall(r"\(([\d.]+),([\d.]+)\)", (GEN / "riskcov_plot.tex").read_text())]
    fig, ax = plt.subplots(figsize=(6.2, 4.6), dpi=200)
    ax.plot([100 * x for x, _ in pts], [100 * y for _, y in pts], color=TEAL, linewidth=2.5)
    ax.axhline(25, color=RED, linestyle="--", linewidth=1.2)
    ax.text(2, 26.2, "target error 25%", color=RED, fontsize=11)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 50)
    ax.set_xlabel("Share of questions the small model answers itself (%)", color=GREY, fontsize=12)
    ax.set_ylabel("Error among its kept answers (%)", color=GREY, fontsize=12)
    ax.set_title("Keep fewer answers, make fewer mistakes", color=INK, fontsize=14, loc="left")
    style(ax)
    fig.tight_layout()
    fig.savefig(OUT / "riskcov.png")
    plt.close(fig)


def violations(m: dict[str, str]) -> None:
    rules = ["Fixed", "Plug-in", "Isotonic", "Certified"]
    keys = ["Fixed", "Plugin", "Iso", "Ltt"]
    viol = [float(m[f"realViol{k}"].rstrip("%")) for k in keys]
    kept = [float(m[f"realKept{k}"].rstrip("%")) for k in keys]
    fig, ax = plt.subplots(figsize=(5.8, 4.6), dpi=200)
    x = range(len(rules))
    w = 0.38
    b1 = ax.bar([i - w / 2 for i in x], viol, w, color=RED, label="Broke the promise (% of trials)")
    b2 = ax.bar([i + w / 2 for i in x], kept, w, color=TEAL, label="Answered by small model (%)")
    for bars in (b1, b2):
        ax.bar_label(bars, fmt="%.0f%%", fontsize=11, color=INK, padding=2)
    ax.axhline(10, color=GREY, linestyle=":", linewidth=1.2, label="Allowed rate of broken promises (10%)")
    ax.set_xticks(list(x), rules, fontsize=12)
    ax.set_ylim(0, 96)
    ax.set_title(f"Does each rule keep its promise? ({m['realDraws']} trials)", color=INK, fontsize=14, loc="left")
    ax.legend(frameon=False, fontsize=11, loc="upper left")
    style(ax)
    fig.tight_layout()
    fig.savefig(OUT / "violations.png")
    plt.close(fig)


def head_to_head() -> None:
    """How often each method broke its error promise: base methods as published, Learn-then-Test recalibrated (target 0.25)."""
    import json

    res = json.loads((ROOT / "runs" / "main" / "analysis" / "comparison.json").read_text())
    rows = [r for r in res["guarantee"] if abs(r["alpha"] - 0.25) < 1e-9]

    def pick(method: str, cond: str) -> float:
        return next(100 * r["violation"] for r in rows if r["method"].startswith(method) and r["condition"].startswith(cond))

    groups = ["Model quantized\n(BF16 → 4-bit)", "Subjects changed\n(→ STEM)"]
    prec, subj = ("precision shift, calibrated at BF16", "subject shift, calibrated on source")
    series = [
        ("UCCI-style (as published)", "#9AA9AD", [pick("UCCI", prec), pick("UCCI", subj)]),
        ("Conformal Cascade-style (as published)", GREY, [pick("Conformal", prec), pick("Conformal", subj)]),
        (
            "Learn-then-Test (published rule), recalibrated",
            TEAL,
            [pick("Learn-then-Test", "precision"), pick("Learn-then-Test", "subject")],
        ),
    ]
    fig, ax = plt.subplots(figsize=(6.4, 4.6), dpi=200)
    w = 0.26
    for i, (name, color, vals) in enumerate(series):
        bars = ax.bar([g + (i - 1) * w for g in range(len(groups))], vals, w, color=color, label=name)
        box = {"facecolor": "white", "edgecolor": "none", "pad": 0.5}
        ax.bar_label(bars, fmt="%.0f%%", fontsize=11, color=INK, padding=3, bbox=box, zorder=4)
    ax.axhline(10, color=RED, linestyle="--", linewidth=1.2, label="Allowed: 10%", zorder=2.5)
    ax.set_xticks(range(len(groups)), groups, fontsize=12)
    ax.set_ylim(0, 150)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.set_title("Calibrations where the error promise broke (target 0.25)", color=INK, fontsize=14, loc="left")
    ax.legend(frameon=False, fontsize=10, loc="upper left", ncol=1)
    style(ax)
    fig.tight_layout()
    fig.savefig(OUT / "head_to_head.png")
    plt.close(fig)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    risk_coverage()
    violations(macros())
    head_to_head()
    print("wrote", OUT.relative_to(ROOT))
