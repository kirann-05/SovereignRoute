"""Check that a model in the local Hugging Face cache is complete and uncorrupted.

    uv run python -m study.verify_model --repo mlx-community/Llama-3.2-3B-Instruct-4bit

Compares every file in the local snapshot with what the hub publishes: size for all files, and
SHA-256 for the large (LFS) ones. A partial or corrupted download shows up here instead of as a
strange number three hours into a run. This is a setup step and reads the hub's public metadata;
collection itself never touches the network.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class FileSpec:
    name: str
    size: int
    sha256: str | None  # set for LFS files only


def fetch_expected(repo: str, revision: str | None = None, timeout: float = 30.0) -> list[FileSpec]:
    where = f"{repo}/revision/{revision}" if revision else repo
    url = f"https://huggingface.co/api/models/{where}?blobs=true"
    with urllib.request.urlopen(url, timeout=timeout) as resp:  # public metadata, no credentials
        info = json.load(resp)
    return [
        FileSpec(s["rfilename"], int(s.get("size") or 0), (s.get("lfs") or {}).get("sha256")) for s in info.get("siblings", [])
    ]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 22), b""):
            h.update(block)
    return h.hexdigest()


def verify(expected: Sequence[FileSpec], snapshot: Path, check_hash: bool = True) -> list[str]:
    """Return a list of problems; an empty list means the snapshot matches the hub."""
    problems = []
    for spec in expected:
        path = snapshot / spec.name
        if not path.exists():
            problems.append(f"missing: {spec.name}")
        elif path.stat().st_size != spec.size:
            problems.append(f"wrong size: {spec.name} is {path.stat().st_size}, hub says {spec.size}")
        elif check_hash and spec.sha256 and sha256_file(path) != spec.sha256:
            problems.append(f"hash mismatch: {spec.name}")
    return problems


def local_snapshot(repo: str, revision: str | None = None) -> Path | None:
    from huggingface_hub import snapshot_download

    try:
        return Path(snapshot_download(repo, revision=revision, local_files_only=True))
    except Exception:  # not downloaded (yet)
        return None


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--revision", help="check this exact revision instead of the latest")
    ap.add_argument("--no-hash", action="store_true", help="sizes only (fast; use while a download is still running)")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)

    snapshot = local_snapshot(a.repo, a.revision)
    if snapshot is None:
        if not a.quiet:
            print(f"{a.repo}: not in the local cache")
        return 1
    problems = verify(fetch_expected(a.repo, a.revision), snapshot, check_hash=not a.no_hash)
    if problems:
        if not a.quiet:
            print(f"{a.repo}: {len(problems)} problem(s)")
            for p in problems:
                print("  " + p)
        return 1
    if not a.quiet:
        print(f"{a.repo}: ok ({'sizes' if a.no_hash else 'sizes and SHA-256'}) revision {snapshot.name[:10]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
