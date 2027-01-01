"""Lay out the help overlay: one page of sections at a time, in columns."""

from itertools import combinations

from prompt_toolkit.lexers import Lexer
from prompt_toolkit.utils import get_cwidth

# The overlay's pages (switched with Tab/Shift+Tab) and the sections on each
HELP_PAGES = (
    ("General", ("Normal", "Tree navigation", "Panes", "Search")),
    ("Modes", ("Goto", "Dataset", "Window")),
    ("Plotting", ("Plot", "Histogram")),
    ("Setup", ("Your key changes", "Setup")),
)

# Space between columns
GAP = 4


def _width(line):
    return sum(get_cwidth(text) for _, text in line)


def _section_lines(name, entries):
    """Styled lines for a section: its heading, then one line per entry.

    An entry is a (key, description) pair, drawn as a key cap, or plain text.
    """
    lines = [[("class:help.heading", name)]]
    for entry in entries:
        if isinstance(entry, tuple):
            key, desc = entry
            lines.append([("class:help.key", f" {key} "), ("", f" {desc}")])
        else:
            lines.append([("", entry)])
    return lines


def _height(column):
    """Lines a column of sections takes, with a blank line between them."""
    return sum(len(b) for b in column) + len(column) - 1


def _split(blocks, n):
    """Split blocks, in order, into n columns with the shortest tallest."""
    ends = len(blocks)
    return min(
        (
            [blocks[a:b] for a, b in zip((0, *cuts), (*cuts, ends))]
            for cuts in combinations(range(1, ends), n - 1)
        ),
        key=lambda cols: max(map(_height, cols)),
    )


def layout_page(sections, width):
    """Return a page's lines (lists of style/text fragments).

    The sections go in as many columns (at most 3) as fit in ``width``.

    Args:
        sections (list):
            ``(name, entries)`` pairs, in order.
        width (int):
            The columns available.
    """
    blocks = [_section_lines(name, entries) for name, entries in sections]
    for n in range(min(3, len(blocks)), 0, -1):
        columns = _split(blocks, n)
        widths = [
            max(_width(line) for b in col for line in b) for col in columns
        ]
        if sum(widths) + GAP * (n - 1) <= width:
            break
    columns = [sum((b + [[]] for b in col), [])[:-1] for col in columns]
    rows = []
    for i in range(max(map(len, columns))):
        row = []
        for col, w in zip(columns, widths):
            line = col[i] if i < len(col) else []
            row += line + [("", " " * (w - _width(line) + GAP))]
        # No padding after the last entry on the row
        while row and row[-1] == ("", " " * len(row[-1][1])):
            row.pop()
        rows.append([f for f in row if f[1]])
    return rows


def tab_bar(current):
    """The overlay title: every page name, the current one highlighted."""
    fragments = []
    for i, (name, _) in enumerate(HELP_PAGES):
        style = "class:help.tab.current" if i == current else "class:help.tab"
        fragments += [(style, f" {name} "), ("", " ")]
    return fragments[:-1]


class FragmentLexer(Lexer):
    """Style a TextArea from precomputed lines of fragments."""

    def __init__(self):
        self.lines = []

    def lex_document(self, document):
        lines = self.lines
        return lambda i: lines[i] if i < len(lines) else []

    def invalidation_hash(self):
        return id(self.lines)
