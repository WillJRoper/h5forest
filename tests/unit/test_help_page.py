"""Tests for laying out the help overlay."""

from prompt_toolkit.document import Document

from h5forest.help_page import FragmentLexer, layout_page, tab_bar

SECTIONS = [
    ("One", [("a", "Alpha"), ("b", "Beta")]),
    ("Two", [("c", "Gamma")]),
    ("Three", ["plain text"]),
]


def _text(lines):
    return ["".join(t for _, t in line) for line in lines]


def test_sections_side_by_side_when_they_fit():
    assert _text(layout_page(SECTIONS, 80)) == [
        "One          Two          Three",
        " a  Alpha     c  Gamma    plain text",
        " b  Beta",
    ]


def test_fewer_columns_when_narrow():
    assert _text(layout_page(SECTIONS, 30)) == [
        "One          Two",
        " a  Alpha     c  Gamma",
        " b  Beta",
        "             Three",
        "             plain text",
    ]
    assert _text(layout_page(SECTIONS, 5)) == [
        "One",
        " a  Alpha",
        " b  Beta",
        "",
        "Two",
        " c  Gamma",
        "",
        "Three",
        "plain text",
    ]


def test_keys_and_headings_are_styled():
    (first, second, *_) = layout_page(SECTIONS[:1], 80)
    assert first == [("class:help.heading", "One")]
    assert second == [("class:help.key", " a "), ("", " Alpha")]


def test_tab_bar_highlights_the_current_page():
    bar = tab_bar(1)
    assert ("class:help.tab.current", " Modes ") in bar
    assert ("class:help.tab", " General ") in bar


def test_lexer_lines_past_the_end_are_empty():
    lexer = FragmentLexer()
    lexer.lines = [[("x", "hi")]]
    get_line = lexer.lex_document(Document("hi\n"))
    assert get_line(0) == [("x", "hi")]
    assert get_line(5) == []
    assert lexer.invalidation_hash() == id(lexer.lines)
