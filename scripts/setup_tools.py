"""Install the report toolchain into ./tools. Nothing outside this folder changes.

    uv run python scripts/setup_tools.py            # install what is missing
    uv run python scripts/setup_tools.py --check    # only report what works

What it installs (Apple Silicon macOS), each pinned to one version:
  * tectonic  - a self-contained LaTeX engine (fetches the TeX packages a document needs, the first time)
  * PlantUML  - draws UML diagrams from text files
  * a small Java runtime (Eclipse Temurin JRE) - PlantUML runs on Java

Every download is checked against the SHA-256 its publisher lists, in a fresh temporary directory,
before anything is unpacked. A mismatch stops the install. To uninstall, delete the tools/ folder.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"


@dataclass(frozen=True)
class Download:
    name: str
    url: str
    sha256: str  # as published by the project that released the file
    size: int  # bytes, for the progress message


TECTONIC = Download(
    "tectonic-0.17.0-aarch64-apple-darwin.tar.gz",
    "https://github.com/tectonic-typesetting/tectonic/releases/download/tectonic%400.17.0/tectonic-0.17.0-aarch64-apple-darwin.tar.gz",
    "a3f1cac7c5678f01661a92212f58480ae3b0634115d880dbc59e2953ded45667",  # GitHub release asset digest
    21_000_000,
)
PLANTUML = Download(
    "plantuml-1.2026.8.jar",
    "https://github.com/plantuml/plantuml/releases/download/v1.2026.8/plantuml-1.2026.8.jar",
    "5e1ecfa8ecd32c90b03bbf3b1eb6f020943f98ab0fcf4032be31a0002ee2c462",  # GitHub release asset digest
    29_800_000,
)
JRE = Download(
    "OpenJDK21U-jre_aarch64_mac_hotspot_21.0.12.1_1.tar.gz",
    "https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.12.1%2B1/OpenJDK21U-jre_aarch64_mac_hotspot_21.0.12.1_1.tar.gz",
    "dec50fc6f9fcd4fe3ae8cabf5a5fa68f6afc48841f7698e468e9aa5d54beed84",  # Adoptium API checksum
    48_144_965,
)

PLANTUML_WRAPPER = """#!/bin/sh
# Runs PlantUML on the bundled Java runtime. Headless: it draws to files and never opens a window.
here="$(cd "$(dirname "$0")" && pwd)"
exec "$here/java" -Djava.awt.headless=true -jar "$here/../plantuml/plantuml.jar" "$@"
"""


class ChecksumError(RuntimeError):
    pass


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fetch(download: Download, directory: Path, timeout: float = 60.0) -> Path:
    """Download into `directory` and verify the checksum. A file that does not match is deleted."""
    dest = directory / download.name
    print(f"  downloading {download.name} ({download.size / 1e6:.0f} MB)")
    with urllib.request.urlopen(download.url, timeout=timeout) as resp, open(dest, "wb") as out:
        shutil.copyfileobj(resp, out)
    actual = sha256_of(dest)
    if actual != download.sha256:
        dest.unlink()
        raise ChecksumError(f"{download.name}: SHA-256 is {actual}, the publisher lists {download.sha256}")
    print("    checksum matches the publisher's")
    return dest


def extract(archive: Path, destination: Path) -> None:
    """Unpack a tar.gz. The 'data' filter refuses absolute paths, parent-directory escapes and device files."""
    destination.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive) as tar:
        tar.extractall(destination, filter="data")


def make_executable(path: Path) -> None:
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def link(target: Path, link_path: Path) -> None:
    link_path.parent.mkdir(parents=True, exist_ok=True)
    if link_path.is_symlink() or link_path.exists():
        link_path.unlink()
    link_path.symlink_to(target)


def find_java(jre_dir: Path) -> Path:
    found = sorted(jre_dir.glob("*/Contents/Home/bin/java"))
    if not found:
        raise FileNotFoundError(f"no java binary found under {jre_dir}")
    return found[0]


def install(tools: Path = TOOLS) -> None:
    bin_dir = tools / "bin"
    if not (tools / "tectonic" / "tectonic").exists():
        with tempfile.TemporaryDirectory() as tmp:
            archive = fetch(TECTONIC, Path(tmp))
            extract(archive, tools / "tectonic")
        make_executable(tools / "tectonic" / "tectonic")
    link(Path("..") / "tectonic" / "tectonic", bin_dir / "tectonic")

    if not list((tools / "jre").glob("*/Contents/Home/bin/java")):
        with tempfile.TemporaryDirectory() as tmp:
            archive = fetch(JRE, Path(tmp))
            extract(archive, tools / "jre")
    java = find_java(tools / "jre")
    link(Path("..") / java.relative_to(tools), bin_dir / "java")

    if not (tools / "plantuml" / "plantuml.jar").exists():
        with tempfile.TemporaryDirectory() as tmp:
            jar = fetch(PLANTUML, Path(tmp))
            (tools / "plantuml").mkdir(parents=True, exist_ok=True)
            shutil.move(str(jar), tools / "plantuml" / "plantuml.jar")
    wrapper = bin_dir / "plantuml"
    wrapper.write_text(PLANTUML_WRAPPER, encoding="utf-8")
    make_executable(wrapper)


PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
TINY_DIAGRAM = b"@startuml\nAlice -> Bob : hello\n@enduml\n"


def check(tools: Path = TOOLS) -> bool:
    """Prove each tool works: LaTeX and Java by their version, PlantUML by drawing a diagram.

    A version string says little (PlantUML even exits non-zero after printing it), so PlantUML is
    judged by its output: it must produce a real PNG.
    """
    ok = True
    for label, cmd in (
        ("tectonic", [str(tools / "bin" / "tectonic"), "--version"]),
        ("java", [str(tools / "bin" / "java"), "-version"]),
    ):
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            text = (out.stdout + out.stderr).strip().splitlines()
            good = out.returncode == 0 and bool(text)
            print(f"  [{'ok' if good else 'FAIL'}] {label}: {text[0] if text else 'no output'}")
            ok &= good
        except (OSError, subprocess.TimeoutExpired) as e:
            print(f"  [FAIL] {label}: {e}")
            ok = False
    try:
        out = subprocess.run(
            [str(tools / "bin" / "plantuml"), "-pipe", "-tpng"], input=TINY_DIAGRAM, capture_output=True, timeout=120
        )
        good = out.stdout.startswith(PNG_SIGNATURE)
        print(f"  [{'ok' if good else 'FAIL'}] plantuml: drew a diagram ({len(out.stdout)} bytes of PNG)")
        ok &= good
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"  [FAIL] plantuml: {e}")
        ok = False
    return ok


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="only report what works; install nothing")
    a = ap.parse_args(argv)
    if not a.check:
        print(f"installing into {TOOLS}")
        install()
    print("checking:")
    return 0 if check() else 1


if __name__ == "__main__":
    sys.exit(main())
