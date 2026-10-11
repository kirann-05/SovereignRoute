# SovereignRoute

SIH26117 (Option A) and senior design project, KLE Technological University, Hubballi. Calibrated escalation between two local open-weight LLMs, and a study of whether its error guarantees survive quantization and a change of domain.

Read [CLAUDE.md](CLAUDE.md) first. It has the scope, the schedule, the hardware facts and the decisions still waiting on the team.

## Setup

Needs [uv](https://docs.astral.sh/uv/). It installs Python 3.12 for you.

```bash
uv sync                  # any machine: enough for the tests and the analysis
uv sync --group mac      # Apple Silicon only: adds MLX, needed to run the real models
uv run pytest
uv run python -m study.demo
```

The tests and the demo need no model and no network. The demo prints tables from synthetic data: it checks that the code works and says nothing about real models.

## Running a real model (Apple Silicon, 16 GB)

The four builds come from `mlx-community` on Hugging Face and are not gated. Download them once (about 21 GB). The default Xet transfer path stalls on some networks, so switch it off:

```bash
HF_HUB_DISABLE_XET=1 uv run hf download mlx-community/Llama-3.2-3B-Instruct-4bit
```

Then check a model works on your machine and see how fast it is:

```bash
uv run python -m study.check_engine --repo mlx-community/Llama-3.2-3B-Instruct-4bit
uv run python -m study.bench --repo mlx-community/Llama-3.2-3B-Instruct-4bit
```

Collection and analysis are described in [docs/collection-harness-spec.md](docs/collection-harness-spec.md).

## Layout

| Path | What it holds |
|---|---|
| `paper/draft.md` | Paper draft: framing and methodology, results still to come |
| `paper/related-work-notes.md` | Per-paper evidence behind the novelty claim; entries marked `[re-read]` need a human check against the PDF |
| `docs/collection-harness-spec.md` | How data is collected and analysed |
| `study/collect.py`, `mlx_engine.py`, `engines.py` | Resumable collector, the real MLX engine, and a deterministic mock engine |
| `study/records.py`, `prompts.py`, `mmlu.py`, `signals.py` | Log format, prompt template, MMLU loader and sampler, confidence-signal maths |
| `study/analyze.py` | Tables for precision transfer, subject shift and label budget |
| `study/replay/` | Deferral rules, selective-risk metrics and the repeated-draw experiments |
| `study/synthetic.py`, `demo.py` | Synthetic data with a known ground truth, and the demo built on it |
| `tests/` | 84 tests, including the check that Learn-then-Test keeps its error guarantee |
| `runs/` | Collection logs (small JSONL files) and manifests: the evidence behind every table |

Not in the repo yet: the orchestration API, the model backends for the live system, and the process-industry question set.

## Working together

Suggested, change anything that does not suit the team.

- Pull before you start and before you push.
- Run `uv run pytest` before you push.
- One branch per task, and stay in your own files where you can, so merges stay small.
