# Project context: SIH26117 Option A (+ research paper track)

Read this before doing anything else in this repo.

## What this is

Smart India Hackathon 2026 problem statement **SIH26117**, "Sovereign On-Premise Agentic AI Workbench Using Open-Weight Multimodal LLMs" (sponsor: MRPL). Also the Senior Design Project (7th semester, BE CSAIE, KLE Technological University, Hubballi) for:

- **Kiran Patil** (01FE24BCI407): routing/calibration, GPU deployment
- **Udita B**: orchestration API, Docker packaging
- **Laxmi B**: evaluation harness, task taxonomy, sovereignty monitor

The team also owes the mentor a **research paper**. The mentor let the team pick this PS on that promise, and expects a draft (framing + methodology, no results needed) about halfway through the 4-6 week project.

## Scope: Option A, deliberately narrow, finalized

The original SIH26117 PS (sovereign, multimodal, RAG-grounded, multi-tool agentic workbench) was flagged by the reviewer as too broad for a 4-6 week window. The team finalized on **Option A**: calibrated model routing between two local open-weight LLMs + a sovereignty (zero-external-call) proof + a thin agent wrapper.

**Explicitly excluded, on purpose**: RAG, multimodal/OCR, multi-tool agents, a vector database. Named future work. Don't reintroduce them without an explicit team decision.

**One exception already made**: a LangGraph-based agent (control-flow complexity, not scope creep: no new tools, no RAG, no vector DB). Any further "make this more complex" idea gets laid out as an option with trade-offs, not silently built.

## Research track (the paper)

Working title: *Does the Guarantee Survive Deployment? Calibrated Model Escalation Under Quantization and Domain Shift for On-Premise LLMs.*

Core claim to test: calibrated cascade-deferral guarantees (UCCI, Conformal Cascade) are established on full-precision models with exchangeable calibration/test data. On-prem deployments violate both (quantization, domain shift). We measure the violation, and how many in-domain labels restore it. **We do not propose a new calibration algorithm.** Contributions are empirical and protocol-level.

- Full draft (framing + methodology): `paper/draft.md`
- Evidence for the novelty claim, per-paper: `paper/related-work-notes.md`. Some claims there are marked **[re-read]**: a human must confirm against the PDF before they go into a submitted draft.
- Target venues (dates from search results, confirm on the CFPs): EACL 2027 Student Research Workshop (mentorship Nov 6 2026, paper Dec 15 2026, first author must be a student); NAACL 2027 SRW (mentorship Nov 16 2026, paper Jan 11 2027) as fallback.

**Design principle that keeps the paper inside the GPU constraint: collect once, replay offline.** The GPU box is only used to run each model/precision over all prompts once and log answer, confidence signals, correctness, and latency. All calibration and shift experiments replay those logs on a laptop.

### Pending team sign-off (do NOT build until Udita and Laxmi agree)

These change the existing plan. They are proposals from one session, not team decisions.

1. **Classifier target:** the Phase-2 trained classifier predicts "will the small model be correct" instead of task type. Task-type routing is a weak contribution; the correctness predictor becomes a baseline signal in the study.
2. **Drop summarization from the guarantee experiments** (no ground-truth correctness label). Affects the `TaskType` enum, `schemas.py`, `task_taxonomy.py`, the eval harness.
3. **Process-industry domain question set:** MCQ, target n ≥ 500, not 300. The label-budget experiment draws random k-subsets and tests on the rest (k ≤ n/2). Certified guarantees need hundreds of labels, so larger n shows more of the curve. Verified by a second person, drafted by an LLM that is *not* the 3B/8B under test. Owner: Laxmi. This is the item most likely to become a bottleneck, so start first.
4. **`schemas.py` change:** add a confidence-signals field and a correctness/log field. This breaks the "freeze `schemas.py`" principle, so it must be a deliberate, named break. Nothing is built yet, so it is free now.
5. **Model pair:** Llama-3.2-3B-Instruct (S) + Llama-3.1-8B-Instruct (L), instead of "3B + 7B", to match Conformal Cascade's Llama pair. Requires accepting the Llama license on Hugging Face once, before going offline.

## Hardware reality

The RTX 4070 Super (12 GB) is **not** anyone's own machine. It belongs to a friend of Kiran's, ~15-20 minutes' travel away. Nobody on the team has ambient GPU access. Develop and test on `BACKEND=mock` on any laptop. `BACKEND=ollama`/vLLM only during sessions at the GPU box. 12 GB means BF16 for the 8B model does not fit; the precision ladder is S ∈ {BF16, INT4}, L ∈ {8-bit, INT4} (8-bit format FP8 vs INT8 decided at the pilot).

## Architecture (target)

```
client -> FastAPI orchestration layer -> classifier -> tier choice -> ModelBackend -> agent (LangGraph) -> response
                                                                  |
                                          MockBackend (dev, default) / real backend (fast 3B + capable 8B)
```

Serving layer target for the real deployment: **vLLM** (continuous batching, OpenAI-compatible API, exposes token logprobs which the study needs; CUDA-only). Check Ollama's logprob support before relying on it.

## Planned file map

```
orchestration/
  schemas.py        Frozen API contract (Pydantic). Don't change without flagging it.
  backend.py        ModelBackend ABC + MockBackend + real backend + get_backend() factory.
                    BACKEND=mock|ollama env var is the single switch. Mock must emit synthetic
                    logprobs/signals so the study pipeline can be developed without a GPU.
  agent.py          Plain single-function agent wrapper (one tool, no control flow), kept for comparison.
  graph_agent.py    LangGraph StateGraph: classify -> generate -> tool -> verify ->
                    (conditionally) escalate + regenerate -> finalize. One tool only.
  main.py           FastAPI app: /health, /route, /agent/run (graph), /agent/run/simple (plain).
routing/
  classifier.py     Phase-1 rule-based classifier; classify() -> (TaskType, confidence) must stay stable.
  baselines.py      RouterBench (arXiv:2403.12031) baseline reproduction. NOTE: RouterBench holds
                    API-model outputs, not local 3B/8B, so it is a credibility exercise, not evidence
                    for the research questions.
sovereignty/
  egress_monitor.py First-pass psutil-based monitor. Polling can miss short-lived connections, so the
                    paper's final run also uses a packet capture. PID filtering and DNS inspection are future work.
evaluation/
  task_taxonomy.py  Example queries per task type.
  harness.py        Sends real HTTP requests to the running API, reports accuracy + p50/p95 latency.
tests/              pytest smoke tests, run against BACKEND=mock.
paper/              draft.md, related-work-notes.md
docs/               collection-harness-spec.md (paper-track data collection; proposal pending sign-off)
study/              (planned, see the spec) collect.py, score.py, replay/, synthetic.py
Dockerfile, docker-compose.yml   Containerizes the orchestration layer ONLY.
requirements.txt, .env.example, .gitignore, README.md
```

## Status

A working version of an earlier scaffold was built and verified in a separate Claude session. That code is **not in this folder**: treat the file map above as the target to build toward. Two bugs from that build, in case they resurface:
1. Classifier regex `\bsummariz\b` can never match "summarize" (fix: `summar\w*`).
2. `percentile()` interpolation bug that let p95 come out below p50 (fix: weight by `k - f`, not `ordered[c] - f`).

**Built (paper track, on synthetic data only):** `study/synthetic.py`, `study/replay/{rules,metrics,experiment}.py`, `study/demo.py`, tests in `tests/`. This is the offline replay machinery from `docs/collection-harness-spec.md`; it runs on a laptop with no GPU. Run `uv sync`, then `uv run pytest` and `uv run python -m study.demo`. Synthetic numbers validate the code, they are not evidence about any real model.

Not built anywhere: trained classifier, validation against real model outputs, the collection harness (`collect.py`, `score.py`), the domain question set, the orchestration layer.

## Open items

- **GitHub repo location unresolved.** `/Users/kiranpatil/Claude/SDP` is not a git repository. Get the actual repo URL (or confirm creating a new one) before any `git init`/`remote add`/`push`.
- GPU access logistics have not been re-planned since confirming the 4070 Super is not local to anyone.
- Paper clock and SDP clock are different: the mentor's halfway draft is due in ~2-3 weeks (needs framing + methodology only); the SDP ends in ~4-6 weeks; the paper deadlines are later. Don't let paper work expand the SDP scope.

## Conventions

- Run tests with `pytest` (BACKEND defaults to mock via `.env`/`.env.example`).
- Don't make `BACKEND=ollama`/GPU the default anywhere. Mock is the dev default on purpose.
