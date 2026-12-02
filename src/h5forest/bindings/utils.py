"""A submodule containing utility functions for H5Forest bindings."""

import threading

from prompt_toolkit.document import Document

from h5forest.errors import error_handler
from h5forest.utils import WaitIndicator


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


def after_range(app, plotter, thread_attr, range_name, then):
    """Call ``then()`` on the UI thread once a min/max calculation is done.

    If the calculation is still running, wait for it in a worker thread (with
    a spinner) rather than blocking the UI. If it failed, its error is
    reported and ``then`` is not called. Either way the finished thread is
    cleared, so selecting another dataset can retry.
    """
    thread = getattr(plotter, thread_attr)

    def finished(ok):
        # A newer selection may have replaced the thread meanwhile
        """Clear the finished range thread and continue (UI thread)."""
        if getattr(plotter, thread_attr) is thread:
            setattr(plotter, thread_attr, None)
        if ok:
            then()

    if thread is None:
        then()
        return

    @error_handler
    def wait():
        """Wait for the range thread with a spinner, then resume on the UI."""
        ok = False
        try:
            with WaitIndicator(app, f"Computing {range_name}..."):
                thread.join()  # re-raises the worker's error
            ok = True
        finally:
            app.call_in_ui(error_handler(finished), ok)

    threading.Thread(target=wait, daemon=True).start()


def toggle_scale(
    app,
    plotter,
    content,
    row,
    label,
    axis,
    thread_attr,
    range_name,
    select_hint,
    check_log=True,
):
    """Toggle a "<label>: linear/log" row of a plot config panel.

    Args:
        app (H5Forest): The application.
        plotter (Plotter): The plotter owning the panel.
        content (TextArea): The panel.
        row (int): The row holding the scale.
        label (str): The row's key, e.g. "x-scale".
        axis (str): Which ``<axis>_min``/``<axis>_max`` range applies.
        thread_attr (str): The plotter thread computing that range.
        range_name (str): How to describe the range in messages.
        select_hint (str): What to select if the range is missing.
        check_log (bool): Refuse log scale for non-positive data.
    """
    after_range(
        app,
        plotter,
        thread_attr,
        range_name,
        lambda: _toggle_scale_now(
            app,
            plotter,
            content,
            row,
            label,
            axis,
            range_name,
            select_hint,
            check_log,
        ),
    )


def _toggle_scale_now(
    app, plotter, content, row, label, axis, range_name, select_hint, check_log
):
    """Toggle the scale row once the data range is known (UI thread)."""
    vmin = getattr(plotter, f"{axis}_min")
    if vmin is None or getattr(plotter, f"{axis}_max") is None:
        app.print(
            f"Cannot toggle {label}: {range_name} not yet computed. "
            f"Please select {select_hint}"
        )
        return

    split_text = content.text.split("\n")
    current = split_text[row].split(": ")[1].strip()
    new_scale = "log" if current == "linear" else "linear"

    if check_log and new_scale == "log" and vmin <= 0:
        app.print(
            f"Cannot use log scale on {label[0]}-axis: data contains "
            f"{'zero' if vmin == 0 else 'negative'} values (min = {vmin})"
        )
        return

    split_text[row] = f"{label}:     {new_scale}"
    set_panel_text(app, plotter, content, "\n".join(split_text))


def edit_panel_entry(app, plotter, content):
    """Edit the config row under the cursor (scales toggle in place)."""
    current_row = content.document.cursor_position_row
    current_pos = content.document.cursor_position
    key, _, value = plotter.get_row(current_row).partition(": ")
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

    def edit_callback():
        """Store the user's new value and return to the panel."""
        app.shift_focus(content)
        write(app.user_input.strip())

    app.input(key, edit_callback)


def select_dataset(app, assign, content, then=None):
    """Assign the dataset under the cursor via ``assign(node, select)``.

    A 1D dataset is assigned whole, for a 2D dataset the user picks a
    column and for a 1D compound dataset a field (see ``prompt_select``).
    Anything else is refused. ``then`` (if given) is called once something
    has been assigned.
    """
    node = app.tree.get_current_node(app.current_row)
    if node.is_group:
        app.print(f"{node.path} is not a Dataset")
        return
    if node.ndim != 1 and (node.ndim != 2 or node.dtype.names):
        app.print(
            f"{node.path} is {node.ndim}D: only 1D datasets or a column "
            "of a 2D dataset can be selected"
        )
        return

    def done(select):
        # Data ranges are computed asynchronously in the background
        """Assign the chosen dataset (or column/field) to the panel."""
        content.text = assign(node, select)
        if then is not None:
            then()

    prompt_select(app, node, done)


def _is_numeric(dtype):
    """Return whether values of ``dtype`` can be used in statistics/plots."""
    return dtype.kind in "biufc"


def prompt_select(app, node, done):
    """Ask which part of the dataset ``node`` to use, then ``done(select)``.

    A compound dataset needs a field name, a 2D dataset a column index and
    anything else is used whole (``select`` is None). Non-numeric data and
    invalid answers are refused with a message.
    """
    fields = node.dtype.names
    if fields is None:
        if not _is_numeric(node.dtype):
            app.print(f"{node.path} is not numeric ({node.datatype})")
        elif node.ndim == 2:
            prompt_column(app, node, done)
        else:
            done(None)
        return

    def field_callback():
        """Pass on the chosen field, refusing unknown or non-numeric ones."""
        name = app.user_input.strip()
        if name not in fields:
            app.print(
                f"Invalid field '{name}': expected one of {', '.join(fields)}"
            )
        elif not _is_numeric(node.dtype[name]):
            app.print(
                f'{node.path}["{name}"] is not numeric ({node.dtype[name]})'
            )
        else:
            done(name)

    app.input(f"Field of {node.path} ({', '.join(fields)}):", field_callback)


def prompt_column(app, node, done):
    """Ask which column of the 2D dataset ``node`` to use.

    ``done(column)`` is called with a valid column, anything out of range
    is refused with a message.
    """
    ncols = node.shape[1]

    def column_callback():
        """Pass on the chosen column, refusing anything out of range."""
        text = app.user_input.strip()
        if not (text.isdecimal() and int(text) < ncols):
            app.print(
                f"Invalid column '{text}': expected an integer "
                f"from 0 to {ncols - 1}"
            )
            return
        done(int(text))

    app.input(f"Column of {node.path} (0-{ncols - 1}):", column_callback)
