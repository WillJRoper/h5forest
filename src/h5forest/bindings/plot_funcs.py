"""This submodule defines the plotting mode functions for H5Forest bindings.

This module contains the functions for binding to plotting events. These
include selecting x and y axes, toggling axis scales, editing plot
configuration, showing and saving plots, and resetting the plot configuration.
"""

from h5forest.bindings.utils import (
    edit_panel_entry,
    select_dataset,
    toggle_scale,
)
from h5forest.dataset_prompts import prompt_for_chunking_preference
from h5forest.errors import error_handler


def _app():
    """Return the application instance (imported late, it imports us)."""
    from h5forest.h5_forest import H5Forest

    return H5Forest()


@error_handler
def select_x(event):
    """Select the x-axis."""
    app = _app()
    select_dataset(app, app.scatter_plotter.set_x_key, app.plot_content)


@error_handler
def select_y(event):
    """Select the y-axis."""
    app = _app()
    select_dataset(app, app.scatter_plotter.set_y_key, app.plot_content)


def _toggle(axis, row):
    """Toggle the scatter plot's ``axis`` scale once its range is known."""
    app = _app()
    toggle_scale(
        app,
        app.scatter_plotter,
        app.plot_content,
        row=row,
        label=f"{axis}-scale",
        axis=axis,
        thread_attr=f"assign{axis}_thread",
        range_name=f"{axis}-axis data range",
        select_hint=f"{axis}-axis dataset first ({axis})",
    )


@error_handler
def plot_toggle_x_scale(event):
    """Toggle the x-axis scale between linear and log."""
    _toggle("x", 4)


@error_handler
def plot_toggle_y_scale(event):
    """Toggle the y-axis scale between linear and log."""
    _toggle("y", 5)


@error_handler
def edit_plot_entry(event):
    """Edit plot param under cursor."""
    app = _app()
    edit_panel_entry(app, app.scatter_plotter, app.plot_content)


def _plot_scatter(save, density=False):
    """Plot (and show or save) once both axes are chosen.

    With ``density`` a 2D density map of y against x is drawn instead.
    """
    app = _app()
    plotter = app.scatter_plotter

    # One background plot at a time: a second one would race the first
    # (e.g. two histogram computations adding into the same counts)
    if plotter.busy:
        app.print("Still generating the previous plot, please wait")
        return

    if "x" not in plotter.plot_params or "y" not in plotter.plot_params:
        app.print(
            "Please select both x-axis (x) and y-axis (y) datasets first"
        )
        return

    @error_handler
    def run(use_chunks):
        # The chunking prompt can call this after the key handler returned,
        # so it needs its own error boundary
        """Draw the scatter (or density) plot, then show or save it."""
        plotter.density = density
        if save:
            plotter.plot_and_save(app.plot_content.text, use_chunks=use_chunks)
        else:
            # Data is read in the background, the plot opens when ready
            plotter.plot_and_show(app.plot_content.text, use_chunks=use_chunks)
            app.default_focus()

    nodes = [plotter.plot_params["x"][0], plotter.plot_params["y"][0]]
    prompt_for_chunking_preference(app, nodes, run)


@error_handler
def plot_scatter(event):
    """Plot and show the scatter plot."""
    _plot_scatter(save=False)


@error_handler
def plot_density(event):
    """Plot and show a 2D density map of y against x."""
    _plot_scatter(save=False, density=True)


@error_handler
def save_scatter(event):
    """Save the plot last drawn: the scatter plot or the density map."""
    _plot_scatter(save=True, density=_app().scatter_plotter.density)


@error_handler
def close_plot_view(event):
    """Close the terminal plot view."""
    _app().close_plot_view()


@error_handler
def reset_plot(event):
    """Reset the plot content."""
    app = _app()
    app.scatter_plotter.close()
    app.plot_content.text = app.scatter_plotter.reset()
    app.app.invalidate()
    app.default_focus()


@error_handler
def edit_plot(event):
    """Toggle focus between the tree and the plot configuration."""
    app = _app()
    if app.app.layout.has_focus(app.plot_content):
        app.shift_focus(app.tree_content)
    else:
        app.shift_focus(app.plot_content)


def exit_edit_plot(event):
    """Exit the edit mode."""
    app = _app()
    app.shift_focus(app.tree_content)
