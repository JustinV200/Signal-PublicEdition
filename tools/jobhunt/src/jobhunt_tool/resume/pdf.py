"""The PDF side: convert with LibreOffice, then check it with poppler's tools."""

import re
import subprocess
import tempfile
import unicodedata
from pathlib import Path

from jobhunt_tool.errors import Refused
from jobhunt_tool.resume import document

TOOL_TIMEOUT_S = 120


def run_program(argv: list[str]) -> subprocess.CompletedProcess:
    """Run a program with its output as UTF-8 text.

    Raises:
        Refused: It isn't installed or took too long.
    """
    try:
        return subprocess.run(
            argv, capture_output=True, encoding="utf-8", errors="replace", timeout=TOOL_TIMEOUT_S
        )
    except FileNotFoundError:
        raise Refused(f"{argv[0]} isn't installed") from None
    except subprocess.TimeoutExpired:
        raise Refused(f"{argv[0]} took longer than {TOOL_TIMEOUT_S} s") from None


def to_pdf(docx: Path, out_dir: Path) -> Path:
    """Convert `docx` into `out_dir` and return the PDF's path.

    Raises:
        Refused: LibreOffice made no PDF.
    """
    # A throwaway profile, so a LibreOffice already open doesn't take the job over.
    with tempfile.TemporaryDirectory() as profile:
        result = run_program(
            [
                "soffice",
                f"-env:UserInstallation={Path(profile).as_uri()}",
                "--headless",
                "--convert-to",
                "pdf",
                "--outdir",
                str(out_dir),
                str(docx),
            ]
        )
    pdf = out_dir / f"{docx.stem}.pdf"
    # soffice can exit 0 without writing anything, so only the file counts.
    if not pdf.is_file():
        raise Refused(f"LibreOffice made no PDF: {(result.stderr or result.stdout).strip()}")
    return pdf


def page_count(pdf: Path) -> int:
    """The number of pages, from pdfinfo.

    Raises:
        Refused: pdfinfo couldn't read it.
    """
    found = re.search(r"^Pages:\s+(\d+)", run_program(["pdfinfo", str(pdf)]).stdout, re.MULTILINE)
    if not found:
        raise Refused(f"pdfinfo couldn't count the pages of {pdf.name}")
    return int(found[1])


def missing_text(docx: Path, pdf: Path) -> int:
    """How many of the docx's body paragraphs aren't in the PDF's text.

    Compared without spaces and after NFKC, so ligatures and line wraps don't count.

    Raises:
        Refused: pdftotext couldn't read the PDF.
    """
    result = run_program(["pdftotext", "-raw", str(pdf), "-"])
    if result.returncode != 0:
        raise Refused(f"pdftotext couldn't read {pdf.name}")
    printed = _squash(result.stdout)
    body = document.paragraphs(document.load_document(docx))
    return sum(_squash(document.paragraph_text(p)) not in printed for p in body)


def _squash(text: str) -> str:
    return "".join(unicodedata.normalize("NFKC", text).split())
