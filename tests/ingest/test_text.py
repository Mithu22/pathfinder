from pathfinder.ingest.text import escaped_html_to_text, html_to_text, normalize_text


def test_html_to_text_keeps_paragraph_breaks() -> None:
    assert html_to_text("<p>First para.</p><p>Second para.</p>") == "First para.\n\nSecond para."


def test_html_to_text_decodes_entities_and_nbsp() -> None:
    assert html_to_text("<p>R&amp;D&nbsp;work</p>") == "R&D work"


def test_html_to_text_bullets_list_items() -> None:
    assert html_to_text("<ul><li>Python</li><li>SQL</li></ul>") == "- Python\n- SQL"


def test_html_to_text_keeps_bullet_on_same_line_when_li_wraps_a_p() -> None:
    # Lever's `lists` content wraps each item's text in <p>.
    html = "<div><p>Skills:</p><li>\n<p>Python</p>\n</li><li><p>SQL</p></li></div>"

    assert html_to_text(html) == "Skills:\n\n- Python\n\n- SQL"


def test_html_to_text_empty_input_returns_none() -> None:
    assert html_to_text(None) is None
    assert html_to_text("") is None
    assert html_to_text("<div> </div>") is None


def test_escaped_html_to_text_unescapes_before_parsing() -> None:
    escaped = "&lt;h2&gt;About:&lt;/h2&gt;&lt;p&gt;We build &amp;amp; ship.&lt;/p&gt;"

    assert escaped_html_to_text(escaped) == "About:\n\nWe build & ship."


def test_normalize_text_collapses_spaces_and_blank_lines() -> None:
    assert normalize_text("  a   b \n\n\n\n c\xa0d  ") == "a b\n\nc d"


def test_normalize_text_whitespace_only_returns_none() -> None:
    assert normalize_text(" \n \n") is None
