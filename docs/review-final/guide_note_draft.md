# Draft note to the guide (not sent)

Send this only if the guide or reviewers already have the earlier report, slides or paper.

---

Subject: Team 93: corrected results in our SDP project

Dear Ms. Patil,

While rechecking our work we found that some results we reported earlier depended on one particular split of the data.
We now draw a new split in every trial. We made this change after seeing the old results, and the corrected numbers are:

| Result (target 0.25 unless stated) | Earlier | Corrected |
|---|---|---|
| Certified rule, no change of conditions: trials that missed the target (10% allowed) | 0 of 300 | 7% |
| Plug-in / isotonic, no change of conditions (they carry no 10% allowance) | 27% / 43% | 45% / 60% |
| Threshold reused on the 4-bit model, target 0.30 / 0.25 | 77% / 38% | 59% / 51% |
| Change of subject, target 0.30 / 0.25 | 53% / 9% | 65% / 37% (breaks at both) |
| Two simpler rules, calibration reused from the 16-bit model or other subjects | 84 to 100% | 92 to 100% |
| The same two rules, calibrated on the deployed setting | 41 to 100% | 56 to 96% |
| Learn-then-Test (a published rule, not ours), calibrated on the deployed setting | 1 to 6% | 4 to 7% |

We also have to correct how we described the comparison. We did not reproduce UCCI or Conformal Cascade, and we did not
use them "as published". We built two simpler rules, each based on one part of them. Neither paper promises a limit on
the error of the answers the small model keeps, which is the yardstick we used. Using a 16-bit calibration on a 4-bit
model is a scenario we constructed. On the same 4-bit data Learn-then-Test had the lowest kept-answer error, but it
kept fewer answers and used more compute, so we do not claim it beats either published system.

We have withdrawn some other statements: that recalibration helps from about 150 to 200 new labels (no cut-off was
fixed in advance); that our label results agree with Salem et al. (they measured something else); and the claim about
planted bugs, for which we saved no record. The 15% target used in the final system was chosen after seeing results,
so the stated probability does not cover that choice. We propose no new method and claim no new general finding.

We also tested more compressed models. Our first new hypothesis, that label-free accuracy estimators miss the drop in
accuracy after compression, did not hold on the new cases, and the report does not claim it. A narrower observation
did meet its rule: two published estimators, used outside their intended setting, were significantly wrong in 9 of 12 new results. This rule was written
after the first Qwen result and before the other cases. Six of the nine come from one aggressive compressed build;
without it, 3 of 6 were wrong, which would not meet the rule. We describe it as an early, exploratory observation.

We can share the updated report and explain the changes whenever convenient.

Regards,
Team 93
