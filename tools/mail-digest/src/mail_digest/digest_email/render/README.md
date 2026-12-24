# mail_digest.digest_email.render

The digest email as one structure, written twice: the plain-text part and the HTML part say the same things in the same order.

## Public API (`from mail_digest.digest_email.render import ...`)

- `Layout(day, summary, warnings, sections, footer_notes, footer)`, `Section(heading, entries, bullets, note, empty)` and `Entry(title, body, more, meta, link)`: plain-text values only. `link` is only ever the news story's own https link.
- `render_text(layout)` returns the plain-text body, headings in capitals and a blank line between items, capped at `MAX_EMAIL_BODY_CHARS` (the middle is cut at a line break, the footer stays). `CUT_NOTE` is the cut's note. Text is written exactly as given.
- `render_html(layout, title)` returns one HTML document: one 600px column in tables with inline styles, a small `<style>` block for a dark theme and narrow screens, no images, scripts, forms, remote fonts or tracking, every value through `html.escape(quote=True)`, and the news link as its only link. Nothing relies on colour. Text contrast is at least 4.5:1 (a test checks the palette).
  - Mail apps turn bare domains and addresses into links on their own. So in the HTML only, a zero-width non-joiner (U+200C) goes after the dots inside domains and after every `@`, which stops that and doesn't show. The plain text part stays as written.

## Dependencies

`mail_digest.settings`. Standard library only.
