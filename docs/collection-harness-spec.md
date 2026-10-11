# Collection harness spec (paper track)

Status: **proposal, pending team sign-off** (see `CLAUDE.md` → Pending team sign-off). Nothing here is built.

## Goal

Visit the GPU box as few times as possible. While there, do **inference only**: run each model configuration over every prompt once and write raw outputs and log-probabilities to disk. Everything else runs offline on a laptop and can be re-run at will: correctness scoring, confidence signals, calibration, shift experiments, plots.

```
 laptop (home)                      GPU box (2-3 visits)                 laptop (any time)
 ─────────────                      ────────────────────                 ─────────────────
 download weights + datasets  ──►   collect.py  ──► raw JSONL logs  ──►  score.py   (correctness, signals)
 hash-pin everything                (inference only, offline)            replay/    (R0-R3, shift, k-budget)
 test whole pipeline on mock                                             figures, tables
```

## Why a separate script, not the FastAPI path

`collect.py` uses vLLM's offline batched engine directly, not the HTTP API. Batching makes collection hours instead of days. It is also the **same engine and the same quantized kernels** the deployed server uses. That matters, because the paper's own assumption A2 says the scored model must be the deployed model. The FastAPI/LangGraph path is exercised separately in the latency run (visit 3).

## Model configurations

| config_id | Model | Precision | Notes |
|---|---|---|---|
| `S_bf16` | Llama-3.2-3B-Instruct | BF16 (native) | ~6.5 GB |
| `S_int4` | Llama-3.2-3B-Instruct | 4-bit AWQ | same AWQ recipe as `L_int4` |
| `L_8bit` | Llama-3.1-8B-Instruct | 8-bit | FP8 (native on Ada) or W8A8-INT8. **Decide at the pilot and record it.** BF16 (~16 GB) does not fit 12 GB |
| `L_int4` | Llama-3.1-8B-Instruct | 4-bit AWQ | |

Each config runs alone on the GPU (no co-residency needed for collection). Record for every run: checkpoint id, SHA-256 of each weight file, quantization method/recipe, vLLM + CUDA + driver versions, `max_model_len`, `gpu_memory_utilization`.

## Datasets

| Dataset | Split | Items | Kind | Correctness computed |
|---|---|---|---|---|
| MMLU | test (5-shot from dev) | 14,042 | MC | offline: argmax letter vs gold |
| Process-industry set | frozen, n ≥ 500 (random k-subsets for recalibration, rest is test) | ~500 | MC | offline |
| GSM8K | test | 1,319 | generation | offline: final-number exact match |
| HumanEval | test | 164 | generation | offline: unit tests in a no-network sandbox |
| MBPP | test | [TBD: full or sanitized] | generation | offline: unit tests |

All datasets are downloaded at home, saved to local files with checksums, and carried to the box. On the box `HF_HUB_OFFLINE=1` / `HF_DATASETS_OFFLINE=1`.

## What is logged (one JSONL line per config × item)

```jsonc
{
  "run_id": "...", "config_id": "S_int4",
  "model_id": "...", "weights_sha256": {"...": "..."}, "quant": "awq-w4-g128",
  "engine": {"vllm": "x.y.z", "cuda": "...", "driver": "..."},
  "dataset": "mmlu", "split": "test", "item_id": "...", "group": "stem",
  "prompt_template_id": "mmlu_5shot_v1", "prompt_sha256": "...",
  "kind": "mc",

  // MC only: log-prob of each option letter at the answer position,
  // logsumexp'd over tokenizer variants ("A" and " A"), from the FULL-vocab log-softmax
  "letter_logprobs": {"A": -0.41, "B": -2.3, "C": -3.9, "D": -4.4},
  "letters_missing_from_topk": [],

  // generation only
  "output_text": "...", "finish_reason": "stop", "n_output_tokens": 212,
  "token_logprobs": [...],       // log-prob of each emitted token
  "token_top2_margin": [...],    // p(top1) - p(top2) per position

  "gold": "C",                   // stored for convenience; correctness is still recomputed offline
  "sampling": {"temperature": 0, "max_tokens": 1, "logprobs": 20, "seed": 0},
  "ts": "2026-..."
}
```

**Not logged during collection:** per-query latency. Under batched collection it is meaningless. Latency comes only from the dedicated latency run (visit 3), where c_S and c_L for the cost metric are measured.

Raw logs are append-only and never edited. `score.py` derives a flat table (one row per config × item): `correct`, MSP, margin, entropy, valid-letter mass, mean token log-prob, min token margin.

## MC scoring details (where silent bugs live)

- **Tokenizer variants.** Llama 3 can emit the answer letter as `A` or ` A` depending on the template. Sum both (logsumexp) per letter and log the total valid-letter probability mass. If the mass is low, the prompt template is wrong; the pilot fixes this before the protocol freeze.
- **Top-k truncation.** vLLM returns top-k log-probs (default cap 20). If a letter is absent from the top-k, record it in `letters_missing_from_topk` and treat its probability as ≤ the k-th value. That should be rare once the template is right; count it.
- **Raw vs processed log-probs.** Confirm in the pilot that the returned values are the model's log-softmax, unaffected by temperature or penalties. Check: for ~20 prompts, compare `S_bf16` vLLM log-probs to a Hugging Face transformers BF16 forward pass. Expect small numeric differences, not different rankings.
- **Identical prompts across precisions.** Same template, same few-shot exemplars, same `prompt_sha256` for every config. Any difference breaks the precision-transfer comparison.

## Generation scoring details

- Greedy decoding (temperature 0), fixed `max_tokens` per task ([TBD] at pilot), chat template applied.
- GSM8K: extract the final number with a fixed regex; log extraction failures as incorrect *and* count them separately.
- Code: execute tests later on a laptop in a subprocess sandbox with a timeout and **no network**. The GPU box never executes model-written code.

## Mock-first development (before anyone travels)

1. `MockBackend` emits synthetic records in the exact schema above. Correctness is drawn from a latent per-item difficulty. Confidence is a noisy, deliberately miscalibrated function of the same latent. A "quantization" knob adds noise and shifts calibration without changing the ranking much.
2. The whole pipeline (`collect.py` on mock → `score.py` → replay → figures) runs end-to-end on synthetic logs.
3. **Statistics sanity test (must pass before any real data):** on synthetic *exchangeable* data, rule R2 (Learn-then-Test) must show a guarantee-violation rate ≤ δ within Monte-Carlo error over 1,000 draws. If it doesn't, the implementation is wrong. Add this as a pytest.
4. Only then does anyone go to the GPU box. The only change on the box is `BACKEND=vllm`.

## GPU visits

| Visit | What | Length (rough; measure in pilot) |
|---|---|---|
| **0: setup + pilot** | Confirm OS (vLLM needs Linux; on Windows use WSL2 + CUDA). Install pinned env from a carried wheel cache. Telemetry audit: list each component's default outbound behaviour and the flag that disables it. Copy weights and datasets from SSD and verify hashes. Pilot on 10% of MMLU dev with `S_bf16` + `S_int4`: template check, letter mass, raw-logprob check, throughput. | one session |
| **1: full collection** | All 4 configs × all datasets, unattended, egress logging on. MMLU MC is prefill-only (`max_tokens=1`), so most of the cost is the generation tasks. | one long session; [TBD] after pilot throughput |
| **2: latency + egress run** | Deployed cascade via the API: S + L co-resident (both 4-bit, or `S_int4` + `L_8bit` if memory allows), recalibrated rule, controlled load. p50/p95, acceptance rate, c_S/c_L. Packet capture as ground truth for "zero non-loopback connections". | one session |

Bring back raw logs, the run manifest (versions, hashes), and the egress log/pcap from every visit.

## Proposed layout

```
study/
  records.py     Pydantic models for the JSONL record above (the study's own schema;
                 does not touch orchestration/schemas.py)
  prompts/       Versioned templates (mmlu_5shot_v1, gsm8k_v1, ...)
  datasets.py    Loaders for the local dataset files + checksum verification
  collect.py     Inference only. BACKEND=mock|vllm
  score.py       Offline correctness + signal derivation → flat table
  replay/        Deferral rules R0-R3, recalibration (k-budget), metrics (GVR, excess risk, acceptance)
  synthetic.py   Mock data generator with calibration/quantization knobs
tests/
  test_ltt_validity.py   The statistics sanity test (step 3 above)
```

**Consequence for `orchestration/schemas.py` (sign-off item 4):** the study's logs use their own schema in `study/records.py`. The API contract only needs **one optional field** on the response, something like `confidence: ConfidenceSignals | None`, so the live system can apply the calibrated rule. That is a smaller break than changing the frozen contract wholesale.

## Proposed ownership

- **Udita:** `collect.py`, the vLLM backend, `records.py`, the env/wheel cache for visit 0.
- **Laxmi:** `datasets.py`, the process-industry set, `score.py` (incl. the code sandbox), egress logging + packet capture.
- **Kiran:** `replay/` (rules, recalibration, metrics), `synthetic.py`, the LTT validity test, GPU-visit logistics.

## Open questions

1. GPU box OS (Linux / Windows+WSL2)? It decides how visit 0 goes.
2. Can a collection run be left unattended on the friend's machine for a few hours?
3. 8-bit format for L: FP8 or INT8?
4. Pre-quantized community AWQ checkpoints, or quantize ourselves with a documented calibration set? Pre-quantized is faster; self-quantized is more reproducible. Either way, pin the hashes.
