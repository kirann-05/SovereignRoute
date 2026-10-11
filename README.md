# SovereignRoute

SIH26117 (Option A) and senior design project, KLE Technological University, Hubballi. Calibrated escalation between two local open-weight LLMs, and a study of whether its error guarantees survive quantization and a change of domain.

Read [CLAUDE.md](CLAUDE.md) first. It has the scope, the hardware limits and the decisions still waiting on the team.

## Setup

Needs [uv](https://docs.astral.sh/uv/). It installs Python 3.12 for you.

```bash
uv sync
uv run pytest
uv run python -m study.demo
```

The demo prints tables from synthetic data. It checks that the code works and says nothing about real models.

## Layout

| Path | What it holds |
|---|---|
| `paper/draft.md` | Paper draft: framing and methodology, results still to come |
| `paper/related-work-notes.md` | Per-paper evidence behind the novelty claim; entries marked `[re-read]` need a human check against the PDF |
| `docs/collection-harness-spec.md` | How we use the GPU box: inference only, three visits, everything else replayed offline |
| `study/synthetic.py` | Synthetic confidence and correctness data with a known ground truth |
| `study/replay/` | Deferral rules, selective-risk metrics and the repeated-draw experiments |
| `tests/` | 29 tests, including the check that Learn-then-Test keeps its error guarantee |

Not in the repo yet: the orchestration API, the model backends, the collection scripts (`collect.py`, `score.py`) and the process-industry question set.

## Working together

Suggested, change anything that does not suit the team.

- Pull before you start and before you push.
- Run `uv run pytest` before you push.
- One branch per task, and stay in your own files where you can, so merges stay small.
