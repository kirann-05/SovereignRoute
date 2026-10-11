# Project context: SIH26117 Option A (+ research paper track)

Read this before doing anything else in this repo.

## What this is

Smart India Hackathon 2026 problem statement **SIH26117**, "Sovereign On-Premise Agentic AI Workbench Using Open-Weight Multimodal LLMs" (sponsor: MRPL). Also the Senior Design Project (7th semester, BE CSAIE, KLE Technological University, Hubballi) for:

- **Kiran Patil** (01FE24BCI407): routing/calibration, deployment
- **Udita B**: orchestration API, Docker packaging
- **Laxmi B**: evaluation harness, task taxonomy, sovereignty monitor

The team also owes the mentor a **research paper**. The mentor let the team pick this PS on that promise, and expects a draft (framing + methodology, no results needed) around the halfway point.

**Schedule:** Review 2 is on **15 Oct 2026**. Review 3 (the final one) is about 3-4 weeks after that (date to confirm). The mentor's halfway draft is due around 17-24 Oct (date to confirm).

## Scope: Option A, deliberately narrow, finalized

The original SIH26117 PS (sovereign, multimodal, RAG-grounded, multi-tool agentic workbench) was flagged by the reviewer as too broad for a 4-6 week window. The team finalized on **Option A**: calibrated model routing between two local open-weight LLMs + a sovereignty (zero-external-call) proof + a thin agent wrapper.

**Explicitly excluded, on purpose**: RAG, multimodal/OCR, multi-tool agents, a vector database. Named future work. Don't reintroduce them without an explicit team decision.

**One exception already made**: a LangGraph-based agent (control-flow complexity, not scope creep: no new tools, no RAG, no vector DB). Any further "make this more complex" idea gets laid out as an option with trade-offs, not silently built.

## Research track (the paper)

Working title: *Does the Guarantee Survive Deployment? Calibrated Model Escalation Under Quantization and Domain Shift for On-Premise LLMs.*

Core claim to test: calibrated cascade-deferral guarantees (UCCI, Conformal Cascade) are established on full-precision models with exchangeable calibration/test data. On-prem deployments violate both (quantization, domain shift). We measure the violation, and how many in-domain labels restore it. **We do not propose a new calibration algorithm.** Contributions are empirical and protocol-level.

- Draft (framing + methodology): `paper/draft.md`
- Per-paper evidence for the novelty claim: `paper/related-work-notes.md`. Entries marked **[re-read]** need a human to confirm them against the PDF before they go into a submitted draft.
- Target venues (dates from search results, confirm on the CFPs): EACL 2027 Student Research Workshop (mentorship Nov 6 2026, paper Dec 15 2026, first author must be a student); NAACL 2027 SRW (mentorship Nov 16 2026, paper Jan 11 2027) as fallback.

**Design principle: collect once, replay offline.** Each model configuration is run once over the sample and logs the log-probabilities of the four answer letters. Everything else (correctness, confidence signals, calibration, shift experiments, plots) is computed from those logs on any laptop.

### Pending team sign-off (do NOT build the affected parts until Udita and Laxmi agree)

These change the existing plan. They are proposals from one session, not team decisions.

1. **Classifier target:** the trained classifier predicts "will the small model be correct" instead of task type. Task-type routing is a weak contribution; the correctness predictor becomes a baseline signal in the study.
2. **Drop summarization from the guarantee experiments** (no ground-truth correctness label). Affects the `TaskType` enum, `schemas.py`, `task_taxonomy.py`, the eval harness.
3. **Process-industry domain question set:** MCQ, target n >= 500. The label-budget experiment draws random k-subsets and tests on the rest (k <= n/2). Certified guarantees need hundreds of labels, so a larger n shows more of the curve. Each question verified by a second person; drafted by an LLM that is *not* the 3B/8B under test. Owner: Laxmi. The item most likely to become a bottleneck, so start first. Fallback if it lags: a public out-of-domain benchmark as the shift test, with the refinery set as a smaller case study.
4. **`schemas.py` change:** one optional `confidence` field on the API response. The study's own logs use `study/records.py`, so the frozen contract is barely touched.
5. **Model pair:** Llama-3.2-3B-Instruct (S) + Llama-3.1-8B-Instruct (L), instead of "3B + 7B", to match Conformal Cascade's Llama pair. Already downloaded as MLX builds (below).

## Hardware and engine

Everything runs on **Kiran's MacBook Air: Apple M5, 16 GB unified memory, no fan, macOS**. The GPU may use at most about 12.7 GB of that (MLX reports `max_recommended_working_set_size`). The RTX 4070 Super at a friend's place is now an optional extra, not a dependency.

**Engine: MLX** via `mlx-lm` (opt-in group: `uv sync --group mac`). vLLM is not used (it targets NVIDIA GPUs). Ollama 0.35.1 and llama.cpp are installed but not used for the study: the model that is scored must be the model that is deployed.

Model builds (all ungated, from `huggingface.co/mlx-community`, group-wise affine quantization with group size 64):

| Config id | Repo | Size |
|---|---|---|
| `S_bf16` | `Llama-3.2-3B-Instruct-bf16` | 6.4 GB |
| `S_4bit` | `Llama-3.2-3B-Instruct-4bit` | 1.8 GB |
| `L_8bit` | `Meta-Llama-3.1-8B-Instruct-8bit` | 8.5 GB |
| `L_4bit` | `Meta-Llama-3.1-8B-Instruct-4bit` | 4.5 GB |

The 8B in BF16 (16.1 GB) does not fit, so the ladder is S in {bf16, 4bit}, L in {8bit, 4bit}. The live cascade keeps the two 4-bit builds resident together (about 6 GB).

Practical notes, all measured on this machine:
- **Download with the Xet transfer disabled** (`HF_HUB_DISABLE_XET=1`): the default Xet path stalls on this network. The line gives about 3 MB/s, so all four builds take about two hours. Parallel streams do not help.
- **3B 4-bit:** about 6.4 MMLU questions/s with the cached five-shot prefix (150-token query), 54 tokens/s decode, peak 2.8 GB. The other three configs are not yet benchmarked.
- **No fan:** long runs will throttle. Run on AC power with the lid open, under `caffeinate -dims`. Collection is resumable, so an interruption never loses finished work.
- Collection runs with `HF_HUB_OFFLINE=1` (forced in `study/mlx_engine.py`), so it makes no network calls.

## Architecture (target)

```
client -> FastAPI orchestration layer -> classifier -> tier choice -> ModelBackend -> agent (LangGraph) -> response
                                                                  |
                                       MockBackend (default) / MLX backend (S 4-bit + L 4-bit resident)
```

## File map

Built (study track):
```
study/
  records.py        Log format (Pydantic): McItem, McRecord, JSONL helpers, cut-off-line repair
  prompts.py        MMLU five-shot template (id mmlu_5shot_v1); the query ends exactly at "Answer:"
  mmlu.py           Loader for cais/mmlu parquet, 57-subject group table, nested sampler, few-shot picker
  engines.py        McEngine interface + deterministic MockEngine
  mlx_engine.py     Real engine on Apple Silicon: cached few-shot prefix, full-vocabulary letter log-probs
  collect.py        Resumable collector -> runs/<run_id>/<config>.jsonl + manifest
  signals.py        Letter log-probs -> msp / margin / entropy confidence, correctness, alignment across configs
  analyze.py        Tables for RQ1 (precision transfer), RQ2 (subject shift), RQ3 (label budget)
  bench.py          Speed and memory benchmark for one model
  check_engine.py   Smoke test for a real model (prompt works, cached == uncached, letter ids)
  synthetic.py, demo.py   Synthetic data with a known ground truth, and the demo built on it
  replay/           rules.py (R0-R2 + Bonferroni variant), metrics.py, experiment.py
tests/              84 tests, no model or download needed
paper/              draft.md, related-work-notes.md
docs/               collection-harness-spec.md
```

Planned, not built (the SDP system itself; the earlier scaffold is not in this folder):
```
orchestration/  schemas.py (frozen API contract), backend.py (Mock + MLX), agent.py, graph_agent.py (LangGraph), main.py (FastAPI)
routing/        classifier.py, baselines.py (RouterBench; API-model outputs, a credibility exercise only)
sovereignty/    egress_monitor.py (polling misses short connections; the final run also uses a packet capture)
evaluation/     task_taxonomy.py, harness.py
Dockerfile, docker-compose.yml (orchestration layer only; the model runs natively because Docker on a Mac cannot use the GPU)
```
Two bugs from the earlier scaffold, in case they resurface: the classifier regex `\bsummariz\b` can never match "summarize" (use `summar\w*`), and `percentile()` interpolation must weight by `k - f`, not `ordered[c] - f`.

## Status

- **Built and tested (84 tests):** the whole study pipeline above. The real engine has passed its smoke test on the 3B 4-bit model: 8/8 on easy questions, probability mass on the four answer letters 1.000, cached prefix matches a full pass to within 0.03 in log-probability.
- **Everything the replay code has shown so far is from synthetic or mock data.** No real MMLU run has happened yet.
- **Waiting on:** the MMLU download (approval pending), the remaining three model downloads (in progress), the team's yes/no on the five items above.
- Run: `uv sync --group mac`, then `uv run pytest` and `uv run python -m study.demo`.

## Open items

- **Repo:** `https://github.com/UditaB20/SovereignRoute` (Udita's; Kiran and Laxmi have write access). It is empty and **public**. Do not push until Udita makes it private: this folder holds an unpublished draft and Kiran's roll number. Local repo: `/Users/kiranpatil/Claude/SDP`, `origin` is set, two commits are ready. SSH keys are not set up on this Mac; push over HTTPS with `git -c credential.helper= -c credential.helper='!gh auth git-credential' push -u origin main`.
- **MMLU:** needs `all/test-*`, `all/dev-*` (and optionally `all/validation-*`) from `cais/mmlu`, about 4 MB, MIT licence. Download into `data/mmlu/` (git-ignored).
- Paper clock and SDP clock differ; do not let paper work expand the SDP scope.

## Conventions

- Run tests with `uv run pytest`. They need no model, no GPU and no network.
- Mock is the default everywhere except an explicit `--engine mlx`.
- Commits end with `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`; PR descriptions end with `🤖 Generated with [Claude Code](https://claude.com/claude-code)`.
