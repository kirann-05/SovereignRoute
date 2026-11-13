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

- [ ] **Warm it up.** Open http://localhost:8000/, go to **Evaluate**, choose **25** questions, sample **1**, and run it
  once. The first question in each subject builds that subject's prompt (up to a minute for law); after that it is
  about a second. Running the same sample in the review is then quick. Also click the three example cards on **Ask**.
- [ ] Open `notebooks/results_walkthrough.ipynb` in VS Code with the `.venv` kernel selected.
- [ ] `caffeinate -dims &` in a spare terminal so the Mac does not sleep.
- [ ] Optional and convincing: **turn Wi-Fi off** before the demo. Everything keeps working.

## Run of show

| Time | What | Where |
|---|---|---|
| 0:00 | **Ask, kept.** Click the *Geography* card. The 3B model is about 100% sure, above the 86% threshold: kept, the 8B never runs. | Ask |
| 0:40 | **Ask, escalated.** Click the *Physics* card (or type one: question, then `A)` to `D)` on new lines, and pick the right subject). Under 86%: the 8B answers. Open **Details**: both models' probabilities, timing. | Ask |
| 1:30 | **Agent mode.** Switch the top toggle to *Agent*, ask again, open Details: the LangGraph trace `classify → answer_small → verify → escalate → finalize`. | Ask |
| 2:15 | **Live evaluation.** Evaluate, 25 questions, sample 1, Start. Accuracy, share escalated and kept-answer error fill in as answers arrive, with every answer checked against the key, and *Outside connections: 0* throughout. | Evaluate |
| 3:30 | **Sovereignty.** Policy and privacy: the live check lists every socket the service holds; all on loopback. Say: *the page itself loads nothing from the internet either.* | Policy and privacy |
| 4:00 | **Results.** The same 100 held-out questions run live under both policies: target 0.15 scored 64% (kept answers wrong 15.6%), target 0.25 scored 61% (22%); no outside connection in either. Then the target table (0.15 beats always-8B: 64.2% vs 63.9%, 20 splits), then the head-to-head with the base papers (their rules break the promise in 84 to 100% of calibrations after quantization or a subject change; ours in 1 to 6%). | Results |
| 4:45 | **Training, evaluation, tests in the editor.** VS Code, the notebook: *Run All* (about a minute). Calibration fit, reliability diagram, the difficulty predictor's training and learning curve, then the full test suite runs in the last cell. | VS Code |

## What to say about the numbers

- A run of 10 or 25 questions **shows the parts working together; it is not an accuracy claim.** Small samples land
  either side of the long-run figures. The claim rests on the recorded 100-question run and on the study (3,000
  questions, 20 random splits).
- The target (15% in the live service, 25% in the study's headline) is on **answers the 3B model keeps**, over many
  calibrations, with at most a 10% chance of missing it.
- **Why 0.15?** The target is a setting. Tightening it from 0.25 to 0.15 cut kept-answer error from 20.8% to 9.5% and
  lifted accuracy from 63.0% to 64.2%, slightly above always using the 8B (63.9%), because on the questions the 3B
  is surest of it is right slightly more often than the 8B. The cost: the 8B runs on about 70% of questions, not 52%.
- **Why not the 8B 8-bit model?** It is more accurate (cascade 65.0%, better in 20 of 20 splits) but with the 3B it
  does not fit in the GPU memory of a 16 GB Mac: live answers took 30 to 45 s. A 24 GB machine would run it.
  It does not promise any single answer is right.
- Latency on a fanless laptop is an indication, not a benchmark.

## If something goes wrong

| Problem | Fallback |
|---|---|
| The real models will not load (memory, heat) | Start the mock: `SR_MMLU_DIR=data/mmlu/all uv run uvicorn --factory orchestration.main:create_app --port 8000`. Every page works; answers are arbitrary, and the page says so in a banner. Real numbers are on Results. |
| A question takes a minute | It is the first in its subject. Say so; it is building the prompt once. |
| Notebook kernel missing | Pick `.venv/bin/python` as the kernel. Or run `uv run pytest -q` in the VS Code terminal. |
| Docker is asked about | `docker compose up --build` runs the same service with mock models: Docker on a Mac cannot reach the Apple GPU, so the real models run natively. |
