"""A submodule containing utility functions for H5Forest bindings."""

from prompt_toolkit.document import Document

from h5forest.node import escape_controls


def translate_key_label(key: str) -> str:
    """Translate a prompt_toolkit key name to a nice display label.

    This function converts lower-case prompt_toolkit key identifiers into
    human-readable labels suitable for display in the UI. Single letter keys
    are left unchanged, while special keys get capitalized or formatted nicely.

    Args:
        key: A prompt_toolkit key identifier (e.g., "enter", "escape", "c-c").

    Returns:
        str: A nicely formatted label for display (e.g., "Enter", "ESC",
            "Ctrl+C")

    Examples:
        >>> translate_key_label("a")
        'a'
        >>> translate_key_label("enter")
        'Enter'
        >>> translate_key_label("escape")
        'ESC'
        >>> translate_key_label("c-c")
        'Ctrl+C'
        >>> translate_key_label("up")
        '↑'
    """
    # Mapping of prompt_toolkit key names to display labels
    key_translations = {
        # Special keys
        "enter": "Enter",
        "escape": "ESC",
        "tab": "Tab",
        "s-tab": "Shift+Tab",
        "space": "Space",
        "backspace": "⌫",
        "delete": "Del",
        # Arrow keys
        "up": "↑",
        "down": "↓",
        "left": "←",
        "right": "→",
        # Navigation keys
        "home": "Home",
        "end": "End",
        "pageup": "PgUp",
        "pagedown": "PgDn",
        # Function keys
        **{f"f{i}": f"F{i}" for i in range(1, 13)},
    }

    # Check if it's already in the translation map
    if key in key_translations:
        return key_translations[key]

    # Handle control keys (c-x format)
    if key.startswith("c-") and len(key) == 3:
        letter = key[2].upper()
        return f"Ctrl+{letter}"

    # Handle alt keys (a-x or m-x format)
    if (key.startswith("a-") or key.startswith("m-")) and len(key) == 3:
        letter = key[2].upper()
        return f"Alt+{letter}"

    # Handle shift keys (s-x format) for letters
    if key.startswith("s-") and len(key) == 3:
        letter = key[2].upper()
        return f"Shift+{letter}"

    # Single letter or number keys remain unchanged
    if len(key) == 1:
        return key

    # For anything else, just capitalize the first letter
    return key.capitalize()


# ---------------------------------------------------------------------------
# Helpers shared by the scatter (plot_funcs) and histogram (hist_funcs)
# configuration panels. Each panel is a TextArea of "key:   value" rows that
# mirrors ``plotter.plot_text``.
# ---------------------------------------------------------------------------


def set_panel_text(app, plotter, content, text, cursor=None):
    """Show new config text in a panel and keep the plotter in sync."""
    content.text = text
    if cursor is not None:
        # Put the cursor back where it was (clamped, the text may be shorter)
        content.document = Document(
            text=text, cursor_position=min(cursor, len(text))
        )
    plotter.plot_text = text
    app.app.invalidate()


def edit_panel_entry(app, plotter, content):
    """Edit the config row under the cursor (scales toggle in place)."""
    current_row = content.document.cursor_position_row
    current_pos = content.document.cursor_position
    key, _, value = plotter.get_row(current_row).partition(": ")
    # The blank line after the last row has nothing to edit
    if not key:
        return
    split_text = content.text.split("\n")

    def write(new_value):
        """Replace the edited row's value and redraw the panel."""
        split_text[current_row] = f"{key}:  ".ljust(13) + new_value
        set_panel_text(
            app, plotter, content, "\n".join(split_text), cursor=current_pos
        )

    # Scales only have two values, so toggle rather than prompt
    if "scale" in key:
        write("log" if value.strip() == "linear" else "linear")
        return

    # The same goes for showing counts or a density
    if key == "y-values":
        write("density" if value.strip() == "counts" else "counts")
        return

    def edit_callback():
        """Store the user's new value and return to the panel."""
        app.shift_focus(content)
        # An empty answer keeps the current value rather than blanking it
        write(app.user_input.strip() or value.strip())

    app.input(key, edit_callback)


def select_dataset(app, assign, content, then=None):
    """Assign the dataset under the cursor via ``assign(node, select)``.

    A 1D dataset is assigned whole, for a 2D dataset the user picks a
    column and for a 1D compound dataset a field (see ``prompt_select``).
    Anything else is refused. ``then`` (if given) is called once something
    has been assigned.
    """
    node = app.tree.get_current_node(app.current_row)
    if refuse_non_values(app, node):
        return
    if node.ndim != 1 and (node.ndim != 2 or node.dtype.names):
        app.print(
            f"{escape_controls(node.path)} is {node.ndim}D: only 1D "
            "datasets or a column of a 2D dataset can be selected"
        )
        return

    def done(select):
        """Assign the chosen dataset (or column/field) to the panel."""
        content.text = assign(node, select)
        if then is not None:
            then()

    prompt_select(app, node, done)


def refuse_non_values(app, node):
    """Report and return True if ``node`` has no values to work with."""
    if node.is_group:
        app.print(f"{escape_controls(node.path)} is not a Dataset")
    elif node.shape is None:
        app.print(
            f"{escape_controls(node.path)} is empty (it has no dataspace)"
        )
    elif getattr(node, "in_special_file", False) is True:
        app.print(
            f"{escape_controls(node.path)} stores its data in a file that "
            "is not a regular file (e.g. a pipe), which cannot be read"
        )
    elif node.datatype == "unsupported HDF5 type":
        app.print(
            f"{escape_controls(node.path)} has a datatype h5forest cannot read"
        )
    else:
        return False
    return True


def _is_numeric(dtype):
    """Return whether values of ``dtype`` can be used in statistics/plots."""
    # Not complex: statistics and plots would need to pick a part
    return dtype.kind in "biuf"


def prompt_select(app, node, done):
    """Ask which part of the dataset ``node`` to use, then ``done(select)``.

    A compound dataset needs a field name, a 2D dataset a column index and
    anything else is used whole (``select`` is None). Non-numeric data and
    invalid answers are refused with a message.
    """
    fields = node.dtype.names
    if fields is None:
        if not _is_numeric(node.dtype):
            path = escape_controls(node.path)
            app.print(f"{path} is not numeric ({node.datatype})")
        elif node.ndim == 2:
            prompt_column(app, node, done)
        else:
            done(None)
        return

    def field_callback():
        """Pass on the chosen field, refusing unknown or non-numeric ones."""
        # The field as typed, or as shown (control characters escaped),
        # with or without surrounding spaces
        typed = {app.user_input, app.user_input.strip()}
        # Exactly as typed first (fields "a" and " a" both exist)
        name = next(
            (f for f in fields if f == app.user_input),
            next((f for f in fields if typed & {f, escape_controls(f)}), None),
        )
        if name is None:
            app.print(
                f"Invalid field '{escape_controls(app.user_input.strip())}':"
                f" expected one of {shown}"
            )
        elif not _is_numeric(node.dtype[name]):
            path = escape_controls(node.path)
            app.print(
                f'{path}["{escape_controls(name)}"] is not numeric '
                f"({node.dtype[name]})"
            )
        else:
            done(name)

    shown = ", ".join(escape_controls(field) for field in fields)
    app.input(
        f"Field of {escape_controls(node.path)} ({shown}):", field_callback
    )


def prompt_column(app, node, done):
    """Ask which column of the 2D dataset ``node`` to use.

    ``done(column)`` is called with a valid column, anything out of range
    is refused with a message.
    """
    ncols = node.shape[1]

    def column_callback():
        """Pass on the chosen column, refusing anything out of range."""
        text = app.user_input.strip()
        if not (text.isascii() and text.isdecimal() and int(text) < ncols):
            app.print(
                f"Invalid column '{text}': expected an integer "
                f"from 0 to {ncols - 1}"
            )
            return
        done(int(text))

    app.input(
        f"Column of {escape_controls(node.path)} (0-{ncols - 1}):",
        column_callback,
    )
