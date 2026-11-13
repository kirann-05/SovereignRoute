# Team update, 13 November 2026 (evening before the final review)

Everything below is pushed to `UditaB20/SovereignRoute` (private). Pull before the review.

## What the reviewer asked for at Review 2, and what we have now

| Review 2 ask | Done |
|---|---|
| "Is there going to be a frontend?" | A web workbench served by FastAPI at `http://localhost:8000`. Pages: **Ask**, **Demo questions**, **Evaluate**, **Results**, **Policy and privacy**. It loads nothing from the internet. |
| "Show training, evaluation and test results running in the code editor" | `notebooks/results_walkthrough.ipynb` in VS Code: calibration, the difficulty predictor's training and learning curve, evaluation, and the full test suite running in the last cell. |

## The headline numbers (say them the same way)

**Error target changed from 0.25 to 0.15.** The deployed service now promises that, over many calibrations, the 3B
model's kept answers are wrong at most 15% of the time (with at most a 10% chance of missing it). The study's
comparison with the base papers still uses 0.25; that is unchanged.

| Measure (MMLU, 20 random splits, 400 test questions each) | α = 0.25 | **α = 0.15 (now live)** |
|---|---|---|
| Cascade accuracy | 63.0% | **64.2%** |
| Always using the 8B model | 63.9% | 63.9% |
| Kept answers wrong | 20.8% | **9.5%** |
| Questions the 3B model keeps | 48% | 29% |
| Compute against always using the 8B | 0.82× | **1.01×** |

How to say it: *tightening the target cost 23% more compute and halved the error of the kept answers (−54%), and the
cascade is now slightly more accurate than the 8B model alone. At 0.15 it costs about the same as the 8B, so its value
there is a certified fast path, not a compute saving.* Do not claim it saves compute at 0.15.

## Production tests (all on the live service, real models, policy unchanged between runs)

| Test | Result |
|---|---|
| ARC-Challenge, a **second dataset** the policy was never calibrated on (1,165 questions) | 78.1% accurate (95% interval 75.6–80.4%) vs 69.7% for the 3B alone; kept answers wrong **9.5%**, inside the 15% target |
| MMLU, 500 held-out questions | 66.0% (61.7–70.0%) vs 59.8% for the 3B alone; kept answers wrong 15.5% (10.7–21.9%): at the target |
| Failed requests | **0 of 1,665** |
| Outside network connections | **none**, in about 1,900 checks |
| Hostile and malformed input (empty, oversized, wrong option count, non-JSON, 1 MB body, Hindi/Kannada, HTML, prompt injection) | **22 of 22** handled; the injection did not change the answer |
| 1, 2, 4, 8 users at once | 95 → 254 answers a minute, 0 errors; median time 0.55 s → 1.8 s |
| 12-minute soak | no slowdown, no thermal warning; free memory dipped to 10% once |
| Docker | image builds and runs (mock models: Docker on a Mac cannot reach the Apple GPU) |

## What changed in the code

- **Frontend:** Ask (chat), **Demo questions** (13 prepared questions, tested on the live models, click to ask; a
  Warm up button), **Evaluate** (live held-out run scored against the key), **Results** (all tables above), live
  **sovereignty check** (every socket the service holds; requests coming in are listed apart from connections going out).
- **Faster demo:** the engine now keeps several subjects' prompt caches (least recently used dropped, about 0.5 GB per
  4,096 tokens per model). Revisited subjects answer in 0.1–0.6 s instead of 1.5–7 s. Checked against the logs: the
  probabilities are identical.
- **New scripts:** `scripts/live_eval.py` (live run + egress monitor + memory/heat sampling), `scripts/stress_test.py`,
  `scripts/pick_demo_questions.py`, `evaluation/live_summary.py` (95% intervals), `study/arc.py` (pinned ARC loader).
- **Policy:** `policies/s4bit_r2_alpha015.json` (threshold 0.863). The 0.25 policy is still there.
- **Paper** (`paper/ieee/main.pdf`): new sections *Choosing the Error Target* (with compute), *Live Deployment*,
  *Production Tests*; abstract and conclusion updated. Every number is generated from the logs.
- **Tests:** 264 passing, lint clean.

## Things we tried that did not make it, and why (be ready to say this)

- **8B 8-bit model as the large tier:** more accurate (cascade 65.0%, better in 20 of 20 splits), but with the 3B model
  it does not fit in the GPU memory of a 16 GB Mac: live answers took 30–45 s. It is in the paper as a measured result
  that needs a 24 GB machine.
- **Combining both models' probabilities on escalation:** helped with the 8-bit tier, hurt with the 4-bit one.
  Inconsistent, so not used.

## Still open

- Process-industry (refinery) question set: not built. ARC stands in as the second-dataset test for now.
- Packet-capture proof (needs admin rights) and a controlled latency benchmark: still pending in the paper.
- Pramod's role, and the AI-use statement wording (red placeholders in the report and paper).

## For the review

- Run of show: `docs/review3_demo_script.md`. Deck: `slides/SovereignRoute_Review3.pptx`.
- Start the service with the `workbench-real` launch configuration or the command in the README, open **Demo
  questions**, press **Warm up** (about a minute), then every demo question answers in about a second.
- Each of you should be able to explain the 0.15 trade-off table and the ARC result in your own words.
