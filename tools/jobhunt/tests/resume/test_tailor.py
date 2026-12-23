"""The font check, and tailoring through LibreOffice. Needs lxml (Linux)."""

import json
import shutil
import subprocess

import pytest

from jobhunt_tool.errors import Refused
from jobhunt_tool.resume import fonts, pdf, tailor

pytest.importorskip("lxml")

needs_office = pytest.mark.skipif(shutil.which("soffice") is None, reason="no LibreOffice")
# What fc-match answers on the PC; anything else falls back to Noto Sans, as it does there.
INSTALLED = {"Times New Roman": "Liberation Serif", "Calibri": "Carlito"}


def fc_match(argv: list[str]) -> subprocess.CompletedProcess:
    name = argv[-1].replace("\\", "")
    return subprocess.CompletedProcess(argv, 0, stdout=INSTALLED.get(name, "Noto Sans"))


def test_symbol_bullets_pass_the_font_check(resume):
    fonts.check_fonts(resume, fc_match)


@pytest.mark.parametrize(
    "paragraph",
    [
        '<w:p><w:r><w:rPr><w:rFonts w:ascii="Fancy Sans"/></w:rPr><w:t>Hi</w:t></w:r></w:p>',
        # Only a character outside ASCII uses the hAnsi font.
        '<w:p><w:r><w:rPr><w:rFonts w:hAnsi="Fancy Sans"/></w:rPr><w:t>\u2013</w:t></w:r></w:p>',
    ],
)
def test_a_text_font_with_no_stand_in_is_refused(make_resume, paragraph):
    with pytest.raises(Refused, match="Fancy Sans"):
        fonts.check_fonts(make_resume([paragraph]), fc_match)


def test_the_default_font_is_checked_and_a_twin_is_enough(make_resume):
    fonts.check_fonts(make_resume(font="Calibri"), fc_match)
    with pytest.raises(Refused, match="Fancy Sans"):
        fonts.check_fonts(make_resume(font="Fancy Sans"), fc_match)


def spec_file(tmp_path, *edits):
    path = tmp_path / "edits.json"
    path.write_text("\ufeff" + json.dumps({"edits": list(edits)}), encoding="utf-8")
    return str(path)


def make(tmp_path, resume, *edits, name="case"):
    return tailor(spec_file(tmp_path, *edits), name, str(resume), str(tmp_path / "out"))


def left(tmp_path) -> list[str]:
    return sorted(p.name for p in (tmp_path / "out").glob("*"))


@needs_office
def test_tailoring_leaves_a_docx_and_a_one_page_pdf_and_never_overwrites(tmp_path, resume):
    made = make(tmp_path, resume, {"find": "second thing", "replace": "better thing"})
    assert made == (tmp_path / "out" / "case.pdf").resolve()
    assert left(tmp_path) == ["case.docx", "case.pdf"]
    before = made.read_bytes()
    with pytest.raises(Refused, match="already exists"):
        make(tmp_path, resume, {"find": "parser", "replace": "lexer"})
    assert made.read_bytes() == before


# Hidden text is in the docx but not printed: the PDF lacks that paragraph.
HIDDEN = "<w:p><w:r><w:rPr><w:vanish/></w:rPr><w:t>Never printed words</w:t></w:r></w:p>"


@needs_office
@pytest.mark.parametrize(
    ("body", "text", "words"),
    [
        (None, "Filler line. " * 600, "2 pages|3 pages"),
        (HIDDEN, "Short.", "missing from the PDF"),
    ],
)
def test_a_bad_result_leaves_no_files(tmp_path, make_resume, body, text, words):
    from_body = ["<w:p><w:r><w:t>Anchor line</w:t></w:r></w:p>", body or ""]
    source = make_resume(from_body)
    with pytest.raises(Refused, match=words):
        make(tmp_path, source, {"find": "Anchor line", "insertAfter": text})
    assert left(tmp_path) == []


def test_no_pdf_from_libreoffice_is_refused(tmp_path, resume, monkeypatch):
    def fake(argv):
        if argv[0] == "fc-match":
            return fc_match(argv)
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

    monkeypatch.setattr(pdf, "run_program", fake)
    with pytest.raises(Refused, match="no PDF"):
        make(tmp_path, resume, {"find": "second", "replace": "third"})
    assert left(tmp_path) == []


@pytest.mark.parametrize("name", ["../escape", "a b", "-lead", "", "a" * 122])
def test_a_name_that_is_not_a_slug_is_refused(tmp_path, resume, name):
    with pytest.raises(Refused, match="bad -Name"):
        make(tmp_path, resume, {"find": "second", "replace": "third"}, name=name)
    assert not (tmp_path / "out").exists()
