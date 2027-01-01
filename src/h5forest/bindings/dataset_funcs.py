"""A submodule containing the dataset mode keybindings for H5Forest.

This module contains the keybindings for the dataset mode. The dataset
mode allows the user to interact with the dataset, such as viewing the
values, getting the minimum and maximum, mean, and standard deviation.
The functions in this module should not be called directly, but are
intended to be used by the main application.
"""

import json
import os

import h5py
import numpy as np

from h5forest.bindings.normal_funcs import copy_and_report
from h5forest.bindings.utils import (
    _is_numeric,
    prompt_select,
    refuse_non_values,
)
from h5forest.dataset_prompts import prompt_for_dataset_operation
from h5forest.errors import PluginError, error_handler, handle_plugins
from h5forest.node import escape_controls, selection_label
from h5forest.progress import start_worker
from h5forest.utils import get_window_size, parse_index, start_dir


@error_handler
def show_values(event):
    """
    Show the values of a dataset.

    This will truncate the value list if the array is large so as not
    to flood memory.
    """
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    # Get the node under the cursor
    node = app.tree.get_current_node(app.current_row)

    # Exit if the node is not a Dataset
    if refuse_non_values(app, node):
        return

    # Back to Normal mode first, so a failed read does not leave the user
    # in Dataset mode
    app.return_to_normal_mode()

    # Get the value string
    text = node.get_value_text()

    app.value_title.update_title(f"Values: {escape_controls(node.path)}")

    # Update the text
    app.values_content.text = text

    # Flag that there are values to show
    app.flag_values_visible = True


@error_handler
def show_values_in_range(event):
    """Show the values of a dataset in an index range."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    # Get the node under the cursor
    node = app.tree.get_current_node(app.current_row)

    # Exit if the node is not a Dataset
    if refuse_non_values(app, node):
        return

    def values_in_range_callback():
        """Parse the index expression from the user input."""
        try:
            index = parse_index(app.user_input, node.shape)
        except ValueError as e:
            # Pasted control characters would break the message line
            app.print(
                escape_controls(f"Invalid index ({app.user_input}): {e}")
            )

            # Exit this attempt gracefully
            app.default_focus()
            app.return_to_normal_mode()
            return

        # Return focus to the tree, and to Normal mode even if the read
        # fails
        app.default_focus()
        app.return_to_normal_mode()

        # Get the value string
        text = node.get_value_text(index=index)

        app.value_title.update_title(f"Values: {escape_controls(node.path)}")

        # Update the text
        app.values_content.text = text

        # Flag that there are values to show
        app.flag_values_visible = True

    # Get the indices from the user
    app.input(
        "Enter an index, e.g. [100:200, 0] or [::10]:",
        values_in_range_callback,
    )


@error_handler
def show_heatmap(event, log=False):
    """Show a 2D numeric dataset or a 2D selection of a higher-rank one."""
    from h5forest.h5_forest import H5Forest

    app = H5Forest()
    node = app.tree.get_current_node(app.current_row)
    if refuse_non_values(app, node):
        return

    path = escape_controls(node.path)
    if not _is_numeric(node.dtype):
        app.print(f"{path} is not numeric ({node.datatype})")
        return
    ndim = len(node.shape)
    if ndim < 2:
        app.print(f"{path} needs at least two dimensions for a heatmap")
        return

    plotter = app.heatmap_plotter
    if plotter.busy:
        app.print("Still generating the previous plot, please wait")
        return

    def draw(index):
        """Restore normal focus before handing the selection to the plotter."""
        app.default_focus()
        app.return_to_normal_mode()
        # A plot may have started while the selection prompt was open.
        if plotter.busy:
            app.print("Still generating the previous plot, please wait")
            return
        height, width = get_window_size()
        plotter.plot_and_show((node, index, width, height, log))

    if ndim == 2:
        draw((slice(None), slice(None)))
        return

    def selection_callback():
        """Parse and validate the selection before starting a worker."""
        try:
            index = parse_index(app.user_input, node.shape)
            # Omitted trailing axes are full slices, as in parse_index.
            index += (slice(None),) * (ndim - len(index))
            if sum(isinstance(part, slice) for part in index) != 2:
                raise ValueError("select exactly two axes for a heatmap")
        except ValueError as e:
            app.default_focus()
            app.return_to_normal_mode()
            app.print(
                escape_controls(f"Invalid index ({app.user_input}): {e}")
            )
            return
        draw(index)

    app.input(
        "Enter a 2D selection, e.g. [0, :, :] for a 3D dataset:",
        selection_callback,
    )


def show_heatmap_log(event):
    """Show a heatmap with a logarithmic colour scale."""
    show_heatmap(event, log=True)


@error_handler
def close_values(event):
    """Close the value pane."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    # Focus must not stay on the pane being hidden
    if app.app.layout.has_focus(app.values_content):
        app.default_focus()
    app.flag_values_visible = False
    app.values_content.text = ""

    # Exit values mode
    app.return_to_normal_mode()


def _leave_dataset_mode(app):
    """Return to normal mode, unless the user already moved on elsewhere.

    A prompt the user has open (e.g. for another summary) is left alone:
    leaving the mode would clear its flag and leave it unanswerable.
    """
    if app._flag_dataset_mode and not app._prompt_active():
        app.return_to_normal_mode()


def _run_statistic(compute, describe):
    """Compute a statistic of the dataset under the cursor in the background.

    The user is first asked for a column or field if needed (see
    ``prompt_select``).

    Args:
        compute (callable): Called as ``compute(node, use_chunks, select)``.
        describe (callable): Turns the result into the message text.
    """
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    # Get the node under the cursor
    node = app.tree.get_current_node(app.current_row)

    # Exit if the node is not a Dataset
    if refuse_non_values(app, node):
        return

    def run_operation(use_chunks, select):
        """Run the computation after user confirmation."""
        label = selection_label(node.path, select)

        @error_handler
        def run_in_thread():
            """Compute the statistic off the UI thread and report it."""
            try:
                result = compute(node, use_chunks, select)
            finally:
                # Leave dataset mode, even after an error (routed to the UI
                # thread, before the report)
                app.call_in_ui(_leave_dataset_mode, app)
            app.print(f"{label}: {describe(result)}")

        # Start the operation in a new thread
        start_worker(run_in_thread)

    # Ask for a column/field if needed, then whether to read in chunks
    prompt_select(
        app,
        node,
        lambda select: prompt_for_dataset_operation(
            app, node, lambda use_chunks: run_operation(use_chunks, select)
        ),
    )


def _describe_summary(s):
    """Format the result of Node.get_summary as a compact message."""
    approx = "~" if s["approximate"] else ""
    s = dict(s)
    # float32/float16 data: show results at its precision, not with
    # float64 noise (0.10000000149011612 for a float32 0.1)
    low = s["min"]
    if isinstance(low, np.floating) and low.dtype.itemsize < 8:
        for key in ("min", "max", "mean", "std", "p5", "median", "p95"):
            if isinstance(s[key], (float, np.floating)):
                s[key] = type(low)(s[key])
    return (
        f"{s['count']} values\n"
        f"NaN = {s['nan']},  +inf = {s['+inf']},  -inf = {s['-inf']},  "
        f"zero = {s['zero']}\n"
        f"Min = {s['min']!s},  Max = {s['max']!s}\n"
        f"Mean = {s['mean']!s},  Std = {s['std']!s}\n"
        f"5% = {approx}{s['p5']!s},  Median = {approx}{s['median']!s},  "
        f"95% = {approx}{s['p95']!s}"
    )


@error_handler
def summary(event):
    """Show summary statistics of a dataset (one pass over the data)."""
    _run_statistic(
        lambda node, use_chunks, select: node.get_summary(
            use_chunks=use_chunks, select=select
        ),
        _describe_summary,
    )


# Refuse exports bigger than this: the selection is held in memory to write
EXPORT_LIMIT = 1024**3


@handle_plugins
def _read_selection(node, index):
    """Read ``node[index]`` (missing filters and read errors reported)."""
    with h5py.File(node.filepath, "r") as hdf:
        return hdf[node.h5path][index]


def _write_selection(app, node, index):
    """Write ``node[index]`` to the path the user just typed."""
    # normpath: ~ expands with / even on Windows, so tidy the separators
    path = os.path.normpath(os.path.expanduser(app.user_input.strip()))
    ext = os.path.splitext(path)[1].lower()
    ndim = len(np.broadcast_to(0, node.shape)[index].shape)
    if not app.user_input.strip():
        app.print("Export cancelled: no file name given")
    elif ext not in (".npy", ".csv", ".txt"):
        app.print(f"Cannot export to {path}: use .npy, .csv or .txt")
    elif ext != ".npy" and (
        node.dtype.names or not _is_numeric(node.dtype) or ndim not in (1, 2)
    ):
        app.print(
            f"Cannot write {escape_controls(node.path)} "
            f"({ndim}D {node.datatype}) as text: "
            "only 1D/2D numeric selections, use .npy instead"
        )
    else:
        # ponytail: read and written on the UI thread, bounded by
        # EXPORT_LIMIT; move to a worker if big exports feel sluggish
        try:
            data = _read_selection(node, index)
        except (ValueError, PluginError) as e:
            app.print(f"Error: {e}")
            app.return_to_normal_mode()
            return
        try:
            if ext == ".npy":
                # Through a file object, or np.save would append ".npy" to
                # a name ending ".NPY"
                with open(path, "wb") as f:
                    np.save(f, data)
            else:
                # The default float format would round large integers
                np.savetxt(
                    path,
                    data,
                    delimiter="," if ext == ".csv" else " ",
                    fmt="%d" if data.dtype.kind in "biu" else "%.18e",
                )
        except OSError as e:
            app.print(f"Error: cannot write {path}: {e.strerror or e}")
        except Exception as e:
            # e.g. object references, which cannot be saved: do not leave
            # a half written file behind
            if os.path.exists(path):
                os.remove(path)
            app.print(f"Error: cannot write {path}: {e}")
        else:
            app.print(f"Exported {np.size(data)} values to {path}")
    app.return_to_normal_mode()


@error_handler
def export_values(event):
    """Write (a selection of) the dataset under the cursor to a file."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    app = H5Forest()
    node = app.tree.get_current_node(app.current_row)
    if refuse_non_values(app, node):
        return

    def index_callback():
        """Check the selection, then ask where to write it."""
        text = app.user_input.strip()
        try:
            index = parse_index(text, node.shape) if text else ()
        except ValueError as e:
            app.print(escape_controls(f"Invalid index ({text}): {e}"))
            app.return_to_normal_mode()
            return

        # Size the selection on a zero-stride view without reading anything
        count = np.broadcast_to(0, node.shape)[index].size
        nbytes = count * node.dtype.itemsize
        if nbytes > EXPORT_LIMIT:
            app.print(
                f"Selection is {nbytes / 1024**3:.1f} GB, over the "
                f"{EXPORT_LIMIT / 1024**3:.0f} GB export limit: "
                "select fewer values"
            )
            app.return_to_normal_mode()
            return

        app.input(
            "Export to (.npy, .csv or .txt):",
            lambda: _write_selection(app, node, index),
            mini_buffer_text=os.path.join(
                start_dir(), f"{escape_controls(node.name)}.npy"
            ),
        )

    app.input(
        "Index to export, e.g. [100:200, 0] (empty for everything):",
        index_callback,
    )


@error_handler
def copy_snippet(event):
    """Copy an h5py snippet reading the dataset under the cursor."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    app = H5Forest()
    node = app.tree.get_current_node(app.current_row)
    if node.is_group:
        app.print(f"{escape_controls(node.path)} is not a Dataset")
        return

    # json.dumps quotes and escapes (e.g. Windows backslashes) validly for
    # Python too; not ensure_ascii, which splits an emoji into surrogates
    key = "/" + node.path.lstrip("/")
    # A name that is not valid UTF-8 can only be opened by its raw bytes
    literal = (
        repr(node.h5path)
        if isinstance(node.h5path, bytes)
        else json.dumps(key, ensure_ascii=False)
    )
    path = os.path.abspath(node.filepath)
    try:
        path.encode("utf-8")
        path = json.dumps(path, ensure_ascii=False)
    except UnicodeEncodeError:
        # A file name that is not valid UTF-8 (Linux) opens by its bytes
        path = repr(os.fsencode(path))
    snippet = (
        "import h5py\n\n"
        f'with h5py.File({path}, "r") as f:\n'
        f"    data = f[{literal}][...]\n"
    )
    copy_and_report(
        app, snippet, event.app.output, f"a snippet for {escape_controls(key)}"
    )
    app.return_to_normal_mode()
