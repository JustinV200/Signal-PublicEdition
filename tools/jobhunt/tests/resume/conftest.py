"""A made-up resume with Symbol bullets, built part by part (no real resume is used)."""

import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import pytest

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
W14 = 'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml"'
MC = 'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" mc:Ignorable="w14"'
DOC_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
BOLD = "<w:b/>"


def run(text: str, look: str = "") -> str:
    body = "<w:tab/>".join(f'<w:t xml:space="preserve">{escape(t)}</w:t>' for t in text.split("\t"))
    return f"<w:r><w:rPr>{look}</w:rPr>{body}</w:r>"


def para(*runs: str, props: str = "") -> str:
    return f'<w:p w14:paraId="1A2B3C4D"><w:pPr>{props}</w:pPr>{"".join(runs)}</w:p>'


BULLET = '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>'
BODY = [
    para(run("Alex Example", BOLD)),
    para(run("Projects\t2024 - 2025")),
    para(run("Widget ", BOLD), run("Gadget Builder, a sample tool")),
    para(run("Built a parser for made-up logs"), props=BULLET),
    para(
        run("Read the "),
        f'<w:hyperlink r:id="rId9">{run("project notes", BOLD)}</w:hyperlink>',
        run(" for more"),
        props=BULLET,
    ),
    para(run("Built a second thing"), props=BULLET),
    para(run("Languages: ", BOLD), run("Python, Rust")),
]


def build_docx(path: Path, body: list[str] = BODY, font: str = "Times New Roman") -> Path:
    """Write a .docx of the given paragraph XML, with `font` as the default text font."""
    fonts = f'<w:rFonts w:ascii="{font}" w:hAnsi="{font}" w:cs="{font}"/>'
    levels = (
        '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/>'
        '<w:lvlText w:val="\uf0b7"/><w:pPr><w:ind w:left="720" w:hanging="360"/></w:pPr>'
        '<w:rPr><w:rFonts w:ascii="Symbol" w:hAnsi="Symbol"/></w:rPr></w:lvl>'
    )
    types = "application/vnd.openxmlformats-officedocument.wordprocessingml"
    parts = {
        "[Content_Types].xml": (
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType='
            '"application/vnd.openxmlformats-package.relationships+xml"/>'
            f'<Override PartName="/word/document.xml" ContentType="{types}.document.main+xml"/>'
            f'<Override PartName="/word/styles.xml" ContentType="{types}.styles+xml"/>'
            f'<Override PartName="/word/numbering.xml" ContentType="{types}.numbering+xml"/>'
            "</Types>"
        ),
        "_rels/.rels": (
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="rId1" Type="{DOC_REL}/officeDocument" Target="word/document.xml"/>'
            "</Relationships>"
        ),
        "word/_rels/document.xml.rels": (
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="rId1" Type="{DOC_REL}/styles" Target="styles.xml"/>'
            f'<Relationship Id="rId2" Type="{DOC_REL}/numbering" Target="numbering.xml"/>'
            f'<Relationship Id="rId9" Type="{DOC_REL}/hyperlink" Target="https://example.test/"'
            ' TargetMode="External"/></Relationships>'
        ),
        "word/styles.xml": (
            f"<w:styles {W}><w:docDefaults><w:rPrDefault><w:rPr>{fonts}"
            '<w:sz w:val="22"/></w:rPr></w:rPrDefault></w:docDefaults></w:styles>'
        ),
        "word/numbering.xml": (
            f'<w:numbering {W}><w:abstractNum w:abstractNumId="0">{levels}</w:abstractNum>'
            '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>'
        ),
        "word/document.xml": (
            f"<w:document {W} {R} {W14} {MC}><w:body>{''.join(body)}"
            '<w:sectPr><w:pgSz w:w="12240" w:h="15840"/></w:sectPr></w:body></w:document>'
        ),
    }
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, text in parts.items():
            archive.writestr(name, text.encode("utf-8"))
    return path


@pytest.fixture
def resume(tmp_path):
    """The made-up resume."""
    return build_docx(tmp_path / "base.docx")


@pytest.fixture
def make_resume(tmp_path):
    """build_docx under tmp_path, for tests that need other paragraphs or fonts."""

    def make(body: list[str] = BODY, font: str = "Times New Roman") -> Path:
        return build_docx(tmp_path / "other.docx", body, font)

    return make
