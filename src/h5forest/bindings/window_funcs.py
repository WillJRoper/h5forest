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


# The focusable panes in number order, as (content, whether it is on
# screen, mode flag the pane belongs to, message when it is hidden)
PANES = (
    ("tree_content", lambda app: True, None, None),
    (
        "attributes_content",
        # Expanded attributes sit on the right, outside the info row
        lambda app: app.flag_expanded_attrs or not app.flag_info_hidden,
        None,
        "The attributes are hidden (show them from window mode)",
    ),
    (
        "values_content",
        lambda app: app.values_frame.filter(),
        None,
        "No values are shown (use dataset mode to show them)",
    ),
    (
        "plot_content",
        lambda app: app.plot_frame.filter(),
        "_flag_plotting_mode",
        "No plot is open (use plotting mode to open it)",
    ),
    (
        "hist_content",
        lambda app: app.hist_frame.filter(),
        "_flag_hist_mode",
        "No histogram is open (use histogram mode to open it)",
    ),
)


def _pane_drawn(app, pane):
    """Return whether the pane was drawn last time the screen was.

    A short terminal can squeeze the right-hand panes out of the screen
    while they are open. The tree always counts as drawn.
    """
    shown = list(app.app.layout.visible_windows)
    content = getattr(app, PANES[pane][0])
    return pane == 0 or not shown or content.window in shown


def _pane_visible(app, pane):
    """Return whether the pane (an index into PANES) is on screen."""
    return PANES[pane][1](app) and _pane_drawn(app, pane)


@error_handler
def focus_pane(pane, require_visible=True):
    """Focus a pane (an index into PANES) and enter the mode it belongs to.

    The plot and histogram panes enter plotting/histogram mode, the others
    return to normal mode. A hidden pane is refused (focusing it would
    strand the user with no visible focus) unless require_visible is False,
    which the plot/histogram pane keys use to open those panes.
    """
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    app = H5Forest()
    content, _, mode, hidden_msg = PANES[pane]

    shown = PANES[pane][1](app)
    if (require_visible and not shown) or (
        shown and not _pane_drawn(app, pane)
    ):
        app.print(
            hidden_msg
            if not shown
            else "The terminal is too small to show that pane"
        )
        if app._flag_window_mode:
            app.return_to_normal_mode()
        return

    app.shift_focus(getattr(app, content))
    app.return_to_normal_mode()
    if mode is not None:
        app._flag_normal_mode = False
        setattr(app, mode, True)


@error_handler
def cycle_pane(step):
    """Focus the next (step=1) or previous (step=-1) visible pane."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    app = H5Forest()
    has_focus = app.app.layout.has_focus
    current = next(
        (i for i, p in enumerate(PANES) if has_focus(getattr(app, p[0]))),
        0,
    )

    # The tree is always visible so this always finds a pane
    for n in range(1, len(PANES) + 1):
        pane = (current + step * n) % len(PANES)
        if _pane_visible(app, pane):
            focus_pane(pane)
            return


def move_tree(event):
    """Move focus to the tree."""
    focus_pane(0)


def move_attr(event):
    """Move focus to the attributes."""
    focus_pane(1)


def move_values(event):
    """Move focus to values."""
    focus_pane(2)


def move_plot(event):
    """Move focus to the plot and enter plotting mode."""
    focus_pane(3, require_visible=False)


def move_hist(event):
    """Move focus to the histogram and enter histogram mode."""
    focus_pane(4, require_visible=False)


def next_pane(event):
    """Move focus to the next visible pane."""
    cycle_pane(1)


def prev_pane(event):
    """Move focus to the previous visible pane."""
    cycle_pane(-1)


def _resize(width_step=0, height_step=0):
    """Resize the panes, clamping so no pane disappears.

    Window mode is left active so the keys can be pressed repeatedly.
    """
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest, default_bottom_panel_height

    app = H5Forest()
    app.right_panel_percent = min(
        MAX_RIGHT_PERCENT,
        max(MIN_RIGHT_PERCENT, app.right_panel_percent + width_step),
    )

    # The bottom row may take at most half the terminal (or the default
    # height on very small terminals)
    default_height = default_bottom_panel_height()
    current = app.bottom_panel_height or default_height
    max_height = max(default_height, get_window_size()[0] // 2)
    app.bottom_panel_height = min(
        max_height,
        max(MIN_BOTTOM_HEIGHT, current + height_step),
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
    from h5forest.h5_forest import DEFAULT_RIGHT_PANEL_PERCENT, H5Forest

    app = H5Forest()
    app.right_panel_percent = DEFAULT_RIGHT_PANEL_PERCENT
    # Back to following the terminal height
    app.bottom_panel_height = None


@error_handler
def toggle_info_row(event):
    """Hide or show the metadata/attributes row.

    Focus leaves the attributes for the tree if they are hidden.
    """
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    app = H5Forest()
    app.flag_info_hidden = not app.flag_info_hidden
    if not _pane_visible(app, 1) and app.app.layout.has_focus(
        app.attributes_content
    ):
        app.shift_focus(app.tree_content)
