"""A submodule defining the histogram mode functions for H5Forest bindings.

This module contains the functions for binding to histogram events. These
include selecting data, editing bins and scales, showing and saving the
histogram, and resetting the histogram configuration.
"""

from h5forest.bindings.utils import (
    edit_panel_entry,
    select_dataset,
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
        # Are these the weights we already have? Then selecting them again
        # takes them off (reset would throw away everything else too)
        if plotter.plot_params.get("weights") == (node, *(column or [None])):
            app.print("No longer weighting the histogram")
            return plotter.clear_weights()

        problem = plotter.weights_problem(node, *column)
        if problem is not None:
            app.print(problem)
            return app.hist_content.text
        return plotter.set_weights_key(node, *column)

    select_dataset(app, assign, app.hist_content)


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

    # The weights are read too
    nodes = [plotter.plot_params["data"][0]]
    if plotter.plot_params.get("weights") is not None:
        nodes.append(plotter.plot_params["weights"][0])

    # As is everything we are overlaying
    for data, weights in plotter.overlay:
        nodes.append(data[0])
        if weights is not None:
            nodes.append(weights[0])
    prompt_for_chunking_preference(app, nodes, run)


@error_handler
def plot_hist(event):
    """Plot and show the histogram."""
    _plot_hist(save=False)


@error_handler
def save_hist(event):
    """Save the histogram."""
    _plot_hist(save=True)


@error_handler
def add_overlay(event):
    """Add the selected data (and weights) to the overlaid histograms."""
    app = _app()

    # Changing what is drawn would quietly throw away a plot in progress
    if app.histogram_plotter.busy:
        app.print("Still generating the previous plot, please wait")
        return

    count = app.histogram_plotter.add_overlay()
    app.print(
        f"Overlaying {count} histogram{'s' if count > 1 else ''}: select "
        "other data to compare with, then show or save the histogram"
    )


@error_handler
def clear_overlay(event):
    """Stop overlaying histograms, leaving only the selected data."""
    app = _app()

    # As above, wait for any plot in progress
    if app.histogram_plotter.busy:
        app.print("Still generating the previous plot, please wait")
        return

    app.histogram_plotter.clear_overlay()
    app.print("Cleared the overlaid histograms")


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
