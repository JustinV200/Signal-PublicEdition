"""A .docx's body text, read and written with lxml so its XML survives unchanged.

Only word/document.xml is ever rewritten; every other part is copied as bytes.
lxml is imported inside the functions: it is installed on Linux only.
"""

import zipfile
from pathlib import Path

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
DOCUMENT_PART = "word/document.xml"


def w(name: str) -> str:
    """The qualified name of a Word element or attribute."""
    return f"{{{W_NS}}}{name}"


def parse_part(data: bytes):
    """One XML part of a .docx as an lxml element (no entities, no network)."""
    from lxml import etree

    return etree.fromstring(data, etree.XMLParser(resolve_entities=False, no_network=True))


def load_document(docx: Path):
    """The root of word/document.xml.

    Raises:
        OSError, zipfile.BadZipFile, KeyError: Not a readable .docx.
    """
    with zipfile.ZipFile(docx) as archive:
        return parse_part(archive.read(DOCUMENT_PART))


def save_document(src: Path, root, dst: Path) -> None:
    """Write `src` to `dst` with `root` as its word/document.xml."""
    from lxml import etree

    body = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    with zipfile.ZipFile(src) as source, zipfile.ZipFile(dst, "w") as target:
        for info in source.infolist():
            data = body if info.filename == DOCUMENT_PART else source.read(info)
            target.writestr(info, data)


def paragraphs(root) -> list:
    """Every paragraph of the body, in order, table cells included."""
    return list(root.find(w("body")).iter(w("p")))


def paragraph_runs(paragraph) -> list:
    """The paragraph's own runs (links included), not those of a text box inside it."""
    return [
        run for run in paragraph.iter(w("r")) if next(run.iterancestors(w("p")), None) is paragraph
    ]


def run_pieces(run) -> list:
    """(element, its text) for the run's text, tabs and breaks."""
    words = {w("tab"): "\t", w("br"): "\n"}
    return [
        (child, (child.text or "") if child.tag == w("t") else words[child.tag])
        for child in run
        if child.tag in (w("t"), w("tab"), w("br"))
    ]


def pieces(paragraph) -> list:
    """(element, text) for the whole paragraph."""
    return [piece for run in paragraph_runs(paragraph) for piece in run_pieces(run)]


def paragraph_text(paragraph) -> str:
    """The paragraph's visible text."""
    return "".join(text for _, text in pieces(paragraph))
