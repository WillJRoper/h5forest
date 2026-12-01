"""A submodule defining the window mode functions for H5Forest bindings.

This module contains the functions for binding to window events. These include
moving focus between different panes in the application window, such as the
tree, attributes, values, and plot areas, and resizing the panes.
"""

from h5forest.errors import error_handler
from h5forest.utils import get_window_size

# Resize steps and limits (percent of terminal width for the right-hand
# panel, lines for the metadata/attributes row)
WIDTH_STEP = 10
MIN_RIGHT_PERCENT = 20
MAX_RIGHT_PERCENT = 80
HEIGHT_STEP = 2
MIN_BOTTOM_HEIGHT = 3


@error_handler
def move_tree(event):
    """Move focus to the tree."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    # Move focus to the tree
    app.shift_focus(app.tree_content)
    app.return_to_normal_mode()


@error_handler
def move_attr(event):
    """Move focus to the attributes."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    # Move focus to the attributes
    app.shift_focus(app.attributes_content)
    app.return_to_normal_mode()


@error_handler
def move_values(event):
    """Move focus to values."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    # Focusing a hidden pane would strand the user with no visible focus
    if not app.flag_values_visible:
        app.print("No values are shown (use dataset mode to show them)")
        app.return_to_normal_mode()
        return

    # Move focus to the values
    app.shift_focus(app.values_content)
    app.return_to_normal_mode()


@error_handler
def move_plot(event):
    """Move focus to the plot."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    # Move focus to the plot
    app.shift_focus(app.plot_content)

    # Plotting is special case where we also want to enter plotting
    # mode
    app._flag_normal_mode = False
    app._flag_window_mode = False
    app._flag_plotting_mode = True


@error_handler
def move_hist(event):
    """Move focus to the plot."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    # Move focus to the plot
    app.shift_focus(app.hist_content)

    # Plotting is special case where we also want to enter plotting
    # mode
    app._flag_normal_mode = False
    app._flag_window_mode = False
    app._flag_hist_mode = True


def _resize(width_step=0, height_step=0):
    """Resize the panes, clamping so no pane disappears.

    Window mode is left active so the keys can be pressed repeatedly.
    """
    # Avoid circular imports
    from h5forest.h5_forest import DEFAULT_BOTTOM_PANEL_HEIGHT, H5Forest

    app = H5Forest()
    app.right_panel_percent = min(
        MAX_RIGHT_PERCENT,
        max(MIN_RIGHT_PERCENT, app.right_panel_percent + width_step),
    )

    # The bottom row may take at most half the terminal (or the default
    # height on very small terminals)
    max_height = max(DEFAULT_BOTTOM_PANEL_HEIGHT, get_window_size()[0] // 2)
    app.bottom_panel_height = min(
        max_height,
        max(MIN_BOTTOM_HEIGHT, app.bottom_panel_height + height_step),
    )


@error_handler
def grow_right_panel(event):
    """Widen the right-hand panel (values/plot/histogram/attributes)."""
    _resize(width_step=WIDTH_STEP)


@error_handler
def shrink_right_panel(event):
    """Narrow the right-hand panel (values/plot/histogram/attributes)."""
    _resize(width_step=-WIDTH_STEP)


@error_handler
def grow_bottom_panel(event):
    """Make the metadata/attributes row taller."""
    _resize(height_step=HEIGHT_STEP)


@error_handler
def shrink_bottom_panel(event):
    """Make the metadata/attributes row shorter."""
    _resize(height_step=-HEIGHT_STEP)


@error_handler
def reset_panel_sizes(event):
    """Restore the default pane sizes."""
    # Avoid circular imports
    from h5forest.h5_forest import (
        DEFAULT_BOTTOM_PANEL_HEIGHT,
        DEFAULT_RIGHT_PANEL_PERCENT,
        H5Forest,
    )

    app = H5Forest()
    app.right_panel_percent = DEFAULT_RIGHT_PANEL_PERCENT
    app.bottom_panel_height = DEFAULT_BOTTOM_PANEL_HEIGHT
