"""Pin, restore and check the model weights the project uses.

    uv run python scripts/models.py lock      # record the exact revision of every model in the local cache
    uv run python scripts/models.py fetch     # download any model that is missing, at its pinned revision, and verify it
    uv run python scripts/models.py verify    # check every model against the hub (size and SHA-256)

The weights live in the Hugging Face cache, outside the project, and are big. This file is what lets them be
deleted to free space and brought back identical: models.lock.json holds the repository and the exact
revision (an immutable commit hash) of each model, and `fetch` verifies every file against the hub afterwards.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCK = ROOT / "models.lock.json"

CONFIGS = {
    "S_bf16": "mlx-community/Llama-3.2-3B-Instruct-bf16",
    "S_4bit": "mlx-community/Llama-3.2-3B-Instruct-4bit",
    "L_8bit": "mlx-community/Meta-Llama-3.1-8B-Instruct-8bit",
    "L_4bit": "mlx-community/Meta-Llama-3.1-8B-Instruct-4bit",
    # Second model family, for the precision-reuse replication (Qwen 3.5, same MLX affine group-64 scheme).
    "Q_bf16": "mlx-community/Qwen3.5-2B-bf16",
    "Q_4bit": "mlx-community/Qwen3.5-2B-4bit",
}

SnapshotOf = Callable[[str, str | None], Path | None]


def build_lock(snapshot_of: SnapshotOf) -> dict[str, dict[str, str]]:
    """The revision of each model found in the local cache. A model that is not cached is left out, loudly."""
    lock, missing = {}, []
    for config, repo in CONFIGS.items():
        snapshot = snapshot_of(repo, None)
        if snapshot is None:
            missing.append(config)
        else:
            lock[config] = {"repo": repo, "revision": snapshot.name}
    if missing:
        print(f"  not in the local cache, so not locked: {', '.join(missing)}")
    return lock


def not_cached(lock: dict[str, dict[str, str]], snapshot_of: SnapshotOf) -> list[str]:
    """Configs in the lock whose pinned revision is not in the local cache."""
    return [c for c, e in lock.items() if snapshot_of(e["repo"], e["revision"]) is None]


def read_lock(path: Path = LOCK) -> dict[str, dict[str, str]]:
    lock = json.loads(path.read_text(encoding="utf-8"))
    for config, entry in lock.items():
        if set(entry) != {"repo", "revision"} or len(entry["revision"]) != 40:
            raise ValueError(f"{path.name}: entry {config!r} needs a repo and a full 40-character revision")
    return lock


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("lock", "fetch", "verify"))
    a = ap.parse_args(argv)

    sys.path.insert(0, str(ROOT))  # lets `study` be imported when this file is run directly as a script
    from study.verify_model import fetch_expected, local_snapshot, verify

    if a.command == "lock":
        lock = build_lock(local_snapshot)
        LOCK.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"wrote {LOCK.name} with {len(lock)} model(s)")
        return 0

    lock = read_lock()
    if a.command == "fetch":
        os.environ.setdefault("HF_HUB_DISABLE_XET", "1")  # the Xet transfer path stalls on some networks
        from huggingface_hub import snapshot_download

        for config in not_cached(lock, local_snapshot):
            entry = lock[config]
            print(f"downloading {config}: {entry['repo']} @ {entry['revision'][:10]}")
            snapshot_download(entry["repo"], revision=entry["revision"])

    bad = 0
    for config, entry in lock.items():
        snapshot = local_snapshot(entry["repo"], entry["revision"])
        problems = (
            ["not in the local cache"] if snapshot is None else verify(fetch_expected(entry["repo"], entry["revision"]), snapshot)
        )
        print(
            f"  [{'ok' if not problems else 'FAIL'}] {config} @ {entry['revision'][:10]}"
            + "".join(f"\n      {p}" for p in problems)
        )
        bad += bool(problems)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
