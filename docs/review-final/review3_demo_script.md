# Review 3 (final): demo script

At Review 2 the reviewer asked for two things: **a frontend**, and **training, evaluation and test results shown running
in the code editor**. This demo answers both, on the real models, in about six minutes.

## The evening before

- [ ] **Plug in.** Two models on battery drain it and the fanless Mac throttles. Close browsers, video and other heavy apps.
- [ ] `uv run pytest -q` passes (about 15 s). Run it now so you know; run it again live in VS Code (step 6).
- [ ] Start the real service (or use the `workbench-real` launch configuration):

```bash
SR_BACKEND=mlx SR_SMALL_REPO=mlx-community/Llama-3.2-3B-Instruct-4bit \
SR_LARGE_REPO=mlx-community/Meta-Llama-3.1-8B-Instruct-4bit SR_MMLU_DIR=data/mmlu/all \
SR_POLICY_PATH=policies/s4bit_r2_alpha015.json uv run uvicorn --factory orchestration.main:create_app --port 8000
```

- [ ] **Warm it up (about a minute).** Open http://localhost:8000/, go to **Demo questions**, press **Warm up**. Every
  demo subject's prompt is then cached, and each demo question answers in about a second (the first time in a subject
  takes 2 to 7 seconds). Do this after starting the service, before the professor arrives.
- [ ] Open `notebooks/results_walkthrough.ipynb` in VS Code with the `.venv` kernel selected.
- [ ] `caffeinate -dims &` in a spare terminal so the Mac does not sleep.
- [ ] Optional and convincing: **turn Wi-Fi off** before the demo. Everything keeps working.

## Run of show

| Time | What | Where |
|---|---|---|
| 0:00 | **Kept.** Demo questions, first group ("The 3B model is sure"): click one. 94 to 100% confident, above the 86% threshold: kept, the 8B never runs. | Demo questions |
| 0:40 | **Escalated.** Second group ("The 3B model is unsure"): click one. Under 86%: the 8B answers. Open **Details**: both models' probabilities, timing. The last card is one the models get wrong, if you want to show that answers can be wrong. | Demo questions |
| 1:30 | **Agent mode.** Switch the top toggle to *Agent*, ask again, open Details: the LangGraph trace `classify → answer_small → verify → escalate → finalize`. | Ask |
| 2:15 | **Live evaluation.** Evaluate, 10 questions, Start (a new random sample each time; new subjects take a few seconds the first time). Say first: ten questions shows the parts working, not accuracy. Accuracy, share escalated and kept-answer error fill in as answers arrive, with every answer checked against the key, and *Outside connections: 0* throughout. | Evaluate |
| 3:30 | **Sovereignty.** Policy and privacy: the live check lists the sockets the service holds at that moment; none to another machine. Say its limits: it polls, so it can miss short connections, and it does not see DNS lookups made by the operating system. *The page itself loads nothing from the internet.* | Policy and privacy |
| 4:00 | **Results.** The same 100 held-out questions run live under both policies: target 0.15 scored 64% (kept answers wrong 15.6%), target 0.25 scored 61% (22%); no outside connection was seen in either run's checks. Then the target table (an offline 20-split average at 0.15: 64.2% against 63.9% for always-8B, about the same), then the comparison with rules based on published methods: with calibration reused from the 16-bit model or from other subjects, the two simpler rules went over the 25% limit in 92 to 100% of calibrations; calibrated on the deployed setting, 56 to 96%; Learn-then-Test on the deployed setting, 4 to 7% (after the subject change it kept only 12% of questions). Neither published system was reproduced. | Results |
| 4:45 | **Training, evaluation, tests in the editor.** VS Code, the notebook: *Run All* (about a minute). Calibration fit, reliability diagram, the difficulty predictor's training and learning curve, then the full test suite runs in the last cell. | VS Code |

## What to say about the numbers

- A run of 10 or 25 questions **shows the parts working together; it is not an accuracy claim.** Small samples land
  either side of the long-run figures, and no single run confirms or disproves the promise.
- The demo questions are curated: 13 picked from 36 tried on the live service.
- The target (15% in the live service, 25% in the study's headline) limits the long-run error of **answers the 3B model
  keeps**. With at least 90% probability over the draw of calibration questions, the chosen threshold meets it, if the
  candidate thresholds were fixed without those questions, calibration and later questions are random draws from one
  source, and the model and prompt are the same. It does not promise any single answer or batch is right. The 15% target
  was chosen after seeing results on the same logs, so that probability does not cover the choice.
- **Why 0.15?** The target is a setting. In the offline 20-split replay (not the single deployed threshold), tightening
  it from 0.25 to 0.15 cut mean kept-answer error from 20.8% to 9.5%. Cascade accuracy went from 63.0% to 64.2%, about
  the same as always using the 8B (63.9%). The cost: the 8B runs on about 71% of questions, not 52%.
- **Neither UCCI nor Conformal Cascade was reproduced.** Neither paper promises a limit on the error of kept answers.
  On the same 4-bit data (target 0.25), Learn-then-Test had the lowest kept-answer error (21.3% against 25.4% isotonic
  and 26.0% set-size) but kept fewer answers and used more compute.
- **Why not the 8B 8-bit model?** Offline, at the 25% target, it is more accurate (cascade 65.0%, better in 20 of 20
  splits). Beside the 3B model the 16 GB Mac paged heavily in informal trials and was too slow to use; timings were not
  saved.
- Latency on a fanless laptop is an indication, not a benchmark.

## If something goes wrong

| Problem | Fallback |
|---|---|
| The real models will not load (memory, heat) | Start the mock: `SR_MMLU_DIR=data/mmlu/all uv run uvicorn --factory orchestration.main:create_app --port 8000`. Every page works; answers are arbitrary, and the page says so in a banner. Real numbers are on Results. |
| A question takes a minute | It is the first in its subject. Say so; it is building the prompt once. |
| Notebook kernel missing | Pick `.venv/bin/python` as the kernel. Or run `uv run pytest -q` in the VS Code terminal. |
| Docker is asked about | `docker compose up --build` runs the same service with mock models: Docker on a Mac cannot reach the Apple GPU, so the real models run natively. |

## Optional: show the model build check (added 29 Nov)
Rehearse this first, and run only one service at a time: it reloads both models. Close other heavy apps. If swap is
already high, skip it and describe it instead.
1. Show *Policy and privacy*: "Model build check: Passed".
2. Stop the service. Start it again with `SR_SMALL_REPO=.models/S_mix36` and the same other settings.
3. The status line reads "Threshold withdrawn: model build changed", and every question goes to the 8B.
4. Say: "The threshold was certified for a different build, so the app will not use it." It does not say the new
   build is worse.
