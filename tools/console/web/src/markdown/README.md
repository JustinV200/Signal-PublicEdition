# markdown

`<Markdown text>` turns Claude's untrusted text into React elements with `react-markdown` + `remark-gfm`. Raw HTML is shown as literal text, only absolute `http(s)` URLs become links (`links.ts`), images render as a `[image] alt` link and never fetch, and nothing touches `innerHTML`. `markdown.module.css` sets the look: 12px between blocks (under Chat's 16px between messages), headings at body size but h1 (+2px), h2 uppercase with 0.06em tracking, 4px from a heading to its section.

`<LinkedText text>` is for one line of plain text, such as where to get a missing program: it parses no Markdown and only turns the bare `http(s)` URLs in it into the same new-tab links (`linkParts` in `links.ts`; trailing sentence punctuation stays outside the link).

`<OutsideMarkdown text onSpent?>` (`outside/`) is for markdown someone else wrote, such as a room agent's reply, which any member can post. Nothing in it links, loads or takes a style or class: a link or image becomes its words and address (an image whose alt holds anything but plain text is shown as typed), list numbers stay as typed, and `spellOut` spells out hidden characters on the parsed tree, so entities are caught. Text with more than 10 list, quote or footnote-label markers in a row (anywhere, not only at a line's start), too much nesting, nothing to read, or a parser error is shown as typed. `onSpent` gets the parse time. It doesn't fold or cap the text: the caller does. `proseText(text)` is the same spelling-out for plain message text: wide spaces become plain ones, and Persian keeps its non-joiner.

Public API: `index.ts`. Depends on `react-markdown`, `remark-gfm` and `ui` (which doesn't import it).
