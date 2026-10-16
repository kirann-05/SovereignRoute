"""The HTTP interface (Facade): four endpoints over the cascade, the agent and the policy.

    uv run uvicorn --factory orchestration.main:create_app          # mock models, anywhere
    SR_BACKEND=mlx SR_SMALL_REPO=... SR_LARGE_REPO=... SR_MMLU_DIR=data/mmlu/all SR_POLICY_PATH=policies/p.json \\
        uv run uvicorn --factory orchestration.main:create_app      # real models, Apple Silicon

The workbench page is at / (served from orchestration/static/, loads nothing from the internet). FastAPI serves the
interactive documentation at /docs and the machine-readable contract at /openapi.json.
"""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse

from orchestration.backend import ModelBackend, UnknownSubjectError, create_backends
from orchestration.config import Settings
from orchestration.graph_agent import GraphAgent
from orchestration.policy import DeferralPolicy, PolicyRepository, default_policy
from orchestration.router import Cascade
from orchestration.schemas import AgentResponse, AnswerResponse, ErrorResponse, HealthResponse, PolicyInfo, QuestionRequest
from study.mmlu import GROUP_OF_SUBJECT
from study.records import McQuestion

VERSION = "0.3.0"
STATIC = Path(__file__).resolve().parent / "static"
RESULTS_DIR = Path(__file__).resolve().parents[1] / "runs" / "main" / "analysis"
RESULT_FILES = {"comparison": "comparison.json", "describe": "describe.json", "difficulty": "difficulty_S_4bit.json"}


def create_app(
    settings: Settings | None = None,
    *,
    small: ModelBackend | None = None,
    large: ModelBackend | None = None,
    policy: DeferralPolicy | None = None,
    results_dir: Path | None = None,
) -> FastAPI:
    """Build the app. Backends and policy may be injected (tests do); otherwise they come from the settings."""
    settings = settings or Settings.from_env()
    if (small is None) != (large is None):
        raise ValueError("inject both backends or neither")
    if small is None or large is None:
        small, large = create_backends(settings)
    if policy is None:
        policy = PolicyRepository(settings.policy_path).load() if settings.policy_path else default_policy()

    cascade, agent = Cascade(small, large, policy), GraphAgent(small, large, policy)
    results_dir = RESULTS_DIR if results_dir is None else Path(results_dir)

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
        "Nothing leaves the machine.",
    )

    @app.exception_handler(UnknownSubjectError)
    async def _unknown_subject(_: Request, exc: UnknownSubjectError) -> JSONResponse:
        return JSONResponse(status_code=400, content=ErrorResponse(detail=str(exc)).model_dump())

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def workbench() -> HTMLResponse:
        return HTMLResponse((STATIC / "index.html").read_text(encoding="utf-8"))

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
        return out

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


def _to_question(req: QuestionRequest) -> McQuestion:
    return McQuestion(subject=req.subject, question=req.question, choices=tuple(req.choices))  # type: ignore[arg-type]
