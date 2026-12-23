"""Refuse a resume whose text fonts this PC would swap for ones of another width.

A substitute of another width moves lines, so the tailored copy would no longer look
like the base. Only fonts on runs with text are checked, never bullets: LibreOffice
draws Symbol bullets in its own font.
"""

import zipfile
from collections.abc import Callable
from pathlib import Path

from jobhunt_tool.errors import Refused
from jobhunt_tool.resume import document
from jobhunt_tool.resume.document import w

# Free fonts made with the same widths as the Microsoft ones.
SAME_WIDTH = {
    "times new roman": "liberation serif",
    "arial": "liberation sans",
    "courier new": "liberation mono",
    "calibri": "carlito",
    "cambria": "caladea",
}
A_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
# A guard against a style that is based on itself.
MAX_STYLE_DEPTH = 20


def check_fonts(docx: Path, run: Callable) -> None:
    """Check every text font with `fc-match`.

    Args:
        docx: The resume to check.
        run: Like `subprocess.run`, called as `run(argv)`, giving `.stdout` text.

    Raises:
        Refused: A font is missing and has no same-width stand-in here.
    """
    for name in sorted(_text_fonts(docx)):
        # "-", ":" and "," mean something in a fontconfig pattern.
        pattern = "".join(f"\\{char}" if char in "\\-:," else char for char in name)
        matched = run(["fc-match", "-f", "%{family}", pattern]).stdout
        families = {family.strip().casefold() for family in matched.split(",")}
        if not families & {name.casefold(), SAME_WIDTH.get(name.casefold())}:
            raise Refused(f"the font '{name}' isn't installed (nor one of the same width)")


def _text_fonts(docx: Path) -> set[str]:
    """The font names the body's text runs ask for."""
    with zipfile.ZipFile(docx) as archive:
        styles = _optional_part(archive, "word/styles.xml")
        theme = _optional_part(archive, "word/theme/theme1.xml")
        root = document.parse_part(archive.read(document.DOCUMENT_PART))
    fonts: set[str] = set()
    for paragraph in document.paragraphs(root):
        for text_run in document.paragraph_runs(paragraph):
            text = "".join(text for _, text in document.run_pieces(text_run))
            if not text.strip():
                continue
            layers = _layers(paragraph, text_run, styles)
            # Word uses the hAnsi font only for characters outside ASCII.
            slots = ["ascii"] if text.isascii() else ["ascii", "hAnsi"]
            fonts |= {name for slot in slots if (name := _font(layers, slot, theme))}
    return fonts


def _optional_part(archive: zipfile.ZipFile, name: str):
    return document.parse_part(archive.read(name)) if name in archive.namelist() else None


def _layers(paragraph, text_run, styles) -> list:
    """The w:rFonts that apply to a run, strongest first."""
    layers = [text_run.find(f"{w('rPr')}/{w('rFonts')}")]
    if styles is not None:
        by_id = {style.get(w("styleId")): style for style in styles.iter(w("style"))}
        layers += _style_chain(by_id, text_run.find(f"{w('rPr')}/{w('rStyle')}"), None)
        default = next(
            (
                style
                for style in by_id.values()
                if style.get(w("type")) == "paragraph" and style.get(w("default")) in ("1", "true")
            ),
            None,
        )
        layers += _style_chain(by_id, paragraph.find(f"{w('pPr')}/{w('pStyle')}"), default)
        layers.append(styles.find(f"{w('docDefaults')}/{w('rPrDefault')}/{w('rPr')}/{w('rFonts')}"))
    return [layer for layer in layers if layer is not None]


def _style_chain(by_id: dict, reference, fallback) -> list:
    """The w:rFonts of a style and the styles it is based on."""
    style = fallback if reference is None else by_id.get(reference.get(w("val")))
    found = []
    for _ in range(MAX_STYLE_DEPTH):
        if style is None:
            break
        found.append(style.find(f"{w('rPr')}/{w('rFonts')}"))
        parent = style.find(w("basedOn"))
        style = None if parent is None else by_id.get(parent.get(w("val")))
    return found


def _font(layers: list, slot: str, theme) -> str | None:
    """The first layer that names a font for `slot`; a theme reference wins within it."""
    for layer in layers:
        themed = layer.get(w(f"{slot}Theme"))
        if themed and theme is not None:
            kind = "majorFont" if themed.startswith("major") else "minorFont"
            face = theme.find(f".//{A_NS}{kind}/{A_NS}latin")
            if face is not None and face.get("typeface"):
                return face.get("typeface")
        if layer.get(w(slot)):
            return layer.get(w(slot))
    return None
