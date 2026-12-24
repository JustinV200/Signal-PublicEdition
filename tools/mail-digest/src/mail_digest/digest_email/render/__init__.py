"""mail_digest.digest_email.render: the email as one layout, written as plain text and as HTML."""

from mail_digest.digest_email.render.html import render_html
from mail_digest.digest_email.render.layout import Entry, Layout, Section
from mail_digest.digest_email.render.text import CUT_NOTE, render_text

__all__ = ["CUT_NOTE", "Entry", "Layout", "Section", "render_html", "render_text"]
