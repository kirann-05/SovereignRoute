# Review 2: demo script and run of show

> **Old figures (note added 29 Nov 2026).** This is the Review 2 script, kept as a record. Its guarantee percentages came from one data split. Do not quote them; use `docs/results_2026-11-29.md`.

The rubric asks for "source code and demonstration of the modules" (10 of 40 marks) and for a presentation that finishes
in time. This script keeps the demonstration to about four minutes, with a fallback for every step.

## Before you walk in (do these the evening before and an hour before)

- [ ] **Plugged in.** The charger is not optional: two models running will drain the battery.
- [ ] Close every other app, especially browsers and video. Two models need about 7 GB of the 16 GB.
- [ ] Prevent sleep during the review: `caffeinate -dims &` in a spare terminal.
- [ ] `uv run pytest -q` passes (about 50 seconds). Do not wait for this live; run it before.
- [ ] Start the real service in a terminal *before* the review so the demo is instant (loading both models takes 10 to 20 seconds):

```bash
SR_BACKEND=mlx \
SR_SMALL_REPO=mlx-community/Llama-3.2-3B-Instruct-4bit \
SR_LARGE_REPO=mlx-community/Meta-Llama-3.1-8B-Instruct-4bit \
SR_MMLU_DIR=data/mmlu/all \
SR_POLICY_PATH=policies/s4bit_r2_alpha025.json \
uv run uvicorn --factory orchestration.main:create_app --port 8000
```

- [ ] Check it answers: `curl -s http://127.0.0.1:8000/health`
- [ ] Open these in tabs: `http://127.0.0.1:8000/docs`, the report PDF (`report/main.pdf`), the slides (`slides/main.pdf`).
- [ ] Optional and dramatic: **turn Wi-Fi off** before the demo. A service that keeps working with no network is the sovereignty claim made visible.

## Run of show (about 13 minutes of slides, 4 of demo)

Slide numbers are for the PowerPoint deck (20 slides), `slides/SovereignRoute_Review2.pptx` (a PDF copy sits next to it). The Beamer
deck `slides/main.pdf` is a backup with the same content in a slightly different order. Slides 7, 10 and 19 are there for
the rubric (principles, API structure, expectations map): show each for about 20 seconds, do not read them out.

| Time | What | Slides |
|---|---|---|
| 0:00 | **Same problem statement, studied in depth** (say this clearly) | 1 to 3 |
| 2:00 | Problem, literature gap | 4, 5 |
| 3:00 | Requirements (with constraints and assumptions), design principles | 6, 7 |
| 4:00 | Architecture, patterns in UML, API structure | 8 to 10 |
| 5:30 | Decision matrices; candidate algorithms and the pseudocode | 11, 12 |
| 7:00 | Implementation (80% vs 50-60% asked, coding standards), testing | 13, 14 |
| 8:00 | Results on real data | 15 |
| 8:45 | **Head-to-head with the base papers** (84-100% broken vs our 1-6%; within 1 point of the 8B at 18% less compute) | 16 |
| 9:45 | **Live demo** | 17 |
| 13:30 | Tools and plan; expectations met and exceeded; questions | 18 to 20 |

## The demo, step by step

1. **Show the contract.** Open `/docs`. Say: *the interface documents itself from the same models the code uses.*
2. **Show the policy.** `GET /policy`. Point at `calibrated: true`, `alpha: 0.25`, `threshold`, and `calibrated_on`. Say: *the service acts on numbers the study measured, and says where they came from.*
3. **A question the small model is sure about.** In `/docs`, `POST /answer` with:

```json
{"subject": "high_school_geography",
 "question": "What is the capital of Australia?",
 "choices": ["Sydney", "Melbourne", "Canberra", "Perth"]}
```
   Expect `tier: small`, `escalated: false`, confidence near 1. Say: *the large model was never called.*

4. **A harder question that escalates.** Use a hard `professional_law` or `college_physics` question; if the first one you try does not escalate, try another. Expect `escalated: true` and a `large` block.
5. **The workflow.** `POST /agent/run` with the same body. Point at `trace`: `classify, answer_small, verify, finalize` (plus `escalate` when it defers).
6. **No outside connection.** In a second terminal:

```bash
uv run python -m sovereignty.egress_monitor --pid $(pgrep -f "uvicorn --factory" | head -1) --children --seconds 30
```
   While it runs, send two or three requests. Expect: `result: clean, no connection to anything but this machine`.

7. **Evaluate from outside (optional, about 1 to 2 minutes).**

```bash
uv run python -m evaluation.harness --url http://127.0.0.1:8000 --mmlu-dir data/mmlu/all --n 15 --seed 5 \
    --exclude-log runs/main/S_4bit.jsonl runs/pilot/S_4bit.jsonl
```
   Say: *fifteen questions only demonstrates that the parts work together; it is not an accuracy claim.* Latency will look slow because every question has a different subject and so pays for a fresh few-shot prefix.

## If something goes wrong

| Problem | Fallback |
|---|---|
| The real models will not load (memory, thermal) | Stop it, start the mock: `uv run uvicorn --factory orchestration.main:create_app --port 8000`. The API and every step above work identically; say the real-model numbers come from the report (Section 9.7). |
| A request errors | Show `/health`, then the same request on the mock. State plainly that real-model behaviour was verified in the live run recorded in the report. |
| The laptop gets hot or slow | `touch runs/PAUSE` does nothing here (that is for collection); close other apps, and fall back to the mock. |
| The network monitor shows something | Read the connection it prints. A loopback connection is allowed; anything else is a finding, so say so and show it. |
| Projector or display trouble | The report and the slides are PDFs; nothing in them needs the demo. |

## What not to say

- Do not call the live run an accuracy result: it has 30 questions.
- Do not quote its latency (9 seconds mean) as performance. It was measured with cold prefixes, at background priority, on a hot fanless laptop.
- Do not say "we changed the problem statement" or "new topic". It is SIH26117, studied in depth on Review 1's advice (slide 2).
- You may say the first precision and subject-shift results exist (paper draft, MMLU only): at target risk 0.30, calibrating at BF16 and deploying at 4-bit raised the certified rule's violation rate from 0.04 to 0.77, and a shift to STEM from 0.01 to 0.53 (allowed: 0.10). Do not say the realistic domain shift is measured: the process-industry question set is not built yet.
