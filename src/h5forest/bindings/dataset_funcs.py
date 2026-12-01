"""A submodule containing the dataset mode keybindings for H5Forest.

This module contains the keybindings for the dataset mode. The dataset
mode allows the user to interact with the dataset, such as viewing the
values, getting the minimum and maximum, mean, and standard deviation.
The functions in this module should not be called directly, but are
intended to be used by the main application.
"""

import threading

from h5forest.bindings.utils import prompt_column
from h5forest.dataset_prompts import prompt_for_dataset_operation
from h5forest.errors import error_handler
from h5forest.utils import parse_index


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
    if node.is_group:
        app.print(f"{node.path} is not a Dataset")
        return

    # Get the value string
    text = node.get_value_text()

    # Ensure there's something to draw
    if len(text) == 0:
        return

    app.value_title.update_title(f"Values: {node.path}")

    # Update the text
    app.values_content.text = text

    # Flag that there are values to show
    app.flag_values_visible = True

    # Exit values mode
    app.return_to_normal_mode()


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
    if node.is_group:
        app.print(f"{node.path} is not a Dataset")
        return

    def values_in_range_callback():
        """Parse the index expression from the user input."""
        try:
            index = parse_index(app.user_input, node.shape)
        except ValueError as e:
            app.print(f"Invalid index ({app.user_input}): {e}")

            # Exit this attempt gracefully
            app.default_focus()
            app.return_to_normal_mode()
            return

        # Return focus to the tree
        app.default_focus()

        # Get the value string
        text = node.get_value_text(index=index)

        # Ensure there's something to draw
        if len(text) == 0:
            return

        app.value_title.update_title(f"Values: {node.path}")

        # Update the text
        app.values_content.text = text

        # Flag that there are values to show
        app.flag_values_visible = True

        # Exit values mode
        app.return_to_normal_mode()

    # Get the indices from the user
    app.input(
        "Enter an index, e.g. [100:200, 0] or [::10]:",
        values_in_range_callback,
    )


@error_handler
def close_values(event):
    """Close the value pane."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    app.flag_values_visible = False
    app.values_content.text = ""

    # Exit values mode
    app.return_to_normal_mode()


def _leave_dataset_mode(app):
    """Return to normal mode, unless the user already moved on elsewhere."""
    if app._flag_dataset_mode:
        app.return_to_normal_mode()


def _run_statistic(compute, describe):
    """Compute a statistic of the dataset under the cursor in the background.

    For a 2D dataset the user is first asked which column to use.

    Args:
        compute (callable): Called as ``compute(node, use_chunks, column)``.
        describe (callable): Turns the result into the message text.
    """
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    # Get the node under the cursor
    node = app.tree.get_current_node(app.current_row)

    # Exit if the node is not a Dataset
    if node.is_group:
        app.print(f"{node.path} is not a Dataset")
        return

    def run_operation(use_chunks, column=None):
        """Run the computation after user confirmation."""
        label = node.path if column is None else f"{node.path}[:, {column}]"

        @error_handler
        def run_in_thread():
            result = compute(node, use_chunks, column)

            # Leave dataset mode and report (both are routed to the UI
            # thread, in order)
            app.call_in_ui(_leave_dataset_mode, app)
            app.print(f"{label}: {describe(result)}")

        # Start the operation in a new thread
        threading.Thread(target=run_in_thread, daemon=True).start()

    # Prompt user if needed (column first for 2D), then run operation
    if node.ndim == 2:
        prompt_column(
            app,
            node,
            lambda column: prompt_for_dataset_operation(
                app, node, lambda use_chunks: run_operation(use_chunks, column)
            ),
        )
    else:
        prompt_for_dataset_operation(app, node, run_operation)


@error_handler
def minimum_maximum(event):
    """Show the minimum and maximum values of a dataset."""
    _run_statistic(
        lambda node, use_chunks, column: node.get_min_max(use_chunks, column),
        lambda r: f"Minimum = {r[0]},  Maximum = {r[1]}",
    )


@error_handler
def mean(event):
    """Show the mean of a dataset."""
    _run_statistic(
        lambda node, use_chunks, column: node.get_mean(use_chunks, column),
        lambda r: f"Mean = {r}",
    )


@error_handler
def std(event):
    """Show the standard deviation of a dataset."""
    _run_statistic(
        lambda node, use_chunks, column: node.get_std(use_chunks, column),
        lambda r: f"Standard Deviation = {r}",
    )


def _describe_summary(s):
    """Format the result of Node.get_summary as a compact message."""
    approx = "~" if s["approximate"] else ""
    return (
        f"{s['count']} values\n"
        f"NaN = {s['nan']},  +inf = {s['+inf']},  -inf = {s['-inf']},  "
        f"zero = {s['zero']}\n"
        f"Min = {s['min']},  Max = {s['max']}\n"
        f"Mean = {s['mean']},  Std = {s['std']}\n"
        f"5% = {approx}{s['p5']},  Median = {approx}{s['median']},  "
        f"95% = {approx}{s['p95']}"
    )


@error_handler
def summary(event):
    """Show summary statistics of a dataset (one pass over the data)."""
    _run_statistic(
        lambda node, use_chunks, column: node.get_summary(
            use_chunks=use_chunks, column=column
        ),
        _describe_summary,
    )
