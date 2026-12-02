"""Tests for compound (table) and string datasets."""

import h5py
import numpy as np
import pytest

from h5forest.node import chunk_slices
from h5forest.plotting import HistogramPlotter, ScatterPlotter
from tests.unit.test_column_selection import _nodes, forest  # noqa: F401
from tests.unit.test_prompt_input import _run

# ``mass`` holds 0..19, ``x`` and ``id`` hold values far outside that range,
# so any leak from another field shows up in ranges and counts
TABLE = np.zeros(
    20, dtype=[("x", "f8"), ("mass", "f4"), ("id", "i8"), ("name", "S4")]
)
TABLE["x"] = -1000.0
TABLE["mass"] = np.arange(20.0)
TABLE["id"] = 1000
TABLE["name"] = b"star"
MASS = TABLE["mass"]


def _file(tmp_path, chunks=None):
    path = tmp_path / "data.h5"
    with h5py.File(path, "w") as hdf:
        hdf.create_dataset("table", data=TABLE, chunks=chunks)
        hdf.create_dataset("grid", data=np.zeros((2, 2), dtype=TABLE.dtype))
        hdf.create_dataset("line", data=np.arange(20.0) * 2)
        hdf.create_dataset("fixed", data=np.array([b"ab", b"cd"]))
        hdf.create_dataset("vbytes", data=[b"ab", b"cd"])
        hdf.create_dataset(
            "vstr", data=["ab", "cd"], dtype=h5py.string_dtype()
        )
        hdf.create_dataset(
            "fstr", data=[b"ab", b"cd"], dtype=h5py.string_dtype(length=2)
        )
    return str(path)


def test_metadata_lists_fields(tmp_path):
    text = _nodes(_file(tmp_path))["table"].get_meta_text()
    assert "Datatype:           compound\n" in text
    assert (
        "Fields:\n"
        "  x:                float64\n"
        "  mass:             float32\n"
        "  id:               int64\n"
        "  name:             |S4\n"
    ) in text


def test_chunk_slices_select_the_field():
    """With a field, every chunk is read but only that field of it."""
    got = list(chunk_slices((5,), (2,), select="mass"))
    assert got == [
        (slice(0, 2), "mass"),
        (slice(2, 4), "mass"),
        (slice(4, 5), "mass"),
    ]


@pytest.mark.parametrize("chunks", [None, (4,)])
@pytest.mark.parametrize("use_chunks", [False, True])
def test_statistics_use_only_the_field(tmp_path, chunks, use_chunks, forest):
    node = _nodes(_file(tmp_path, chunks))["table"]
    kw = dict(use_chunks=use_chunks, select="mass")
    assert node.get_min_max(**kw) == (0.0, 19.0)
    assert node.get_mean(**kw) == 9.5
    assert np.isclose(node.get_std(**kw), MASS.std())
    s = node.get_summary(**kw)
    assert (s["count"], s["min"], s["max"], s["zero"]) == (20, 0, 19, 1)


@pytest.mark.parametrize("chunks", [None, (4,)])
@pytest.mark.parametrize("use_chunks", [False, True])
def test_scatter_reads_the_selected_fields(
    tmp_path, chunks, use_chunks, forest
):
    nodes = _nodes(_file(tmp_path, chunks))
    plotter = ScatterPlotter()
    plotter.set_x_key(nodes["table"], "mass")
    text = plotter.set_y_key(nodes["line"])
    path = nodes["table"].path
    assert text.split("\n")[0] == f'x-axis:      {path}["mass"]'
    assert text.split("\n")[2] == f'x-label:     {path}["mass"]'
    pairs = plotter._prepare(text, use_chunks)
    np.testing.assert_array_equal(np.concatenate([p[0] for p in pairs]), MASS)
    assert (plotter.x_min, plotter.x_max) == (0.0, 19.0)
    if chunks and use_chunks:
        assert len(pairs) == 5  # one per chunk of 4 rows


@pytest.mark.parametrize("chunks", [None, (4,)])
@pytest.mark.parametrize("use_chunks", [False, True])
def test_histogram_of_a_field(tmp_path, chunks, use_chunks, forest):
    node = _nodes(_file(tmp_path, chunks))["table"]
    plotter = HistogramPlotter()
    text = plotter.set_data_key(node, "mass")
    assert text.split("\n")[0] == f'data:        {node.path}["mass"]'
    plotter.compute_hist(text, use_chunks=use_chunks)
    plotter._join_thread("compute_hist_thread")
    assert (plotter.x_min, plotter.x_max) == (0.0, 19.0)
    expected, _ = np.histogram(MASS, bins=plotter.bin_edges)
    np.testing.assert_array_equal(plotter.hist, expected)
    assert plotter.hist.sum() == 20


@pytest.mark.parametrize("name", ["fixed", "vbytes", "vstr", "fstr"])
def test_string_values_are_shown_as_text(tmp_path, name):
    node = _nodes(_file(tmp_path))[name]
    assert node.get_value_text() == "['ab' 'cd']"
    assert node.get_value_text(index=(slice(1, 2),)).startswith("['cd']")


# --- Via real key presses ----------------------------------------------------


def _press(path, name, handler, keys, done):
    """Press ``handler`` on ``name``, type ``keys``, exit when ``done``."""

    def start(app):
        names = [n.name for n in app.tree.nodes_by_row]
        row = names.index(name)
        app.set_cursor_position(
            app.tree.tree_text,
            sum(len(t) + 1 for t in app.tree.tree_text_split[:row]),
        )
        handler(None)

        def poll():
            if done(app):
                app.app.exit()
            else:
                app.app.loop.call_later(0.01, poll)

        poll()

    return _run(path, start, keys)


def _message(app):
    """The mini buffer text, once it is a message rather than a prompt."""
    return "" if app._prompt_active() else app.mini_buffer_content.text


def _statistic_handlers():
    from h5forest.bindings import dataset_funcs

    return {
        "m": dataset_funcs.minimum_maximum,
        "M": dataset_funcs.mean,
        "s": dataset_funcs.std,
        "S": dataset_funcs.summary,
    }


@pytest.mark.parametrize(
    "key, expected",
    [
        ("m", "Minimum = 0.0,  Maximum = 19.0"),
        ("M", "Mean = 9.5"),
        ("s", f"Standard Deviation = {MASS.std()}"),
        ("S", "20 values"),
    ],
)
def test_statistic_of_a_field_via_prompt(tmp_path, key, expected):
    app = _press(
        _file(tmp_path),
        "table",
        _statistic_handlers()[key],
        "mass\r",
        lambda app: "=" in _message(app),
    )
    assert f'/table["mass"]: {expected}' in app.mini_buffer_content.text


@pytest.mark.parametrize(
    "typed, message",
    [
        ("mas", "Invalid field 'mas': expected one of x, mass, id, name"),
        ("name", '/table["name"] is not numeric (|S4)'),
    ],
    ids=["unknown", "non-numeric"],
)
@pytest.mark.parametrize("key", ["m", "M", "s", "S", "x", "hist"])
def test_bad_field_is_refused(tmp_path, key, typed, message):
    from h5forest.bindings import hist_funcs, plot_funcs

    handler = {
        **_statistic_handlers(),
        "x": plot_funcs.select_x,
        "hist": hist_funcs.select_data,
    }[key]
    app = _press(_file(tmp_path), "table", handler, typed + "\r", _message)
    assert app.mini_buffer_content.text.endswith(message)
    assert app.scatter_plotter.plot_params == {}
    assert app.histogram_plotter.plot_params == {}


@pytest.mark.parametrize("name", ["fixed", "vstr"])
@pytest.mark.parametrize("key", ["m", "S", "x", "hist"])
def test_strings_are_refused(tmp_path, key, name):
    from h5forest.bindings import hist_funcs, plot_funcs

    handler = {
        **_statistic_handlers(),
        "x": plot_funcs.select_x,
        "hist": hist_funcs.select_data,
    }[key]
    app = _press(_file(tmp_path), name, handler, "", _message)
    assert f"/{name} is not numeric (" in app.mini_buffer_content.text
    assert app.scatter_plotter.plot_params == {}
    assert app.histogram_plotter.plot_params == {}


@pytest.mark.parametrize("action", ["x", "hist"])
def test_select_field_via_prompt(tmp_path, action):
    from h5forest.bindings import hist_funcs, plot_funcs

    handler = {"x": plot_funcs.select_x, "hist": hist_funcs.select_data}
    plotter, key, content = {
        "x": ("scatter_plotter", "x", "plot_content"),
        "hist": ("histogram_plotter", "data", "hist_content"),
    }[action]
    app = _press(
        _file(tmp_path),
        "table",
        handler[action],
        "mass\r",
        lambda app: key in getattr(app, plotter).plot_params,
    )
    node, select = getattr(app, plotter).plot_params[key]
    assert (node.name, select) == ("table", "mass")
    assert f'{node.path}["mass"]' in getattr(app, content).text


def test_2d_compound_is_refused_for_plotting(tmp_path):
    from h5forest.bindings import plot_funcs

    app = _press(_file(tmp_path), "grid", plot_funcs.select_x, "", _message)
    assert app.mini_buffer_content.text.endswith(
        "/grid is 2D: only 1D datasets or a column of a 2D dataset can be "
        "selected"
    )
