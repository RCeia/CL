"""Build report/final_report.pdf locally with Tectonic (https://tectonic-typesetting.github.io), as an alternative to Overleaf.

    python report/build_pdf.py

Tectonic runs XeTeX, where times.sty finds no Times; the build copy therefore sets the text in TeX Gyre Termes, a
Times clone, and nothing else changes (the .tex itself keeps times.sty for pdfLaTeX on Overleaf). The first run
downloads the LaTeX packages it needs into Tectonic's cache. Prints the page count, the page where the conclusions
start, and any line that overflows its column.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCES = ["final_report.tex", "references.bib", "ijcai27.sty", "named.bst", "human_values.tex"]
TERMES = (r"\usepackage{fontspec}"
          r"\setmainfont{texgyretermes}[Extension=.otf,UprightFont=*-regular,BoldFont=*-bold,ItalicFont=*-italic,BoldItalicFont=*-bolditalic]"
          r"\setsansfont{texgyreheros}[Extension=.otf,UprightFont=*-regular,BoldFont=*-bold,ItalicFont=*-italic,BoldItalicFont=*-bolditalic]")


def tectonic() -> str:
    found = shutil.which("tectonic") or Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "tectonic" / "tectonic.exe"
    if not Path(found).is_file():
        sys.exit("tectonic not found: install it (https://tectonic-typesetting.github.io) or compile on Overleaf")
    return str(found)


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        build = Path(folder)
        for name in SOURCES:
            if (HERE / name).is_file():
                shutil.copy(HERE / name, build / name)
        shutil.copytree(HERE / "figures", build / "figures")
        tex = (build / "final_report.tex").read_text(encoding="utf-8")
        (build / "final_report.tex").write_text(tex.replace(r"\usepackage{times}", TERMES, 1), encoding="utf-8")
        result = subprocess.run([tectonic(), "--keep-logs", "--keep-intermediates", "--untrusted", "final_report.tex"],
                                cwd=build, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if result.returncode:
            sys.exit(result.stderr[-3000:])
        shutil.copy(build / "final_report.pdf", HERE / "final_report.pdf")
        aux = (build / "final_report.aux").read_text(encoding="utf-8", errors="replace")
        pages = re.search(r"abspage@last\{(\d+)\}", aux)
        conclusions = re.search(r"\\newlabel\{sec:limits\}\{\{[^}]*\}\{(\d+)\}", aux)
        overfull = [line for line in result.stderr.splitlines() if "Overfull" in line]
    print(f"wrote {HERE / 'final_report.pdf'}: {pages.group(1) if pages else '?'} pages, conclusions start on page "
          f"{conclusions.group(1) if conclusions else '?'} (limit: 7 pages of content plus 1 of references)")
    for line in overfull:
        print(line)


if __name__ == "__main__":
    main()
