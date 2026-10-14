"""Build the review documents: render the UML diagrams, refresh the generated tables, compile the PDFs.

    uv run python scripts/build_report.py              # diagrams, tables, report and slides
    uv run python scripts/build_report.py --diagrams   # only the diagrams
    uv run python scripts/build_report.py --report     # only report/main.pdf
    uv run python scripts/build_report.py --slides     # only slides/main.pdf

Needs the tools from scripts/setup_tools.py. The diagram sources are docs/uml/*.puml; the figures made from them
(report/figures/*.png) are committed, so the PDFs can be rebuilt even without PlantUML.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UML = ROOT / "docs" / "uml"
FIGURES = ROOT / "report" / "figures"
BIN = ROOT / "tools" / "bin"


def stale(png: Path, sources: list[Path]) -> bool:
    return not png.exists() or any(s.stat().st_mtime > png.stat().st_mtime for s in sources)


def render_diagrams(force: bool = False) -> bool:
    """Render every docs/uml/NN_*.puml to a PNG. PlantUML draws an error image and still exits 0 on a syntax
    error, so the output is checked for its error message too."""
    FIGURES.mkdir(parents=True, exist_ok=True)
    style = UML / "_style.puml"
    ok = True
    for src in sorted(UML.glob("[0-9]*.puml")):
        png = FIGURES / f"{src.stem}.png"
        if not force and not stale(png, [src, style]):
            print(f"  up to date  {png.name}")
            continue
        run = subprocess.run(
            [str(BIN / "plantuml"), "-tpng", "-o", str(FIGURES), str(src)], capture_output=True, text=True, timeout=300
        )
        output = (run.stdout + run.stderr).strip()
        if run.returncode != 0 or "Error" in output or not png.exists():
            print(f"  FAILED      {src.name}\n    {output}")
            ok = False
        else:
            print(f"  rendered    {png.name}")
    return ok


def compile_tex(folder: Path, name: str = "main.tex") -> bool:
    """Compile with tectonic inside `folder`, so \\input and figure paths are relative to it."""
    run = subprocess.run([str(BIN / "tectonic"), name], cwd=folder, capture_output=True, text=True, timeout=900)
    text = run.stdout + run.stderr
    errors = [ln for ln in text.splitlines() if ln.startswith("error") or "LaTeX Error" in ln or "Undefined control" in ln]
    warnings = [ln for ln in text.splitlines() if "Overfull" in ln or "undefined" in ln.lower() and "reference" in ln.lower()]
    if run.returncode != 0:
        print(f"  FAILED      {folder.name}/{name}")
        print("\n".join(errors or text.splitlines()[-25:]))
        return False
    print(
        f"  built       {folder.name}/{Path(name).stem}.pdf"
        + (f"  ({len(warnings)} layout/reference warning(s))" if warnings else "")
    )
    return True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--diagrams", action="store_true")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--slides", action="store_true")
    ap.add_argument("--force", action="store_true", help="re-render diagrams even if they look up to date")
    a = ap.parse_args(argv)
    everything = not (a.diagrams or a.report or a.slides)

    ok = True
    if everything or a.diagrams:
        print("diagrams:")
        ok &= render_diagrams(a.force)
    if everything or a.report:
        print("report:")
        ok &= compile_tex(ROOT / "report")
    if everything or a.slides:
        print("slides:")
        ok &= compile_tex(ROOT / "slides")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
