"""Bounded heatmap previews for two-dimensional HDF5 selections."""

from dataclasses import dataclass

import h5py
import numpy as np
from matplotlib.colors import LogNorm
from prompt_toolkit.utils import get_cwidth

from h5forest.errors import handle_plugins
from h5forest.plotting import DENSITY_RAMP, Plotter, _math_safe

# The terminal size is not necessarily bounded (e.g. a resized pane or a
# programmatic caller). Bound the number of samples requested per axis.
MAX_HEATMAP_AXIS = 512


@dataclass(frozen=True)
class HeatmapData:
    """A sampled plane and its range, excluding masked values."""

    values: np.ndarray
    path: str
    log: bool
    vmin: float
    vmax: float
    selection_shape: tuple[int, int]


def _valid(values, log):
    """Select finite values, and only positive ones on a log colour scale."""
    finite = np.isfinite(values)
    return finite & (values > 0) if log else finite


def _row_limit(height):
    """Leave space for title and range, but always sample at least once."""
    return max(1, height - 2)


def _fit(text, width):
    """Keep a label within the pane, escaping non-printable path characters."""
    text = "".join(c if c.isprintable() else repr(c)[1:-1] for c in text)
    end = 0
    for i, c in enumerate(text):
        end += get_cwidth(c)
        if end > width:
            return text[:i]
    return text


class HeatmapPlotter(Plotter):
    """Display a bounded, strided sample of a numeric dataset plane."""

    @handle_plugins
    def _prepare(self, text, use_chunks=False):
        """Read one hyperslab, preserving the user's selected slice grid."""
        node, index, width, height, log = text
        if not node.is_dataset or node.shape is None:
            raise ValueError("Heatmaps require a numeric dataset")
        if node.in_special_file:
            raise ValueError("Cannot plot data stored in a special file")
        with h5py.File(node.filepath, "r") as hdf:
            dataset = hdf[node.h5path]
            if (
                not isinstance(dataset, h5py.Dataset)
                or dataset.shape is None
                or dataset.dtype.kind not in "biuf"
            ):
                raise ValueError("Heatmaps require a real numeric dataset")
            shape = dataset.shape
            if len(index) > len(shape):
                raise ValueError("Too many indices for the heatmap dataset")
            index = index + (slice(None),) * (len(shape) - len(index))
            if sum(isinstance(i, slice) for i in index) != 2:
                raise ValueError("Select exactly two slice axes for a heatmap")

            limits = iter(
                (
                    min(MAX_HEATMAP_AXIS, _row_limit(height)),
                    min(MAX_HEATMAP_AXIS, max(1, width)),
                )
            )
            selection = []
            selection_shape = []
            for dim, item in zip(shape, index):
                if not isinstance(item, slice):
                    if not -dim <= item < dim:
                        raise ValueError("Heatmap index is out of range")
                    selection.append(item)
                    continue
                start, stop, step = item.indices(dim)
                if step < 1:
                    raise ValueError("Heatmap slice steps must be positive")
                count = max(0, (stop - start + step - 1) // step)
                if not count:
                    raise ValueError("Heatmap selection is empty")
                selection_shape.append(count)
                # Decimate across the selection rather than taking a leading
                # corner. Multiplying its step preserves the selected indices.
                factor = -(-count // next(limits))
                selection.append(slice(start, stop, step * factor))
            values = np.asarray(dataset[tuple(selection)], dtype=float)

        valid = _valid(values, log)
        if not valid.any():
            raise ValueError(
                "Heatmap sample has no positive finite values"
                if log
                else "Heatmap sample has no finite values"
            )
        finite = values[valid]
        path = node.path
        if len(shape) > 2:
            # Show the requested plane, not the additional sampling stride.
            axes = []
            for dim, item in zip(shape, index):
                if isinstance(item, slice):
                    start, stop, step = item.indices(dim)
                    axes.append(f"{start}:{stop}:{step}")
                else:
                    axes.append(str(item))
            path += "[" + ", ".join(axes) + "]"
        return HeatmapData(
            values,
            path,
            log,
            float(finite.min()),
            float(finite.max()),
            tuple(selection_shape),
        )

    def _keep(self, text, prepared):
        """Keep the sample for terminal redraws at different pane sizes."""
        self.terminal_plot = prepared
        self._rendered = (None, "")
        return True

    def render(self, width, height):
        """Render a character heatmap and the sampled value range."""
        if self.terminal_plot is None or width < 1 or height < 1:
            return ""
        if self._rendered[0] == (width, height):
            return self._rendered[1]
        sample = self.terminal_plot
        values = sample.values[
            :: -(-sample.values.shape[0] // _row_limit(height)),
            :: -(-sample.values.shape[1] // width),
        ]
        valid = _valid(values, sample.log)
        chars = np.full(values.shape, "?", dtype="<U1")
        scaled = values[valid]
        lo, hi = sample.vmin, sample.vmax
        if sample.log:
            scaled = np.log10(scaled)
            lo, hi = np.log10(lo), np.log10(hi)
        if hi == lo:
            chars[valid] = DENSITY_RAMP[len(DENSITY_RAMP) // 2]
        else:
            # Avoid overflowing the range for large, opposite-sign floats.
            if not np.isfinite(hi - lo):
                scaled, lo, hi = scaled / 2, lo / 2, hi / 2
            fraction = np.clip((scaled - lo) / (hi - lo), 0, 1)
            ramp = np.array(list(DENSITY_RAMP))
            chars[valid] = ramp[
                np.rint(fraction * (len(ramp) - 1)).astype(int)
            ]

        lines = []
        if height >= 2:
            scale = "log" if sample.log else "linear"
            lines.append(_fit(f"{sample.path} ({scale} heatmap)", width))
        if height >= 3:
            lines.append(
                _fit(
                    f"Sample min={sample.vmin:.6g} max={sample.vmax:.6g}",
                    width,
                )
            )
        lines.extend("".join(row) for row in chars)
        self._rendered = ((width, height), "\n".join(lines))
        return self._rendered[1]

    def _draw(self, text, prepared):
        """Draw the same sample in a Matplotlib window or kitty view."""
        self._create_figure()
        values = np.ma.array(
            prepared.values, mask=~_valid(prepared.values, prepared.log)
        )
        norm = LogNorm() if prepared.log else None
        label = "Value"
        # Matplotlib's colourbar creates extra limits and ticks. Near the
        # float extremes these calculations can overflow or round to zero.
        # Use clearly labelled display units in that case, not altered data.
        scale = max(abs(prepared.vmin), abs(prepared.vmax))
        if prepared.log and (prepared.vmin < 1e-150 or scale > 1e150):
            values = np.ma.log10(values)
            norm = None
            label = "log10(Value)"
        elif not prepared.log and (scale > 1e150 or 0 < scale < 1e-150):
            values = values / scale
            label = f"Value × {scale:.6g}"
        image = self.ax.imshow(
            values,
            interpolation="nearest",
            aspect="auto",
            origin="upper",
            norm=norm,
        )
        self.ax.set_title(_math_safe(prepared.path))
        self.ax.set_xlabel(
            f"Sample column (min={prepared.vmin:.6g}, max={prepared.vmax:.6g})"
        )
        self.ax.set_ylabel("Sample row")
        self.fig.colorbar(image, ax=self.ax, label=label)
        return True
