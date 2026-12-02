"""A submodule defining the histogram mode functions for H5Forest bindings.

This module contains the functions for binding to histogram events. These
include selecting data, editing bins and scales, showing and saving the
histogram, and resetting the histogram configuration.
"""

from h5forest.bindings.utils import (
    after_range,
    edit_panel_entry,
    select_dataset,
    set_panel_text,
    toggle_scale,
)
from h5forest.dataset_prompts import prompt_for_chunking_preference
from h5forest.errors import error_handler


def _app():
    """Return the application instance (imported late, it imports us)."""
    from h5forest.h5_forest import H5Forest

    return H5Forest()


@error_handler
def select_data(event):
    """Select the dataset for the histogram."""
    app = _app()
    select_dataset(app, app.histogram_plotter.set_data_key, app.hist_content)


@error_handler
def select_weights(event):
    """Select the dataset (or column) weighting each histogram value."""
    app = _app()
    plotter = app.histogram_plotter
    if not plotter.data_assigned:
        app.print("Please select a dataset first (Enter)")
        return

    def assign(node, *column):
        """Use the weights if they fit the data, otherwise say why not."""
        problem = plotter.weights_problem(node, *column)
        if problem is not None:
            app.print(problem)
            return app.hist_content.text
        return plotter.set_weights_key(node, *column)

    select_dataset(app, assign, app.hist_content)


@error_handler
def edit_bins(event):
    """Edit the number of bins."""
    app = _app()
    plotter = app.histogram_plotter

    def ask_for_bins():
        """Prompt for the bin count once the data range is known."""
        if plotter.x_min is None or plotter.x_max is None:
            app.print(
                "Cannot edit bins: data range not yet computed. "
                "Please select a dataset first (Enter)"
            )
            return

        split_text = app.hist_content.text.split("\n")
        current_bins = split_text[1].split(": ")[1].strip()

        def edit_bins_callback():
            """Update the bins value and return to the tree."""
            split_text[1] = f"nbins:       {app.user_input.strip()}"
            set_panel_text(
                app, plotter, app.hist_content, "\n".join(split_text)
            )
            app.shift_focus(app.tree_content)

        app.input(
            "Number of bins", edit_bins_callback, mini_buffer_text=current_bins
        )

    after_range(app, plotter, "assign_data_thread", "data range", ask_for_bins)


def _toggle(label, row, check_log):
    """Toggle a histogram axis scale once the data range is known."""
    app = _app()
    toggle_scale(
        app,
        app.histogram_plotter,
        app.hist_content,
        row=row,
        label=label,
        axis="x",
        thread_attr="assign_data_thread",
        range_name="data range",
        select_hint="a dataset first (Enter)",
        check_log=check_log,
    )


@error_handler
def toggle_x_scale(event):
    """Toggle the x-axis scale between linear and log."""
    _toggle("x-scale", 3, check_log=True)


@error_handler
def toggle_y_scale(event):
    """Toggle the y-axis scale between linear and log."""
    # The y-axis is the counts, which only exist once the histogram is
    # computed, so log validation happens at plot time instead
    _toggle("y-scale", 4, check_log=False)


@error_handler
def edit_hist_entry(event):
    """Edit histogram param under cursor."""
    app = _app()
    edit_panel_entry(app, app.histogram_plotter, app.hist_content)


def _plot_hist(save):
    """Compute the histogram, then show or save it."""
    app = _app()
    plotter = app.histogram_plotter

    # One background plot at a time: a second one would race the first
    # (e.g. two histogram computations adding into the same counts)
    if plotter.busy:
        app.print("Still generating the previous plot, please wait")
        return

    # With nothing selected yet, select the dataset under the cursor (this
    # may ask for a column or field) and carry on once it is assigned
    if len(plotter.plot_params) == 0:
        select_dataset(
            app,
            plotter.set_data_key,
            app.hist_content,
            then=lambda: _plot_hist(save),
        )
        return

    if "data" not in plotter.plot_params:
        app.print("Please select a dataset first (Enter)")
        return

    @error_handler
    def run(use_chunks):
        # The chunking prompt can call this after the key handler returned,
        # so it needs its own error boundary. Both steps run in background.
        """Compute the histogram, then show or save it (in the background)."""
        app.hist_content.text = plotter.compute_hist(
            app.hist_content.text, use_chunks=use_chunks
        )
        action = plotter.plot_and_save if save else plotter.plot_and_show
        action(app.hist_content.text, use_chunks=use_chunks)

    prompt_for_chunking_preference(app, [plotter.plot_params["data"][0]], run)


@error_handler
def plot_hist(event):
    """Plot and show the histogram."""
    _plot_hist(save=False)


@error_handler
def save_hist(event):
    """Save the histogram."""
    _plot_hist(save=True)


@error_handler
def reset_hist(event):
    """Reset the histogram content."""
    app = _app()
    app.histogram_plotter.close()
    app.hist_content.text = app.histogram_plotter.reset()
    app.return_to_normal_mode()
    app.default_focus()


@error_handler
def edit_hist(event):
    """Toggle focus between the tree and the histogram configuration."""
    app = _app()
    if app.app.layout.has_focus(app.hist_content):
        app.shift_focus(app.tree_content)
    else:
        app.shift_focus(app.hist_content)


def exit_edit_hist(event):
    """Exit the edit mode."""
    app = _app()
    app.shift_focus(app.tree_content)
