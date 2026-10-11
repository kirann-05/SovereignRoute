import json
import shutil
import zipfile
from pathlib import Path

import pytest

from scripts.archive import (
    MANIFEST,
    PACKAGE_NAME,
    build_archive,
    collect_files,
    is_excluded,
    storage_report,
    tree_bytes,
    verify_archive,
)


@pytest.fixture
def project(tmp_path) -> Path:
    """A miniature project: things to keep, things that can be rebuilt, and things that must never be packaged."""
    root = tmp_path / "proj"
    keep = {
        "README.md": "hello",
        "pyproject.toml": "[project]",
        "uv.lock": "lock",
        "study/a.py": "x = 1",
        "runs/main/S_4bit.jsonl": '{"a": 1}\n',
        "report/main.tex": "\\documentclass{article}",
        "data/mmlu/all/dev.parquet": "PAR1",
        ".git/HEAD": "ref: refs/heads/main",
        ".git/objects/ab/cdef": "obj",
    }
    drop = {
        ".venv/lib/python3.12/site.py": "x",
        "tools/bin/java": "x",
        "study/__pycache__/a.cpython-312.pyc": "x",
        ".pytest_cache/v/cache": "x",
        ".DS_Store": "x",
        ".coverage": "x",
        "weights/model.safetensors": "x",
        "node_modules/p/i.js": "x",
    }
    for rel, text in {**keep, **drop}.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return root


def names(zip_path: Path) -> set[str]:
    with zipfile.ZipFile(zip_path) as zf:
        return {n.removeprefix(f"{PACKAGE_NAME}/") for n in zf.namelist()}


def test_the_package_keeps_what_cannot_be_rebuilt_and_drops_what_can(project, tmp_path):
    got = names(build_archive(project, tmp_path / "out", stamp="t"))
    assert {
        "README.md",
        "uv.lock",
        "study/a.py",
        "runs/main/S_4bit.jsonl",
        "report/main.tex",
        "data/mmlu/all/dev.parquet",
        MANIFEST,
    } <= got
    assert ".git/HEAD" in got
    assert not any(n.startswith((".venv", "tools", "node_modules", ".pytest_cache")) or "__pycache__" in n for n in got)
    assert not any(n.endswith((".DS_Store", ".coverage", ".safetensors")) for n in got)


def test_the_git_history_can_be_left_out(project, tmp_path):
    got = names(build_archive(project, tmp_path / "out", include_git=False, stamp="t"))
    assert not any(n.startswith(".git") for n in got) and "README.md" in got


def test_a_fresh_package_verifies(project, tmp_path):
    assert verify_archive(build_archive(project, tmp_path / "out", stamp="t")) == []


def test_the_manifest_lists_every_file_with_its_checksum_and_the_git_state(project, tmp_path):
    with zipfile.ZipFile(build_archive(project, tmp_path / "out", stamp="t")) as zf:
        manifest = json.loads(zf.read(f"{PACKAGE_NAME}/{MANIFEST}"))
    assert manifest["files"]["README.md"]["bytes"] == 5 and len(manifest["files"]["README.md"]["sha256"]) == 64
    assert "commit" in manifest["git"] and manifest["includes_git_history"] is True


def tamper(src: Path, dst: Path, member: str, new_bytes: bytes | None):
    """Copy a package, replacing (or, with None, removing) one member."""
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w") as zout:
        for item in zin.infolist():
            if item.filename == f"{PACKAGE_NAME}/{member}":
                if new_bytes is not None:
                    zout.writestr(item, new_bytes)
            else:
                zout.writestr(item, zin.read(item.filename))


def test_verification_catches_a_changed_file(project, tmp_path):
    good = build_archive(project, tmp_path / "out", stamp="t")
    bad = tmp_path / "bad.zip"
    tamper(good, bad, "study/a.py", b"x = 2")
    assert verify_archive(bad) == ["checksum mismatch: study/a.py"]


def test_verification_catches_a_missing_file(project, tmp_path):
    good = build_archive(project, tmp_path / "out", stamp="t")
    bad = tmp_path / "bad.zip"
    tamper(good, bad, "README.md", None)
    assert verify_archive(bad) == ["missing: README.md"]


def test_verification_catches_a_package_without_a_manifest(project, tmp_path):
    good = build_archive(project, tmp_path / "out", stamp="t")
    bad = tmp_path / "bad.zip"
    tamper(good, bad, MANIFEST, None)
    assert verify_archive(bad) == [f"{MANIFEST} is missing"]


def test_a_symbolic_link_is_skipped_with_a_note_and_is_never_followed(project):
    (project / "link.txt").symlink_to(project / "README.md")
    files, notes = collect_files(project)
    assert Path("link.txt") not in files and any("symbolic link: link.txt" in n for n in notes)


def test_exclusion_rules():
    assert (
        is_excluded(Path(".venv/bin/python"))
        and is_excluded(Path("study/__pycache__/x.pyc"))
        and is_excluded(Path("tools/bin/java"))
    )
    assert not is_excluded(Path("study/replay/rules.py")) and not is_excluded(Path("runs/main/S_4bit.jsonl"))
    assert is_excluded(Path(".git/HEAD"), include_git=False) and not is_excluded(Path(".git/HEAD"))


def test_storage_report_separates_portable_from_rebuildable(project, tmp_path):
    cache = tmp_path / "hf"
    blobs = cache / "models--mlx-community--Llama-3.2-3B-Instruct-4bit" / "blobs"
    blobs.mkdir(parents=True)
    (blobs / "abc").write_bytes(b"x" * 1000)
    report = storage_report(project, hf_cache=cache)
    values = dict(zip(("portable", "venv", "tools", "models"), report.values(), strict=True))
    assert values["portable"] > 0 and values["venv"] == 1 and values["tools"] == 1 and values["models"] == 1000
    assert tree_bytes(tmp_path / "nowhere") == 0
    shutil.rmtree(cache)
