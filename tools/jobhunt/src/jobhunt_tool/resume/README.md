# resume

The Linux side of `tailor-resume.ps1`: applies the run's edit list to the base resume and makes a
one-page PDF. It edits `word/document.xml` directly and prints with LibreOffice.

## Public API

- `tailor(spec, name, base=None, out_dir=None)`: returns the PDF's path.
- `base_paragraphs(base=None)`: the base resume's text, for `-List`.
- With no `base`, both use `config.toml`'s `[applicant] base_resume`.
- `apply_edits(src, edits, dst)`, `list_paragraphs(docx)`: the edits alone.

Refused, leaving no files: an edit that doesn't apply, a text font with no same-width stand-in,
more than one page, or any paragraph missing from the PDF's text.

## Needs

`lxml`, and on Arch `sudo pacman -S libreoffice-fresh poppler ttf-liberation`.
