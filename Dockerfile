# The SovereignRoute service in a container (module M9).
#
#   docker compose up --build        then open http://localhost:8000
#
# What runs in here: the FastAPI service, the cascade, the LangGraph agent, the calibrated policy, the workbench
# page and the sovereignty check. The models are the mock engine: MLX needs Apple's Metal GPU, which Docker on a
# Mac cannot reach, so on Apple Silicon the real Llama models run natively (see the README). A Linux GPU server
# would add an engine for its own runtime behind the same ModelBackend interface.
FROM python:3.12.12-slim-bookworm

# lsof and ps power the /sovereignty check; uv installs the locked dependencies.
RUN apt-get update && apt-get install -y --no-install-recommends lsof procps && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.12.22 /uv /bin/uv

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/app/.venv
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

COPY orchestration orchestration
COPY sovereignty sovereignty
COPY study study
COPY evaluation evaluation
COPY policies policies
COPY runs/main runs/main

RUN useradd --system --uid 10001 app && chown -R app /app
USER app
ENV SR_BACKEND=mock SR_POLICY_PATH=policies/s4bit_r2_alpha025.json PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"
CMD ["uvicorn", "--factory", "orchestration.main:create_app", "--host", "0.0.0.0", "--port", "8000"]
