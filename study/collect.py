"""Run one model configuration over a sample of MMLU and append what it returns to a JSONL log.

    uv run python -m study.collect --engine mlx --config-id S_4bit \\
        --repo mlx-community/Llama-3.2-3B-Instruct-4bit --mmlu-dir data/mmlu --n 500 --run-id pilot

Resumable: kill it any time and rerun the same command; finished items are skipped, and a line
cut in half by the kill is dropped. Raising --n later extends the same log, because the sample
is nested (study/mmlu.py). One run directory holds one log per configuration, all over the same items.
"""

from __future__ import annotations

import argparse
import hashlib
import math
import platform
import sys
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

from study.arc import DATASET as ARC_DATASET
from study.arc import REVISION as ARC_REVISION
from study.arc import load_arc
from study.engines import McEngine, MockEngine
from study.mmlu import load_split, sample_items, shots_by_subject
from study.prompts import MMLU_TEMPLATE_ID, template_fingerprint
from study.records import McItem, McRecord, done_keys, repair_truncated_tail, write_json


def collect(
    engine: McEngine,
    items: Sequence[McItem],
    shots: dict[str, list[McItem]],
    *,
    config_id: str,
    run_id: str,
    log_path: Path,
    template_id: str = MMLU_TEMPLATE_ID,
    progress: Callable[[str], None] = print,
    every: int = 25,
    duty: float = 1.0,
    pause_file: Path | None = None,
    clock: Callable[[], float] = time.perf_counter,
    sleep: Callable[[float], None] = time.sleep,
) -> dict:
    """Append one record per not-yet-done item. `items` must already be grouped by subject.

    Two controls keep a long run from taking over a laptop someone is using. `duty` is the share of time
    spent computing (0.5 sleeps as long as each item took, so the GPU rests half the time). While
    `pause_file` exists the run waits between items without losing anything; delete it to continue.
    """
    if not 0 < duty <= 1:
        raise ValueError("duty must be in (0, 1]")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    dropped = repair_truncated_tail(log_path)
    done = done_keys(log_path)
    todo = [it for it in items if (it.dataset, it.item_id) not in done]
    progress(
        f"{config_id}: {len(done)} already done, {len(todo)} to do"
        + (f" (dropped {dropped} bytes of a cut-off last line)" if dropped else "")
    )

    t0 = time.perf_counter()
    query_tokens = 0
    subject = None
    with open(log_path, "a", encoding="utf-8") as fh:
        for k, item in enumerate(todo, 1):
            if pause_file is not None and pause_file.exists():
                progress(f"  paused ({pause_file} exists); delete it to continue")
                while pause_file.exists():
                    sleep(1.0)
            started = clock()
            if item.subject != subject:
                engine.start_subject(item.subject, shots[item.subject])
                subject = item.subject
            letter_lp, n_tok = engine.letter_logprobs(item)
            rec = McRecord(
                run_id=run_id,
                config_id=config_id,
                dataset=item.dataset,
                item_id=item.item_id,
                subject=item.subject,
                group=item.group,
                prompt_template_id=template_id,
                gold=item.gold,
                letter_logprobs=letter_lp,
                valid_mass=sum(math.exp(v) for v in letter_lp.values()),
                n_query_tokens=n_tok,
                ts=datetime.now(UTC).isoformat(timespec="seconds"),
            )
            fh.write(rec.model_dump_json() + "\n")
            fh.flush()
            query_tokens += n_tok
            if duty < 1:
                sleep((clock() - started) * (1 / duty - 1))
            if k % every == 0 or k == len(todo):
                elapsed = time.perf_counter() - t0
                progress(
                    f"  {config_id}: {k}/{len(todo)}  {elapsed:6.0f}s  {k / elapsed:5.2f} items/s  "
                    f"{query_tokens / elapsed:6.0f} query tok/s  eta {(len(todo) - k) * elapsed / k:5.0f}s"
                )
    seconds = time.perf_counter() - t0
    return {
        "items_done_before": len(done),
        "items_new": len(todo),
        "seconds": round(seconds, 1),
        "query_tokens": query_tokens,
        "truncated_bytes_dropped": dropped,
    }


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--engine", choices=("mlx", "mock"), required=True)
    ap.add_argument("--config-id", required=True, help="e.g. S_bf16, S_4bit, L_8bit, L_4bit")
    ap.add_argument("--repo", help="mlx engine: Hugging Face repo id of a model already in the local cache")
    ap.add_argument("--mmlu-dir", type=Path, required=True)
    ap.add_argument("--split", default="test")
    ap.add_argument(
        "--dataset", choices=("mmlu", ARC_DATASET), default="mmlu", help="ARC takes its worked examples from MMLU dev"
    )
    ap.add_argument("--arc-dir", type=Path, default=Path("data/arc"))
    ap.add_argument("--n", type=int, required=True, help="sample size (nested: raising it extends the log)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--shots", type=int, default=5)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--out-dir", type=Path, default=Path("runs"))
    ap.add_argument(
        "--duty", type=float, default=1.0, help="share of time spent computing; 0.5 leaves the GPU idle half the time"
    )
    ap.add_argument(
        "--pause-file", type=Path, default=None, help="while this file exists, wait between items (default: <out-dir>/PAUSE)"
    )
    a = ap.parse_args(argv)

    if a.engine == "mlx" and not a.repo:
        ap.error("--repo is required for --engine mlx")

    pool = load_arc(a.arc_dir, a.split)[0] if a.dataset == ARC_DATASET else load_split(a.mmlu_dir, a.split)
    dev = load_split(a.mmlu_dir, "dev")
    items = sample_items(pool, a.n, a.seed)
    shots = shots_by_subject(dev, a.shots)
    missing = {it.subject for it in items} - set(shots)
    if missing:
        raise SystemExit(f"no dev examples for subjects: {sorted(missing)}")

    if a.engine == "mlx":
        from study.mlx_engine import MlxMcEngine

        engine: McEngine = MlxMcEngine(a.repo, a.config_id)
    else:
        engine = MockEngine(a.config_id)

    run_dir = a.out_dir / a.run_id
    log_path = run_dir / f"{a.config_id}.jsonl"
    stats = collect(
        engine,
        items,
        shots,
        config_id=a.config_id,
        run_id=a.run_id,
        log_path=log_path,
        duty=a.duty,
        pause_file=a.pause_file or a.out_dir / "PAUSE",
    )
    write_json(
        run_dir / f"manifest.{a.config_id}.json",
        {
            "run_id": a.run_id,
            "config_id": a.config_id,
            "finished": datetime.now(UTC).isoformat(timespec="seconds"),
            "args": {k: str(v) for k, v in vars(a).items()},
            "prompt_template_id": MMLU_TEMPLATE_ID,
            "prompt_template_sha256": template_fingerprint(),
            "dataset": {
                "name": a.dataset,
                "split": a.split,
                "n_requested": a.n,
                "n_in_sample": len(items),
                "seed": a.seed,
                **(
                    {"revision": ARC_REVISION}
                    if a.dataset == ARC_DATASET
                    else {"test_parquet_sha256": _sha256_file(next(Path(a.mmlu_dir).glob(f"{a.split}-*.parquet")))}
                ),
            },
            "collection": stats,
            "engine": engine.describe(),
            "host": {"platform": platform.platform(), "machine": platform.machine()},
        },
    )
    engine.close()
    print(f"wrote {log_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
