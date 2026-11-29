# 1 December: what to say

## Pitch
"Sir, the cascade and the threshold method are published work, and we don't claim them. We asked a deployment question:
before shipping a compressed model, which checks can you trust? We tested seven compression cases across three models
from two families and two benchmarks. In four new cases, two published label-free accuracy estimators were
significantly wrong in 9 of 12 results. Six of those come from one aggressive build. Without it, only 3 of 6 were
wrong, so this is an early observation, not an established pattern. Reusing the old threshold broke in some cases and
not in others. Re-running the saved labelled questions on the compressed model stayed within its limit every time,
which is what the method is designed to do. It is a small measurement study, not a new algorithm."

## What to show
End-semester deck slides 34 and 39. If asked "so what does your app do with this?": it records the model build behind each threshold
and withdraws the threshold if the loaded build differs (*Policy and privacy* page). Call it engineering.

## Likely questions
**What is novel?** A small, limited measurement of two approval shortcuts. Our searches, which were not exhaustive,
found no earlier test of DoC or ATC under quantization. No new algorithm.

**What use is it?** A deployment rule: score the exact compressed build on your labelled set before using it. That
advice is already published. Our cases show examples where each shortcut went wrong, not how often it will.

**Doesn't Claude do this?** Don't argue that it can't. Say: "Orchestration isn't our contribution. We measured when a
local compressed model's checks can be trusted. A hosted model is also ruled out by the sovereignty requirement."

**Isn't it obvious these estimators fail?** Their authors' field already knows label-free estimates can fail under some
shifts (Garg et al.). We measured how they fail under compression.

**Did all your hypotheses hold?** No. "The estimators miss the drop" failed in all 4 new testable cases. The broader
"wrong in either direction" met its rule (9 of 12), but we formed it after the first Qwen result, the results share
models and benchmarks, and without the mixed 3/6-bit build it is 3 of 6, all errors optimistic.

**Are the estimators useless?** No. On average DoC was closer to the truth (3.7 points off) than assuming no change
(5.6). ATC was worse than that baseline (7.9 and 9.3). We added this comparison afterwards.

**Why did your numbers change (77% to 59%)?** The old figures used one data split and depended on it. We now re-split
every time, and we changed this after seeing the old results.

**Limits?** Multiple choice only, MLX compression only. AWQ and the 8-bit 8B on ARC did not fit in memory. The mixed
3/6-bit build is not a different algorithm.

Don't quote: 91%, 77%, "0 of 300", "84 to 100%". Don't say "unreliable in both directions" or "safe" for the cases
that did not meet the "broke" rule.
