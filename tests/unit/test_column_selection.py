"""Tests for plotting/histogramming a single column of a 2D dataset."""

from unittest.mock import patch

import h5py
import numpy as np
import pytest

from h5forest.node import Node, chunk_slices
from h5forest.plotting import HistogramPlotter, ScatterPlotter
from tests.unit.test_prompt_input import _run

# Column 1 holds 0..19, the other columns hold values far outside that
# range, so any leak from another column shows up in ranges and counts
DATA = np.stack(
    [np.full(20, -1000.0), np.arange(20.0), np.full(20, 1000.0)], axis=1
)


def _file(tmp_path, chunks=None, **extra):
    path = tmp_path / "cols.h5"
    with h5py.File(path, "w") as hdf:
        hdf.create_dataset("table", data=DATA, chunks=chunks)
        hdf.create_dataset("line", data=np.arange(20.0) * 2)
        hdf.create_dataset("short", data=np.arange(5.0))
        for name, data in extra.items():
            hdf.create_dataset(name, data=data)
    return str(path)


@pytest.fixture
def forest():
    """Stand in for the app (progress bars and messages) in plotter tests."""
    with patch("h5forest.h5_forest.H5Forest") as cls:
        yield cls.return_value


def _nodes(path):
    hdf = h5py.File(path, "r")
    root = Node("root", hdf, path)
    nodes = {k: Node(k, hdf[k], path, parent=root) for k in hdf}
    hdf.close()
    return nodes


def test_chunk_slices_select_only_the_column():
    """With a column, chunks run over rows and pick just that column."""
    got = list(chunk_slices((7, 5), (3, 2), select=4))
    assert got == [
        (slice(0, 3), 4),
        (slice(3, 6), 4),
        (slice(6, 7), 4),
    ]


@pytest.mark.parametrize("chunks", [None, (4, 3)])
@pytest.mark.parametrize("use_chunks", [False, True])
def test_min_max_uses_only_the_column(tmp_path, chunks, use_chunks, forest):
    node = _nodes(_file(tmp_path, chunks))["table"]
    assert node.get_min_max(use_chunks=use_chunks, select=1) == (0.0, 19.0)


@pytest.mark.parametrize("chunks", [None, (4, 3)])
@pytest.mark.parametrize("use_chunks", [False, True])
def test_scatter_reads_the_selected_columns(
    tmp_path, chunks, use_chunks, forest
):
    nodes = _nodes(_file(tmp_path, chunks))
    plotter = ScatterPlotter()
    plotter.set_x_key(nodes["table"], 1)
    text = plotter.set_y_key(nodes["line"])
    table, line = nodes["table"].path, nodes["line"].path
    rows = text.split("\n")
    assert rows[0] == f"x-axis:      {table}[:, 1]"
    assert rows[2] == f"x-label:     {table}[:, 1]"
    assert rows[1] == f"y-axis:      {line}"
    assert plotter.plot_params["x"] == (nodes["table"], 1)
    assert plotter.plot_params["y"] == (nodes["line"], None)

    pairs = plotter._prepare(text, use_chunks)
    x = np.concatenate([p[0] for p in pairs])
    y = np.concatenate([p[1] for p in pairs])
    assert (plotter.x_min, plotter.x_max) == (0.0, 19.0)
    np.testing.assert_array_equal(x, DATA[:, 1])
    np.testing.assert_array_equal(y, np.arange(20.0) * 2)
    if chunks and use_chunks:
        assert len(pairs) == 5  # one per chunk of 4 rows


def test_scatter_two_columns_of_one_dataset(tmp_path, forest):
    nodes = _nodes(_file(tmp_path, (4, 3)))
    plotter = ScatterPlotter()
    plotter.set_x_key(nodes["table"], 1)
    text = plotter.set_y_key(nodes["table"], 2)
    path = nodes["table"].path
    assert text.split("\n")[1] == f"y-axis:      {path}[:, 2]"
    pairs = plotter._prepare(text, True)
    np.testing.assert_array_equal(
        np.concatenate([p[1] for p in pairs]), DATA[:, 2]
    )
    assert (plotter.y_min, plotter.y_max) == (1000.0, 1000.0)


def test_scatter_column_length_must_match(tmp_path, forest):
    nodes = _nodes(_file(tmp_path))
    plotter = ScatterPlotter()
    plotter.set_x_key(nodes["short"])
    plotter.set_y_key(nodes["table"], 1)
    forest.print.assert_called_once_with("Datasets must have the same shape!")
    assert "y" not in plotter.plot_params


@pytest.mark.parametrize("chunks", [None, (4, 3)])
@pytest.mark.parametrize("use_chunks", [False, True])
def test_histogram_of_a_column(tmp_path, chunks, use_chunks, forest):
    node = _nodes(_file(tmp_path, chunks))["table"]
    plotter = HistogramPlotter()
    text = plotter.set_data_key(node, 1)
    assert text.split("\n")[0] == f"data:        {node.path}[:, 1]"
    assert text.split("\n")[2] == f"x-label:     {node.path}[:, 1]"
    plotter.compute_hist(text, use_chunks=use_chunks)
    plotter._join_thread("compute_hist_thread")
    assert (plotter.x_min, plotter.x_max) == (0.0, 19.0)
    expected, _ = np.histogram(DATA[:, 1], bins=plotter.bin_edges)
    np.testing.assert_array_equal(plotter.hist, expected)
    assert plotter.hist.sum() == 20


# --- Selecting via real key presses -----------------------------------------


def _select(path, name, keys, action="x"):
    """Put the cursor on ``name``, press the selection key, type ``keys``."""
    from h5forest.bindings import hist_funcs, plot_funcs

    handler = {
        "x": plot_funcs.select_x,
        "y": plot_funcs.select_y,
        "hist": hist_funcs.select_data,
    }[action]

    def start(app):
        names = [n.name for n in app.tree.nodes_by_row]
        row = names.index(name)
        app.set_cursor_position(
            app.tree.tree_text,
            sum(len(t) + 1 for t in app.tree.tree_text_split[:row]),
        )
        handler(None)
        app.app.loop.call_later(0.3, app.app.exit)

    return _run(path, start, keys)


def test_select_x_column_via_prompt(tmp_path):
    app = _select(_file(tmp_path), "table", "2\r")
    node, column = app.scatter_plotter.plot_params["x"]
    assert (node.name, column) == ("table", 2)
    assert app.plot_content.text.split("\n")[0] == (
        f"x-axis:      {node.path}[:, 2]"
    )


def test_select_y_column_via_prompt(tmp_path):
    app = _select(_file(tmp_path), "table", "0\r", action="y")
    assert app.scatter_plotter.plot_params["y"][1] == 0


def test_select_histogram_column_via_prompt(tmp_path):
    app = _select(_file(tmp_path), "table", "1\r", action="hist")
    node, column = app.histogram_plotter.plot_params["data"]
    assert column == 1
    assert app.hist_content.text.startswith(f"data:        {node.path}[:, 1]")


def test_select_1d_does_not_prompt(tmp_path):
    app = _select(_file(tmp_path), "line", "")
    node, column = app.scatter_plotter.plot_params["x"]
    assert (node.name, column) == ("line", None)
    assert app.plot_content.text.split("\n")[0] == f"x-axis:      {node.path}"


@pytest.mark.parametrize("typed", ["3", "-1", "abc", ""])
def test_bad_column_is_refused(tmp_path, typed):
    app = _select(_file(tmp_path), "table", typed + "\r")
    assert "x" not in app.scatter_plotter.plot_params
    assert app.mini_buffer_content.text == (
        f"Invalid column '{typed}': expected an integer from 0 to 2"
    )


@pytest.mark.parametrize(
    "name, ndim", [("cube", 3), ("scalar", 0)], ids=["3d", "0d"]
)
def test_other_dimensions_are_refused(tmp_path, name, ndim):
    path = _file(tmp_path, cube=np.zeros((2, 2, 2)), scalar=1.0)
    app = _select(path, name, "")
    assert app.scatter_plotter.plot_params == {}
    assert app.mini_buffer_content.text.endswith(
        f"/{name} is {ndim}D: only 1D datasets or a column of a 2D "
        "dataset can be selected"
    )


def test_plot_hist_with_nothing_selected_asks_for_column(tmp_path):
    """Pressing plot on a 2D dataset asks for the column, then plots."""
    from h5forest.bindings.hist_funcs import plot_hist

    shown = []

    def start(app):
        names = [n.name for n in app.tree.nodes_by_row]
        row = names.index("table")
        app.set_cursor_position(
            app.tree.tree_text,
            sum(len(t) + 1 for t in app.tree.tree_text_split[:row]),
        )
        app.open_plot_view = lambda plotter: (
            shown.append(plotter),
            app.app.exit(),
        )
        plot_hist(None)

    app = _run(_file(tmp_path), start, "1\r")
    assert shown == [app.histogram_plotter]
    assert app.histogram_plotter.plot_params["data"][1] == 1
    assert app.histogram_plotter.hist.sum() == 20


@pytest.mark.parametrize("chunks", [None, (4, 3)])
@pytest.mark.parametrize("use_chunks", [False, True])
def test_summary_uses_only_the_column(tmp_path, chunks, use_chunks, forest):
    node = _nodes(_file(tmp_path, chunks))["table"]
    s = node.get_summary(use_chunks=use_chunks, select=1)
    assert (s["count"], s["min"], s["max"], s["mean"]) == (20, 0, 19, 9.5)
    assert np.isclose(s["std"], DATA[:, 1].std())


def _statistic(path, name, keys):
    """Press the dataset-mode summary key on ``name`` and type ``keys``."""
    from h5forest.bindings import dataset_funcs

    handler = dataset_funcs.summary

    def start(app):
        names = [n.name for n in app.tree.nodes_by_row]
        row = names.index(name)
        app.set_cursor_position(
            app.tree.tree_text,
            sum(len(t) + 1 for t in app.tree.tree_text_split[:row]),
        )
        handler(None)
        app.app.loop.call_later(0.5, app.app.exit)

    return _run(path, start, keys)


def test_statistic_of_a_column_via_prompt(tmp_path):
    app = _statistic(_file(tmp_path), "table", "1\r")
    assert "/table[:, 1]: 20 values" in app.mini_buffer_content.text
    assert "Mean = 9.5," in app.mini_buffer_content.text


def test_statistic_of_1d_does_not_prompt(tmp_path):
    app = _statistic(_file(tmp_path), "line", "")
    assert "/line: 20 values" in app.mini_buffer_content.text
    assert "Mean = 19.0," in app.mini_buffer_content.text


def test_statistic_bad_column_is_refused(tmp_path):
    app = _statistic(_file(tmp_path), "table", "3\r")
    assert app.mini_buffer_content.text == (
        "Invalid column '3': expected an integer from 0 to 2"
    )


def test_plot_selection_refuses_an_empty_dataset():
    """A null dataspace dataset is called empty, not 0D."""
    from unittest.mock import MagicMock

    from h5forest.bindings.utils import select_dataset

    app = MagicMock()
    node = app.tree.get_current_node.return_value
    node.is_group, node.shape, node.path = False, None, "/null"
    assign = MagicMock()
    select_dataset(app, assign, MagicMock())
    app.print.assert_called_once_with("/null is empty (it has no dataspace)")
    assign.assert_not_called()


def test_dataset_with_an_unreadable_type_is_refused():
    """A dataset h5py cannot convert is refused with a clear reason."""
    from unittest.mock import MagicMock

    from h5forest.bindings.utils import refuse_non_values

    app, node = MagicMock(), MagicMock()
    node.is_group, node.shape, node.path = False, (3,), "/t"
    node.datatype = "unsupported HDF5 type"
    assert refuse_non_values(app, node)
    app.print.assert_called_once_with("/t has a datatype h5forest cannot read")
