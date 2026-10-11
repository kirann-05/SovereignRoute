"""Package the project for storage (Google Drive, an external drive) and check a package.

    uv run python scripts/archive.py --storage               # where the disk space goes, and what is safe to delete
    uv run python scripts/archive.py --out ~/Desktop         # write SovereignRoute-<timestamp>.zip
    uv run python scripts/archive.py --verify SovereignRoute-20261215-1030.zip

The package holds everything that cannot be rebuilt: source, tests, the collection logs, the report and its
figures, the notes, the small datasets and the git history. It leaves out what can be rebuilt from files that
are inside it: the Python environment (.venv, from uv.lock), the report tools (tools/, from
scripts/setup_tools.py), caches, and the model weights (from models.lock.json). The weights live outside the
project, in the Hugging Face cache; they are large and use symbolic links, which Google Drive does not keep,
so they are re-downloaded instead of uploaded.

Upload the .zip file itself, not the unpacked folder: Drive handles one file far better than thousands of
small ones, and a zip checks itself (--verify) after the round trip.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE_NAME = "SovereignRoute"
MANIFEST = "ARCHIVE_MANIFEST.json"

# Directories that can be rebuilt (or are only caches), matched by name anywhere in the tree.
REBUILDABLE_DIRS = {".venv", "tools", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache", "htmlcov"}
REBUILDABLE_SUFFIXES = {".pyc", ".safetensors", ".gguf"}
REBUILDABLE_FILES = {".DS_Store", ".coverage"}
MAX_FILE_BYTES = 200 * 1024 * 1024  # a single file this big is almost certainly not meant to be archived


def is_excluded(rel: Path, include_git: bool = True) -> bool:
    parts = set(rel.parts[:-1])
    if rel.parts[0] == ".git":
        return not include_git
    return (
        bool(parts & REBUILDABLE_DIRS)
        or rel.name in REBUILDABLE_FILES
        or rel.suffix in REBUILDABLE_SUFFIXES
        or rel.parts[0] in REBUILDABLE_DIRS
    )


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def collect_files(root: Path, include_git: bool = True) -> tuple[list[Path], list[str]]:
    """Files to package (relative paths, sorted) and a note for everything skipped for being too big or a link."""
    keep, notes = [], []
    for path in sorted(root.rglob("*")):
        if path.is_dir():
            continue
        rel = path.relative_to(root)
        if is_excluded(rel, include_git):
            continue
        if path.is_symlink():
            notes.append(f"skipped symbolic link: {rel}")
        elif path.stat().st_size > MAX_FILE_BYTES:
            notes.append(f"skipped, larger than {MAX_FILE_BYTES // 2**20} MB: {rel}")
        else:
            keep.append(rel)
    return keep, notes


def git_state(root: Path) -> dict:
    def run(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=30).stdout.strip()

    try:
        return {"commit": run("rev-parse", "HEAD") or None, "uncommitted_changes": bool(run("status", "--porcelain"))}
    except (OSError, subprocess.TimeoutExpired):
        return {"commit": None, "uncommitted_changes": None}


def build_archive(root: Path, out_dir: Path, include_git: bool = True, stamp: str | None = None) -> Path:
    files, notes = collect_files(root, include_git)
    stamp = stamp or datetime.now().strftime("%Y%m%d-%H%M")
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{PACKAGE_NAME}-{stamp}.zip"
    manifest = {
        "package": PACKAGE_NAME,
        "created": datetime.now().isoformat(timespec="seconds"),
        "git": git_state(root),
        "includes_git_history": include_git,
        "notes": notes,
        "files": {},
    }
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel in files:
            src = root / rel
            manifest["files"][rel.as_posix()] = {"sha256": sha256_of(src), "bytes": src.stat().st_size}
            zf.write(src, f"{PACKAGE_NAME}/{rel.as_posix()}")
        zf.writestr(f"{PACKAGE_NAME}/{MANIFEST}", json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return target


def verify_archive(path: Path) -> list[str]:
    """Problems found in a package; an empty list means it is complete and every file matches its checksum."""
    problems = []
    with zipfile.ZipFile(path) as zf:
        bad = zf.testzip()
        if bad:
            problems.append(f"corrupt member: {bad}")
        try:
            manifest = json.loads(zf.read(f"{PACKAGE_NAME}/{MANIFEST}"))
        except KeyError:
            return problems + [f"{MANIFEST} is missing"]
        names = set(zf.namelist())
        for rel, info in manifest["files"].items():
            member = f"{PACKAGE_NAME}/{rel}"
            if member not in names:
                problems.append(f"missing: {rel}")
            elif hashlib.sha256(zf.read(member)).hexdigest() != info["sha256"]:
                problems.append(f"checksum mismatch: {rel}")
        extra = names - {f"{PACKAGE_NAME}/{r}" for r in manifest["files"]} - {f"{PACKAGE_NAME}/{MANIFEST}"}
        problems += [f"not in the manifest: {n}" for n in sorted(extra)]
    return problems


def tree_bytes(path: Path) -> int:
    """Size on disk of everything under `path`, counting each real file once and not following links."""
    if not path.exists():
        return 0
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file() and not p.is_symlink())


def storage_report(root: Path, hf_cache: Path | None = None) -> dict[str, int]:
    files, _ = collect_files(root)
    portable = sum((root / r).stat().st_size for r in files)
    report = {
        "portable (goes in the package)": portable,
        ".venv (rebuild: uv sync --group mac)": tree_bytes(root / ".venv"),
        "tools (rebuild: scripts/setup_tools.py)": tree_bytes(root / "tools"),
    }
    cache = hf_cache or Path.home() / ".cache" / "huggingface" / "hub"
    report["model weights, outside the project (re-download: see models.lock.json)"] = sum(
        tree_bytes(d / "blobs") for d in cache.glob("models--mlx-community--*")
    )
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path, help="folder to write the package into")
    group.add_argument("--verify", type=Path, help="check a package")
    group.add_argument("--storage", action="store_true", help="show where the disk space goes")
    ap.add_argument("--no-git", action="store_true", help="leave the git history out of the package")
    a = ap.parse_args(argv)

    if a.storage:
        for label, size in storage_report(ROOT).items():
            print(f"  {size / 1e6:9.1f} MB  {label}")
        print("\nTo free space after packaging: delete .venv/ and tools/ (rebuilt in minutes),")
        print("and the model cache if you are done with it.")
        return 0
    if a.verify:
        problems = verify_archive(a.verify)
        for p in problems:
            print("  " + p)
        print("package is complete and every checksum matches" if not problems else f"{len(problems)} problem(s)")
        return 0 if not problems else 1

    target = build_archive(ROOT, a.out.expanduser(), include_git=not a.no_git)
    problems = verify_archive(target)
    print(
        f"wrote {target} ({target.stat().st_size / 1e6:.1f} MB), checked: "
        + ("ok" if not problems else f"{len(problems)} problem(s)")
    )
    print(f"sha256 {sha256_of(target)}")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
