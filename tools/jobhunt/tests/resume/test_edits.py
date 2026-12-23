"""The edit kinds on the .docx, and what is refused. Needs lxml (Linux)."""

import re
import zipfile

import pytest

from jobhunt_tool.errors import Refused
from jobhunt_tool.resume import apply_edits, list_paragraphs

pytest.importorskip("lxml")


def runs_of(docx, contains: str) -> list[tuple[str, bool]]:
    """(text, is bold) of each run of the one paragraph holding `contains`."""
    from jobhunt_tool.resume import document

    root = document.load_document(docx)
    (paragraph,) = [p for p in document.paragraphs(root) if contains in document.paragraph_text(p)]
    return [
        (
            "".join(t for _, t in document.run_pieces(r)),
            r.find(f"{document.w('rPr')}/{document.w('b')}") is not None,
        )
        for r in document.paragraph_runs(paragraph)
        if document.run_pieces(r)
    ]


def edited(resume, tmp_path, *edits):
    out = tmp_path / "out.docx"
    apply_edits(resume, list(edits), out)
    return out


@pytest.mark.parametrize(
    ("edit", "contains", "expected"),
    [
        # Across a bold and a plain run: the new text takes the first one's look.
        (
            {"find": "Widget Gadget", "replace": "Widget Helper"},
            "Helper",
            [("Widget Helper", True), (" Builder, a sample tool", False)],
        ),
        # Across a link and the plain text around it.
        (
            {"find": "the project notes for", "replace": "these notes, for"},
            "these",
            [("Read these notes, for", False), ("", True), (" more", False)],
        ),
        (
            {"find": "project", "replace": "design"},
            "design",
            [("Read the ", False), ("design notes", True), (" for more", False)],
        ),
        (
            {"find": "made-up logs", "paragraph": "Rewritten\tbullet"},
            "Rewritten",
            [("Rewritten\tbullet", False)],
        ),
        # A new paragraph takes the last run's look, here the plain one after the label.
        (
            {"find": "Languages", "insertAfter": "Tools: git"},
            "Tools",
            [("Tools: git", False)],
        ),
    ],
)
def test_an_edit_keeps_the_formatting(resume, tmp_path, edit, contains, expected):
    out = edited(resume, tmp_path, edit)
    got = runs_of(out, contains)
    assert [r for r in got if r[0]] == [r for r in expected if r[0]]


def test_edits_apply_in_order_and_only_the_document_part_changes(resume, tmp_path):
    out = edited(
        resume,
        tmp_path,
        {"find": "second thing", "paragraph": "Rewritten bullet."},
        {"find": "Rewritten bullet.", "insertAfter": "Inserted bullet."},
        {"find": "made-up logs", "delete": True},
        {"find": "Python, Rust", "insertAfter": "Last line."},
    )
    lines = list_paragraphs(out)
    assert lines[-4:] == ["Rewritten bullet.", "Inserted bullet.", "Languages: Python, Rust",
                          "Last line."]  # fmt: skip
    assert not any("made-up logs" in line for line in lines)
    with zipfile.ZipFile(resume) as before, zipfile.ZipFile(out) as after:
        assert before.namelist() == after.namelist()
        for name in before.namelist():
            assert (before.read(name) == after.read(name)) == (name != "word/document.xml")
        xml = after.read("word/document.xml").decode()
    assert 'mc:Ignorable="w14"' in xml and "xmlns:w14=" in xml
    # The bullet comes with the inserted paragraph; the copied one keeps no paragraph id.
    inserted = xml[: xml.index("Inserted bullet.")].rsplit("<w:p>", 1)
    assert len(inserted) == 2 and "<w:numPr>" in inserted[1]


@pytest.mark.parametrize(
    "edit",
    [
        {"find": "No such text", "replace": "x"},
        {"find": "Built", "replace": "Made"},  # twice
        {"find": "parser for made-up logsRead the", "replace": "x"},  # two paragraphs
        {"find": "", "replace": "x"},
        {"find": "x" * 256, "replace": "x"},
        {"find": "second thing", "replace": "two\nlines"},
        {"find": "second thing", "insertAfter": "two\rlines"},
        {"find": "second thing", "rename": "x"},
        {"find": "second thing", "delete": "yes"},
    ],
)
def test_an_edit_that_does_not_apply_is_refused(resume, tmp_path, edit):
    with pytest.raises(Refused):
        edited(resume, tmp_path, edit)
    assert not (tmp_path / "out.docx").exists()


def test_new_tabs_become_tab_elements(resume, tmp_path):
    out = edited(resume, tmp_path, {"find": "made-up logs", "paragraph": "One\ttwo"})
    with zipfile.ZipFile(out) as archive:
        xml = archive.read("word/document.xml").decode()
    assert re.search(r">One</w:t><w:tab/><w:t[^>]*>two</w:t>", xml)


def test_a_find_over_words_limit_is_refused_even_when_it_is_there(make_resume, tmp_path):
    source = make_resume([f"<w:p><w:r><w:t>{'x' * 256}</w:t></w:r></w:p>"])
    with pytest.raises(Refused, match="1-255"):
        edited(source, tmp_path, {"find": "x" * 256, "replace": "y"})


def linked(text: str) -> str:
    return (
        f'<w:hyperlink r:id="rId9"><w:r><w:rPr><w:b/></w:rPr><w:t>{text}</w:t></w:r></w:hyperlink>'
    )


PLAIN = '<w:r><w:t xml:space="preserve"> and the rest</w:t></w:r>'


def test_replacing_a_paragraph_that_starts_with_a_link_drops_the_link(make_resume, tmp_path):
    source = make_resume([f"<w:p>{linked('Project page')}{PLAIN}</w:p>"])
    out = edited(source, tmp_path, {"find": "the rest", "paragraph": "A new bullet"})
    assert runs_of(out, "A new bullet") == [("A new bullet", False)]
    with zipfile.ZipFile(out) as archive:
        assert "<w:hyperlink" not in archive.read("word/document.xml").decode()


def test_replacing_a_paragraph_that_is_all_link_is_refused(make_resume, tmp_path):
    source = make_resume([f"<w:p>{linked('Project page')}</w:p>"])
    with pytest.raises(Refused, match="whole paragraph is a link"):
        edited(source, tmp_path, {"find": "Project", "paragraph": "A new bullet"})


def test_a_replace_that_runs_out_of_a_link_is_refused(make_resume, tmp_path):
    source = make_resume([f"<w:p>{linked('Project page')}{PLAIN}</w:p>"])
    with pytest.raises(Refused, match="runs past its end"):
        edited(source, tmp_path, {"find": "page and", "replace": "site, with"})


def test_an_empty_list_is_refused(resume, tmp_path):
    with pytest.raises(Refused, match="no edits"):
        edited(resume, tmp_path)


def test_a_section_break_stays_at_the_end_of_its_section(make_resume, tmp_path):
    section_end = (
        "<w:p><w:pPr><w:sectPr/></w:pPr><w:r><w:t>End of one</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>Start of two</w:t></w:r></w:p>"
    )
    source = make_resume([section_end])
    out = edited(source, tmp_path, {"find": "End of one", "insertAfter": "Also in one"})
    with zipfile.ZipFile(out) as archive:
        xml = archive.read("word/document.xml").decode()
    # One break in the middle plus the body's own, the middle one now on the new paragraph.
    assert xml.count("<w:sectPr") == 2
    assert xml.index("End of one") < xml.index("<w:sectPr") < xml.index("Also in one")
    with pytest.raises(Refused, match="ends a section"):
        apply_edits(source, [{"find": "End of one", "delete": True}], tmp_path / "no.docx")
