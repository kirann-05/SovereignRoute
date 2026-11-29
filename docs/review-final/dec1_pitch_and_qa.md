# 1 December: what to say

## Pitch
"Sir, the cascade and the threshold method are published work, and we don't claim them. We propose no new method and
claim no new general finding. We built a local system and ran a small, partly exploratory study of one deployment
question: before shipping a compressed model, which checks can you trust? We tested seven compression cases across
three models from two families and two benchmarks. In four new cases, two published label-free accuracy estimators,
used outside their intended setting, were significantly wrong in 9 of 12 results. Six of those come from one aggressive
build. Without it, only 3 of 6 were wrong, so this is an early observation, not an established pattern. Reusing the old
threshold broke in some cases and not in others. Re-running the saved labelled questions on the compressed model stayed
within the 10% allowance in all seven cases and four limits (it missed in at most 8.3% of trials), which is what the method is designed to do."

## What to show
End-semester deck slides 3, 10 and 12. If asked "so what does your app do with this?": it records the model build behind each threshold
and withdraws the threshold if the loaded build differs (*Policy and privacy* page). Call it engineering.

## Likely questions
**What is novel?** "We propose no new method and claim no new general finding. We built a local system and report a
small, partly exploratory measurement in one setting (multiple-choice LLM cascade, MLX quantization). Closely related
effects have been published; our limited search did not find this exact setting." Related work: Doula and Muhlhauser
(arXiv:2610.28937) measured reuse of a calibration across precision and temperature for prediction-set coverage.
Teacher-labelled versions of ATC and DoC have already been tested on quantized image classifiers (Dominguez et al.,
arXiv:2609.31155). In our limited searches we did not find the labelled-source forms tested on compressed language
models. That confidence-based estimators can fail under quantization has been reported before.

**What use is it?** A deployment rule: score the exact compressed build on your labelled set before using it. That
advice is already published. Our cases show examples where each shortcut went wrong, not how often it will.

**Doesn't Claude do this?** Don't argue that it can't. Say: "Orchestration isn't our contribution. We measured when a
local compressed model's checks can be trusted. A hosted model is also ruled out by the sovereignty requirement."

**Isn't it obvious these estimators fail?** It is already known that label-free estimates can fail under some shifts
(Garg et al.). Both estimators were designed for one fixed model facing new data; we use them across a change of model,
which is outside that design, so our errors do not show that they fail at their intended task. In 8 of the 9 errors the
error followed the change in average confidence, which is partly built into the estimators.

**Did you compare with UCCI and Conformal Cascade?** Not with the systems themselves; neither was reproduced. We ran an
isotonic rule (UCCI-inspired) and a set-size rule (one-pass, Conformal-Cascade-inspired). Neither paper promises a limit
on the error of kept answers. On the same 4-bit data Learn-then-Test had the lowest kept-answer error, but kept fewer
answers and used more compute.

**Did all your hypotheses hold?** No. "The estimators miss the drop" failed in all 4 new testable cases. The broader
"wrong in either direction" met its rule (9 of 12), but we formed it after the first Qwen result, the results share
models and benchmarks, and without the mixed 3/6-bit build it is 3 of 6, all errors optimistic.

**Are the estimators useless?** No. On average DoC was closer to the truth (3.7 points off) than assuming no change
(5.6). ATC was worse than that baseline (7.9 and 9.3). We added this comparison afterwards.

**Why did your numbers change (77% to 59%)?** The old figures used one data split and depended on it. We now re-split
every time, and we changed this after seeing the old results.

**How many new labels after a change of subject?** No cut-off was fixed in advance. At a 30% limit with 300 old
labels, a rule set on 50, 100, 150, 200 or 300 new labels kept nothing in 89, 56, 33, 22 and 7% of trials. Do not
compare this with Salem et al.; they measured the share of questions answered, in another setting.

**Was 15% fixed in advance?** No. It was chosen after seeing results on the same logs, so the stated probability does
not cover that choice.

**Limits?** Multiple choice only, MLX compression only. AWQ and the 8-bit 8B on ARC did not fit in memory. The mixed
3/6-bit build is not a different algorithm.

Don't quote: 91%, 77%, "0 of 300", "84 to 100%". Don't say "unreliable in both directions" or "safe" for the cases
that did not meet the "broke" rule. Don't say "as published", "no earlier test", or that Learn-then-Test beats either
published system.
