"""Tests for h5forest.styles module."""

import pytest
from prompt_toolkit.styles import Style

from h5forest.styles import make_style


def test_make_style_defaults_to_reverse():
    """The cursor row uses reverse video unless configured otherwise."""
    attrs = make_style().get_attrs_for_style_str("class:under_cursor")
    assert attrs.reverse and not attrs.blink


def test_make_style_accepts_blink():
    """Blink stays available as a configurable cursor style."""
    style = make_style("blink")
    assert isinstance(style, Style)
    assert style.get_attrs_for_style_str("class:under_cursor").blink


def test_make_style_rejects_garbage():
    """Unparseable style strings raise so config can fall back."""
    with pytest.raises(ValueError):
        make_style("blnik")
