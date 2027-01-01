"""Heatmap tests using small, independent HDF5 fixtures and headless plots."""

import base64
import io
import re
import struct
from unittest.mock import Mock, patch

import h5py
import numpy as np
import pytest
from matplotlib.colors import LogNorm
from prompt_toolkit.utils import get_cwidth

from h5forest import kitty_graphics
from h5forest.heatmap import HeatmapPlotter
from h5forest.node import Node
from h5forest.utils import parse_index


def _node(tmp_path, data=None, name="matrix", **kwargs):
    """Return an ordinary Node whose HDF5 file is closed before plotting."""
    path = str(tmp_path / "heatmap.h5")
    with h5py.File(path, "w") as hdf:
        root = Node("root", hdf, path)
        dataset = hdf.create_dataset(name, data=data, **kwargs)
        return Node(name, dataset, path, parent=root)


def _request(node, expression="", width=80, height=24, log=False):
    index = parse_index(expression, node.shape) if expression else ()
    return node, index, width, height, log


@pytest.mark.parametrize("use_chunks", [False, True])
@pytest.mark.parametrize(
    "expression, index",
    [
        ("", (slice(None), slice(None))),
        ("[-4:-1:2, 1:7:2]", (slice(-4, -1, 2), slice(1, 7, 2))),
    ],
)
def test_prepare_numeric_slice(tmp_path, use_chunks, expression, index):
    """Plot a selection of real chunked data, preserving spatial layout."""
    data = np.arange(42).reshape(6, 7)
    node = _node(tmp_path, data, chunks=(2, 3))
    plotter = HeatmapPlotter()
    prepared = plotter._prepare(_request(node, expression), use_chunks)
    assert prepared is not None
    np.testing.assert_array_equal(prepared.values, data[index])
    assert prepared.selection_shape == data[index].shape
    assert prepared.path == node.path
    assert prepared.vmin == data[index].min()
    assert prepared.vmax == data[index].max()
    assert not prepared.log


@pytest.mark.parametrize("expression", ["[-2]", "[-2, :, :]"])
def test_prepare_cube_slice_with_trailing_axes(tmp_path, expression):
    data = np.arange(3 * 4 * 5).reshape(3, 4, 5)
    node = _node(tmp_path, data)
    sample = HeatmapPlotter()._prepare(_request(node, expression))
    np.testing.assert_array_equal(sample.values, data[-2])
    assert sample.selection_shape == (4, 5)


def test_prepare_nonadjacent_slice_axes(tmp_path):
    data = np.arange(3 * 4 * 5 * 6).reshape(3, 4, 5, 6)
    node = _node(tmp_path, data)
    sample = HeatmapPlotter()._prepare(_request(node, "[:, 2, 1:4:2, -1]"))
    np.testing.assert_array_equal(sample.values, data[:, 2, 1:4:2, -1])
    assert sample.selection_shape == (3, 2)


def test_large_read_is_one_bounded_hyperslab(tmp_path, monkeypatch):
    # Real chunked dataset, not a mocked reader that could hide an eager read.
    data = np.arange(1025 * 1031, dtype=np.int32).reshape(1025, 1031)
    node = _node(tmp_path, data, chunks=(64, 64))
    reads = []
    original = h5py.Dataset.__getitem__

    def getitem(dataset, index, *args, **kwargs):
        result = original(dataset, index, *args, **kwargs)
        reads.append((index, result.shape))
        return result

    monkeypatch.setattr(h5py.Dataset, "__getitem__", getitem)
    sample = HeatmapPlotter()._prepare(
        _request(node, width=3000, height=3000), use_chunks=True
    )
    # 1025 and 1031 require step 3 to fit within 512 samples per axis.
    assert reads == [((slice(0, 1025, 3), slice(0, 1031, 3)), (342, 344))]
    np.testing.assert_array_equal(sample.values, data[::3, ::3])
    assert sample.selection_shape == data.shape
    assert sample.values.size <= 512**2


def test_sample_respects_original_stride_and_pane(tmp_path):
    data = np.arange(19 * 22).reshape(19, 22)
    node = _node(tmp_path, data)
    sample = HeatmapPlotter()._prepare(
        _request(node, "[1:18:2, 2:21:3]", width=4, height=5)
    )
    np.testing.assert_array_equal(sample.values, data[1:18:6, 2:21:6])
    assert sample.selection_shape == (9, 7)
    assert sample.values.shape == (3, 4)


@pytest.mark.parametrize("dtype", [np.bool_, np.uint16, np.int16, np.float32])
def test_prepare_numeric_types(tmp_path, dtype):
    data = np.array([[0, 1, 2], [3, 4, 5]], dtype=dtype)
    sample = HeatmapPlotter()._prepare(_request(_node(tmp_path, data)))
    np.testing.assert_array_equal(sample.values, data)
    assert sample.values.dtype.kind == "f"


@pytest.mark.parametrize(
    "data, expression, message",
    [
        (np.arange(5), "", "two slice axes"),
        (np.zeros((2, 3, 4)), "", "two slice axes"),
        (np.ones((2, 3)), "[1]", "two slice axes"),
        (np.ones((2, 3)), "[0:0, :]", "selection is empty"),
        (np.empty((0, 3)), "", "selection is empty"),
        (np.array(4), "", "two slice axes"),
        (np.ones((2, 2), dtype=complex), "", "real numeric dataset"),
        (np.array([[b"a", b"b"]]), "", "real numeric dataset"),
        (np.zeros((2, 2), dtype=[("x", "f8")]), "", "real numeric dataset"),
    ],
)
def test_prepare_rejects_invalid_selection(
    tmp_path, data, expression, message
):
    with pytest.raises(ValueError, match=message):
        HeatmapPlotter()._prepare(_request(_node(tmp_path, data), expression))


@pytest.mark.parametrize(
    "index, message",
    [
        ((slice(None),) * 4, "Too many indices"),
        ((5, slice(None), slice(None)), "out of range"),
        ((-4, slice(None), slice(None)), "out of range"),
        ((0, slice(None, None, -1), slice(None)), "positive"),
    ],
)
def test_direct_invalid_indices(tmp_path, index, message):
    node = _node(tmp_path, np.ones((3, 4, 5)))
    with pytest.raises(ValueError, match=message):
        HeatmapPlotter()._prepare((node, index, 80, 24, False))


def test_prepare_group_and_special_file_are_not_read(tmp_path, monkeypatch):
    with h5py.File(tmp_path / "groups.h5", "w") as hdf:
        root = Node("root", hdf, str(tmp_path / "groups.h5"))
    node = _node(tmp_path, np.ones((2, 2)))
    monkeypatch.setattr(node, "in_special_file", True)
    with patch("h5forest.heatmap.h5py.File") as opened:
        with pytest.raises(ValueError, match="numeric dataset"):
            HeatmapPlotter()._prepare(_request(root))
        with pytest.raises(ValueError, match="special file"):
            HeatmapPlotter()._prepare(_request(node))
        opened.assert_not_called()


def test_empty_hdf5_dataset_and_stale_shape(tmp_path):
    node = _node(
        tmp_path, dtype="f8"
    )  # HDF5 null dataspace (not [] or scalar)
    assert node.shape is None
    with pytest.raises(ValueError, match="numeric dataset"):
        HeatmapPlotter()._prepare(_request(node))

    # A previously selected array might be replaced before its worker reads.
    node.shape = (2, 2)
    with pytest.raises(ValueError, match="numeric dataset"):
        HeatmapPlotter()._prepare(_request(node))


@pytest.mark.parametrize("log", [False, True])
def test_masked_values_and_range(tmp_path, log):
    data = np.array([[0, -3, np.nan, 1], [np.inf, -np.inf, 10, 100]])
    node = _node(tmp_path, data)
    sample = HeatmapPlotter()._prepare(_request(node, log=log))
    np.testing.assert_array_equal(sample.values, data)
    assert sample.log is log
    assert sample.vmin == (1 if log else -3)
    assert sample.vmax == 100


@pytest.mark.parametrize(
    "data, log, message",
    [
        (np.array([[np.nan, np.inf, -np.inf]]), False, "no finite values"),
        (
            np.array([[0, -1, np.nan, np.inf]]),
            True,
            "no positive finite values",
        ),
    ],
)
def test_no_valid_samples_refused(tmp_path, data, log, message):
    node = _node(tmp_path, data)
    with pytest.raises(ValueError, match=message):
        HeatmapPlotter()._prepare(_request(node, log=log))


def test_terminal_layout_and_resize(tmp_path):
    plotter = HeatmapPlotter()
    text = _request(_node(tmp_path, np.array([[0, 1, 2], [3, 4, 8]])))
    assert plotter.render(80, 24) == ""
    sample = plotter._prepare(text)
    assert plotter._keep(text, sample)
    first = plotter.render(80, 24)
    assert first.splitlines() == [
        "/matrix (linear heatmap)",
        "Sample min=0 max=8",
        ".:-",
        "=+@",
    ]
    assert plotter.render(80, 24) is first  # redraw cache at same size
    assert plotter.render(0, 24) == ""
    assert plotter.render(80, 0) == ""
    assert plotter.render(2, 1) == ".-"
    assert plotter.render(3, 2).splitlines() == ["/ma", ".:-"]
    assert len(plotter.render(1, 3).splitlines()) == 3
    for width, height in [(1, 3), (2, 2), (3, 4), (10, 3)]:
        lines = plotter.render(width, height).splitlines()
        assert len(lines) <= height and all(
            get_cwidth(s) <= width for s in lines
        )
    second = plotter._prepare(_request(text[0], "[:, 0:1]"))
    assert plotter._keep(text, second)
    assert plotter.render(80, 24) != first


def test_terminal_escapes_and_clips_wide_path(tmp_path):
    plotter = HeatmapPlotter()
    node = _node(tmp_path, np.ones((2, 2)), name="甲乙\n丙丁")
    text = _request(node)
    assert plotter._keep(text, plotter._prepare(text))
    lines = plotter.render(80, 4).splitlines()
    assert lines[0] == r"/甲乙\n丙丁 (linear heatmap)"
    assert len(lines) == 4
    for width in [1, 2, 3, 4, 5, 6, 8]:
        assert all(
            get_cwidth(s) <= width
            for s in plotter.render(width, 4).splitlines()
        )


def test_terminal_log_shading_and_missing_values(tmp_path):
    data = np.array([[1, 10, 100], [0, -1, np.nan]])
    plotter = HeatmapPlotter()
    text = _request(_node(tmp_path, data), log=True)
    sample = plotter._prepare(text)
    assert plotter._keep(text, sample)
    assert plotter.render(40, 4).splitlines() == [
        "/matrix (log heatmap)",
        "Sample min=1 max=100",
        ".+@",
        "???",
    ]


@pytest.mark.parametrize("value, log", [(0, False), (2, True)])
def test_constant_range_preview_and_figure(tmp_path, value, log):
    plotter = HeatmapPlotter()
    text = _request(_node(tmp_path, np.full((2, 3), value)), log=log)
    sample = plotter._prepare(text)
    assert sample.vmin == sample.vmax == value
    assert plotter._keep(text, sample)
    rows = plotter.render(40, 4).splitlines()[-2:]
    assert rows[0] == rows[1] and len(set(rows[0])) == 1
    assert rows[0][0] not in "? "
    assert plotter._draw(text, sample)
    try:
        (image,) = plotter.ax.images
        assert image.norm.vmin <= value <= image.norm.vmax
        png = io.BytesIO()
        plotter.fig.savefig(png, format="png")
        assert png.getvalue().startswith(b"\x89PNG\r\n\x1a\n")
    finally:
        plotter.close()


def test_terminal_extreme_float_range(tmp_path):
    data = np.array([[-1.0e308, 0, 1.0e308]])
    plotter = HeatmapPlotter()
    text = _request(_node(tmp_path, data))
    assert plotter._keep(text, plotter._prepare(text))
    assert plotter.render(3, 1) == ".+@"


@pytest.mark.parametrize("log", [False, True])
def test_agg_image_colorbar_and_mask(tmp_path, log):
    data = np.array([[0, np.inf, 10], [100, -3, np.nan]])
    plotter = HeatmapPlotter({"backend": "matplotlib"})
    text = _request(_node(tmp_path, data), log=log)
    try:
        assert plotter._plot(text)
        (image,) = plotter.ax.images
        mask = ~np.isfinite(data)
        if log:
            mask |= data <= 0
        np.testing.assert_array_equal(
            np.ma.getmaskarray(image.get_array()), mask
        )
        np.testing.assert_array_equal(
            image.get_array().data[~mask], data[~mask]
        )
        assert isinstance(image.norm, LogNorm) is log
        assert image.get_interpolation() == "nearest"
        assert plotter.ax.get_title() == "/matrix"
        assert len(plotter.fig.axes) == 2
        assert plotter.fig.axes[1].get_ylabel() == "Value"
        png = io.BytesIO()
        plotter.fig.savefig(png, format="png")
        assert png.getvalue().startswith(b"\x89PNG\r\n\x1a\n")
    finally:
        plotter.close()


def test_kitty_backend_sends_headless_heatmap_png(tmp_path):
    plotter = HeatmapPlotter({"backend": "kitty"})
    text = _request(_node(tmp_path, np.arange(1, 13).reshape(3, 4)), log=True)
    sample = plotter._prepare(text)
    forest = Mock()
    with (
        patch("h5forest.h5_forest.H5Forest", return_value=forest),
        patch(
            "h5forest.plotting.kitty_graphics.cell_pixels",
            return_value=(8, 16),
        ),
    ):
        assert plotter._draw_for_kitty(text, sample)
        visible = plotter.view(60, 20)
        write_raw = forest.app.output.write_raw
        write_raw.assert_called_once()
        sent = write_raw.call_args.args[0]
        (image_id,) = re.findall(r"a=T,U=1,f=100,i=(\d+)", sent)
        png = base64.standard_b64decode(
            "".join(re.findall(r";([^\x1b]*)\x1b", sent))
        )
        assert png.startswith(b"\x89PNG")
        assert struct.unpack(">II", png[16:24]) == (480, 320)
        assert visible == kitty_graphics.placeholders(int(image_id), 60, 20)
        assert plotter.view(60, 20) == visible and write_raw.call_count == 1
        plotter.end_view()
        assert write_raw.call_args.args[0] == kitty_graphics.delete(
            int(image_id)
        )
        assert plotter.fig is None


@pytest.mark.parametrize(
    "data, log, expected, label",
    [
        ([-1e308, 0, 1e308], False, [-1, 0, 1], "Value × 1e+308"),
        ([-1e-300, 0, 1e-300], False, [-1, 0, 1], "Value × 1e-300"),
        ([1e-300, 1, 1e300], True, [-300, 0, 300], "log10(Value)"),
        ([1, 1e150, 1e300], True, [0, 150, 300], "log10(Value)"),
    ],
)
def test_agg_extreme_values_have_labelled_display_units(
    tmp_path, data, log, expected, label
):
    """Extreme finite samples still produce a PNG and readable colorbar."""
    original = np.array([data])
    plotter = HeatmapPlotter()
    text = _request(_node(tmp_path, original), log=log)
    sample = plotter._prepare(text)
    try:
        assert plotter._draw(text, sample)
        (image,) = plotter.ax.images
        np.testing.assert_allclose(image.get_array(), np.array([expected]))
        np.testing.assert_array_equal(sample.values, original)
        assert plotter.fig.axes[1].get_ylabel() == label
        png = io.BytesIO()
        plotter.fig.savefig(png, format="png")
        assert png.getvalue().startswith(b"\x89PNG\r\n\x1a\n")
    finally:
        plotter.close()
