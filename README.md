# SovereignRoute

Senior design project (Team 93), KLE Technological University, Hubballi. Calibrated escalation between two local open-weight LLMs, and a study of whether its error guarantees survive quantization and a change of domain.

**Current deliverables:** the report in `report_final/`, the end-semester deck `slides/SovereignRoute_EndSem.pptx` and the study results in [docs/study/results_2026-11-29.md](docs/study/results_2026-11-29.md). `report/` now holds only the figures and generated numbers that the tools still use.

[START_HERE.md](START_HERE.md) says where things are. [CLAUDE.md](CLAUDE.md) holds working notes, including earlier planning history.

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

## The workbench (web page)

```bash
SR_MMLU_DIR=data/mmlu/all uv run uvicorn --factory orchestration.main:create_app --port 8000   # mock models: anywhere
```

Open http://localhost:8000/. Four pages:

- **Ask**: type a question and four options; see which model answered and why (confidence against the threshold, both
  models' probabilities, the agent workflow's trace).
- **Demo questions**: 13 held-out questions picked from 36 tried on the live models (`scripts/pick_demo_questions.py`),
  so they are curated examples, not a measure of accuracy; grouped
  by what happens (kept by the 3B model, sent to the 8B model, one the models get wrong). Click to ask; **Warm up** caches
  every demo subject's prompt so each then answers in about a second.
- **Evaluate**: runs 10, 25 or 50 MMLU questions the policy never saw through the live service and scores them against
  the answer key as they arrive (accuracy, share escalated, kept-answer error against the policy's target, latency), while
  checking for outside connections every two seconds. The same seed gives the same questions.
- **Results**: the study's measured results, and the recorded end-to-end run of the service (`scripts/live_eval.py`).
- **Policy and privacy**: the calibrated policy with its provenance, and a live sovereignty check (`GET /sovereignty`:
  every socket the service holds at that moment; loopback is the only allowed peer). The check polls, so it can miss
  short connections and does not see DNS lookups made by the operating system: a clean result is evidence, not proof.

Before a demonstration, start the real service and run `uv run python scripts/preflight.py`: it checks every page-facing
endpoint, the sovereignty check and every demo question, and warms them up. Up to 4,096 tokens of subject prompts stay
cached per model (`SR_PREFIX_CACHE_TOKENS`, about 0.5 GB each).

The page is self-contained and loads nothing from the internet. The first question in a subject is slow (the model
builds that subject's five-shot prompt once, up to a minute for long law examples); later ones take about a second.
For the real models (on AC power, other apps closed; the policy targets 15% error on kept answers,
`policies/s4bit_r2_alpha025.json` is the 25% policy the study's headline uses):

```bash
SR_BACKEND=mlx SR_SMALL_REPO=mlx-community/Llama-3.2-3B-Instruct-4bit \
SR_LARGE_REPO=mlx-community/Meta-Llama-3.1-8B-Instruct-4bit SR_MMLU_DIR=data/mmlu/all \
SR_POLICY_PATH=policies/s4bit_r2_alpha015.json uv run uvicorn --factory orchestration.main:create_app --port 8000
```

To record an end-to-end run of the live service with the egress monitor watching (writes
`runs/main/analysis/live_eval.json`, shown on the Results page):

```bash
uv run python scripts/live_eval.py --n 100
```

## In a container

```bash
docker compose up --build        # http://localhost:8000, published on this machine only
```

The image (`Dockerfile`) holds the service, the agent, the calibrated policy, the workbench page and the sovereignty
check, with the locked dependencies. It runs the **mock** models: MLX needs Apple's Metal GPU, which Docker on a Mac
cannot reach, so the real Llama models run natively as above. A Linux GPU server would add an engine for its runtime
behind the same `ModelBackend` interface.

## Training, evaluation and test results in VS Code

**For a live check in front of an examiner:** `notebooks/live_checks.ipynb` is run again during the demonstration (the
saved copy holds the outputs of a run on 17 November). It runs top to bottom in
about 10 seconds: the date and code version, the over-confidence table, calibration, 500 recalibrations testing the
promise, the cascade over 10 splits, training the difficulty predictor, a test subset, and a question to the running
service. Change `ALPHA`, `SEED` or `REPEATS` in its first cell and press Run All. Rebuilt and verified by
`uv run python scripts/build_live_notebook.py`.

`notebooks/results_walkthrough.ipynb` runs the whole study step by step from the logs: over-confidence, fitting and
evaluating the threshold, the repeated-calibration check, the comparison with rules based on published methods, training the
difficulty predictor (M10) with ROC and learning curves, and the full test suite. Open it in VS Code with the Python and
Jupyter extensions (recommended in `.vscode/extensions.json`) and pick the `.venv` kernel. It is saved with its outputs;
`uv run python scripts/build_notebook.py` rebuilds and re-runs it (about a minute, CPU only). VS Code tasks
(*Terminal > Run Task*) run the tests, the workbench, the predictor and the comparison.

## Layout

| Path | What it holds |
|---|---|
| `paper/ieee/` | The paper in IEEE conference format (`main.tex`, `main.pdf`); most numbers come from `make_paper_data.py`; the compression results are copied from `quant_audit.json` |
| `paper/draft.md` | Earlier working draft: framing and full methodology |
| `paper/related-work-notes.md` | Per-paper evidence behind the novelty claim; entries marked `[re-read]` need a human check against the PDF |
| `docs/collection-harness-spec.md` | How data is collected and analysed |
| `study/collect.py`, `mlx_engine.py`, `engines.py` | Resumable collector, the real MLX engine, and a deterministic mock engine |
| `study/records.py`, `prompts.py`, `mmlu.py`, `signals.py` | Log format, prompt template, MMLU loader and sampler, confidence-signal maths |
| `study/analyze.py` | Tables for precision transfer, subject shift and label budget |
| `study/difficulty.py` | M10: the difficulty predictor, trained and evaluated on held-out questions |
| `notebooks/` | The results walkthrough notebook (training, evaluation, tests), built by `scripts/build_notebook.py` |
| `orchestration/static/` | The workbench web page served at `/` |
| `study/compare.py` | Comparison of Learn-then-Test with an isotonic rule (UCCI-inspired) and a set-size rule (one-pass, Conformal-Cascade-inspired), three rules by two calibration precisions, and the end-to-end cascade cost. Neither published system is reproduced |
| `study/replay/` | Deferral rules, selective-risk metrics and the repeated-draw experiments |
| `study/synthetic.py`, `demo.py` | Synthetic data with a known ground truth, and the demo built on it |
| `orchestration/` | The service: API contract, model backends, deferral policy and its calibration, the cascade, the LangGraph workflow, the FastAPI app |
| `sovereignty/`, `evaluation/` | The network monitor, and the harness that drives the service and reports accuracy, routing and latency |
| `scripts/` | Setup and housekeeping: `setup_tools.py` (LaTeX, UML, Java), `models.py` (pin and restore model weights), `archive.py` (package the project) |
| `report_final/` | The final report (LaTeX and PDFs, CSE and CSE-AI versions) |
| `slides/`, `docs/uml/` | The end-semester deck (`build_endsem.js`), earlier decks, and the UML diagram sources |
| `report/` | Figures, data and generated numbers still used by the tools |
| `policies/` | Calibrated policy files the service loads |
| `docs/study/`, `docs/audit/` | Results, the rules for the compression tests, and review material |
| `docs/review-final/` | Pitch, likely questions and demo script |
| `tests/` | 285 tests, including the check that Learn-then-Test keeps its error guarantee and that the workflow decides like the cascade |
| `runs/` | Collection logs (small JSONL files) and manifests: the evidence behind every table |

Not in the repo yet: the process-industry question set and a packet-capture check of the network monitor.

## Building the final report and deck

```bash
uv run python scripts/setup_tools.py                       # once: LaTeX, UML and Java, verified by checksum
cd report_final && ../tools/bin/tectonic main.tex && ../tools/bin/tectonic main_cseai.tex && cd ..
cd slides && npm ci && cd ..                               # once: pptxgenjs, pinned
uv run --with matplotlib python slides/make_charts.py && node slides/build_endsem.js
cd paper/ieee && ../../tools/bin/tectonic main.tex && cd ../..   # the paper
```

The paper's tables and plots come from `uv run --with matplotlib python paper/ieee/make_paper_data.py`.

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
