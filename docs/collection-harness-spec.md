# Data collection and analysis (paper track)

How the study gets from "a model" to the tables in the paper (`paper/ieee/main.tex`). References such as "draft §5.2" point to an earlier working draft that is no longer part of the repository. The pipeline is built and tested; the parts that still wait on data or on decisions are marked **pending**.

## Idea

Run each model configuration **once** over a sample of questions and log what it returns. Everything else is derived from those logs on any laptop, so a change to the scoring or the analysis never means re-running a model.

```
models (MLX, local)  ->  study/collect.py  ->  runs/<run>/<config>.jsonl  ->  study/signals.py  ->  study/analyze.py  ->  tables
                          resumable, offline    one line per config x item     correctness + confidence   RQ1 / RQ2 / RQ3
```

## Configurations

| Config id | Model build (`mlx-community/…`) | Size |
|---|---|---|
| `S_bf16` | `Llama-3.2-3B-Instruct-bf16` | 6.4 GB |
| `S_4bit` | `Llama-3.2-3B-Instruct-4bit` | 1.8 GB |
| `L_8bit` | `Meta-Llama-3.1-8B-Instruct-8bit` | 8.5 GB |
| `L_4bit` | `Meta-Llama-3.1-8B-Instruct-4bit` | 4.5 GB |

Machine: MacBook Air, Apple M5, 16 GB. The 8B in BF16 (16.1 GB) does not fit. Quantization is the publisher's MLX group-wise affine scheme (group size 64), not AWQ or GPTQ; this is stated as a limitation in the draft. Each run manifest records the repository revision hash, the versions of MLX and mlx-lm, and the device.

## Data

| Dataset | Use | Status |
|---|---|---|
| MMLU (`cais/mmlu`, MIT) | Main source. Five-shot, scored on the next-token distribution over the four answer letters | **pending download** (about 4 MB) |
| Process-industry MCQ set | The domain-shift test (draft §5.2) | **pending**, owner Laxmi |
| GSM8K | Optional generation task | not started; cut first if time is short |

The sample is **nested**: for a fixed seed the n=500 sample is a subset of the n=3000 sample, so a pilot is never wasted; rerunning `collect` with a larger `--n` extends the same log. Items are processed grouped by subject so each subject's five-shot prefix is computed once and reused.

## The log record

One JSON line per config x item (`study/records.py`):

```jsonc
{ "run_id": "pilot", "config_id": "S_4bit", "dataset": "mmlu", "item_id": "mmlu/test/01234",
  "subject": "college_physics", "group": "stem", "prompt_template_id": "mmlu_5shot_v1", "gold": "C",
  "letter_logprobs": {"A": -3.1, "B": -2.2, "C": -0.4, "D": -2.9},   // full-vocabulary log-softmax, " A" and "A" token variants summed
  "valid_mass": 0.998,        // probability on the four letters; should be near 1
  "n_query_tokens": 143, "ts": "2026-10-13T10:00:00+00:00" }
```

Logs are append-only. Correctness and the confidence signals (`msp`, `margin`, `ent`) are computed from `letter_logprobs` in `study/signals.py`. Per-query latency is deliberately **not** logged: with a cached prefix it would not reflect deployment. Latency comes from the dedicated run below.

## What protects the numbers

- **The prompt is checked, not assumed.** The query must end exactly at `Answer:` (no trailing space); a test enforces it. `study/check_engine.py` confirms on the real model that probability mass sits on the answer letters and that the cached prefix gives the same letter probabilities as one full pass (a development note records a gap of at most 0.03 in log-probability on the 3B 4-bit model, on 8 hand-written questions; the output was not saved).
- **Resumable.** Kill a run any time and rerun the same command; finished items are skipped and a line cut in half by the kill is dropped. A corrupt line anywhere else is an error.
- **Offline.** The MLX engine sets `HF_HUB_OFFLINE=1` by default (a value already in the environment is kept) and loads models with `local_files_only=True`. No network capture of a collection run was made.
- **What is kept apart in the analysis.** The pilot part only places the threshold grid (from scores, not labels) and shares no question with the calibration sample. In the repeated-draw experiments there is a new split each repetition: calibration questions are drawn with replacement from the non-pilot questions, and the error is measured on all of those, including the drawn ones. This models calibration and later questions as draws from one pool; it is not a separate held-out test part. In the label-budget experiment and the recalibration arm of the subject-shift comparison (`study/compare.py`), the new labels are likewise drawn from the target questions on which the error is measured. The end-to-end cascade comparisons use 20 random pilot, calibration and test splits with disjoint parts. Paired comparisons between precisions use identical indices.
- **The statistics are tested.** On exchangeable data Learn-then-Test must violate its target no more often than δ, and the tests also show that a plug-in rule goes over the target more often than δ on that data.

## Commands

```bash
# 1. check a model works on this machine
uv run python -m study.check_engine --repo mlx-community/Llama-3.2-3B-Instruct-4bit

# 2. collect (resumable; --engine mock runs the whole chain with no model)
uv run python -m study.collect --engine mlx --config-id S_4bit --repo mlx-community/Llama-3.2-3B-Instruct-4bit \
    --mmlu-dir data/mmlu --n 500 --run-id pilot

# 3. analyse
uv run python -m study.analyze describe  --run-dir runs/pilot --configs S_bf16 S_4bit
uv run python -m study.analyze precision --run-dir runs/pilot --ref S_bf16 --dep S_4bit --alpha 0.2 0.25
uv run python -m study.analyze shift     --run-dir runs/pilot --config S_4bit --alpha 0.2
```

## Run plan

1. **Pilot, n = 500 per config.** For description only (accuracy, overconfidence, AUROC, calibration error, risk-coverage). Too small to certify a guarantee. Also fixes the feasible α range, as the protocol freeze in draft §5.6 requires.
2. **Main run, n = 3000 or more.** Large enough for the guarantee experiments (a calibration pool of about 1200 and a test part of about 1200). Size it from measured throughput: the 3B 4-bit build does about 6 questions/s, so 3000 questions take about 8 minutes; the other builds are slower and **not yet benchmarked**.
3. **Domain set and label budget (RQ3).** Needs the process-industry questions (pending). Until they exist, the same machinery runs on a subject-group shift inside MMLU (calibrate on humanities, social sciences and other; test on STEM).
4. **Cascade run (RQ4).** The two 4-bit builds resident together (about 6 GB), driven end to end through the API with the recalibrated rule: p50 and p95 latency, acceptance rate against always-L, a cold run and a sustained run after ten minutes (the Air has no fan). Connection logging with `lsof` or `nettop` throughout, and a `tcpdump` capture on the final run (needs administrator rights, so Kiran runs it).

## Open questions

- Throughput of the other three builds, and whether the Air throttles over a long run (benchmark pending the downloads).
- Whether the five-shot prompt keeps `valid_mass` near 1 on real MMLU for all four builds. The smoke test says yes for 3B 4-bit.
- The published builds do not record how they were quantized beyond group size and bits.
- Whether to add a second model family (cut first if short of time).
