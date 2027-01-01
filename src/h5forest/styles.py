"""The prompt_toolkit style used by the h5forest interface."""

from prompt_toolkit.styles import Style


def make_style(cursor_style="reverse"):
    """Build the application style.

    Args:
        cursor_style (str):
            prompt_toolkit style string for the row under the cursor.
    """
    return Style.from_dict(
        {
            "group": "bold",
            "under_cursor": cursor_style,
            # The help overlay: section headings, key caps and page tabs
            "help.heading": "bold underline",
            "help.key": "reverse bold",
            "help.tab.current": "reverse bold",
        }
    )
