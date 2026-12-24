# mail_digest.digest_email.news

The digest email's one news story: the first item of an RSS feed. Runner code reads it; no model ever sees it.

## Public API (`from mail_digest.digest_email.news import ...`)

- `NewsStory(title, description, source, link)`: `link` is `""` unless it is a plain https address.
- `top_story(path=MODELS_PATH)` returns the first story of the configured feed, or None (off, or any failure). Never raises. `no_news()` returns None and is the default wherever a test or the assignment checker builds an email, so they never touch the network.
- `load_news_feed(path)` reads `[news] feed` in `mail-digest.toml`: the BBC world feed by default, `""` for off, and the default again (with a warning) for a value that isn't an https address.
- `fetch_story(feed, download=None)` downloads and parses one feed, returning None on any failure (logged, never retried). `download(url)` is replaceable for tests.
- `parse_feed(data)` and `https_link(value)`: the pure parts.

## Rules

- **Fetch** (`fetch.py`): standard library only. https only, also after every redirect. At most 1 MB. A generic User-Agent with nothing personal. The whole download, redirects and a slow drip included, runs in a daemon thread and is abandoned after `NEWS_TIMEOUT_S` (10 s) in total.
- **Parse** (`story.py`): the bytes are decoded first (UTF-8, or UTF-16 with or without a BOM; anything else is refused), and that text is checked for a DOCTYPE or ENTITY (refused) and then parsed. Text is unescaped, stripped of tags and control characters, and cut on a word (title 150, description 220, source 60).
- **Link**: kept only if it is https with a normal host, port 443 or none, no `@` anywhere in the host part, no credentials, no spaces or quotes, under 500 chars. Otherwise the story shows without a link. There's no same-site check.

## Files

`story.py` (the story, parsing, the link rule), `fetch.py` (the limited download), `config.py` (the setting, `top_story`, `fetch_story`).

## Dependencies

`mail_digest.digest_email.words` (`cut`) and `mail_digest.settings`. Standard library only.
