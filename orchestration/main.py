"""The HTTP interface (Facade): the cascade, the agent, the policy, live evaluation and the sovereignty check.

    uv run uvicorn --factory orchestration.main:create_app          # mock models, anywhere
    SR_BACKEND=mlx SR_SMALL_REPO=... SR_LARGE_REPO=... SR_MMLU_DIR=data/mmlu/all SR_POLICY_PATH=policies/p.json \\
        uv run uvicorn --factory orchestration.main:create_app      # real models, Apple Silicon

The workbench page is at / (served from orchestration/static/, loads nothing from the internet). FastAPI serves the
interactive documentation at /docs and the machine-readable contract at /openapi.json.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
from collections.abc import Callable, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from functools import cache
from pathlib import Path

from fastapi import FastAPI, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse

from evaluation.live_summary import summarize
from orchestration.backend import ModelBackend, UnknownSubjectError, create_backends
from orchestration.certificate import apply_certificate
from orchestration.config import Settings
from orchestration.graph_agent import GraphAgent
from orchestration.policy import DeferralPolicy, PolicyRepository, default_policy
from orchestration.router import Cascade
from orchestration.schemas import AgentResponse, AnswerResponse, ErrorResponse, HealthResponse, PolicyInfo, QuestionRequest
from sovereignty.egress_monitor import Connection, EgressMonitor, exposed_listeners, inbound_clients, violations
from study.mmlu import GROUP_OF_SUBJECT, load_split, sample_items
from study.records import McItem, McQuestion, done_keys

VERSION = "0.4.0"
log = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[1]
STATIC = Path(__file__).resolve().parent / "static"
RESULTS_DIR = ROOT / "runs" / "main" / "analysis"
RESULT_FILES = {
    "comparison": "comparison.json",
    "describe": "describe.json",
    "difficulty": "difficulty_S_4bit.json",
    "live": "live_eval.json",  # policy alpha 0.25
    "live_alpha015": "live_eval_alpha015.json",
    "stress": "stress.json",
}
# Larger live runs under the deployed policy; each has a per-question log the page summarizes with 95% intervals.
PRODUCTION_RUNS = {"MMLU, held out": "live_mmlu500_alpha015", "ARC-Challenge (new dataset)": "live_arc_alpha015"}
COLLECTION_DIR = ROOT / "runs" / "main"  # questions logged here were used for calibration, so live evaluation skips them
MAX_EVAL_QUESTIONS = 200


def create_app(
    settings: Settings | None = None,
    *,
    small: ModelBackend | None = None,
    large: ModelBackend | None = None,
    policy: DeferralPolicy | None = None,
    results_dir: Path | None = None,
    eval_pool: Callable[[], Sequence[McItem]] | None = None,
    sockets: Callable[[], list[Connection]] | None = None,
) -> FastAPI:
    """Build the app. Backends, policy, the evaluation pool and the socket probe may be injected (tests do);
    otherwise they come from the settings and the operating system."""
    settings = settings or Settings.from_env()
    if (small is None) != (large is None):
        raise ValueError("inject both backends or neither")
    if small is None or large is None:
        small, large = create_backends(settings)
    if policy is None:
        policy = PolicyRepository(settings.policy_path).load() if settings.policy_path else default_policy()

    policy = apply_certificate(policy, small.describe())  # a threshold only applies to the build it was calibrated on
    if policy.certificate == "mismatch":
        log.warning(
            "calibrated threshold withdrawn, every question goes to the large model: %s",
            "; ".join(policy.certificate_differences),
        )
    cascade, agent = Cascade(small, large, policy), GraphAgent(small, large, policy)
    results_dir = RESULTS_DIR if results_dir is None else Path(results_dir)
    pool = eval_pool or cache(lambda: held_out_pool(settings.mmlu_dir, COLLECTION_DIR))
    probe = sockets or EgressMonitor([os.getpid()], include_children=True).poll

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        small.close()
        large.close()

    app = FastAPI(
        title="SovereignRoute",
        version=VERSION,
        lifespan=lifespan,
        description="Answers multiple-choice questions with a small local model and escalates to a larger one "
        "only when a calibrated policy says the small model's answer cannot be trusted. "
        "The models run on this machine from local files; a polling monitor lists any outside connection it sees.",
    )

    @app.exception_handler(UnknownSubjectError)
    async def _unknown_subject(_: Request, exc: UnknownSubjectError) -> JSONResponse:
        return JSONResponse(status_code=400, content=ErrorResponse(detail=str(exc)).model_dump())

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def workbench() -> HTMLResponse:
        return HTMLResponse((STATIC / "index.html").read_text(encoding="utf-8"))

    @app.get("/demo/questions", summary="Questions prepared for a demonstration, each tested on the live models")
    def demo_questions() -> dict:
        path = STATIC / "demo_questions.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"questions": []}

    @app.get("/subjects", summary="The MMLU subjects a question can name, with their subject group")
    def subjects() -> dict:
        return {"subjects": [{"name": s, "group": g} for s, g in sorted(GROUP_OF_SUBJECT.items())]}

    @app.get("/results", summary="The study's measured results (read-only), for the workbench dashboard")
    def results() -> dict:
        out: dict = {"available": False}
        for key, name in RESULT_FILES.items():
            path = results_dir / name
            if path.exists():
                out[key] = json.loads(path.read_text(encoding="utf-8"))
                out["available"] = True
        production = []
        for label, stem in PRODUCTION_RUNS.items():
            report, questions = results_dir / f"{stem}.json", results_dir / f"{stem}.questions.jsonl"
            if report.exists() and questions.exists():
                r = json.loads(report.read_text(encoding="utf-8"))
                production.append({"label": label, "run": r.get("run", {}), "egress": r.get("egress"),
                                   "latency_ms_p50": r["latency_ms_p50"], "latency_ms_p95": r["latency_ms_p95"],
                                   "resources": r.get("resources", []), "summary": summarize(questions)})  # fmt: skip
        if production:
            out["production"] = production
        return out

    @app.get("/evaluation/questions", summary="Held-out MMLU questions with their gold answers, for a live evaluation run")
    def evaluation_questions(n: int = Query(20, ge=1, le=MAX_EVAL_QUESTIONS), seed: int = 1) -> dict:
        try:
            items = pool()
        except (FileNotFoundError, NotADirectoryError) as e:
            return {"available": False, "reason": str(e), "questions": []}
        picked = sample_items(items, min(n, len(items)), seed)
        return {
            "available": True,
            "pool": len(items),
            "seed": seed,
            "questions": [
                {"id": it.item_id, "subject": it.subject, "question": it.question, "choices": list(it.choices), "gold": it.gold}
                for it in picked
            ],
        }

    @app.get("/sovereignty", summary="Live check: does this service hold a connection to anything outside this machine?")
    def sovereignty() -> dict:
        try:
            conns = probe()
        except (OSError, subprocess.SubprocessError) as e:  # lsof missing or stuck: say so, never claim clean
            return {"available": False, "clean": None, "reason": str(e), "pid": os.getpid()}
        external, exposed = violations(conns), exposed_listeners(conns)
        return {
            "available": True,
            "clean": not external,
            "checked_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "pid": os.getpid(),
            "sockets": len(conns),
            "external": [c.describe() for c in external],
            "exposed_listeners": [c.describe() for c in exposed],
            "inbound_clients": [c.describe() for c in inbound_clients(conns)],
            "method": "lsof snapshot of the service and its children; flags other-machine connections open when checked",
        }

    @app.get("/health", response_model=HealthResponse, summary="Is the service up, and what is it running?")
    def health() -> HealthResponse:
        return HealthResponse(
            status="ok",
            backend=settings.backend,
            small_model=small.name,
            large_model=large.name,
            policy_calibrated=policy.calibrated,
        )

    @app.get("/policy", response_model=PolicyInfo, summary="The deferral policy in force, with its provenance")
    def get_policy() -> PolicyInfo:
        return policy.info()

    @app.post(
        "/answer",
        response_model=AnswerResponse,
        responses={400: {"model": ErrorResponse}},
        summary="Answer a multiple-choice question with the cascade",
    )
    def answer(req: QuestionRequest) -> AnswerResponse:
        return cascade.answer(_to_question(req))

    @app.post(
        "/agent/run",
        response_model=AgentResponse,
        responses={400: {"model": ErrorResponse}},
        summary="Answer the same question through the LangGraph workflow, with a trace of the steps",
    )
    def agent_run(req: QuestionRequest) -> AgentResponse:
        return agent.run(_to_question(req))

    return app


def held_out_pool(mmlu_dir: Path | None, collection_dir: Path) -> list[McItem]:
    """MMLU test questions minus every question in a collection log: the policy never saw these."""
    if mmlu_dir is None:
        raise FileNotFoundError("no MMLU directory configured (set SR_MMLU_DIR)")
    used = set().union(*(done_keys(p) for p in sorted(collection_dir.glob("*.jsonl"))))
    return [it for it in load_split(mmlu_dir, "test") if (it.dataset, it.item_id) not in used]


def _to_question(req: QuestionRequest) -> McQuestion:
    return McQuestion(subject=req.subject, question=req.question, choices=tuple(req.choices))  # type: ignore[arg-type]
