"""`tailor-resume`: an edited copy of the base resume and its one-page PDF.

The rules are tailor-resume.ps1's. On any failure nothing is left, so the run
uploads the base resume.
"""

import json
import re
import shutil
import tempfile
from pathlib import Path

from jobhunt_tool import paths
from jobhunt_tool.errors import Refused
from jobhunt_tool.resume import docx_edits, fonts, pdf
from jobhunt_tool.settings import load_settings, require_applicant

MAX_PAGES = 1
# The name becomes a file name. Case is ignored, as PowerShell's -match does.
NAME_PATTERN = r"[a-z0-9][a-z0-9-]{0,120}"


def configured_base() -> Path:
    """The base resume config.toml names, in the job search's resume folder.

    Raises ConfigError when config.toml lacks it.
    """
    name = require_applicant(load_settings(paths.CONFIG_PATH)).base_resume
    return paths.JOB_SEARCH_DIR / "resume" / name


def base_paragraphs(base: str | None = None) -> list[str]:
    """The base resume's paragraphs, for `-List`."""
    return docx_edits.list_paragraphs(_base(base))


def tailor(spec: str, name: str, base: str | None = None, out_dir: str | None = None) -> Path:
    """Make <name>.docx and <name>.pdf in `out_dir` and return the PDF's path.

    Args:
        spec: A JSON file {"edits": [...]}.
        name: The file name without extension.
        base: The resume to copy; config.toml's [applicant] base_resume by default.
        out_dir: Where the two files go; resume/tailored by default.

    Raises:
        Refused: A bad name or spec, an edit that doesn't apply, a missing font, a
            result over one page or with text missing from the PDF, or a name in use.
    """
    if not re.fullmatch(NAME_PATTERN, name, re.IGNORECASE):
        raise Refused(f"bad -Name '{name}' (lowercase letters, digits, hyphens)")
    source = _base(base)
    edits = _read_edits(Path(spec))
    target = Path(out_dir) if out_dir else paths.JOB_SEARCH_DIR / "resume" / "tailored"
    target.mkdir(parents=True, exist_ok=True)
    finals = [target.resolve() / f"{name}.docx", target.resolve() / f"{name}.pdf"]
    if any(path.exists() for path in finals):
        raise Refused(f"{name} already exists in {target}")
    with tempfile.TemporaryDirectory() as work:
        docx = Path(work) / f"{name}.docx"
        made = [docx, _make(source, edits, docx)]
        _move_both(made, finals)
    return finals[1]


def _make(source: Path, edits: list, docx: Path) -> Path:
    """Build and check both files in the work folder; returns the PDF."""
    docx_edits.apply_edits(source, edits, docx)
    fonts.check_fonts(docx, pdf.run_program)
    printed = pdf.to_pdf(docx, docx.parent)
    pages = pdf.page_count(printed)
    if pages > MAX_PAGES:
        raise Refused(f"tailored resume is {pages} pages (max {MAX_PAGES})")
    missing = pdf.missing_text(docx, printed)
    if missing:
        raise Refused(f"{missing} paragraphs of the resume are missing from the PDF")
    return printed


def _move_both(made: list[Path], finals: list[Path]) -> None:
    try:
        for source, final in zip(made, finals, strict=True):
            shutil.move(source, final)
    except OSError:
        for final in finals:
            final.unlink(missing_ok=True)
        raise


def _base(base: str | None) -> Path:
    path = Path(base) if base else configured_base()
    if not path.is_file():
        raise Refused(f"no resume at {path}")
    return path


def _read_edits(spec: Path) -> list:
    data = json.loads(spec.read_text(encoding="utf-8-sig"))
    edits = data.get("edits") if isinstance(data, dict) else None
    if not edits:
        raise Refused(f"no edits in {spec}")
    return edits
