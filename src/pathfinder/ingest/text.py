import re
from html import unescape
from html.parser import HTMLParser

# Tags that start a new line in the rendered page. <li> is handled separately
# so list items keep a "- " bullet.
_BLOCK_TAGS = {
    "p",
    "div",
    "br",
    "section",
    "article",
    "header",
    "footer",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "ul",
    "ol",
    "tr",
    "table",
    "blockquote",
}


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        # convert_charrefs=True decodes &amp;, &nbsp;, etc. inside text for us.
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._bullet_pending = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "li":
            self.parts.append("\n")
            # Deferred to the first real text: Lever wraps each <li>'s text in a
            # <p>, which would otherwise leave the bullet on a line of its own.
            self._bullet_pending = True
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        # Not "li": the next <li> or the closing </ul> already starts a new line.
        if tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._bullet_pending and data.strip():
            self.parts.append("- ")
            data = data.lstrip()
            self._bullet_pending = False
        self.parts.append(data)


def normalize_text(text: str | None) -> str | None:
    """Collapse whitespace within lines and runs of blank lines; None if nothing is left."""
    if not text:
        return None
    lines = (" ".join(line.replace("\xa0", " ").split()) for line in text.splitlines())
    cleaned = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return cleaned or None


def html_to_text(html: str | None) -> str | None:
    """Render an HTML fragment as plain text, keeping paragraph breaks and list bullets."""
    if not html:
        return None
    parser = _TextExtractor()
    parser.feed(html)
    parser.close()
    return normalize_text("".join(parser.parts))


def escaped_html_to_text(escaped: str | None) -> str | None:
    """For HTML that arrives entity-escaped (Greenhouse's `content`: `&lt;p&gt;` not `<p>`)."""
    return html_to_text(unescape(escaped)) if escaped else None
