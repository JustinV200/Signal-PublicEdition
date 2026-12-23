"""Tailored resume: the Linux side of tailor-resume.ps1 (LibreOffice instead of Word)."""

from jobhunt_tool.resume.docx_edits import apply_edits, list_paragraphs
from jobhunt_tool.resume.tailor import base_paragraphs, tailor

__all__ = ["apply_edits", "base_paragraphs", "list_paragraphs", "tailor"]
