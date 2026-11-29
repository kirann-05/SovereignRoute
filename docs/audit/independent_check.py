"""Second implementation of the compression results, imports nothing from the project.

    uv run python -I docs/audit/independent_check.py .

Same raw logs and published rules, a different bootstrap/split seed, and its own Learn-then-Test code. It was
written by the same assistant that wrote study/quant_audit.py (after reading the rule code), so it is not an
independent review. The "sensitivity" section at the end was chosen after the results were known.
"""

import json
import sys
from pathlib import Path

import numpy as np
from scipy.stats import binom

root = sys.argv[1]
CELLS = [
    ("main", "S_bf16", "S_4bit", "3B MMLU"),
    ("main", "L_8bit", "L_4bit", "8B MMLU"),
    ("main", "Q_bf16", "Q_4bit", "Qwen MMLU"),
    ("main", "S_bf16", "S_mix36", "mix36 MMLU"),
    ("arc", "S_bf16", "S_4bit", "3B ARC"),
    ("arc", "Q_bf16", "Q_4bit", "Qwen ARC"),
    ("arc", "S_bf16", "S_mix36", "mix36 ARC"),
]


def load(d, c):
    return {r["item_id"]: r for r in map(json.loads, open(f"{root}/runs/{d}/{c}.jsonl"))}


def probs(rows, ids):
    x = np.array([[rows[i]["letter_logprobs"][k] for k in "ABCD"] for i in ids])
    x = np.exp(x - x.max(1, keepdims=True))
    return x / x.sum(1, keepdims=True)


def atc(sh, ch, sl):
    t = np.quantile(sh, 1 - ch.mean())
    return (sl > t).mean()


def ent(p):
    return (p * np.log(p + 1e-300)).sum(1)


def three(ph, pl, ch):
    return np.array(
        [pl.max(1).mean() - ph.max(1).mean(), atc(ph.max(1), ch, pl.max(1)) - ch.mean(), atc(ent(ph), ch, ent(pl)) - ch.mean()]
    )


def ltt_reuse(sh, ch, sl, cl, rng, reps=4000, ncal=300, delta=0.1):
    n = len(sh)
    alphas = [0.15, 0.2, 0.25, 0.3]
    miss = np.zeros((2, 4))
    for _ in range(reps):
        o = rng.permutation(n)
        pilot, pop = o[: round(0.2 * n)], o[round(0.2 * n) :]
        cal = pop[rng.integers(0, len(pop), ncal)]
        for j, (score, corr) in enumerate([(sh, ch), (sl, cl)]):  # 0: threshold from H, 1: threshold from L
            grid = np.unique(np.quantile(score[pilot], np.linspace(0.05, 0.8, 200)))[::-1]
            s, w = score[cal], ~corr[cal]
            keep = s[None, :] >= grid[:, None]
            k = keep.sum(1)
            e = (keep & w[None, :]).sum(1)
            for a, al in enumerate(alphas):
                p = np.where(k > 0, binom.cdf(e, np.maximum(k, 1), al), 1.0)
                bad = np.flatnonzero(p > delta)
                m = bad[0] if bad.size else len(grid)
                if m == 0:
                    continue
                acc = sl[pop] >= grid[m - 1]
                if acc.any() and (~cl[pop][acc]).mean() > al:
                    miss[j, a] += 1
    return miss / reps


pub = {
    (c["run_dir"].split("/")[1], c["low"], c["high"]): c
    for c in json.loads(Path(f"{root}/runs/main/analysis/quant_audit.json").read_text())["cells"]
}
rng = np.random.default_rng(12345)
wrong = {}
maxd = 0
strict = {}
err = {}
truth = {}
for d, h, low, name in CELLS:
    H, L = load(d, h), load(d, low)
    ids = sorted(set(H) & set(L))
    n = len(ids)
    assert all(H[i]["gold"] == L[i]["gold"] for i in ids)
    g = np.array(["ABCD".index(H[i]["gold"]) for i in ids])
    ph, pl = probs(H, ids), probs(L, ids)
    ch, cl = ph.argmax(1) == g, pl.argmax(1) == g
    true = cl.mean() - ch.mean()
    est = three(ph, pl, ch)
    boot = np.empty((10000, 3))
    for b in range(10000):
        i = rng.integers(0, n, n)
        boot[b] = three(ph[i], pl[i], ch[i]) - (cl[i].mean() - ch[i].mean())
    lo, hi = np.quantile(boot, [0.025, 0.975], axis=0)
    w = (lo > 0) | (hi < 0)
    wrong[name] = w
    blo, bhi = np.quantile(boot, [0.05 / 24, 1 - 0.05 / 24], axis=0)
    strict[name] = (blo > 0) | (bhi < 0)
    err[name] = est - true
    truth[name] = true
    miss = ltt_reuse(ph.max(1), ch, pl.max(1), cl, rng)
    br = [bool(m1 <= 0.15 and m0 > 0.10 and m0 - m1 >= 0.10) for m0, m1 in zip(*miss, strict=True)]
    P = pub[(d, low, h)]
    maxd = max(
        [maxd, abs(true - P["true_change"])]
        + [abs(est[k] - P["estimators"][x]["predicted_change"]) for k, x in enumerate(["doc_msp", "atc_msp", "atc_ent"])]
    )
    pbr = [r["breaks"] for r in P["reuse"]]
    print(
        f"{name:11} n={n:4} true {100 * true:+5.1f} est "
        + " ".join(
            f"{100 * e:+6.1f}{'*' if q else ' '}{'B' if (a > 0 or z < 0) else ' '}"
            for e, q, a, z in zip(est, w, blo, bhi, strict=True)
        )
    )
    print(
        "            reuse miss % ",
        np.round(100 * miss[0]).astype(int),
        "recal % ",
        np.round(100 * miss[1]).astype(int),
        "breaks",
        sum(br),
        "published",
        sum(pbr),
        "over10% but counted holds:",
        sum((not b) and m > 0.10 for b, m in zip(br, miss[0], strict=True)),
    )
new = ["mix36 MMLU", "3B ARC", "Qwen ARC", "mix36 ARC"]
print("claim D significant:", int(sum(wrong[x].sum() for x in new)), "/ 12")
print("largest difference from published point estimates (points):", round(100 * maxd, 3))

print("\nsensitivity (chosen after seeing the results); claim D rule: supported if more than half are wrong")
for label, cases in [
    ("all new cases", new),
    ("without the mixed 3/6-bit build", [x for x in new if not x.startswith("mix36")]),
    ("only the mixed 3/6-bit build", [x for x in new if x.startswith("mix36")]),
]:
    sig = sum(int(wrong[x].sum()) for x in cases)
    high = sum(int((wrong[x] & (err[x] > 0)).sum()) for x in cases)
    low = sum(int((wrong[x] & (err[x] < 0)).sum()) for x in cases)
    corr = sum(int(strict[x].sum()) for x in cases)
    print(
        f"  {label}: {sig}/{3 * len(cases)} wrong (too optimistic {high}, too pessimistic {low}); "
        f"with Bonferroni over 12: {corr}/{3 * len(cases)}"
    )
mae = np.mean([np.abs(err[x]) for x in new], axis=0)
print(
    "mean absolute error, new cases, points: DoC {:.1f}, ATC {:.1f}, ATC-entropy {:.1f}".format(*tuple(100 * mae)),
    '| predicting "no change": %.1f' % (100 * np.mean([abs(truth[x]) for x in new])),
)
