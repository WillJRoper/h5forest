"""Escape sequences for showing images with the kitty graphics protocol.

The image is sent in-band (base64 in the terminal's byte stream, so it also
works over SSH) and placed with Unicode placeholders: ordinary text cells
whose foreground colour names the image and whose combining marks give the
row and column each cell shows. prompt_toolkit can lay those cells out like
any other text.

Inside tmux the escapes are wrapped so that tmux passes them through to the
terminal (which needs ``set -g allow-passthrough on`` in tmux); the
placeholder cells are plain text to tmux and need nothing special.

See https://sw.kovidgoyal.net/kitty/graphics-protocol/.
"""

import base64
import os
import struct
import sys

# The character a terminal replaces with a cell of the image
PLACEHOLDER = "\U0010eeee"

# The combining marks that number rows and columns, in order (from kitty's
# gen/rowcolumn-diacritics.txt). An image can span at most this many cells
# in either direction.
DIACRITICS = tuple(
    chr(int(code, 16))
    for code in """
0305 030D 030E 0310 0312 033D 033E 033F 0346 034A 034B 034C 0350 0351 0352
0357 035B 0363 0364 0365 0366 0367 0368 0369 036A 036B 036C 036D 036E 036F
0483 0484 0485 0486 0487 0592 0593 0594 0595 0597 0598 0599 059C 059D 059E
059F 05A0 05A1 05A8 05A9 05AB 05AC 05AF 05C4 0610 0611 0612 0613 0614 0615
0616 0617 0657 0658 0659 065A 065B 065D 065E 06D6 06D7 06D8 06D9 06DA 06DB
06DC 06DF 06E0 06E1 06E2 06E4 06E7 06E8 06EB 06EC 0730 0732 0733 0735 0736
073A 073D 073F 0740 0741 0743 0745 0747 0749 074A 07EB 07EC 07ED 07EE 07EF
07F0 07F1 07F3 0816 0817 0818 0819 081B 081C 081D 081E 081F 0820 0821 0822
0823 0825 0826 0827 0829 082A 082B 082C 082D 0951 0953 0954 0F82 0F83 0F86
0F87 135D 135E 135F 17DD 193A 1A17 1A75 1A76 1A77 1A78 1A79 1A7A 1A7B 1A7C
1B6B 1B6D 1B6E 1B6F 1B70 1B71 1B72 1B73 1CD0 1CD1 1CD2 1CDA 1CDB 1CE0 1DC0
1DC1 1DC3 1DC4 1DC5 1DC6 1DC7 1DC8 1DC9 1DCB 1DCC 1DD1 1DD2 1DD3 1DD4 1DD5
1DD6 1DD7 1DD8 1DD9 1DDA 1DDB 1DDC 1DDD 1DDE 1DDF 1DE0 1DE1 1DE2 1DE3 1DE4
1DE5 1DE6 1DFE 20D0 20D1 20D4 20D5 20D6 20D7 20DB 20DC 20E1 20E7 20E9 20F0
2CEF 2CF0 2CF1 2DE0 2DE1 2DE2 2DE3 2DE4 2DE5 2DE6 2DE7 2DE8 2DE9 2DEA 2DEB
2DEC 2DED 2DEE 2DEF 2DF0 2DF1 2DF2 2DF3 2DF4 2DF5 2DF6 2DF7 2DF8 2DF9 2DFA
2DFB 2DFC 2DFD 2DFE 2DFF A66F A67C A67D A6F0 A6F1 A8E0 A8E1 A8E2 A8E3 A8E4
A8E5 A8E6 A8E7 A8E8 A8E9 A8EA A8EB A8EC A8ED A8EE A8EF A8F0 A8F1 AAB0 AAB2
AAB3 AAB7 AAB8 AABE AABF AAC1 FE20 FE21 FE22 FE23 FE24 FE25 FE26 10A0F
10A38 1D185 1D186 1D187 1D188 1D189 1D1AA 1D1AB 1D1AC 1D1AD 1D242 1D243
1D244
""".split()
)
MAX_CELLS = len(DIACRITICS)

# Image ids travel in a 24-bit foreground colour
MAX_IMAGE_ID = 0xFFFFFF

# Largest base64 payload the protocol allows in one escape sequence
CHUNK_SIZE = 4096

# Cell size to assume when the terminal does not report its pixel size
DEFAULT_CELL_PIXELS = (10, 20)


def _command(keys, payload=""):
    """Return one graphics escape sequence, wrapped if inside tmux."""
    escape = f"\x1b_G{keys};{payload}\x1b\\"
    if os.environ.get("TMUX"):
        # tmux's passthrough sequence, with the escapes inside it doubled
        escape = escape.replace("\x1b", "\x1b\x1b")
        return f"\x1bPtmux;{escape}\x1b\\"
    return escape


def transmit(png, image_id, cols, rows):
    """Return the escapes that send a PNG to be shown through placeholders.

    Nothing is drawn until placeholder cells for ``image_id`` are on screen
    (see `placeholders`). The terminal is told not to reply.

    Args:
        png (bytes):
            The PNG file contents.
        image_id (int):
            The id to give the image, from 1 to ``MAX_IMAGE_ID``.
        cols (int):
            The number of columns the image spans.
        rows (int):
            The number of rows the image spans.
    """
    data = base64.standard_b64encode(png).decode("ascii")
    chunks = [
        data[i : i + CHUNK_SIZE] for i in range(0, len(data), CHUNK_SIZE)
    ] or [""]
    first = f"a=T,U=1,f=100,i={image_id},c={cols},r={rows},q=2,"
    last = len(chunks) - 1
    return "".join(
        _command(f"{first if n == 0 else ''}m={int(n < last)}", chunk)
        for n, chunk in enumerate(chunks)
    )


def delete(image_id):
    """Return the escape that removes an image and frees its memory."""
    return _command(f"a=d,d=I,i={image_id},q=2")


def placeholders(image_id, cols, rows):
    """Return ANSI text of placeholder cells showing an image.

    Every cell carries its row and column, so the image survives a renderer
    that only rewrites the cells that changed.

    Args:
        image_id (int):
            The id the image was transmitted with.
        cols (int):
            The number of columns, at most ``MAX_CELLS``.
        rows (int):
            The number of rows, at most ``MAX_CELLS``.
    """
    colour = (
        f"\x1b[38;2;{image_id >> 16 & 255};{image_id >> 8 & 255};"
        f"{image_id & 255}m"
    )
    return "\n".join(
        colour
        + "".join(PLACEHOLDER + row + column for column in DIACRITICS[:cols])
        + "\x1b[0m"
        for row in DIACRITICS[:rows]
    )


def cell_pixels():
    """Return the (width, height) of a terminal cell in pixels.

    Falls back to ``DEFAULT_CELL_PIXELS`` where the terminal does not say
    (or cannot be asked, e.g. on Windows or when output is not a terminal).
    """
    try:
        import fcntl
        import termios

        rows, cols, width, height = struct.unpack(
            "HHHH",
            # The real terminal: sys.stdout is silenced while the UI runs
            fcntl.ioctl(
                sys.__stdout__.fileno(), termios.TIOCGWINSZ, b"\0" * 8
            ),
        )
    except (ImportError, OSError, ValueError, AttributeError):
        return DEFAULT_CELL_PIXELS
    if not (rows and cols and width and height):
        return DEFAULT_CELL_PIXELS
    return width / cols, height / rows
