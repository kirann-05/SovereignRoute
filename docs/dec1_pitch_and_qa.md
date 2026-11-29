# 1 December: what to say

## Pitch
"Sir, the cascade and the threshold method are published work, and we don't claim them. We asked a deployment question:
before shipping a compressed model, which checks can you trust? We tested seven compression cases across three models
from two families and two benchmarks. Two published label-free accuracy estimators were often badly wrong, sometimes predicting
a gain for a loss and sometimes three times the real loss. Reusing the old threshold was safe in some cases and unsafe
in others. Re-running the saved labelled questions on the compressed model stayed within its limit every time. It is a
measurement study, not a new algorithm."

## What to show
Slides 17 and 18. If asked "so what does your app do with this?": it records the model build behind each threshold
and withdraws the threshold if the loaded build differs (*Policy and privacy* page). Call it engineering.

## Likely questions
**What is novel?** The evidence about the shortcuts. Our searches, which were not exhaustive, found no earlier test of
DoC or ATC under quantization. No new algorithm.

**What use is it?** A deployment rule: score the exact compressed build on your labelled set before using it. That
advice is already published; we show why two shortcuts can't replace it.

**Doesn't Claude do this?** Don't argue that it can't. Say: "Orchestration isn't our contribution. We measured when a
local compressed model's checks can be trusted. A hosted model is also ruled out by the sovereignty requirement."

**Isn't it obvious these estimators fail?** Their authors' field already knows label-free estimates can fail under some
shifts (Garg et al.). We measured how they fail under compression.

**Did all your hypotheses hold?** No. "The estimators miss the drop" failed in all 4 new testable cases. The broader
"wrong in either direction" held in 9 of 12, but we formed it after the first Qwen result, and the 12 share models and
benchmarks.

**Why did your numbers change (77% to 59%)?** The old figures used one data split and depended on it. We now re-split
every time, and we changed this after seeing the old results.

**Limits?** Multiple choice only, MLX compression only. AWQ and the 8-bit 8B on ARC did not fit in memory. The mixed
3/6-bit build is not a different algorithm.

Don't quote: 91%, 77%, "0 of 300", "84 to 100%".
