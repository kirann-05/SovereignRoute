"""Collection logs -> every number, table and plot in the IEEE paper (paper/ieee/main.tex).

    uv run --with matplotlib python paper/ieee/make_paper_data.py

Writes paper/ieee/generated/*.tex and paper/ieee/figures/{riskcov_precision,budget}.png. Nothing in the
paper's results is typed by hand. Settings match the `study.analyze` command-line defaults (n_cal 300,
2000 draws, delta 0.10, seed 0), so `study.analyze --draws 2000` gives the same
tables up to the randomness of the draws. Configurations whose logs
are missing or incomplete are reported as pending rather than estimated.
"""

from __future__ import annotations

import re
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from study.analyze import descriptive, label_budget, load, precision_transfer, subject_shift, three_way_split  # noqa: E402
from study.compare import N_SPLITS, comparison  # noqa: E402
from study.replay.rules import LearnThenTest, grid_from_pilot  # noqa: E402
from study.signals import align  # noqa: E402

RUN = ROOT / "runs" / "main"
HERE = Path(__file__).resolve().parent
GEN, FIG = HERE / "generated", HERE / "figures"
DELTA, N_CAL, DRAWS, SEED = 0.10, 300, 2000, 0
ALPHAS = (0.25, 0.30)
EXPECTED = {"S_bf16": 2000, "S_4bit": 3000, "L_8bit": 1000, "L_4bit": 1000}
LABEL = {"S_bf16": "3B BF16", "S_4bit": "3B 4-bit", "L_8bit": "8B 8-bit", "L_4bit": "8B 4-bit"}
TAG = {"S_bf16": "Full", "S_4bit": "Quant"}
RULE = {"plug-in-empirical": "Plug-in", "R1-isotonic": "Isotonic", "R2-ltt": "LTT"}
KS = (0, 25, 50, 100, 150, 200, 250, 300)


def available() -> dict:
    out = {}
    for cfg, n in EXPECTED.items():
        path = RUN / f"{cfg}.jsonl"
        if path.exists():
            s = load(RUN, cfg)
            if len(s) >= n:
                out[cfg] = s
    return out


def pct(x: float) -> str:
    """Percentage to one decimal, halves rounded up (57.25 -> 57.3), as the slides round them."""
    return str(Decimal(f"{100 * x:.6f}").quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


WORDS = {0: "Zero", 4: "Four", 8: "Eight", 10: "Ten", 15: "Fifteen", 16: "Sixteen", 20: "Twenty", 25: "TwentyFive",
         30: "Thirty", 50: "Fifty", 100: "Hundred",
         150: "OneFifty", 200: "TwoHundred", 250: "TwoFifty", 300: "ThreeHundred"}  # fmt: skip


def macro(name: str, value) -> str:
    """\\newcommand line; LaTeX command names may not contain digits, so numbers are spelled out."""
    name = re.sub(r"\d+", lambda m: WORDS[int(m.group())], name.replace("_", "").replace("-", ""))
    return rf"\newcommand{{\{name}}}{{{value}}}"


def signals_table(cfgs: dict) -> tuple[str, list[str]]:
    rows, macros = [], []
    for cfg in EXPECTED:
        if cfg not in cfgs:
            rows.append(rf"{LABEL[cfg]} & \multicolumn{{5}}{{c}}{{\textit{{collection pending}}}} \\")
            continue
        d = descriptive(cfgs[cfg])
        rows.append(
            rf"{LABEL[cfg]} & {d['n']:,} & {pct(d['accuracy'])} & "
            rf"{d['mean_msp']:.3f} & {d['ece_msp']:.3f} & {d['auroc_msp']:.3f} \\"
        )
        tag = cfg.replace("_", "")
        macros += [
            macro(f"acc{tag}", pct(d["accuracy"]) + r"\%"),
            macro(f"conf{tag}", f"{d['mean_msp']:.3f}"),
            macro(f"ece{tag}", f"{d['ece_msp']:.3f}"),
            macro(f"auroc{tag}", f"{d['auroc_msp']:.3f}"),
            macro(f"n{tag}", f"{d['n']:,}".replace(",", r"\,")),
        ]
        if cfg == "S_4bit":
            macros += [macro("aurocmarginSfour", f"{d['auroc_margin']:.3f}"), macro("aurocentSfour", f"{d['auroc_ent']:.3f}")]
            macros.append(macro("validmassSfour", f"{d['valid_mass_min']:.3f}"))
    body = "\n".join(rows).replace(",", r"\,")
    return body, macros


def _gvr_row(lead: str, rows: list[dict], alpha: float) -> str:
    by = {r["rule"]: r for r in rows if abs(r["alpha"] - alpha) < 1e-9}
    ltt = by["R2-ltt"]
    cells = [f"{by[k]['gvr']:.2f}" for k in ("plug-in-empirical", "R1-isotonic", "R2-ltt")]
    return f"{lead} & " + " & ".join(cells) + f" & {100 * ltt['excess_risk']:.2f} & {ltt['mean_acceptance']:.2f} \\\\"


def precision_table(cfgs: dict) -> tuple[str, list[str], list[dict]]:
    if not {"S_bf16", "S_4bit"} <= cfgs.keys():
        return r"\multicolumn{7}{c}{\textit{pending}} \\", [], []
    rows = precision_transfer(cfgs["S_bf16"], cfgs["S_4bit"], "msp", ALPHAS, DELTA, N_CAL, DRAWS, SEED)
    out, macros = [], []
    full, quant = (descriptive(x) for x in align(cfgs["S_bf16"], cfgs["S_4bit"]))  # same questions for both
    macros += [
        macro("pairN", f"{full['n']:,}".replace(",", r"\,")),
        macro("pairAccDrop", f"{100 * (full['accuracy'] - quant['accuracy']):.1f}"),
        macro("pairEceFull", f"{full['ece_msp']:.3f}"),
        macro("pairEceQuant", f"{quant['ece_msp']:.3f}"),
        macro("pairEceRise", f"{100 * (quant['ece_msp'] / full['ece_msp'] - 1):.0f}"),
        macro("pairAurocFull", f"{full['auroc_msp']:.3f}"),
        macro("pairAurocQuant", f"{quant['auroc_msp']:.3f}"),
        macro("pairAurocDrop", f"{full['auroc_msp'] - quant['auroc_msp']:.3f}"),
    ]
    for alpha in ALPHAS:
        out.append(rf"\multicolumn{{7}}{{l}}{{\textit{{Target risk $\alpha={alpha:.2f}$}}}} \\")
        for cal in ("S_bf16", "S_4bit"):
            for dep in ("S_bf16", "S_4bit"):
                sel = [r for r in rows if r["calibrate"] == cal and r["deploy"] == dep]
                lead = f"{LABEL[cal].split()[1]} & {LABEL[dep].split()[1]}"
                out.append(_gvr_row(lead, sel, alpha))
                for r in sel:
                    if abs(r["alpha"] - alpha) < 1e-9 and r["rule"] in RULE:
                        tag = f"{TAG[cal]}{TAG[dep]}A{int(round(alpha * 100))}"
                        macros.append(macro(f"gvr{RULE[r['rule']]}{tag}", f"{r['gvr']:.2f}"))
                        if r["rule"] == "R2-ltt":
                            macros.append(macro(f"exLTT{tag}", f"{100 * r['excess_risk']:.1f}"))
                            macros.append(macro(f"accLTT{tag}", f"{r['mean_acceptance']:.2f}"))
                            macros.append(macro(f"mrLTT{tag}", f"{r['mean_risk']:.3f}"))  # mean kept-answer error
        out.append(r"\midrule")
    return "\n".join(out[:-1]), macros, rows


def shift_table(s) -> tuple[str, list[str]]:
    src, tgt = ["humanities", "social_sciences", "other"], ["stem"]
    rows = subject_shift(s, "msp", src, tgt, ALPHAS, DELTA, N_CAL, DRAWS, SEED)
    out, macros = [], []
    for alpha in ALPHAS:
        for cond, lead in (("no shift (source -> source)", "None"), ("shift (source -> target)", "To STEM")):
            sel = [r for r in rows if r["condition"] == cond]
            out.append(f"{alpha:.2f} & " + _gvr_row(lead, sel, alpha))
            by = {r["rule"]: r for r in sel if abs(r["alpha"] - alpha) < 1e-9}
            tag = ("None" if lead == "None" else "Shift") + str(int(round(alpha * 100)))
            for k, v in RULE.items():
                macros.append(macro(f"gvr{v.replace('-', '')}{tag}", f"{by[k]['gvr']:.2f}"))
            macros.append(macro(f"accLTT{tag}", f"{by['R2-ltt']['mean_acceptance']:.2f}"))
            macros.append(macro(f"exLTT{tag}", f"{100 * by['R2-ltt']['excess_risk']:.1f}"))
            macros.append(macro(f"mrLTT{tag}", f"{by['R2-ltt']['mean_risk']:.3f}"))
            macros.append(macro(f"nTest{tag}", sel[0]["n_test"]))
    return "\n".join(out), macros


def budget(s) -> tuple[str, list[str], list[dict]]:
    alpha = 0.30
    rows = label_budget(s, "msp", ["humanities", "social_sciences", "other"], ["stem"], alpha, DELTA, N_CAL, KS, DRAWS, SEED)
    out, macros = [], [macro("budgetAlpha", f"{alpha:.2f}"), macro("budgetNtest", rows[0]["n_target_test"])]
    for k in sorted({r["k"] for r in rows}):
        t = next(r for r in rows if r["k"] == k and r["variant"] == "target_only")
        p = next(r for r in rows if r["k"] == k and r["variant"] == "pooled")
        out.append(
            f"{k} & {t['gvr']:.2f} & {t['mean_acceptance']:.2f} & {t['frac_vacuous']:.2f} & "
            f"{p['gvr']:.2f} & {p['mean_acceptance']:.2f} \\\\"
        )
        for name, r in (("T", t), ("P", p)):
            macros += [
                macro(f"bud{name}gvr{k}", f"{r['gvr']:.2f}"),
                macro(f"bud{name}acc{k}", f"{r['mean_acceptance']:.2f}"),
                macro(f"bud{name}vac{k}", f"{r['frac_vacuous']:.2f}"),
            ]
    return "\n".join(out), macros, rows


def cascade_table(cfgs: dict) -> tuple[str, list[str]]:
    """Items logged for both tiers, averaged over N_SPLITS random pilot/calibration/test splits: LTT threshold
    from the small model's calibration part, applied to the test part. End-to-end accuracy is reported, not
    controlled."""
    out, macros = [], []
    for lcfg in ("L_4bit", "L_8bit"):
        if lcfg not in cfgs or "S_4bit" not in cfgs:
            out.append(rf"3B 4-bit $\rightarrow$ {LABEL[lcfg]} & \multicolumn{{5}}{{c}}{{\textit{{collection pending}}}} \\")
            continue
        s, l_ = align(cfgs["S_4bit"], cfgs[lcfg])
        for alpha in ALPHAS:
            acc_s, acc_l, casc, kept, kept_right, kept_n, n_test = [], [], [], [], 0, 0, 0
            for i in range(N_SPLITS):
                split = three_way_split(len(s), SEED + i)
                grid = grid_from_pilot(s.msp[split.pilot], top_acceptance=0.2)
                t = split.test
                theta = LearnThenTest(grid).fit(s.msp[split.pool], s.correct[split.pool], alpha, DELTA)
                keep = s.msp[t] >= theta
                acc_s.append(s.correct[t].mean())
                acc_l.append(l_.correct[t].mean())
                casc.append(np.where(keep, s.correct[t], l_.correct[t]).mean())
                kept.append(keep.mean())
                kept_right += int(s.correct[t][keep].sum())
                kept_n += int(keep.sum())
                n_test = len(t)
            a_s, a_l, a_c, k = (float(np.mean(x)) for x in (acc_s, acc_l, casc, kept))
            out.append(
                rf"3B 4-bit $\rightarrow$ {LABEL[lcfg]} & {alpha:.2f} & "
                rf"{pct(a_s)} & {pct(a_l)} & {pct(a_c)} & {k:.2f} \\"
            )
            tag = f"{lcfg[2:]}{int(round(alpha * 100))}"
            macros += [
                macro(f"cascAcc{tag}", pct(a_c) + r"\%"),
                macro(f"cascKeep{tag}", f"{k:.2f}"),
                macro(f"cascS{tag}", pct(a_s) + r"\%"),
                macro(f"cascL{tag}", pct(a_l) + r"\%"),
                macro(f"cascSkept{tag}", pct(kept_right / max(kept_n, 1)) + r"\%"),
                macro(f"cascNtest{tag}", n_test),
            ]
    macros.append(macro("cascSplits", N_SPLITS))
    return "\n".join(out), macros


def figures(cfgs: dict, budget_rows: list[dict]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.family": "serif", "font.size": 9})
    FIG.mkdir(parents=True, exist_ok=True)
    if {"S_bf16", "S_4bit"} <= cfgs.keys():
        fig, ax = plt.subplots(figsize=(3.4, 2.4), dpi=300)
        for s, style in zip(align(cfgs["S_bf16"], cfgs["S_4bit"]), ("-", "--"), strict=True):
            order = np.argsort(-s.msp)
            err = np.cumsum(~s.correct[order]) / np.arange(1, len(s) + 1)
            cov = np.arange(1, len(s) + 1) / len(s)
            ax.plot(cov[19:], err[19:], style, color="black", linewidth=1.2, label=LABEL[s.config_id])
        ax.axhline(0.25, color="grey", linewidth=0.7, linestyle=":")
        ax.set_xlabel("Acceptance rate (share kept by the 3B model)")
        ax.set_ylabel("Selective risk")
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 0.45)
        ax.legend(frameon=False)
        fig.tight_layout()
        fig.savefig(FIG / "riskcov_precision.png")
        plt.close(fig)
    if budget_rows:
        fig, ax = plt.subplots(figsize=(3.4, 2.4), dpi=300)
        for variant, style, name in (("target_only", "-o", "Target only"), ("pooled", "--s", "Pooled with source")):
            rr = [r for r in budget_rows if r["variant"] == variant]
            ax.plot(
                [r["k"] for r in rr],
                [r["gvr"] for r in rr],
                style,
                color="black",
                markersize=3,
                linewidth=1,
                label=f"{name}: GVR",
            )
        rr = [r for r in budget_rows if r["variant"] == "target_only"]
        ax.plot(
            [r["k"] for r in rr],
            [r["mean_acceptance"] for r in rr],
            ":^",
            color="grey",
            markersize=3,
            linewidth=1,
            label="Target only: acceptance",
        )
        ax.axhline(DELTA, color="grey", linewidth=0.7)
        ax.set_xlabel("In-domain labels $k$")
        ax.set_ylabel("Rate")
        ax.set_ylim(0, 0.75)
        ax.legend(frameon=False, fontsize=7, loc="upper right", ncol=1)
        fig.tight_layout()
        fig.savefig(FIG / "budget.png")
        plt.close(fig)


CMP_METHOD = {
    "Isotonic rule (UCCI-inspired)": ("Iso", "Isotonic"),
    "Set-size rule (one-pass, Conformal-Cascade-inspired)": ("Conf", "Set-size"),
    "Learn-then-Test (certified)": ("Ours", r"\textbf{LTT}"),
}
CASCADE_TAG = {"isotonic": ("Iso", "Isotonic"), "conformal": ("Conf", "Set-size"), "ltt": ("Ours", "LTT")}
# Macro suffix for each cascade cell. The unsuffixed names are the two simpler rules calibrated at BF16 and LTT
# calibrated at 4-bit; "Re" is a simpler rule recalibrated at 4-bit and "Bf" is LTT calibrated at BF16.
CASCADE_SUFFIX = {
    ("isotonic", "BF16"): "", ("isotonic", "4-bit"): "Re",
    ("conformal", "BF16"): "", ("conformal", "4-bit"): "Re",
    ("ltt", "BF16"): "Bf", ("ltt", "4-bit"): "",
}  # fmt: skip
SINGLE_MODEL = {"Always 8B (4-bit)": ("Large", "Always 8B"), "Always 3B (4-bit)": ("Small", "Always 3B")}


def compare_cascade_tex(cascade: list[dict]) -> tuple[str, list[str]]:
    """The cascade table (two single models, then three rules x two calibration precisions at alpha 0.25)
    and the cascade macros for every alpha, from study.compare cascade_rows."""
    macros, table, last_rule = [], [], None
    for r in cascade:
        if r["rule"] is None:
            tag, name = SINGLE_MODEL[r["method"]]
        else:
            base, label = CASCADE_TAG[r["rule"]]
            tag = base + CASCADE_SUFFIX[r["rule"], r["calibration"]]
            if r["rule"] == "ltt" and r["calibration"] == "4-bit":
                label = rf"\textbf{{{label}}}"
            name = f"{label} ({r['calibration']})"
        a = "" if r["alpha"] is None else f"A{int(round(r['alpha'] * 100))}"
        macros += [
            macro(f"ccAcc{tag}{a}", pct(r["accuracy"]) + "\\%"),
            macro(f"ccKept{tag}{a}", f"{r['kept']:.2f}"),
            macro(f"ccCompute{tag}{a}", f"{r['compute']:.2f}"),
            macro(f"ccSaving{tag}{a}", f"{100 * (1 - r['compute']):.0f}\\%"),
        ]
        if r["kept_error"] is not None:
            macros.append(macro(f"ccErr{tag}{a}", f"{r['kept_error']:.3f}"))
        if tag in ("Ours", "Large"):
            macros.append(macro(f"ccSd{tag}{a}", f"{100 * r['accuracy_sd']:.1f}"))
        if r["alpha"] in (None, 0.25):
            if r["rule"] != last_rule:
                table.append(r"\midrule")
                last_rule = r["rule"]
            err = "--" if r["kept_error"] is None else f"{r['kept_error']:.3f}"
            table.append(f"{name} & {pct(r['accuracy'])} & {r['kept']:.2f} & {err} & {r['compute']:.2f} \\\\")
    macros.append(macro("ccNtest", cascade[0]["n_test"]))
    macros.append(macro("ccSplits", cascade[0]["n_splits"]))
    return "\n".join(table), macros


def compare_tables() -> tuple[str, str, list[str], dict]:
    """Two simpler rules (calibrated before the change, and recalibrated) against Learn-then-Test; see
    study/compare.py. In the macro names, "Pub" marks calibration before the change (BF16, or the source
    subjects) and "Re" calibration on the deployed model or on STEM labels."""
    res = comparison(RUN, ALPHAS, DELTA, N_CAL, 200, DRAWS, SEED)
    macros, rows = [], []
    for r in res["guarantee"]:
        mtag, mname = CMP_METHOD[r["method"]]
        ctag = "Prec" if r["condition"].startswith("precision") else "Subj"
        before = "calibrated at BF16" in r["condition"] or "source subjects" in r["condition"]
        tag = f"{mtag}{ctag}{'Pub' if before else 'Re'}A{int(round(r['alpha'] * 100))}"
        macros += [
            macro(f"cmpViol{tag}", f"{100 * r['violation']:.0f}\\%"),
            macro(f"cmpErr{tag}", f"{r['mean_risk']:.3f}"),
            macro(f"cmpKept{tag}", f"{r['acceptance']:.2f}"),
            macro(f"cmpJoint{tag}", f"{r['joint_error']:.3f}"),
        ]
        if r["miscoverage"] is not None:
            macros.append(macro(f"cmpMiscov{tag}", f"{r['miscoverage']:.3f}"))
        if abs(r["alpha"] - 0.25) < 1e-9:
            cal = ("BF16" if ctag == "Prec" else "source") if before else ("4-bit" if ctag == "Prec" else "200 STEM")
            rows.append(
                (ctag, f"{mname} & {cal} & {r['mean_risk']:.3f} & {100 * r['violation']:.0f} & {r['acceptance']:.2f} \\\\")
            )
    body = [r"\multicolumn{5}{l}{\textit{Precision shift: deployed at 4-bit}} \\"]
    body += [b for c, b in rows if c == "Prec"]
    body += [r"\midrule", r"\multicolumn{5}{l}{\textit{Subject shift: deployed on STEM}} \\"]
    body += [b for c, b in rows if c == "Subj"]
    ctable, m = compare_cascade_tex(res["cascade"])
    return "\n".join(body), ctable, macros + m, res


LIVE_RUNS = {25: "live_eval.json", 15: "live_eval_alpha015.json"}  # alpha in force (percent) -> recorded run


def targets_table(res: dict) -> tuple[str, list[str]]:
    """The error-target trade-off (study.compare large_tier_rows over TARGET_ALPHAS, 8B 4-bit tier)."""
    rows, macros = [], []
    for r in (r for r in res.get("targets", []) if r["large"] == "L_4bit"):
        a = int(round(r["alpha"] * 100))
        rows.append(
            f"{r['alpha']:.2f} & {pct(r['accuracy'])} & {pct(r['kept_error'])} & {r['kept']:.2f} & {r['compute']:.2f} \\\\"
        )
        macros += [
            macro(f"tgtAcc{a}", pct(r["accuracy"]) + "\\%"),
            macro(f"tgtErr{a}", pct(r["kept_error"]) + "\\%"),
            macro(f"tgtKept{a}", pct(r["kept"]) + "\\%"),
            macro(f"tgtCompute{a}", f"{r['compute']:.2f}"),
        ]
        macros.append(macro("tgtAlwaysLarge", pct(r["always_large_accuracy"]) + "\\%"))
    by = {round(r["alpha"], 2): r for r in res.get("targets", []) if r["large"] == "L_4bit"}
    if 0.15 in by and 0.25 in by:  # what tightening the target from 0.25 to 0.15 cost and bought
        a, b = by[0.25], by[0.15]
        macros += [
            macro("tgtComputeRise", f"{100 * (b['compute'] / a['compute'] - 1):.0f}\\%"),
            macro("tgtErrCut", f"{100 * (1 - b['kept_error'] / a['kept_error']):.0f}\\%"),
            macro("tgtAccGain", f"{100 * (b['accuracy'] - a['accuracy']):.1f}"),
        ]
    for r in (r for r in res.get("large_tier", []) if r["large"] == "L_8bit" and abs(r["alpha"] - 0.25) < 1e-9):
        macros += [
            macro("tierAccEightbit", pct(r["accuracy"]) + "\\%"),
            macro("tierGainEightbit", pct(r["gain_vs_first"])),
            macro("tierBetterEightbit", r["splits_better"]),
        ]
    return "\n".join(rows), list(dict.fromkeys(macros))


def live_table() -> tuple[str, list[str]]:
    """Recorded end-to-end runs of the live service (scripts/live_eval.py), one per policy."""
    import json

    rows, macros = [], []
    for a, name in LIVE_RUNS.items():
        path = RUN / "analysis" / name
        if not path.exists():
            continue
        r = json.loads(path.read_text(encoding="utf-8"))
        e = r["egress"]
        kept_err = 1 - r["accepted_accuracy"] if r["accepted_accuracy"] is not None else None
        rows.append(
            f"{a / 100:.2f} & {pct(r['accuracy'])} & {'--' if kept_err is None else pct(kept_err)} & "
            f"{pct(r['escalation_rate'])} & {r['latency_ms_p50'] / 1000:.2f} & {e['polls']} / {len(e['violations'])} \\\\"
        )
        macros += [
            macro(f"liveAcc{a}", pct(r["accuracy"]) + "\\%"),
            macro(f"liveErr{a}", "--" if kept_err is None else pct(kept_err) + "\\%"),
            macro(f"liveEsc{a}", pct(r["escalation_rate"]) + "\\%"),
            macro(f"livePolls{a}", e["polls"]),
            macro(f"liveSeconds{a}", e["seconds"]),
            macro(f"liveN{a}", r["n_requests"]),
        ]
    return "\n".join(rows), macros


PRODUCTION = {"Mmlu": ("live_mmlu500_alpha015", "MMLU (held out)"), "Arc": ("live_arc_alpha015", "ARC-Challenge")}


def production_table() -> tuple[str, list[str]]:
    """Larger live runs under the deployed policy, with Wilson intervals, plus the stress test (scripts/stress_test.py)."""
    import json

    from evaluation.live_summary import summarize

    rows, macros = [], []
    ci = lambda x: f"{pct(x['rate'])} [{pct(x['ci95'][0])}, {pct(x['ci95'][1])}]"  # noqa: E731
    for tag, (stem, label) in PRODUCTION.items():
        rep, qs = RUN / "analysis" / f"{stem}.json", RUN / "analysis" / f"{stem}.questions.jsonl"
        if not (rep.exists() and qs.exists()):
            continue
        r, sm = json.loads(rep.read_text(encoding="utf-8")), summarize(qs)
        rows.append(
            f"{label} & {sm['questions']} & {ci(sm['accuracy'])} & {pct(sm['small_alone_accuracy']['rate'])} & "
            f"{ci(sm['kept_error'])} & {sm['errors']} \\\\"
        )
        macros += [
            macro(f"prod{tag}N", f"{sm['questions']:,}".replace(",", "{,}")),
            macro(f"prod{tag}Acc", pct(sm["accuracy"]["rate"]) + "\\%"),
            macro(f"prod{tag}AccLo", pct(sm["accuracy"]["ci95"][0]) + "\\%"),
            macro(f"prod{tag}AccHi", pct(sm["accuracy"]["ci95"][1]) + "\\%"),
            macro(f"prod{tag}Small", pct(sm["small_alone_accuracy"]["rate"]) + "\\%"),
            macro(f"prod{tag}Err", pct(sm["kept_error"]["rate"]) + "\\%"),
            macro(f"prod{tag}ErrLo", pct(sm["kept_error"]["ci95"][0]) + "\\%"),
            macro(f"prod{tag}ErrHi", pct(sm["kept_error"]["ci95"][1]) + "\\%"),
            macro(f"prod{tag}Kept", pct(1 - sm["escalated"]["rate"]) + "\\%"),
            macro(f"prod{tag}Errors", sm["errors"]),
            macro(f"prod{tag}Polls", r["egress"]["polls"]),
            macro(f"prod{tag}Seconds", r["egress"]["seconds"]),
            macro(f"prod{tag}Pfifty", f"{r['latency_ms_p50'] / 1000:.2f}"),
        ]
        kept_ms = np.array([q["ms"] for q in map(json.loads, qs.read_text(encoding="utf-8").splitlines()) if not q["escalated"]])
        macros += [  # end-to-end time of the answers the small model kept (caching is not logged)
            macro(f"prod{tag}KeptLatN", len(kept_ms)),
            macro(f"prod{tag}KeptLatMedian", f"{np.median(kept_ms) / 1000:.2f}"),
            macro(f"prod{tag}KeptLatPninetyfive", f"{np.percentile(kept_ms, 95) / 1000:.2f}"),
            macro(f"prod{tag}KeptUnderSecond", pct(float((kept_ms < 1000).mean())) + "\\%"),
        ]
        free = [x["memory_free_pct"] for x in r.get("resources", []) if x.get("memory_free_pct") is not None]
        if free:
            macros.append(macro(f"prod{tag}MinFree", f"{min(free)}\\%"))
            macros.append(
                macro(f"prod{tag}Thermal", "none" if not any(x.get("thermal_warning") for x in r["resources"]) else "recorded")
            )
    stress = RUN / "analysis" / "stress.json"
    if stress.exists():
        st = json.loads(stress.read_text(encoding="utf-8"))
        macros += [macro("stressPassed", st["robustness_passed"]), macro("stressTotal", st["robustness_total"])]
        for c in st["concurrency"]:
            w = {1: "One", 2: "Two", 4: "Four", 8: "Eight"}[c["clients"]]
            macros += [
                macro(f"conc{w}Rate", f"{c['throughput_per_min']:.0f}"),
                macro(f"conc{w}Pfifty", f"{c['p50_ms'] / 1000:.2f}"),
                macro(f"conc{w}Pninetyfive", f"{c['p95_ms'] / 1000:.2f}"),
                macro(f"conc{w}Errors", c["errors"]),
            ]
    return "\n".join(rows), macros


def main() -> int:
    GEN.mkdir(parents=True, exist_ok=True)
    cfgs = available()
    print("configurations with complete logs:", ", ".join(cfgs) or "none")
    macros = [macro("paperDelta", f"{DELTA:.2f}"), macro("paperNcal", N_CAL), macro("paperDraws", DRAWS)]
    sig, m = signals_table(cfgs)
    macros += m
    prec, m, _ = precision_table(cfgs)
    macros += m
    shift, m = shift_table(cfgs["S_4bit"])
    macros += m
    bud, m, brows = budget(cfgs["S_4bit"])
    macros += m
    casc, m = cascade_table(cfgs)
    macros += m
    cmp_body, cmp_casc, m, res = compare_tables()
    macros += m
    tgt, m = targets_table(res)
    macros += m
    live, m = live_table()
    macros += m
    prod, m = production_table()
    macros += m
    for name, body in (
        ("tab_signals", sig),
        ("tab_precision", prec),
        ("tab_shift", shift),
        ("tab_budget", bud),
        ("tab_cascade", casc),
        ("tab_compare", cmp_body),
        ("tab_compare_cascade", cmp_casc),
        ("tab_targets", tgt),
        ("tab_live", live),
        ("tab_production", prod),
    ):
        (GEN / f"{name}.tex").write_text(body + "\n", encoding="utf-8")
    (GEN / "numbers.tex").write_text("\n".join(macros) + "\n", encoding="utf-8")
    figures(cfgs, brows)
    print("wrote", GEN.relative_to(ROOT), "and", FIG.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
