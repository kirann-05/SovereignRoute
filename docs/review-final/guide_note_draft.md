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
| Threshold reused on the 4-bit model, target 0.30 / 0.25 | 77% / 38% | 59% / 51% |
| Base-paper methods used as published | 84 to 100% | 92 to 100% |
| Our deployed rule in the same comparison | 1 to 6% | 4 to 7% |

We also tested more compressed models. Our first new hypothesis, that label-free accuracy estimators miss the drop in
accuracy after compression, did not hold on the new cases, and the report does not claim it. A narrower observation
did meet its rule: two published estimators were significantly wrong in 9 of 12 new results. This rule was written
after the first Qwen result and before the other cases. Six of the nine come from one aggressive compressed build;
without it, 3 of 6 were wrong, which would not meet the rule. We describe it as an early, exploratory observation.

We can share the updated report and explain the changes whenever convenient.

Regards,
Team 93
