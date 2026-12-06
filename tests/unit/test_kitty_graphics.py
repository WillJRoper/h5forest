"""Tests for the kitty graphics protocol helpers."""

import base64
import re
import struct
import sys
import unicodedata

import pytest

from h5forest import kitty_graphics

COMMAND = re.compile(r"\x1b_G([^;]*);([^\x1b]*)\x1b\\")


class TestDiacritics:
    """Test the row/column numbering marks."""

    def test_table_is_the_published_one(self):
        """The table has kitty's 297 distinct combining marks, in order."""
        assert (
            len(kitty_graphics.DIACRITICS) == kitty_graphics.MAX_CELLS == 297
        )
        assert len(set(kitty_graphics.DIACRITICS)) == 297
        assert all(unicodedata.combining(c) for c in kitty_graphics.DIACRITICS)
        assert kitty_graphics.DIACRITICS[:3] == ("̅", "̍", "̎")
        assert kitty_graphics.DIACRITICS[-1] == "\U0001d244"


class TestTransmit:
    """Test sending an image."""

    def test_small_image_is_one_command(self):
        """A small PNG fits in one escape that says no more data follows."""
        out = kitty_graphics.transmit(b"png", 7, 40, 10)

        assert COMMAND.findall(out) == [
            ("a=T,U=1,f=100,i=7,c=40,r=10,q=2,m=0", "cG5n")
        ]
        assert COMMAND.sub("", out) == ""

    def test_large_image_is_chunked(self):
        """Payloads over the chunk size are split and flagged as partial."""
        png = bytes(range(256)) * 40

        commands = COMMAND.findall(kitty_graphics.transmit(png, 1, 2, 3))

        assert [keys for keys, _ in commands] == [
            "a=T,U=1,f=100,i=1,c=2,r=3,q=2,m=1",
            "m=1",
            "m=1",
            "m=0",
        ]
        assert all(
            len(data) <= kitty_graphics.CHUNK_SIZE for _, data in commands
        )
        payload = "".join(data for _, data in commands)
        assert base64.standard_b64decode(payload) == png

    def test_empty_image_still_ends_the_transfer(self):
        """No data still gives one complete command."""
        assert len(COMMAND.findall(kitty_graphics.transmit(b"", 1, 1, 1))) == 1


class TestDelete:
    """Test removing an image."""

    def test_delete_frees_the_image_quietly(self):
        """The image and its data are deleted without a reply."""
        assert kitty_graphics.delete(9) == "\x1b_Ga=d,d=I,i=9,q=2;\x1b\\"


class TestTmux:
    """Test passing the escapes through tmux."""

    @pytest.fixture(autouse=True)
    def inside_tmux(self, monkeypatch):
        """Pretend to run inside tmux."""
        monkeypatch.setenv("TMUX", "/tmp/tmux-501/default,123,0")

    def test_delete_is_wrapped_for_passthrough(self):
        """The escape is wrapped and the escapes inside it are doubled."""
        assert kitty_graphics.delete(9) == (
            "\x1bPtmux;\x1b\x1b_Ga=d,d=I,i=9,q=2;\x1b\x1b\\\x1b\\"
        )

    def test_every_chunk_is_wrapped_on_its_own(self):
        """tmux needs each escape of a chunked image wrapped separately."""
        png = bytes(range(256)) * 40

        out = kitty_graphics.transmit(png, 1, 2, 3)

        wrapped = re.findall(r"\x1bPtmux;(.*?)\x1b\\(?=\x1bPtmux;|$)", out)
        assert len(wrapped) == 4
        assert "".join(f"\x1bPtmux;{w}\x1b\\" for w in wrapped) == out
        commands = COMMAND.findall(
            "".join(wrapped).replace("\x1b\x1b", "\x1b")
        )
        assert [keys for keys, _ in commands][1:] == ["m=1", "m=1", "m=0"]
        payload = "".join(data for _, data in commands)
        assert base64.standard_b64decode(payload) == png

    def test_placeholders_are_not_wrapped(self):
        """The cells are ordinary text, which tmux already handles."""
        assert "tmux" not in kitty_graphics.placeholders(1, 2, 2)


class TestPlaceholders:
    """Test the text cells that show an image."""

    def test_grid_numbers_every_cell(self):
        """Each cell is the placeholder plus its row and column marks."""
        d = kitty_graphics.DIACRITICS
        p = kitty_graphics.PLACEHOLDER

        lines = kitty_graphics.placeholders(1, 2, 2).split("\n")

        assert lines == [
            f"\x1b[38;2;0;0;1m{p}{d[0]}{d[0]}{p}{d[0]}{d[1]}\x1b[0m",
            f"\x1b[38;2;0;0;1m{p}{d[1]}{d[0]}{p}{d[1]}{d[1]}\x1b[0m",
        ]

    def test_image_id_is_the_foreground_colour(self):
        """All 24 bits of the id are spread over red, green and blue."""
        text = kitty_graphics.placeholders(0x0A0B0C, 1, 1)

        assert text.startswith("\x1b[38;2;10;11;12m")

    def test_grid_stops_at_the_numbering_limit(self):
        """A pane larger than the table gets the largest possible image."""
        lines = kitty_graphics.placeholders(1, 400, 300).split("\n")

        assert len(lines) == kitty_graphics.MAX_CELLS
        assert (
            lines[0].count(kitty_graphics.PLACEHOLDER)
            == kitty_graphics.MAX_CELLS
        )

    def test_cells_are_one_column_wide_to_prompt_toolkit(self):
        """The layout must count a numbered cell as a single column."""
        from prompt_toolkit.utils import get_cwidth

        cell = (
            kitty_graphics.PLACEHOLDER
            + kitty_graphics.DIACRITICS[5]
            + kitty_graphics.DIACRITICS[9]
        )

        assert get_cwidth(cell) == 1


class TestCellPixels:
    """Test asking the terminal for its cell size."""

    def test_falls_back_when_output_is_not_a_terminal(self, monkeypatch):
        """A stream without a terminal behind it gives the default."""
        import io

        monkeypatch.setattr(sys, "__stdout__", io.StringIO())

        assert (
            kitty_graphics.cell_pixels() == kitty_graphics.DEFAULT_CELL_PIXELS
        )

    def test_reads_the_reported_size(self, monkeypatch):
        """The window's pixel size is divided by its size in cells."""
        import io

        fcntl = pytest.importorskip("fcntl")
        # sys.stdout is silenced while the UI runs: the terminal is asked
        monkeypatch.setattr(sys, "stdout", io.StringIO())
        monkeypatch.setattr(
            fcntl,
            "ioctl",
            lambda *args: struct.pack("HHHH", 50, 200, 3200, 1700),
        )

        assert kitty_graphics.cell_pixels() == (16, 34)

    def test_falls_back_when_pixels_are_not_reported(self, monkeypatch):
        """Terminals that report zero pixels give the default."""
        fcntl = pytest.importorskip("fcntl")
        monkeypatch.setattr(sys, "stdout", sys.__stdout__)
        monkeypatch.setattr(
            fcntl, "ioctl", lambda *args: struct.pack("HHHH", 50, 200, 0, 0)
        )

        assert (
            kitty_graphics.cell_pixels() == kitty_graphics.DEFAULT_CELL_PIXELS
        )
