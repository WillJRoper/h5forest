"""A module for plotting with matplotlib directly from the HDF5 file.

This is only ever called from the h5forest module and is not intended to be
used directly by the user.
"""

import io
import itertools
import os
import threading
import warnings
from pathlib import Path

import h5py
import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import plotext
from matplotlib.colors import LogNorm
from matplotlib.figure import Figure
from matplotlib.mathtext import MathTextParser

from h5forest import kitty_graphics
from h5forest.config import MAX_DENSITY_BINS, MAX_HIST_BINS
from h5forest.errors import error_handler, handle_plugins
from h5forest.node import (
    chunk_slices,
    escape_controls,
    selection_label,
)
from h5forest.progress import ProgressBar, start_worker

# Supress warnings related to numpy
warnings.filterwarnings("ignore")

# Matplotlib backends that cannot open a window
NON_INTERACTIVE_BACKENDS = {
    "agg",
    "cairo",
    "pdf",
    "pgf",
    "ps",
    "svg",
    "template",
}


def _parse_bins(text, limit, what):
    """Return ``text`` as a bin count in [1, limit], or raise ValueError."""
    if (
        not (text.isascii() and text.isdecimal())
        or not 1 <= int(text) <= limit
    ):
        raise ValueError(
            f"Invalid {what} '{text}': expected an integer from 1 to {limit}"
        )
    return int(text)


def _index(rows, select):
    """Index ``rows`` of a selection, keeping only its column/field if one."""
    return rows if select is None else (rows, select)


def _bin_edges(vmin, vmax, nbins, scale):
    """Return ``nbins`` bin edges spanning a range (log-spaced if log)."""
    # Small types (e.g. float16) would overflow working out the edges
    vmin, vmax = float(vmin), float(vmax)
    # Constant data would give zero-width bins, so widen the range
    if scale == "log":
        if vmin == vmax:
            vmin, vmax = vmin / 2, vmax * 2
        edges = np.logspace(np.log10(vmin), np.log10(vmax), nbins + 1)
        # The end edges can round just inside the data, dropping its extremes
        edges[0], edges[-1] = vmin, vmax
        # Over a very narrow range (e.g. timestamps near 1.7e18) rounding
        # can make neighbouring edges go backwards, which NumPy refuses
        return np.maximum.accumulate(edges)
    if vmin == vmax:
        # Relative to the value: +-0.5 is lost in rounding beyond 2**53
        pad = max(0.5, abs(vmin) * 1e-6)
        vmin, vmax = vmin - pad, vmax + pad
    return np.linspace(vmin, vmax, nbins + 1)


def _merge_bins(hist, edges, max_bins):
    """Merge neighbouring bins until there are at most ``max_bins``.

    The terminal cannot show more bars than it has columns for, and
    plotext takes seconds to draw thousands of them.
    """
    factor = -(-len(hist) // max(1, max_bins))
    if factor <= 1:
        return hist, edges
    pad = -len(hist) % factor
    merged = np.concatenate([hist, np.zeros(pad)]).reshape(-1, factor)
    return merged.sum(axis=1), np.append(edges[:-1:factor], edges[-1])


def _density(hist, edges):
    """Return counts as a probability density (one that integrates to 1).

    Args:
        hist (np.ndarray of float):
            The (possibly weighted) counts in each bin.
        edges (np.ndarray of float):
            The bin edges.

    Returns:
        np.ndarray of float:
            The density in each bin (all zeros if nothing was counted).
    """
    # Nothing counted means there is nothing to normalise
    total = hist.sum()
    if total == 0:
        return hist.astype(float)

    return hist / (total * np.diff(edges))


def _label_parts(labels, suffixes):
    """Split dataset paths into their groups, for comparing them.

    Args:
        labels (list of str):
            The path of each dataset.
        suffixes (list of str):
            The column or field of each dataset (see _select_suffix), which
            stays attached to the dataset's name, or None for no suffixes.

    Returns:
        tuple:
            The parts of each path, how many parts they all start with and
            how many they all end with.
    """
    # The column or field is part of the name (and a field can contain a
    # slash of its own, so it can't be split along with the path)
    parts = [label.split("/") for label in labels]
    for part, suffix in zip(parts, suffixes or []):
        part[-1] += suffix

    # How many groups do they all start with, and names do they all end with?
    nlead = len(os.path.commonprefix(parts))
    ntrail = len(os.path.commonprefix([p[::-1] for p in parts]))

    return parts, nlead, ntrail


def _select_suffix(select):
    """Return how a column or field is written after its dataset's path."""
    return selection_label("", select)


def _shared_label(labels, suffixes=None):
    """Return the end of the dataset paths that they all share.

    This is what overlaid histograms have in common (``gas/Temperature``
    for the temperatures in two snapshots), so it labels their shared axis.

    Args:
        labels (list of str):
            The path of each dataset.
        suffixes (list of str):
            The column or field of each dataset, if any.

    Returns:
        str:
            The shared end of the paths (empty if they share nothing).
    """
    parts, _, ntrail = _label_parts(labels, suffixes)
    return "/".join(parts[0][len(parts[0]) - ntrail :])


def _distinct_labels(labels, suffixes=None):
    """Shorten dataset paths to the part that tells them apart.

    Overlaid histograms are usually the same quantity from different
    groups (or different quantities from the same group), so the shared
    start and end of their paths only pads out the legend.

    Args:
        labels (list of str):
            The path of each dataset.
        suffixes (list of str):
            The column or field of each dataset, if any.

    Returns:
        list of str:
            The shortened labels, or the labels as they are if shortening
            would leave any of them empty.
    """
    # Keep what is left between the shared start and end
    parts, nlead, ntrail = _label_parts(labels, suffixes)
    short = ["/".join(p[nlead : len(p) - ntrail]) for p in parts]

    # Did that leave us with nothing for any of them (e.g. the same dataset
    # twice with different weights)? Then the full labels will have to do
    if not all(short):
        return ["/".join(p) for p in parts]

    return short


def _math_safe(label):
    """Return ``label``, with ``$`` escaped if it is not valid mathtext.

    Dataset names can contain pairs of ``$`` that Matplotlib would read as
    (broken) maths; a label the user typed as valid maths is kept.
    """
    if label.count("$") < 2:
        return label
    try:
        MathTextParser("path").parse(label)
    except ValueError:
        return label.replace("$", r"\$")
    return label


def _fraction(values, flip=False):
    """Place values along a plotext 6 axis: 0 at its start, 1 at its end.

    The limits are the data extremes and the y-axis runs downwards. A log
    axis is passed as log10 values (see ``ScatterPlotter._log_axes``).
    """
    # Integers would wrap (or bools refuse) when subtracted in their own type
    values = np.asarray(values, dtype=float)
    lo, hi = values.min(), values.max()
    if flip:
        lo, hi = hi, lo
    return (values - lo) / ((hi - lo) or 1)


def _dots(fraction, cells, per_cell):
    """Number the braille dot plotext lights for each axis fraction.

    plotext 6 maps the axis to half a character, plus a hair, inside each
    end of the canvas (its ``rescale_element``) and lights the dot at
    ``floor(position * per_cell)``.
    """
    left, right = 0.5016585662, 0.501516152
    position = left + (cells - left - right) * fraction
    return (position * per_cell).astype(np.intp)  # truncation is floor here


# Characters shading a terminal density map, sparsest to densest
DENSITY_RAMP = ".:-=+*#%@"

# Markers telling overlaid histograms apart in the terminal (it has no
# colours to do it with), repeated if there are more histograms than markers
OVERLAY_MARKERS = ("hd", "•", "x", "+", "o", "*")

# What stands for a marker in the legend, where it isn't the marker itself
OVERLAY_KEYS = {"hd": "▚"}


def _terminal_figure(width, height):
    """Return plotext's figure, cleared and sized for a terminal plot.

    The panel, not the terminal, bounds the plot. The colorless theme emits
    no colour codes at all, so the terminal's own foreground and background
    show through.
    """
    plotext.terminal.limit(False, False)
    fig = plotext.figure
    fig.clear()
    fig.plot_size(width, height)
    fig.theme("colorless")
    return fig


def _log_ticks(lo, hi, offset=0):
    """Tick a log10 axis drawn linearly: the decades in [lo, hi], or three
    evenly spaced ticks when fewer than two decades fit.

    Returns the tick positions (shifted by -offset) and their labels.
    """
    ticks = np.arange(np.ceil(lo), np.floor(hi) + 1)
    if ticks.size < 2:
        # One tick for constant data, not three on top of each other
        ticks = np.linspace(lo, hi, 3) if hi > lo else np.array([lo])
    return list(ticks - offset), [f"{10**t:.3g}" for t in ticks]


class PlotThread(threading.Thread):
    """A plotting worker that hands failures back to its caller.

    Python normally prints an exception raised in a thread and then forgets
    about it. That is particularly unhelpful in the TUI because the traceback
    is hidden behind the interface and the main thread carries on as if the
    plot worked. We hold on to the exception here and raise it from ``join`` so
    the normal ``error_handler`` boundary can report it in the mini buffer.
    """

    def run(self):
        """Run the target and retain any exception for the joining thread."""
        self.exception = None
        self.traceback = None
        try:
            super().run()
        except Exception as exc:
            self.exception = exc
            self.traceback = exc.__traceback__

    def join(self, timeout=None):
        """Wait for completion and propagate a completed worker's failure."""
        result = super().join(timeout)
        # A timed join can return while the worker is still running. Only pass
        # the exception on once we know the worker has actually finished.
        if not self.is_alive() and self.exception is not None:
            raise self.exception.with_traceback(self.traceback)
        return result


class Plotter:
    """
    A class to handle the plotting of data from the HDF5 file.

    This is the parent class to all other plotting classes and contains only
    the generic plotting methods.

    Attributes:
        plot_params (dict):
            A dictionary to store the plot parameters.
        default_plot_text (str):
            The default text to display in the plotting TextArea.
        plot_text (str):
            The text to display in the plotting TextArea.
    """

    # Shown while the data is read in the background
    wait_message = "Generating plot..."

    # Image ids for the kitty backend, shared by every plotter. Starting from
    # the process id keeps instances in one terminal (e.g. in tmux panes)
    # from replacing each other's images.
    _image_ids = itertools.count(os.getpid() << 8)

    def __init__(self, plotting_config=None):
        """Initialise the plotter.

        Args:
            plotting_config (dict):
                Plot appearance settings loaded from the config file.
        """
        # Plotters are also instantiated directly in tests and can be useful
        # without ConfigManager, so be defensive at this boundary. A malformed
        # top-level value should give us the established appearance rather than
        # failing during construction.
        if not isinstance(plotting_config, dict):
            plotting_config = {}

        # Figure and save options belong to the base class because scatter and
        # histogram plots use exactly the same canvas and output path. Keep
        # explicit fallbacks here as a second line of defence for direct users;
        # normal application construction has already validated these values.
        figure_config = plotting_config.get("figure", {})
        if not isinstance(figure_config, dict):
            figure_config = {}
        self.figure_config = {
            "width": figure_config.get("width", 3.5),
            "height": figure_config.get("height", 3.5),
            "grid": figure_config.get("grid", True),
            "grid_axis": figure_config.get("grid_axis", "both"),
            "grid_alpha": figure_config.get("grid_alpha"),
            "face_color": figure_config.get("face_color"),
            "axes_face_color": figure_config.get("axes_face_color"),
        }

        # A style sheet changes Matplotlib's defaults for every figure made
        # from here on (both plotters share it), so it is applied once here
        # rather than around each of the places a figure is built or drawn
        style = figure_config.get("style")
        if style is not None:
            try:
                plt.style.use(style)
            except (OSError, TypeError, ValueError):
                warnings.warn(f"Unknown plotting.figure.style {style!r}")

        save_config = plotting_config.get("save", {})
        if not isinstance(save_config, dict):
            save_config = {}
        self.save_config = {
            "dpi": save_config.get("dpi", 100),
            "bbox_inches": save_config.get("bbox_inches", "tight"),
        }

        kitty_config = plotting_config.get("kitty", {})
        if not isinstance(kitty_config, dict):
            kitty_config = {}
        self.kitty_config = {
            "text_scale": kitty_config.get("text_scale", 2),
            "tight_layout": kitty_config.get("tight_layout", True),
        }

        # Show plots in the terminal (as text, or as an image with the kitty
        # graphics protocol) or in a Matplotlib window
        self.backend = plotting_config.get("backend", "terminal")

        # Whether the next figure is for a Matplotlib window (only then is
        # it built through pyplot, see _create_figure)
        self.for_window = False

        # The data shown in the terminal plot view while it is open
        self.terminal_plot = None

        # The image the kitty plot view is showing: ((cols, rows), image id)
        self._kitty_image = None

        # Container for the plot parameters
        self.plot_params = {}

        # Placeholder for the fig and ax
        self.fig = None
        self.ax = None

        # A plot is being prepared in the background (refuse another), and
        # a counter bumped whenever the data or settings are reset so a
        # stale background result is dropped instead of drawn
        self.busy = False
        self.generation = 0

    def view(self, width, height):
        """Return the plot view's ANSI text at this size (UI thread only).

        The terminal backend draws the plot as text. The kitty backend
        sends the Matplotlib figure to the terminal as an image whenever
        the size changes and returns the cells that show it.
        """
        if self.backend != "kitty":
            return self.render(width, height)

        from h5forest.h5_forest import H5Forest

        cols = min(width, kitty_graphics.MAX_CELLS)
        rows = min(height, kitty_graphics.MAX_CELLS)
        if cols < 1 or rows < 1:
            return ""
        if self._kitty_image is None or self._kitty_image[0] != (cols, rows):
            # Matplotlib redraws the whole figure at the new size; like the
            # matplotlib backend this happens here on the UI thread
            cell_width, cell_height = kitty_graphics.cell_pixels()

            # Draw at the display's density, so markers, lines and text
            # keep their size against the terminal's text on any display:
            # Matplotlib's default 10 point text is then about as tall as
            # the terminal's (0.7 of a cell)
            dpi = 5 * cell_height
            self.fig.set_size_inches(
                cols * cell_width / dpi, rows * cell_height / dpi
            )
            png = io.BytesIO()
            with self._kitty_text():
                # Fit the axes and labels to the pane instead of the
                # margins Matplotlib leaves around a figure of its default
                # size (a pane too small for the labels keeps its margins)
                if self.kitty_config["tight_layout"]:
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore")
                        self.fig.tight_layout()
                self.fig.savefig(png, format="png", dpi=dpi)

            # Each size gets a new image id: terminals keep an id's first
            # placement, so a reused id shows the new image in the old box
            image_id = next(self._image_ids) % kitty_graphics.MAX_IMAGE_ID + 1
            H5Forest().app.output.write_raw(
                self._delete_kitty_image()
                + kitty_graphics.transmit(png.getvalue(), image_id, cols, rows)
            )
            self._kitty_image = ((cols, rows), image_id)
        return kitty_graphics.placeholders(self._kitty_image[1], cols, rows)

    def _kitty_text(self):
        """Return a context in which Matplotlib text has the kitty size.

        Only text is scaled, not markers or lines. Text takes its size when
        it is created, and tick labels are only created when the figure is
        first rendered, so both drawing and rendering happen in here.
        """
        size = matplotlib.rcParams["font.size"]
        return matplotlib.rc_context(
            {"font.size": size * self.kitty_config["text_scale"]}
        )

    def _draw_for_kitty(self, text, prepared):
        """Build the figure with text sized for the kitty plot view."""
        with self._kitty_text():
            return self._draw(text, prepared)

    def _delete_kitty_image(self):
        """Forget the image on show, returning the escape that deletes it."""
        if self._kitty_image is None:
            return ""
        image_id = self._kitty_image[1]
        self._kitty_image = None
        return kitty_graphics.delete(image_id)

    def end_view(self):
        """Free what the plot view was showing (UI thread only)."""
        from h5forest.h5_forest import H5Forest

        self.terminal_plot = None
        if self.backend == "kitty":
            H5Forest().app.output.write_raw(self._delete_kitty_image())
            self.close()

    def _join_thread(self, name):
        """Join and clear a thread attribute, propagating worker failures."""
        thread = getattr(self, name)
        if thread is None:
            return
        if thread.ident is None:
            # Range reads wait until a plot is asked for (and a large read
            # confirmed): selecting a 10 GB dataset should not read it
            start_worker(thread=thread)
        failed = True
        try:
            thread.join()
            failed = False
        finally:
            # Do this even when join re-raises. Otherwise every later plot
            # would keep joining the same failed worker and could never retry.
            # A failed range read is replaced by a fresh one, so the next
            # plot reads it again (e.g. after a file lock was released).
            # A newer thread stored meanwhile (a reselection) is kept: it
            # only publishes its result while it is the stored one
            if getattr(self, name) is thread:
                retry = getattr(thread, "retry", None)
                if failed and retry is not None:
                    retry()
                else:
                    setattr(self, name, None)

    def _range_thread(self, name, node, select, publish):
        """Store (unstarted) a thread reading the data range of a selection.

        It calls ``publish(vmin, vmax)`` while it is still the one stored
        in attribute ``name``, and is started when the plot needs the
        range (see _join_thread): selecting a 10 GB dataset should not read
        it.
        """

        def run_in_thread():
            """Compute the data range in the background."""
            vmin, vmax = node.get_min_max(select=select)
            # A worker replaced by a newer selection keeps its result (and
            # any error) to itself: nobody joins it
            if getattr(self, name) is thread:
                publish(vmin, vmax)

        thread = PlotThread(target=run_in_thread, daemon=True)
        thread.retry = lambda: self._range_thread(name, node, select, publish)
        setattr(self, name, thread)

    @staticmethod
    def _without_none(options):
        """Drop optional keyword arguments that were left unset.

        There is a useful difference between passing ``None`` to Matplotlib
        and not passing a keyword at all. Omitting it allows the active style
        and colour cycle to supply their defaults, which is what a null config
        value means throughout this module.
        """
        return {
            key: value for key, value in options.items() if value is not None
        }

    def _create_figure(self):
        """Create a figure and axes using the shared appearance settings.

        Scatter and histogram rendering both call this helper, so changes to
        dimensions, backgrounds, or grids behave identically in both modes.
        """
        # Only ever keep one figure registered with pyplot, otherwise
        # plt.show() would also pop up stale or half-built earlier figures
        self.close()

        # Face colour is optional. Leaving it out completely lets Matplotlib's
        # current style choose the figure background.
        figure_kwargs = self._without_none(
            {"facecolor": self.figure_config["face_color"]}
        )
        # Figures only being saved bypass pyplot: they never touch a GUI
        # backend, so no window, dock icon or event loop appears
        new_figure = plt.figure if self.for_window else Figure
        self.fig = new_figure(
            figsize=(
                self.figure_config["width"],
                self.figure_config["height"],
            ),
            **figure_kwargs,
        )
        self.ax = self.fig.add_subplot(111)

        # Axes colour has no figure-constructor equivalent, so apply it after
        # creating the subplot and only when the user explicitly set one.
        if self.figure_config["axes_face_color"] is not None:
            self.ax.set_facecolor(self.figure_config["axes_face_color"])

        # ``axis='both'`` is Matplotlib's default. Omitting it in that case is
        # useful because the same helper can also cleanly omit a null alpha.
        # When the grid itself is disabled, pass no styling kwargs at all.
        grid_kwargs = {}
        if self.figure_config["grid"]:
            grid_kwargs = self._without_none(
                {
                    "axis": (
                        self.figure_config["grid_axis"]
                        if self.figure_config["grid_axis"] != "both"
                        else None
                    ),
                    "alpha": self.figure_config["grid_alpha"],
                }
            )
        self.ax.grid(self.figure_config["grid"], **grid_kwargs)
        self.ax.set_axisbelow(True)

    @error_handler
    def get_row(self, row):
        """
        Return the current row in the plot text.

        Args:
            row (int):
                The row to return.
        """
        return self.plot_text.split("\n")[row]

    def __len__(self):
        """Return the number of plot parameters."""
        return len(self.plot_params)

    @error_handler
    def show(self):
        """Show the plot in a Matplotlib window."""
        backend = plt.get_backend().lower()
        if backend in NON_INTERACTIVE_BACKENDS:
            # No window can open (e.g. over SSH); Matplotlib's own warning
            # is silenced
            raise ValueError(
                f"No Matplotlib window available (backend {backend}): set "
                "the plotting backend to terminal or kitty, or save the "
                "plot instead"
            )
        plt.show()

    @error_handler
    def close(self):
        """Close the figure if it exists."""
        if self.fig is not None:
            plt.close(self.fig)
            self.fig = None
            self.ax = None

    @error_handler
    def save(self):
        """Save the plot and reset everything."""
        from h5forest.h5_forest import H5Forest

        @error_handler
        def save_callback():
            """Get the filepath and save the plot."""
            # Strip the user input
            typed = H5Forest().user_input.strip()
            out_path = os.path.expanduser(typed)

            # Without a file name (e.g. the pre-filled directory) Matplotlib
            # would write a hidden ".png", so ask again
            stem, ext = os.path.splitext(os.path.basename(out_path))
            if not stem or (stem.startswith(".") and not ext):
                H5Forest().input(
                    "Enter a file name, e.g. plot.png: ",
                    save_callback,
                    mini_buffer_text=typed,
                )
                return

            # Matplotlib adds its default format to a name with no extension
            if not ext:
                out_path += ".png"

            try:
                self.fig.savefig(
                    out_path,
                    dpi=self.save_config["dpi"],
                    bbox_inches=self.save_config["bbox_inches"],
                )
            except OSError as e:
                raise ValueError(
                    f"cannot save {out_path}: {e.strerror or e}"
                ) from None

            app = H5Forest()
            app.print(f"Plot saved to {out_path}")
            # Leave the mode the save started from. A save finishing in the
            # background may find the user elsewhere (searching, over the
            # help page or plot view...): the prompt gives focus back there
            in_mode = (
                app._flag_hist_mode
                if isinstance(self, HistogramPlotter)
                else app._flag_plotting_mode
            )
            if in_mode and not (
                app.flag_help_visible or app.flag_plot_view_visible
            ):
                app.default_focus()
                app.return_to_normal_mode()

        try:
            start = str(Path.cwd())
        except OSError:
            # The working directory was deleted meanwhile
            start = str(Path.home())
        H5Forest().input(
            "Enter the filepath to save the plot: ",
            save_callback,
            mini_buffer_text=start + "/",
        )

    def _prepare(self, text, use_chunks):
        """Read and validate the data to plot (runs in a worker thread).

        Returns:
            The data ``_draw`` needs, or None if validation failed (after
            printing why).
        """
        raise NotImplementedError

    def _draw(self, text, prepared):
        """Build the figure from prepared data (runs on the UI thread).

        Returns:
            bool: Whether a complete figure was built.
        """
        raise NotImplementedError

    def _plot(self, text, use_chunks=False):
        """Prepare and draw synchronously on the calling thread.

        Args:
            text (str):
                The text to extract the plot parameters from.
            use_chunks (bool):
                Whether to use chunked processing.
        """
        prepared = self._prepare(text, use_chunks)
        return prepared is not None and self._draw(text, prepared)

    def _plot_in_background(self, text, use_chunks, then, draw=None):
        """Read data in a worker, then draw and call ``then`` on the UI thread.

        ``draw`` replaces ``_draw`` (which builds the Matplotlib figure).

        Reading (possibly chunk by chunk) can take a long time, so it must
        not block the event loop: that would freeze the TUI and stop the
        progress bar and wait indicator from drawing. Matplotlib on the
        other hand must stay on the main thread, so drawing is handed back.
        """
        from h5forest.h5_forest import H5Forest
        from h5forest.utils import WaitIndicator

        app = H5Forest()
        self.busy = True
        generation = self.generation

        def done():
            """Mark the plotter as idle again."""
            self.busy = False

        @error_handler
        def finish(prepared):
            """Draw the prepared data (UI thread) unless it went stale."""
            done()
            # Drop the result if the plotter was reset or re-pointed at new
            # data meanwhile. Validation failures return False with a
            # message already shown; then there is no figure to show/save.
            if generation != self.generation:
                return
            try:
                drawn = (draw or self._draw)(text, prepared)
            except Exception:
                # A half-built pyplot figure would pop up with the next
                # plt.show (the other plotter's)
                self.close()
                raise
            if drawn:
                then()
            else:
                self.close()

        @error_handler
        def work():
            """Prepare data off the UI thread, then pass it to ``finish``."""
            handed_over = False
            try:
                with WaitIndicator(app, self.wait_message):
                    prepared = self._prepare(text, use_chunks)
                if prepared is not None:
                    app.call_in_ui(finish, prepared)
                    handed_over = True
            except Exception:
                # A reset mid-read can pull the data out from under us;
                # that is not an error worth reporting
                if generation != self.generation:
                    return
                raise
            finally:
                if not handed_over:
                    app.call_in_ui(done)

        start_worker(work)

    def plot_and_show(self, text, use_chunks=False):
        """
        Plot in the background, then show it in the terminal plot view.

        With the matplotlib backend a Matplotlib window opens instead. The
        kitty backend shows the Matplotlib figure in the plot view.

        Args:
            text (str):
                The text to extract the plot parameters from.
            use_chunks (bool):
                Whether to use chunked processing.
        """
        from h5forest.h5_forest import H5Forest

        if self.backend == "matplotlib":
            self.for_window = True
            self._plot_in_background(text, use_chunks, self.show)
            return
        self._plot_in_background(
            text,
            use_chunks,
            lambda: H5Forest().open_plot_view(self),
            draw=(
                self._draw_for_kitty if self.backend == "kitty" else self._keep
            ),
        )

    def plot_and_save(self, text, use_chunks=False):
        """
        Plot the data (in the background) and save the plot.

        Args:
            text (str):
                The text to extract the plot parameters from.
            use_chunks (bool):
                Whether to use chunked processing.
        """
        self.for_window = False
        self._plot_in_background(text, use_chunks, self.save)


class ScatterPlotter(Plotter):
    """
    The scatter plotting class.

    Attributes:
        plot_params (dict):
            A dictionary to store the plot parameters.
        default_plot_text (str):
            The default text to display in the plotting TextArea.
        plot_text (str):
            The text to display in the plotting TextArea.
        x_min (float):
            The minimum value for the x-axis.
        x_max (float):
            The maximum value for the x-axis.
        y_min (float):
            The minimum value for the y-axis.
        y_max (float):
            The maximum value for the y-axis.
    """

    # Shown while the data is read in the background
    wait_message = "Generating scatter plot..."

    def __init__(self, plotting_config=None):
        """Initialise the scatter plotter."""
        # Call the parent class
        super().__init__(plotting_config)

        # The application normally supplies a validated section, but retaining
        # local defaults keeps direct construction backwards compatible and
        # prevents a bad nested mapping from breaking plotter initialisation.
        scatter_config = {}
        if isinstance(plotting_config, dict):
            scatter_config = plotting_config.get("scatter", {})
        if not isinstance(scatter_config, dict):
            scatter_config = {}
        self.scatter_config = {
            "marker": scatter_config.get("marker", "."),
            "color": scatter_config.get("color", "r"),
            "marker_size": scatter_config.get("marker_size"),
            "alpha": scatter_config.get("alpha"),
            "edge_color": scatter_config.get("edge_color"),
            "marker_line_width": scatter_config.get("marker_line_width"),
            "line_style": scatter_config.get("line_style", "none"),
            "line_color": scatter_config.get("line_color"),
            "line_width": scatter_config.get("line_width"),
        }
        density_config = {}
        if isinstance(plotting_config, dict):
            density_config = plotting_config.get("density", {})
        if not isinstance(density_config, dict):
            density_config = {}
        self.density_config = {
            "bins": density_config.get("bins", 100),
            "log_color": density_config.get("log_color", True),
            "colormap": density_config.get("colormap"),
        }

        # The marker is editable in the plot TextArea, so seed that interface
        # from config as well as retaining the other, non-editable style values
        # in ``scatter_config`` for use when we draw the artist.
        self.default_plot_text = (
            "x-axis:      <key>\n"
            "y-axis:      <key>\n"
            "x-label:     <label>\n"
            "y-label:     <label>\n"
            "x-scale:     linear\n"
            "y-scale:     linear\n"
            f"marker:      {self.scatter_config['marker']}\n"
            f"density bins: {self.density_config['bins']}\n"
        )

        # Define the text for the plotting TextArea
        self.plot_text = self.default_plot_text

        # Initialise containters for minima and maxima
        self.x_min = None
        self.x_max = None
        self.y_min = None
        self.y_max = None

        # Attributes for working with threads
        self.assignx_thread = None
        self.assigny_thread = None

        # Draw a 2D density map of y against x instead of a scatter (set
        # before each plot, only ever while no plot is in progress)
        self.density = False

    @property
    def data_assigned(self):
        """Return whether data has been assigned."""
        return "x" in self.plot_params and "y" in self.plot_params

    def _set_axis(self, axis, node, select=None):
        """
        Set the dataset (or a column/field of one) for one axis.

        This sets the plot parameter, updates the plotting text and prepares
        to read the axis' data range when a plot needs it.

        Args:
            axis (str):
                "x" or "y".
            node (h5forest.h5_forest.Node):
                The node to use for that axis.
            select (int or str):
                The column of a 2D node or field of a compound node to
                use, None to use a 1D node whole.
        """
        from h5forest.h5_forest import H5Forest

        # Check the node is 1D (a 2D node needs a column picked)
        if select is None and node.ndim > 1:
            H5Forest().print("Dataset must be 1D!")
            return self.plot_text

        # The other axis (if set) must have the same length (the first
        # axis is the whole of a 1D dataset and the rows of a column)
        other = self.plot_params.get("y" if axis == "x" else "x")
        if other is not None and node.shape[:1] != other[0].shape[:1]:
            H5Forest().print("Datasets must have the same shape!")
            return self.plot_text

        # Set the plot parameter for this axis (any plot in progress for
        # the old selection is now stale)
        self.generation += 1
        self.plot_params[axis] = (node, select)

        # Set the text in the plotting area (axis key, then its label)
        row = 0 if axis == "x" else 1
        label = selection_label(node.path, select)
        split_text = self.plot_text.split("\n")
        split_text[row] = f"{axis}-axis:      {label}"
        split_text[row + 2] = f"{axis}-label:     {label}"
        self.plot_text = "\n".join(split_text)

        # Do not leave the previous dataset's range around while this worker
        # runs. If the new calculation fails, ``None`` correctly prevents log
        # validation from accidentally approving the stale range.
        setattr(self, f"{axis}_min", None)
        setattr(self, f"{axis}_max", None)

        def publish(vmin, vmax):
            setattr(self, f"{axis}_min", vmin)
            setattr(self, f"{axis}_max", vmax)

        self._range_thread(f"assign{axis}_thread", node, select, publish)

        return self.plot_text

    def set_x_key(self, node, select=None):
        """Set the x-axis dataset (see ``_set_axis``)."""
        return self._set_axis("x", node, select)

    def set_y_key(self, node, select=None):
        """Set the y-axis dataset (see ``_set_axis``)."""
        return self._set_axis("y", node, select)

    def _keep(self, text, prepared):
        """Keep the prepared data for the terminal plot view (UI thread).

        A density map keeps its counts and bin edges.
        """
        from h5forest.h5_forest import H5Forest

        self._rendered = (None, "")
        self._fractions = None
        if self.density:
            if not prepared[0].any():
                H5Forest().print("Cannot plot density: no points in range")
                return False
            self.terminal_plot = (text, *prepared)
            self.terminal_density = True
            return True

        x = np.concatenate([x for x, _ in prepared])
        y = np.concatenate([y for _, y in prepared])
        # plotext cannot place non-finite points (it raises mid-render)
        finite = np.isfinite(x) & np.isfinite(y)
        if not finite.any():
            H5Forest().print("Cannot plot: no finite (x, y) points")
            return False
        self.terminal_plot = (text, x[finite], y[finite])
        self.terminal_density = False
        return True

    def _terminal_axes(self, width, height, suffix=""):
        """Return a sized figure with the panel's labels, title and scales."""
        text = self.terminal_plot[0]
        rows = [row.split(": ")[1].strip() for row in text.split("\n")[:6]]
        x_key, y_key, x_label, y_label, x_scale, y_scale = rows
        fig = _terminal_figure(width, height)
        # Log scales are drawn as log10 values on linear axes (see
        # _log_axes): plotext's own log axes fail on a narrow range
        fig.label(x_label, "x")
        fig.label(y_label, "y")
        fig.title(f"{y_key} vs {x_key}{suffix}")
        return fig, x_scale, y_scale

    @staticmethod
    def _log_axes(fig, x, y, x_scale, y_scale):
        """Return ``x`` and ``y`` as log10 values where their axis is log,
        and a function labelling those axes in the original units.

        plotext's log axes pad a narrow range (e.g. constant 0.5) to below
        zero and then fail ("math domain error").
        """
        ticks = {}
        values = {"x": x, "y": y}
        for axis, scale in (("x", x_scale), ("y", y_scale)):
            if scale == "log":
                values[axis] = np.log10(np.asarray(values[axis], float))
                ticks[axis] = _log_ticks(
                    values[axis].min(), values[axis].max()
                )

        def label():
            """Set the ticks (after drawing, which resets them)."""
            for axis, (positions, labels) in ticks.items():
                fig.ruler(axis).ticks(positions, labels)

        return values["x"], values["y"], label

    def render(self, width, height):
        """Return the kept scatter plot as ANSI text of the given size.

        Called on every render of the plot view (UI thread only: plotext's
        figure is shared state). The result is reused until the size
        changes.
        """
        if self._rendered[0] == (width, height):
            return self._rendered[1]
        if self.terminal_density:
            self._rendered = (
                (width, height),
                self._render_density(width, height),
            )
            return self._rendered[1]

        _, x, y = self.terminal_plot
        fig, x_scale, y_scale = self._terminal_axes(width, height)
        x, y, label = self._log_axes(fig, x, y, x_scale, y_scale)

        # plotext takes ~10s per million points, so it only gets one point
        # per braille dot it would light. The extreme points alone fix the
        # limits, ticks and so the canvas size: build once to learn it
        if self._fractions is None:
            fx = _fraction(x)
            fy = _fraction(y, flip=True)
            ends = [fx.argmin(), fx.argmax(), fy.argmin(), fy.argmax()]
            self._fractions = (fx, fy, ends)
        fx, fy, ends = self._fractions
        fig.draw(fig.signal(x[ends], y[ends], marker="braille"))
        label()  # the tick labels' width sizes the canvas too
        fig.build()
        cols, lines = fig._parts.canvas.size()
        dots = _dots(fx, cols, 2) * 4 * lines + _dots(fy, lines, 4)
        point = np.full(8 * cols * lines, -1)
        point[dots] = np.arange(dots.size)  # any point in a dot will do
        point = point[point >= 0]
        fig.draw(fig.signal(x[point], y[point], marker="braille"))
        label()
        self._rendered = ((width, height), str(fig.build()))
        return self._rendered[1]

    def _render_density(self, width, height):
        """Shade each character cell by the density bin under its centre.

        Sampling the bin under each cell (rather than spreading bins over
        cells) leaves no blank stripes whether the bins are finer or coarser
        than the cells. Darker characters mean more points, in the
        terminal's own colours.
        """
        _, counts, x_edges, y_edges = self.terminal_plot
        fig, x_scale, y_scale = self._terminal_axes(
            width, height, " (density)"
        )
        # The bins are even in (log) axis units: work in those
        x_edges, y_edges, label = self._log_axes(
            fig, x_edges, y_edges, x_scale, y_scale
        )

        # Invisible points at the outer edges fix the limits to the map,
        # and so the canvas size: build once to learn it
        fig.draw(fig.signal(x_edges[[0, -1]], y_edges[[0, -1]], marker=" "))
        label()  # the tick labels' width sizes the canvas too
        fig.build()
        cols, lines = fig._parts.canvas.size()

        # Fractions along each axis of the cell centres (the inverse of
        # _dots: plotext keeps about half a cell clear at each end). The
        # bins are even in (log) axis units, so a fraction picks its bin
        left, right = 0.5016585662, 0.501516152
        fx = (np.arange(cols) + 0.5 - left) / (cols - left - right)
        fy = 1 - (np.arange(lines) + 0.5 - left) / (lines - left - right)
        fx, fy = np.clip(fx, 0, 1), np.clip(fy, 0, 1)
        nx, ny = counts.shape
        cell = counts[
            np.minimum((fx * nx).astype(int), nx - 1)[:, None],
            np.minimum((fy * ny).astype(int), ny - 1)[None, :],
        ]

        def place(fraction, edges):
            """Map axis fractions back to (log10) data values."""
            return edges[0] + fraction * (edges[-1] - edges[0])

        x, y = np.meshgrid(
            place(fx, x_edges), place(fy, y_edges), indexing="ij"
        )
        filled = cell > 0
        if not filled.any():  # every filled bin fell between cell centres
            label()
            return str(fig.build())
        x, y, value = x[filled], y[filled], cell[filled]
        if self.density_config["log_color"]:
            value = np.log10(value)
        span = (value.max() - value.min()) or 1
        level = (
            (value - value.min()) / span * (len(DENSITY_RAMP) - 1)
        ).round()
        for i, char in enumerate(DENSITY_RAMP):
            at = level == i
            if at.any():
                fig.draw(fig.signal(x[at], y[at], marker=char))
        label()
        return str(fig.build())

    def reset(self):
        """Reset the plotting text."""
        self.generation += 1
        self.plot_text = self.default_plot_text
        self.x_min = self.x_max = self.y_min = self.y_max = None
        self.density = False
        self.close()
        self.plot_params = {}
        return self.plot_text

    def _prepare(self, text, use_chunks):
        """
        Validate the axes and read the scatter data (worker thread).

        Args:
            text (str):
                The text to extract the plot parameters from.
            use_chunks (bool):
                Whether to read chunk by chunk.

        Returns:
            ``(x, y)`` array pairs to scatter, or for a density map the
            ``(counts, x_edges, y_edges)`` of its 2D histogram. None if
            validation failed.
        """

        from h5forest.h5_forest import H5Forest

        # An axis changed while we waited makes this plot stale: say nothing
        generation = self.generation

        def refuse(message):
            """Report why the plot cannot be made (unless it is stale)."""
            if generation == self.generation:
                H5Forest().print(message)

        # Don't move on until the data ranges are known
        self._join_thread("assignx_thread")
        self._join_thread("assigny_thread")

        # Unpack the scales
        split_text = text.split("\n")
        x_scale = split_text[4].split(": ")[1].strip()
        y_scale = split_text[5].split(": ")[1].strip()

        # Check that min/max values are available
        # If None after joining threads, it means get_min_max() failed
        for axis, vmin, vmax in (
            ("x", self.x_min, self.x_max),
            ("y", self.y_min, self.y_max),
        ):
            if vmin is None or vmax is None:
                refuse(
                    f"Cannot plot: failed to determine {axis}-axis data "
                    "range. See error above for details."
                )
                return None

        # Validate data for log scales
        for axis, scale, vmin in (
            ("x", x_scale, self.x_min),
            ("y", y_scale, self.y_min),
        ):
            if scale == "log" and vmin <= 0:
                refuse(
                    f"Cannot use log scale on {axis}-axis: data contains "
                    f"{'zero' if vmin == 0 else 'negative'} values "
                    f"(min = {vmin})"
                )
                return None

        if not self.density:
            return list(self._read_pairs(use_chunks))

        # Bin into a density map over the known ranges, adding up each
        # chunk's counts so memory stays bounded however many points
        try:
            nbins = _parse_bins(
                split_text[7].split(": ")[1].strip(),
                MAX_DENSITY_BINS,
                "density bins",
            )
        except ValueError as e:
            refuse(f"Error: {e}")
            return None
        if not np.isfinite(
            [self.x_min, self.x_max, self.y_min, self.y_max]
        ).all():
            refuse(
                "Cannot plot density: data range is not finite (the data "
                "may be empty or contain infinities)"
            )
            return None
        x_edges = _bin_edges(self.x_min, self.x_max, nbins, x_scale)
        y_edges = _bin_edges(self.y_min, self.y_max, nbins, y_scale)
        counts = np.zeros((nbins, nbins))
        for x_data, y_data in self._read_pairs(use_chunks):
            counts += np.histogram2d(x_data, y_data, (x_edges, y_edges))[0]
        return counts, x_edges, y_edges

    def _read_pairs(self, use_chunks):
        """Yield the ``(x, y)`` arrays to plot (in a worker thread).

        Load all at once unless the user wants chunking and x or y is
        chunked (both are read in the row chunks of the chunked one, x's
        if both are; the lengths match). Only the selected column or field
        is read.
        """
        x_node, x_col = self.plot_params["x"]
        y_node, y_col = self.plot_params["y"]
        chunked = next((n for n in (x_node, y_node) if n.is_chunked), None)
        with h5py.File(x_node.filepath, "r") as hdf:
            x_dset = hdf[x_node.h5path]
            y_dset = hdf[y_node.h5path]
            if not use_chunks or chunked is None or not x_node.shape[0]:
                yield x_dset[_index(..., x_col)], y_dset[_index(..., y_col)]
                return

            total = x_node.shape[0]
            description = "Density" if self.density else "Scatter"
            with ProgressBar(total=total, description=description) as pb:
                for (rows,) in chunk_slices(
                    chunked.shape[:1], chunked.chunks[:1]
                ):
                    x_data = x_dset[_index(rows, x_col)]
                    yield x_data, y_dset[_index(rows, y_col)]
                    pb.advance(step=x_data.size)

    def _draw(self, text, prepared):
        """
        Draw the scatter plot from the prepared data (UI thread).

        Args:
            text (str):
                The text to extract the plot parameters from.
            prepared:
                What ``_prepare`` returned.

        Returns:
            bool: Whether the figure was built.
        """
        from h5forest.h5_forest import H5Forest

        # Unpack the labels, scales and marker
        split_text = text.split("\n")
        x_label = split_text[2].split(": ")[1].strip()
        y_label = split_text[3].split(": ")[1].strip()
        x_scale = split_text[4].split(": ")[1].strip()
        y_scale = split_text[5].split(": ")[1].strip()
        marker = split_text[6].split(": ")[1].strip()

        # Build Matplotlib kwargs once so every chunk is drawn identically.
        # Null settings are removed and therefore inherit from the active
        # style rather than being passed as explicit None.
        scatter_kwargs = self._without_none(
            {
                "marker": marker,
                "color": self.scatter_config["color"],
                "s": self.scatter_config["marker_size"],
                "alpha": self.scatter_config["alpha"],
                "edgecolors": self.scatter_config["edge_color"],
                "linewidths": self.scatter_config["marker_line_width"],
            }
        )
        line_style = self.scatter_config["line_style"]

        # Several config spellings naturally mean "markers only"
        draw_line = str(line_style).lower() not in {"", "none", "null"}
        line_kwargs = self._without_none(
            {
                "linestyle": line_style,
                "color": self.scatter_config["line_color"]
                or self.scatter_config["color"],
                "linewidth": self.scatter_config["line_width"],
                "alpha": self.scatter_config["alpha"],
            }
        )

        self._create_figure()

        # Set the labels
        self.ax.set_xlabel(_math_safe(x_label))
        self.ax.set_ylabel(_math_safe(y_label))

        # Set the scale with error handling
        try:
            self.ax.set_xscale(x_scale)
        except Exception as e:
            H5Forest().print(f"Error setting x-scale to {x_scale}: {str(e)}")
            return False

        try:
            self.ax.set_yscale(y_scale)
        except Exception as e:
            H5Forest().print(f"Error setting y-scale to {y_scale}: {str(e)}")
            return False

        if self.density:
            counts, x_edges, y_edges = prepared
            # Log colours if configured, unless every bin is empty (nothing
            # to log-scale)
            log = self.density_config["log_color"] and counts.any()
            mesh = self.ax.pcolormesh(
                x_edges,
                y_edges,
                counts.T,
                norm=LogNorm() if log else None,
                cmap=self.density_config["colormap"],
            )
            self.fig.colorbar(mesh, ax=self.ax, label="Count")
            return True

        # One call for all chunks: one colour from the cycle and one
        # unbroken line
        x_data = np.concatenate([x for x, _ in prepared])
        y_data = np.concatenate([y for _, y in prepared])
        self.ax.scatter(x_data, y_data, **scatter_kwargs)
        if draw_line:
            self.ax.plot(x_data, y_data, **line_kwargs)

        return True


class HistogramPlotter(Plotter):
    """
    The histogram plotting class.

    Attributes:
        plot_params (dict):
            A dictionary to store the plot parameters.
        default_plot_text (str):
            The default text to display in the plotting TextArea.
        plot_text (str):
            The text to display in the plotting TextArea.
        x_min (float):
            The minimum value for the x-axis.
        x_max (float):
            The maximum value for the x-axis.
        hist (np.ndarray):
            The histogram.
        xs (np.ndarray):
            The x-axis grid.
        widths (np.ndarray):
            The bin widths.
    """

    # Shown while the histogram is computed in the background
    wait_message = "Generating histogram..."

    def __init__(self, plotting_config=None):
        """Initialise the histogram plotter."""
        # Call the parent class
        super().__init__(plotting_config)

        # As with scatter settings, repeat the defaults here so direct plotter
        # construction remains safe even when ConfigManager is not involved.
        histogram_config = {}
        if isinstance(plotting_config, dict):
            histogram_config = plotting_config.get("histogram", {})
        if not isinstance(histogram_config, dict):
            histogram_config = {}
        self.histogram_config = {
            "bins": histogram_config.get("bins", 50),
            "type": histogram_config.get("type", "bar"),
            "terminal_outline": histogram_config.get("terminal_outline", True),
            "color": histogram_config.get("color"),
            "edge_color": histogram_config.get("edge_color"),
            "line_width": histogram_config.get("line_width"),
            "alpha": histogram_config.get("alpha"),
        }

        # ConfigManager rejects unsupported types in the application path, but
        # this guard protects direct callers too. Falling back to bars keeps
        # the historical renderer and still leaves a warning explaining why.
        if self.histogram_config["type"] not in {
            "bar",
            "step",
            "stepfilled",
        }:
            warnings.warn(
                "Unknown plotting.histogram.type "
                f"'{self.histogram_config['type']}'; using 'bar'."
            )
            self.histogram_config["type"] = "bar"

        # Bin count remains editable in histogram mode. Starting the TextArea
        # from config makes that value the visible default rather than hiding a
        # different setting behind the interface.
        self.default_plot_text = (
            "data:        <key>\n"
            f"nbins:       {self.histogram_config['bins']}\n"
            "x-label:     <label>\n"
            "x-scale:     linear\n"
            "y-scale:     linear\n"
            "weights:     <none>\n"
            "y-values:    counts\n"
        )

        # Define the text for the plotting TextArea
        self.plot_text = self.default_plot_text

        # Initialise containers for minima and maxima
        self.x_min = None
        self.x_max = None

        # Initialise the scaling of each axis (we'll assume linear for now)
        self.x_scale = "linear"
        self.y_scale = "linear"

        # Plotting data containers
        # Throw the old result away before starting. If this computation fails
        # we must report that failure, not quietly redraw the previous dataset.
        self.hist = None
        self.xs = None
        self.widths = None
        self.bin_edges = None

        # The (data, weights) selections drawn together with the current
        # one, and the data ranges we have already read for them
        self.overlay = []
        self._ranges = {}

        # The (label, counts) of every histogram drawn together (empty when
        # there is only the one in self.hist)
        self.overlaid = []

        # Attributes for working with threads
        self.assign_data_thread = None
        self.compute_hist_thread = None

    @property
    def data_assigned(self):
        """Return whether data has been assigned."""
        return "data" in self.plot_params

    def set_data_key(self, node, select=None):
        """
        Set the data key (a dataset or a column/field of one) for the plot.

        This will set the plot parameter for the data key and update the
        plotting text.

        Args:
            node (h5forest.h5_forest.Node):
                The node to use for the data.
            select (int or str):
                The column of a 2D node or field of a compound node to
                use, None to use a 1D node whole.
        """
        # Set the plot parameter for the data key (any plot in progress for
        # the old selection is now stale)
        self.generation += 1
        self.plot_params["data"] = (node, select)

        # Set the text in the plotting area
        label = selection_label(node.path, select)
        split_text = self.plot_text.split("\n")
        split_text[0] = f"data:        {label}"
        split_text[2] = f"x-label:     {self._x_label(node, select)}"
        self.plot_text = "\n".join(split_text)

        # Clear the old range up front. A failed worker should leave an
        # obviously unavailable range, never values from the previous data.
        self.x_min = None
        self.x_max = None

        def publish(vmin, vmax):
            self.x_min, self.x_max = vmin, vmax

        self._range_thread("assign_data_thread", node, select, publish)

        return self.plot_text

    def _x_label(self, node, select):
        """
        Return the automatic x-axis label for a newly selected dataset.

        On its own that is the dataset's label. Drawn together with an
        overlay it is the end of the paths they all share, since the axis
        belongs to all of them (unless they share nothing).

        Args:
            node (h5forest.h5_forest.Node):
                The newly selected dataset.
            select (int or str):
                Its column or field, if any.
        """
        datas = [data for data, _ in self.overlay] + [(node, select)]
        shared = _shared_label(
            [escape_controls(data.path) for data, _ in datas],
            [_select_suffix(sel) for _, sel in datas],
        )
        return shared or selection_label(node.path, select)

    def _selections(self):
        """
        Return the (data, weights) selections that are drawn together.

        That is everything in the overlay along with the current selection,
        which goes last (and only once if it is in the overlay too).
        """
        current = (
            self.plot_params.get("data"),
            self.plot_params.get("weights"),
        )
        return [s for s in self.overlay if s != current] + [current]

    def weights_problem(self, node, select=None):
        """
        Explain why a selection cannot weight the data (None if it can).

        Args:
            node (h5forest.h5_forest.Node):
                The weights dataset.
            select (int or str):
                The column of a 2D node or field of a compound node to
                use, None for the whole dataset.
        """
        label = selection_label(node.path, select)
        with h5py.File(node.filepath, "r") as hdf:
            dtype = hdf[node.h5path].dtype
        if isinstance(select, str):
            dtype = dtype[select]
        if dtype.kind not in "biuf":
            return f"Cannot use {label} as weights: it is not numeric"
        data, data_select = self.plot_params["data"]
        n = data.selected_size(data_select)
        nw = node.selected_size(select)
        if n != nw:
            return (
                f"Cannot use {label} as weights: it has {nw} values but "
                f"{selection_label(data.path, data_select)} has {n}"
            )
        return None

    def set_weights_key(self, node, select=None):
        """
        Set the weights (a dataset or a column/field of one) for the plot.

        Args:
            node (h5forest.h5_forest.Node):
                The node to use for the weights.
            select (int or str):
                The column of a 2D node or field of a compound node to
                use, None for the whole dataset.
        """
        self.generation += 1
        self.plot_params["weights"] = (node, select)
        split_text = self.plot_text.split("\n")
        split_text[5] = f"weights:     {selection_label(node.path, select)}"
        self.plot_text = "\n".join(split_text)
        return self.plot_text

    def clear_weights(self):
        """Stop weighting the data, going back to plain counts."""
        self.generation += 1
        self.plot_params.pop("weights", None)
        split_text = self.plot_text.split("\n")
        split_text[5] = "weights:     <none>"
        self.plot_text = "\n".join(split_text)
        return self.plot_text

    def add_overlay(self):
        """
        Add the current selection to the histograms drawn together.

        The data (and weights, if any) selected now will be drawn in the
        same bins as whatever is selected when the histogram is shown.

        Returns:
            int:
                The number of selections now in the overlay.
        """
        # Nothing to do if we already have this one
        data = self.plot_params["data"]
        selection = (data, self.plot_params.get("weights"))
        if selection in self.overlay:
            return len(self.overlay)

        # Any plot in progress is now stale
        self.generation += 1
        self.overlay.append(selection)

        # Have we already read the range of this data? If so hold on to it
        # (otherwise it is read when the histograms are computed)
        if self.x_min is not None and self.x_max is not None:
            self._ranges[data] = (self.x_min, self.x_max)

        return len(self.overlay)

    def clear_overlay(self):
        """Forget the selections drawn together with the current one."""
        self.generation += 1
        self.overlay = []
        self._ranges = {}

    @staticmethod
    def _is_density(text):
        """
        Return whether the config asks for a density rather than counts.

        Args:
            text (str):
                The text to extract the plot parameters from.
        """
        rows = text.split("\n")
        return (
            len(rows) > 6 and rows[6].partition(": ")[2].strip() == "density"
        )

    def compute_hist(self, text, use_chunks=False):
        """
        Compute the histogram.

        Args:
            text (str):
                The text to extract the plot parameters from.
            use_chunks (bool):
                Whether to use chunked processing.
        """

        # The weights are first read here (they have no range check), so a
        # missing filter needs the readable message here too
        @handle_plugins
        def run_in_thread():
            """Compute the histogram."""
            # Unpack the node (and the weights, if any)
            node, select = self.plot_params["data"]
            weights = self.plot_params.get("weights")
            if weights is not None:
                # The data may have been reselected since the weights were
                problem = self.weights_problem(*weights)
                if problem is not None:
                    raise ValueError(problem)

            def read_weights(hdf, rows):
                """Read the weights for ``rows`` (NaN weights count as 0)."""
                if weights is None:
                    return None
                w = hdf[weights[0].h5path][_index(rows, weights[1])]
                # In float64: small types (uint8, float16) would overflow
                # when np.histogram sums them
                w = np.asarray(w, dtype=np.float64)
                return np.where(np.isnan(w), 0, w)

            # Split the text
            split_text = text.split("\n")

            # Unpack the number of bins
            nbins = _parse_bins(
                split_text[1].split(": ")[1].strip(), MAX_HIST_BINS, "nbins"
            )

            # Unpack scales
            x_scale = split_text[3].split(": ")[1].strip()

            # We need to wait for the data assignment thread to finish
            self._join_thread("assign_data_thread")

            # Check that min/max values are available
            # If None after joining thread, it means get_min_max() failed
            if self.x_min is None or self.x_max is None:
                raise ValueError(
                    "Cannot compute histogram: failed to determine data range"
                )

            # Bins need a finite range (NaNs are already ignored by
            # get_min_max, infinities are not something we can bin)
            if not np.isfinite([self.x_min, self.x_max]).all():
                raise ValueError(
                    "Cannot compute histogram: data range "
                    f"({self.x_min}, {self.x_max}) is not finite"
                )
            x_min, x_max = self.x_min, self.x_max

            # Everything in the overlay is drawn along with the current
            # selection (which goes last, and only once)
            selections = self._selections()

            # Which of them reaches lowest? (a log scale needs to say so)
            lowest = "data"

            # They all share one set of bins so the comparison is fair,
            # which means we need the range of each of them
            for data, _ in selections[:-1]:
                if data not in self._ranges:
                    self._ranges[data] = data[0].get_min_max(select=data[1])
                other_min, other_max = self._ranges[data]
                if other_min is None or other_max is None:
                    raise ValueError(
                        "Cannot compute histogram: failed to determine the "
                        "data range of "
                        f"{selection_label(data[0].path, data[1])}"
                    )
                if not np.isfinite([other_min, other_max]).all():
                    raise ValueError(
                        "Cannot compute histogram: data range "
                        f"({other_min}, {other_max}) of "
                        f"{selection_label(data[0].path, data[1])} is not "
                        "finite"
                    )
                if other_min < x_min:
                    lowest = selection_label(data[0].path, data[1])
                x_min, x_max = min(x_min, other_min), max(x_max, other_max)

            # Validate data for log scale
            if x_scale == "log":
                if x_min <= 0:
                    raise ValueError(
                        f"Cannot use log scale: {lowest} contains "
                        f"{'zero' if x_min == 0 else 'negative'} values "
                        f"(min = {x_min})"
                    )
            bins = _bin_edges(x_min, x_max, nbins, x_scale)

            # Count each selection in turn (read_weights reads whichever
            # weights we are on, and the current selection is last so its
            # counts are what we are left holding)
            hists = []
            for (node, select), weights in selections:
                # Use chunk preference to determine if we should load in
                # chunks. Load all at once if:
                # 1. User preference is to not use chunking
                #    (use_chunks == False)
                # 2. Dataset is not chunked
                should_load_all = not use_chunks or not node.is_chunked

                if should_load_all:
                    # Get the data all at once
                    with h5py.File(node.filepath, "r") as hdf:
                        data = hdf[node.h5path][_index(..., select)]
                        w = read_weights(hdf, ...)

                    # Compute the histogram
                    hist, _ = np.histogram(data, bins=bins, weights=w)

                else:
                    # Load in chunks - read the data chunk by chunk and add
                    # each chunk's histogram to the total
                    # Initialise the histogram
                    hist = np.zeros(nbins)

                    # Get the data
                    with h5py.File(node.filepath, "r") as hdf:
                        data = hdf[node.h5path]

                        # Loop over the chunks
                        total = node.selected_size(select)
                        with ProgressBar(
                            total=total, description="Hist"
                        ) as pb:
                            for slices in chunk_slices(
                                node.shape, node.chunks, select
                            ):
                                # Get the chunk
                                chunk_data = data[slices]

                                # Compute the histogram for the chunk,
                                # weighting by the same rows of the weights
                                chunk_density, _ = np.histogram(
                                    chunk_data,
                                    bins=bins,
                                    weights=read_weights(hdf, slices[0]),
                                )

                                # Add it to the total
                                hist += chunk_density

                                pb.advance(step=chunk_data.size)

                hists.append(hist)

            # Are we drawing several together? If so label each one by the
            # part of its path the others don't share (saying what weights
            # it, since the same data can be in there more than once)
            overlaid = []
            if len(selections) > 1:
                labels = _distinct_labels(
                    [escape_controls(d[0].path) for d, _ in selections],
                    [_select_suffix(d[1]) for d, _ in selections],
                )

                # The name of the weights is enough, unless two different
                # weights would then read the same
                used = {w for _, w in selections if w is not None}
                names = {
                    w: selection_label(w[0].path.rsplit("/", 1)[-1], w[1])
                    for w in used
                }
                if len(set(names.values())) < len(used):
                    names = {w: selection_label(w[0].path, w[1]) for w in used}

                for label, (_, weighted_by), counts in zip(
                    labels, selections, hists
                ):
                    if weighted_by is not None:
                        label += f" (weighted by {names[weighted_by]})"
                    overlaid.append((label, counts))

            # Publish everything together at the end so a reader never
            # sees counts and bins from different computations
            self.widths = bins[1:] - bins[:-1]
            self.xs = (bins[1:] + bins[:-1]) / 2
            self.bin_edges = bins
            self.overlaid = overlaid
            self.hist = hist

        self.hist = None
        self.overlaid = []
        self.xs = None
        self.widths = None
        self.bin_edges = None
        self.compute_hist_thread = start_worker(run_in_thread, PlotThread)

        return self.plot_text

    def _prepare(self, text, use_chunks):
        """
        Wait for the histogram computation and validate it (worker thread).

        Args:
            text (str):
                The text to extract the plot parameters from.
            use_chunks (bool):
                Unused, the chunking choice was made in ``compute_hist``.

        Returns:
            bool: True when ready to draw, None if validation failed.
        """
        from h5forest.h5_forest import H5Forest

        # Data reselected while we waited makes this plot stale: say nothing
        generation = self.generation

        def refuse(message):
            """Report why the plot cannot be made (unless it is stale)."""
            if generation == self.generation:
                H5Forest().print(message)

        # Don't move on until the histogram is computed
        if self.compute_hist_thread is None:
            raise RuntimeError("histogram has not been computed")
        self._join_thread("compute_hist_thread")

        y_scale = text.split("\n")[4].split(": ")[1].strip()

        # Check that histogram was computed successfully
        # If None after joining thread, it means compute_hist failed
        if self.hist is None:
            refuse(
                "Cannot plot histogram: histogram computation failed. "
                "See error above for details."
            )
            return None

        # It is perfectly normal for some histogram bins to be empty, and
        # Matplotlib simply leaves those bars out on a log axis. We only need
        # to stop when every bin is empty because then there is no finite value
        # that Matplotlib can display.
        drawn = [counts for _, counts in self.overlaid] or [self.hist]
        if y_scale == "log" and not any(np.any(h > 0) for h in drawn):
            refuse(
                "Cannot use log scale on y-axis: histogram contains no "
                "positive counts"
            )
            return None

        return True

    def _draw(self, text, prepared):
        """
        Draw the computed histogram (UI thread).

        Args:
            text (str):
                The text to extract the plot parameters from.
            prepared:
                Unused, the histogram lives on the plotter.

        Returns:
            bool: Whether the figure was built.
        """
        from h5forest.h5_forest import H5Forest

        # Unpack the labels scales
        split_text = text.split("\n")
        x_label = split_text[2].split(": ")[1].strip()
        x_scale = split_text[3].split(": ")[1].strip()
        y_scale = split_text[4].split(": ")[1].strip()

        self._create_figure()

        # These kwargs apply to all supported histogram artists. As elsewhere,
        # null means "let Matplotlib's current style decide" and is omitted.
        artist_kwargs = self._without_none(
            {
                "color": self.histogram_config["color"],
                "edgecolor": self.histogram_config["edge_color"],
                "linewidth": self.histogram_config["line_width"],
                "alpha": self.histogram_config["alpha"],
            }
        )

        # Are we showing counts or a density?
        density = self._is_density(text)
        hist = _density(self.hist, self.bin_edges) if density else self.hist

        # Are we drawing several histograms together? Those are always
        # outlines, one colour each: bars or fills would hide each other (so
        # the type and colours in the config are for a single histogram)
        if self.overlaid:
            outline_kwargs = self._without_none(
                {
                    "linewidth": self.histogram_config["line_width"],
                    "alpha": self.histogram_config["alpha"],
                }
            )
            for label, counts in self.overlaid:
                if density:
                    counts = _density(counts, self.bin_edges)
                self.ax.stairs(
                    counts,
                    self.bin_edges,
                    label=_math_safe(label),
                    **outline_kwargs,
                )
            self.ax.legend()

        # Bars use centres and widths, while step renderers need the original
        # bin edges. ``stepfilled`` is the same stairs artist with its fill
        # flag enabled, so the two step variants can share this branch cleanly.
        elif self.histogram_config["type"] == "bar":
            self.ax.bar(
                self.xs,
                hist,
                width=self.widths,
                **artist_kwargs,
            )
        else:
            self.ax.stairs(
                hist,
                self.bin_edges,
                fill=self.histogram_config["type"] == "stepfilled",
                **artist_kwargs,
            )

        # Set the labels
        self.ax.set_xlabel(_math_safe(x_label))
        weighted = [w is not None for _, w in self._selections()]
        if density:
            self.ax.set_ylabel("Density")
        elif all(weighted):
            self.ax.set_ylabel("Weighted count")
        elif any(weighted):
            # Some are weighted and some aren't (the legend says which)
            self.ax.set_ylabel("Count")
        else:
            self.ax.set_ylabel("$N$")

        # Set the scale with error handling
        try:
            self.ax.set_xscale(x_scale)
        except Exception as e:
            H5Forest().print(f"Error setting x-scale to {x_scale}: {str(e)}")
            return False

        try:
            self.ax.set_yscale(y_scale)
        except Exception as e:
            H5Forest().print(f"Error setting y-scale to {y_scale}: {str(e)}")
            return False

        return True

    def _keep(self, text, prepared):
        """Keep the histogram for the terminal plot view (UI thread)."""
        self.terminal_plot = (
            text,
            self.hist.copy(),
            self.bin_edges.copy(),
            [(label, counts.copy()) for label, counts in self.overlaid],
        )
        self._rendered = (None, "")
        return True

    def render(self, width, height):
        """Return the kept histogram as ANSI text of the given size.

        UI thread only, like ``ScatterPlotter.render``. The result is reused
        until the size changes.
        """
        if self._rendered[0] == (width, height):
            return self._rendered[1]

        text, hist, all_edges, overlaid = self.terminal_plot
        rows = [row.split(": ")[1].strip() for row in text.split("\n")[:5]]
        key, _, x_label, x_scale, y_scale = rows
        density = self._is_density(text)

        # Everything we draw goes through the same steps, whether that is
        # the one histogram or several of them together (a density is
        # worked out after merging, merged bins are wider)
        hists = []
        for _, counts in overlaid or [("", hist)]:
            counts, edges = _merge_bins(counts, all_edges, 2 * width)
            hists.append(_density(counts, edges) if density else counts)

        # Several histograms get a legend under the plot (plotext's own
        # sits on top of the data), in as many lines as it needs up to a
        # third of the height
        legend = []
        for (label, _), marker in zip(
            overlaid, itertools.cycle(OVERLAY_MARKERS)
        ):
            entry = f"{OVERLAY_KEYS.get(marker, marker)} {label}"
            if legend and len(legend[-1]) + 3 + len(entry) <= width:
                legend[-1] += "   " + entry
            else:
                legend.append(entry)
        if len(legend) > height // 3:
            legend = legend[: height // 3]
            if legend:
                legend[-1] = legend[-1][: width - 2] + " …"

        fig = _terminal_figure(width, height - len(legend))
        fig.label(x_label, "x")
        fig.label("Density" if density else "N", "y")

        # The title names the data, which the legend does when there are
        # several histograms
        if not overlaid:
            fig.title(key)

        # plotext bars are drawn on linear axes (its log axes would size
        # them wrongly and cannot place their zero base), so log scales are
        # drawn as log10 values with ticks labelled in the original units.
        # Drawing bars resets the ticks, so they are set afterwards
        ticks = {}
        if x_scale == "log":
            edges = np.log10(edges)
            ticks["x"] = _log_ticks(edges[0], edges[-1])
        if y_scale == "log":
            logged = [
                np.log10(h, where=h > 0, out=np.full(h.shape, np.nan))
                for h in hists
            ]
            # Rest the bars just below the smallest count so it still shows
            base = np.nanmin(logged) - 0.3
            hists = [np.nan_to_num(values - base) for values in logged]
            ticks["y"] = _log_ticks(base, np.nanmax(logged), base)

        # Several histograms together are drawn as outlines, each with its
        # own marker and a legend entry (bars would hide each other)
        if overlaid:
            for counts, marker in zip(hists, itertools.cycle(OVERLAY_MARKERS)):
                outline = fig.signal(
                    np.repeat(edges, 2)[1:-1],
                    np.repeat(counts, 2),
                    marker=marker,
                )
                fig.draw(outline.lines())
        else:
            fig.draw(
                fig.bar(
                    (edges[1:] + edges[:-1]) / 2,
                    hists[0],
                    width=1,
                    fill=not self.histogram_config["terminal_outline"],
                )
            )
        for axis, (positions, labels) in ticks.items():
            fig.ruler(axis).ticks(positions, labels)
        # Setting y ticks after filled bars makes plotext rescale the x-axis,
        # so pin it to the bin edges
        fig.ruler("x").lim(edges[0], edges[-1])
        plot = "\n".join([str(fig.build()).rstrip("\n"), *legend])
        self._rendered = ((width, height), plot)
        return self._rendered[1]

    def reset(self):
        """Reset the histogram."""
        self.generation += 1
        self.hist = None
        self.xs = None
        self.widths = None
        self.bin_edges = None
        self.overlay = []
        self._ranges = {}
        self.overlaid = []
        self.plot_text = self.default_plot_text
        self.close()
        self.plot_params = {}
        return self.plot_text
