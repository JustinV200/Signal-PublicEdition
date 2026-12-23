"""Apply the tailoring edit list to a .docx, keeping the layout and formatting.

The kinds are tailor-resume.ps1's: each edit has "find" (1-255 characters, once in
the body, inside one paragraph) and one of "replace", "paragraph", "insertAfter"
or "delete": true.
"""

import copy
from pathlib import Path

from jobhunt_tool.errors import Refused
from jobhunt_tool.resume import document
from jobhunt_tool.resume.document import w

MAX_FIND = 255  # Word's limit, kept so a spec behaves the same on both systems
TEXT_KINDS = ("replace", "paragraph", "insertAfter")
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
# Word's per-paragraph ids; a copied paragraph must not repeat them.
W14_NS = "http://schemas.microsoft.com/office/word/2010/wordml"


def list_paragraphs(docx: Path) -> list[str]:
    """The text of each non-empty body paragraph, so edits can quote it exactly."""
    texts = map(document.paragraph_text, document.paragraphs(document.load_document(docx)))
    return [text for text in texts if text.strip()]


def apply_edits(src: Path, edits: list, dst: Path) -> None:
    """Write `src` with the edits applied, in order, to `dst`.

    Raises:
        Refused: An empty list, an unknown kind, text not found exactly once, a line
            break in new text, deleting a paragraph that ends a section, a replace
            leaving the link it starts in, or a paragraph edit on an all-link paragraph.
    """
    if not isinstance(edits, list) or not edits:
        raise Refused("no edits")
    root = document.load_document(src)
    for edit in edits:
        _apply(root, edit)
    document.save_document(src, root, dst)


def _apply(root, edit) -> None:
    if not isinstance(edit, dict):
        raise Refused(f"not an edit: {edit!r}")
    find = str(edit.get("find") or "")
    paragraph, start = _find_unique(root, find)
    kind = next((name for name in TEXT_KINDS if edit.get(name) is not None), None)
    if kind is None:
        if edit.get("delete") is not True:
            raise Refused(f"edit has no replace, paragraph, insertAfter or delete: '{find}'")
        _delete(paragraph, find)
        return
    text = str(edit[kind])
    if "\n" in text or "\r" in text:
        raise Refused(f"new text can't hold a line break: '{find}'")
    if kind == "replace":
        _refuse_leaving_link(paragraph, start, start + len(find), find)
        _replace_span(paragraph, start, start + len(find), text)
    elif kind == "paragraph":
        _drop_links(paragraph, find)
        _replace_span(paragraph, 0, len(document.paragraph_text(paragraph)), text)
    else:
        _insert_after(paragraph, text)


def _find_unique(root, find: str) -> tuple:
    """(paragraph, offset) of the one case-sensitive, literal match of `find`."""
    if not 1 <= len(find) <= MAX_FIND:
        raise Refused(f"find must be 1-{MAX_FIND} characters: '{find}'")
    found = []
    for paragraph in document.paragraphs(root):
        text = document.paragraph_text(paragraph)
        start = text.find(find)
        while start >= 0:
            found.append((paragraph, start))
            start = text.find(find, start + len(find))
    if len(found) != 1:
        raise Refused(f"found {len(found)} times (need 1): '{find}'")
    return found[0]


def _link_of(element):
    """The w:hyperlink holding the element, or None."""
    return next(element.iterancestors(w("hyperlink")), None)


def _refuse_leaving_link(paragraph, start: int, end: int, find: str) -> None:
    """Refuse a span that starts inside a link and runs past it: the link would swallow it."""
    offset = 0
    matched = []
    for element, text in document.pieces(paragraph):
        begin, offset = offset, offset + len(text)
        if offset > start and begin < end:
            matched.append(element)
    link = _link_of(matched[0])
    if link is not None and _link_of(matched[-1]) is not link:
        raise Refused(f"the text starts inside a link and runs past its end: '{find}'")


def _drop_links(paragraph, find: str) -> None:
    """Remove the paragraph's links, as Word does when the whole paragraph is replaced.

    The new text then goes into the first run that was outside a link.
    """
    pieces = document.pieces(paragraph)
    links = {link for element, _ in pieces if (link := _link_of(element)) is not None}
    if not links:
        return
    if all(_link_of(element) is not None for element, _ in pieces if element.tag == w("t")):
        raise Refused(f"the whole paragraph is a link, so there's no plain text to use: '{find}'")
    for link in links:
        link.getparent().remove(link)


def _replace_span(paragraph, start: int, end: int, new_text: str) -> None:
    """Replace characters [start, end); the new text takes the first matched run's look."""
    offset = 0
    target = None
    for element, text in document.pieces(paragraph):
        begin, offset = offset, offset + len(text)
        if offset <= start or begin >= end:
            continue
        before, after = text[: max(start - begin, 0)], text[max(end - begin, 0) :]
        if element.tag != w("t"):
            element.getparent().remove(element)
        elif target is None:
            target = (element, before, after)
        else:
            element.text = before + after
            element.set(XML_SPACE, "preserve")
    if target is None:
        raise Refused(f"the matched text has no words to replace: '{new_text}'")
    element, before, after = target
    _write_text(element, before + new_text + after)


def _write_text(element, text: str) -> None:
    """Put `text` in a w:t, turning each tab into a w:tab as Word would."""
    first, *rest = text.split("\t")
    element.text = first
    element.set(XML_SPACE, "preserve")
    last = element
    for part in rest:
        tab = element.makeelement(w("tab"))
        words = element.makeelement(w("t"), {XML_SPACE: "preserve"})
        words.text = part
        last.addnext(tab)
        tab.addnext(words)
        last = words


def _insert_after(paragraph, text: str) -> None:
    """A copy of the paragraph after it (same style and bullet) holding `text`."""
    new = copy.deepcopy(paragraph)
    for name in list(new.attrib):
        if name.startswith(f"{{{W14_NS}}}"):
            del new.attrib[name]
    for child in list(new):
        if child.tag != w("pPr"):
            new.remove(child)
    # A section break stays at the end of its section, so it moves to the new paragraph.
    old_break = paragraph.find(f"{w('pPr')}/{w('sectPr')}")
    if old_break is not None:
        old_break.getparent().remove(old_break)
    run = new.makeelement(w("r"))
    worded = [r for r in document.paragraph_runs(paragraph) if document.run_pieces(r)]
    look = worded[-1].find(w("rPr")) if worded else None
    if look is not None:
        run.append(copy.deepcopy(look))
    words = run.makeelement(w("t"))
    run.append(words)
    new.append(run)
    _write_text(words, text)
    paragraph.addnext(new)


def _delete(paragraph, find: str) -> None:
    if paragraph.find(f"{w('pPr')}/{w('sectPr')}") is not None:
        raise Refused(f"can't delete a paragraph that ends a section: '{find}'")
    paragraph.getparent().remove(paragraph)
