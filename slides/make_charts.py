"""Draw the three result charts for the PowerPoint deck as PNGs.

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

ACCENT, MUTED, FAINT, INK, RULE = "#B8420F", "#5C636E", "#B7BCC3", "#16181D", "#E9EAEC"
plt.rcParams["font.family"] = ["Arial", "DejaVu Sans"]


def macros() -> dict[str, str]:
    out = {}
    for line in (GEN / "macros.tex").read_text().splitlines():
        m = re.match(r"\\newcommand\{\\(\w+)\}\{(.*)\}$", line)
        if m:
            out[m[1]] = m[2].replace("\\%", "%").replace("\\,", ",")
    return out


def style(ax) -> None:
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    for side in ("bottom",):
        ax.spines[side].set_color(FAINT)
    ax.tick_params(colors=MUTED, labelsize=12, length=0)
    ax.yaxis.grid(True, color=RULE, linewidth=0.8)
    ax.set_axisbelow(True)


def risk_coverage() -> None:
    pts = [tuple(map(float, p)) for p in re.findall(r"\(([\d.]+),([\d.]+)\)", (GEN / "riskcov_plot.tex").read_text())]
    fig, ax = plt.subplots(figsize=(5.75, 4.05), dpi=220)
    ax.plot([100 * x for x, _ in pts], [100 * y for _, y in pts], color=INK, linewidth=2.5)
    ax.axhline(25, color=ACCENT, linestyle="--", linewidth=1.4)
    ax.text(2, 26.4, "25% error limit", color=ACCENT, fontsize=11)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 50)
    ax.set_xlabel("Share of questions the small model keeps (%)", color=MUTED, fontsize=11)
    ax.set_ylabel("Error among kept answers (%)", color=MUTED, fontsize=11)
    style(ax)
    fig.tight_layout()
    fig.savefig(OUT / "riskcov.png")
    plt.close(fig)


def violations(m: dict[str, str]) -> None:
    rules = ["Fixed 0.9", "Plug-in", "Isotonic", "Certified"]
    keys = ["Fixed", "Plugin", "Iso", "Ltt"]
    viol = [float(m[f"realViol{k}"].rstrip("%")) for k in keys]
    kept = [float(m[f"realKept{k}"].rstrip("%")) for k in keys]
    fig, ax = plt.subplots(figsize=(5.75, 4.05), dpi=220)
    x = range(len(rules))
    w = 0.38
    b1 = ax.bar([i - w / 2 for i in x], viol, w, color=ACCENT, label="Broke the limit (% of trials)")
    b2 = ax.bar([i + w / 2 for i in x], kept, w, color=FAINT, label="Kept by small model (%)")
    for bars in (b1, b2):
        ax.bar_label(bars, fmt="%.0f%%", fontsize=11, color=INK, padding=2)
    ax.axhline(10, color=INK, linestyle=":", linewidth=1.2, label="Allowed: 10% of trials")
    ax.set_xticks(list(x), rules, fontsize=12)
    ax.set_ylim(0, 96)
    ax.legend(frameon=False, fontsize=11, loc="upper left")
    style(ax)
    fig.tight_layout()
    fig.savefig(OUT / "violations.png")
    plt.close(fig)


def head_to_head() -> None:
    """Share of calibrations whose kept-answer error exceeded 0.25: each simpler rule calibrated before the change and
    on the deployed setting, next to Learn-then-Test on the deployed setting. Calibration and rule effects stay apart."""
    import json

    res = json.loads((ROOT / "runs" / "main" / "analysis" / "comparison.json").read_text())
    rows = {(r["method"], r["condition"]): 100 * r["violation"] for r in res["guarantee"] if abs(r["alpha"] - 0.25) < 1e-9}
    iso, conf = "Isotonic rule (UCCI-inspired)", "Set-size rule (one-pass, Conformal-Cascade-inspired)"
    ltt = "Learn-then-Test (certified)"
    old = ("precision shift, calibrated at BF16", "subject shift, calibrated on source subjects")
    new = ("precision shift, recalibrated at 4-bit", "subject shift, recalibrated on 200 STEM labels")
    groups = ["Model quantized\n(BF16 to 4-bit)", "Subjects changed\n(to STEM)"]
    series = [  # legend label, fill, hatch, method, conditions
        ("Isotonic, calibrated before change", "white", "////", iso, old),
        ("Isotonic, on deployed setting", FAINT, "", iso, new),
        ("Set-size, calibrated before change", "white", "xxxx", conf, old),
        ("Set-size, on deployed setting", MUTED, "", conf, new),
        ("Learn-then-Test, on deployed setting", ACCENT, "", ltt, new),
    ]
    fig, ax = plt.subplots(figsize=(6.0, 4.0), dpi=220)
    w = 0.18
    for i, (name, color, hatch, method, conds) in enumerate(series):
        vals = [rows[(method, c)] for c in conds]
        edge = MUTED if hatch else color
        bars = ax.bar([g + (i - 2) * w for g in range(len(groups))], vals, w, facecolor=color, edgecolor=edge,
                      linewidth=0.8, hatch=hatch, label=name)  # fmt: skip
        box = {"facecolor": "white", "edgecolor": "none", "pad": 0.4}
        ax.bar_label(bars, fmt="%.0f%%", fontsize=9.5, color=INK, padding=3, bbox=box, zorder=4)
    ax.axhline(10, color=INK, linestyle=":", linewidth=1.2, label="10%: LTT's allowance", zorder=2.5)
    ax.set_xticks(range(len(groups)), groups, fontsize=12)
    ax.set_ylim(0, 150)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.legend(frameon=False, fontsize=9.5, loc="upper left", ncol=2, columnspacing=0.8, handlelength=1.4)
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
