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
| `orchestration/` | The service: API contract, model backends, deferral policy and its calibration, the cascade, the LangGraph workflow, the FastAPI app |
| `sovereignty/`, `evaluation/` | The network monitor, and the harness that drives the service and reports accuracy, routing and latency |
| `scripts/` | Setup and housekeeping: `setup_tools.py` (LaTeX, UML, Java), `models.py` (pin and restore model weights), `archive.py` (package the project) |
| `tests/` | 200+ tests, including the check that Learn-then-Test keeps its error guarantee and that the workflow decides like the cascade |
| `runs/` | Collection logs (small JSONL files) and manifests: the evidence behind every table |

Not in the repo yet: Docker packaging, the process-industry question set, the report and its diagrams (in progress).

## Moving or archiving the project

Everything the project needs is inside this folder, except two things that are big and can be rebuilt from files that *are* inside it: the Python environment and the model weights.

| Part | Size | Kept in the package? | How it comes back |
|---|---|---|---|
| Source, tests, collection logs, report, notes, small datasets, git history | about 7 MB | yes | it is the package |
| `.venv/` (Python environment) | 0.6 GB | no | `uv sync --group mac`, from `uv.lock` |
| `tools/` (LaTeX, UML, Java) | 0.2 GB | no | `uv run python scripts/setup_tools.py`, versions and checksums pinned |
| Model weights (Hugging Face cache, outside the folder) | about 21 GB | no | `hf download`, with the revisions pinned in `models.lock.json` |

```bash
uv run python scripts/archive.py --storage                  # where the disk space goes
uv run python scripts/archive.py --out ~/Desktop            # write SovereignRoute-<timestamp>.zip and check it
uv run python scripts/archive.py --verify SovereignRoute-20261215-1030.zip
```

Upload the `.zip` file to Google Drive (or copy it to the external drive), not the unpacked folder: Drive copes far better with one file than with thousands of small ones. The package contains `ARCHIVE_MANIFEST.json` with a SHA-256 for every file, so `--verify` proves a copy that has been through Drive is intact.

To restore on a new machine:

```bash
unzip SovereignRoute-<timestamp>.zip && cd SovereignRoute
uv sync --group mac                                # Python environment (Apple Silicon; plain `uv sync` elsewhere)
uv run pytest                                      # no model, GPU or network needed
uv run python scripts/setup_tools.py               # only to rebuild the report and diagrams
```

The models are only needed to rerun collection or the live service. The collection logs in `runs/` already hold everything the analysis and the report use.

## Working together

Suggested, change anything that does not suit the team.

- Pull before you start and before you push.
- Run `uv run pytest` before you push.
- One branch per task, and stay in your own files where you can, so merges stay small.
