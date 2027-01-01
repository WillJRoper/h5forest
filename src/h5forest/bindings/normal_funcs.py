"""A submodule defining the normal mode functions for H5Forest bindings.

These functions are bound to keys in the H5KeyBindings defined in
h5forest.bindings. They implement the behavior of normal mode, such as
exiting the app, entering leader modes, expanding/collapsing attributes,
searching, restoring the tree, and copying keys to the clipboard.
"""

import base64
import platform
import subprocess

from prompt_toolkit.document import Document

from h5forest.errors import error_handler
from h5forest.node import escape_controls


def exit_app(event):
    """Exit the app."""
    event.app.exit()


def goto_leader_mode(event):
    """Enter goto mode."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    app._flag_normal_mode = False
    app._flag_jump_mode = True


def dataset_leader_mode(event):
    """Enter dataset mode."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    app._flag_normal_mode = False
    app._flag_dataset_mode = True


def window_leader_mode(event):
    """Enter window mode."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    app._flag_normal_mode = False
    app._flag_window_mode = True


def plotting_leader_mode(event):
    """Enter plotting mode."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    app._flag_normal_mode = False
    app._flag_plotting_mode = True


def hist_leader_mode(event):
    """Enter hist mode."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    app._flag_normal_mode = False
    app._flag_hist_mode = True


@error_handler
def exit_leader_mode(event):
    """Exit leader mode."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    app.return_to_normal_mode()
    app.default_focus()
    event.app.invalidate()


def _show_help_page(app, index):
    """Show a page of the help overlay (wrapping around the ends)."""
    from h5forest.help_page import HELP_PAGES, layout_page

    app.help_page = index % len(HELP_PAGES)
    sections = app.bindings.get_help_sections()
    names = HELP_PAGES[app.help_page][1]
    lines = layout_page(
        [(name, sections[name]) for name in names if name in sections],
        app.help_width(),
    )
    app.help_lexer.lines = lines
    app.help_content.text = "\n".join(
        "".join(text for _, text in line) for line in lines
    )
    app.help_content.buffer.cursor_position = 0


@error_handler
def show_help(event):
    """Open the help overlay listing every mode's key bindings."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest
    from h5forest.help_page import HELP_PAGES

    app = H5Forest()
    # Opened from a mode, the overlay starts at the page with its keys
    section = next(
        (
            name
            for flag, name in (
                (app.flag_jump_mode, "Goto"),
                (app.flag_dataset_mode, "Dataset"),
                (app.flag_window_mode, "Window"),
                (app.flag_plotting_mode, "Plot"),
                (app.flag_hist_mode, "Histogram"),
            )
            if flag
        ),
        "Normal",
    )
    # Opened from a leader mode, closing the help lands back in normal mode
    app.return_to_normal_mode()
    _show_help_page(
        app, next(i for i, (_, s) in enumerate(HELP_PAGES) if section in s)
    )
    app.flag_help_visible = True
    app.shift_focus(app.help_content)


@error_handler
def next_help_page(event):
    """Show the next page of the help overlay."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    app = H5Forest()
    _show_help_page(app, app.help_page + 1)


@error_handler
def prev_help_page(event):
    """Show the previous page of the help overlay."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    app = H5Forest()
    _show_help_page(app, app.help_page - 1)


@error_handler
def close_help(event):
    """Close the help page and return to the tree."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    app = H5Forest()
    app.flag_help_visible = False
    app.default_focus()


@error_handler
def dismiss_message(event):
    """Clear the message shown in the mini buffer."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    H5Forest().print("")


@error_handler
def restore_tree_to_initial(event):
    """Restore the tree to initial state (as when app was opened)."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    # Clear any saved filtering state
    app.tree.original_tree_text = None
    app.tree.original_tree_text_split = None
    app.tree.original_nodes_by_row = None
    app.tree.matched_paths = set()
    app.tree.search_opened_nodes = []

    # Close all children of the root to collapse everything
    for child in app.tree.root.children:
        child.close_node()

    # Clear the root's children list (and invalidate any background load)
    app.tree.root.children = []
    app.tree.root.generation += 1

    # Reopen just the root level to restore initial state, loading any
    # children beyond the first batch in the background as at start-up
    app.tree.root.open_lazily()

    # Rebuild tree from root - shows tree as when first opened
    tree_text = app.tree.get_tree_text()

    # Update the display
    app.tree_buffer.set_document(
        Document(text=tree_text, cursor_position=0),
        bypass_readonly=True,
    )
    app.load_children_in_background(app.tree.root)

    # Invalidate to refresh display
    event.app.invalidate()


def _clipboard_commands():
    """Return the clipboard commands to try, in order, for this platform."""
    system = platform.system()
    if system == "Darwin":
        return [["pbcopy"]]
    if system == "Windows":
        return [["clip"]]
    # Linux and others: Wayland first, then the X11 tools
    return [
        ["wl-copy"],
        ["xclip", "-selection", "clipboard"],
        ["xsel", "--clipboard", "--input"],
    ]


def _encode_for(command, text):
    """Encode text the way the clipboard command expects."""
    # Windows' clip decodes stdin with the console code page unless given
    # UTF-16 with a byte order mark, which garbles non-ASCII names
    if command[0] == "clip":
        return b"\xff\xfe" + text.encode("utf-16-le")
    return text.encode("utf-8")


def copy_to_clipboard(text, output):
    """Copy text to the system clipboard.

    Tries the platform's clipboard tools in turn. If none work (none
    installed, no display, e.g. over SSH) falls back to OSC 52, an escape
    sequence asking the terminal itself to set the clipboard.

    Args:
        text (str): The text to copy.
        output: The prompt_toolkit output to write the escape sequence to.

    Returns:
        bool: True if a clipboard tool succeeded, False if we fell back to
            OSC 52 (which cannot report whether the terminal accepted it).
    """
    for command in _clipboard_commands():
        try:
            # Output goes to DEVNULL: xclip forks a process that keeps the
            # selection alive, and a pipe it inherited would block us forever
            result = subprocess.run(
                command,
                input=_encode_for(command, text),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=2,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if result.returncode == 0:
            return True

    payload = base64.b64encode(text.encode("utf-8")).decode("ascii")
    output.write_raw(f"\x1b]52;c;{payload}\x07")
    output.flush()
    return False


def copy_and_report(app, text, output, what):
    """Copy ``text`` to the clipboard and tell the user (``what`` names it)."""
    if copy_to_clipboard(text, output):
        app.print(f"Copied {what} into the clipboard")
    else:
        app.print(
            f"No clipboard tool worked, asked the terminal to copy "
            f"{what} (needs a terminal with OSC 52 support)"
        )


@error_handler
def copy_key(event):
    """Copy the HDF5 key of the current node to the clipboard."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    # Get the current node
    node = app.tree.get_current_node(app.current_row)

    # Get the HDF5 key path (without filename and leading slashes)
    hdf5_key = node.path.lstrip("/")
    if not hdf5_key:
        app.print("The root group has no key to copy")
        return

    copy_and_report(app, hdf5_key, event.app.output, escape_controls(hdf5_key))

    event.app.invalidate()
