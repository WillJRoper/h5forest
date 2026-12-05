"""Tests for the one-pass dataset summary (Node.get_summary)."""

from unittest.mock import MagicMock, patch

import h5py
import numpy as np
import pytest

from h5forest.bindings.dataset_funcs import _describe_summary, summary
from h5forest.node import Node


def make_node(tmp_path, data, chunks=None, **kwargs):
    path = tmp_path / "d.h5"
    with h5py.File(path, "w") as hdf:
        hdf.create_dataset("d", data=data, chunks=chunks, **kwargs)
        root = Node("root", hdf, str(path))
        return Node("d", hdf["d"], str(path), parent=root)


@pytest.fixture(autouse=True)
def no_progress_bar():
    with patch("h5forest.node.ProgressBar"):
        yield


def test_whole_and_chunked_agree(tmp_path):
    rng = np.random.default_rng(1)
    data = rng.normal(5.0, 2.0, 20_000)
    node = make_node(tmp_path, data, chunks=(1000,))

    whole = node.get_summary(use_chunks=False)
    with patch("h5forest.node.SUMMARY_SAMPLE_SIZE", 5000):
        chunked = node.get_summary(use_chunks=True)

    assert not whole["approximate"]
    assert chunked["approximate"]
    for key in ("count", "nan", "+inf", "-inf", "zero", "min", "max"):
        assert whole[key] == chunked[key]
    assert chunked["mean"] == pytest.approx(whole["mean"])
    assert chunked["std"] == pytest.approx(whole["std"])
    assert whole["mean"] == pytest.approx(data.mean())
    assert whole["std"] == pytest.approx(data.std())
    exact = np.percentile(data, [5, 50, 95])
    assert [whole["p5"], whole["median"], whole["p95"]] == list(exact)
    # A 5000 value sample puts percentiles within ~0.1 sigma here
    approx = [chunked["p5"], chunked["median"], chunked["p95"]]
    assert np.allclose(approx, exact, atol=0.25)


def test_chunked_summary_is_deterministic(tmp_path):
    node = make_node(tmp_path, np.random.random(5000), chunks=(500,))
    with patch("h5forest.node.SUMMARY_SAMPLE_SIZE", 100):
        first, second = node.get_summary(), node.get_summary()
    assert first["approximate"]
    assert first == second


def test_chunked_small_dataset_is_exact(tmp_path):
    data = np.arange(100.0)
    node = make_node(tmp_path, data, chunks=(7,))
    s = node.get_summary()
    assert not s["approximate"]
    assert s["median"] == np.median(data)


@pytest.mark.parametrize("use_chunks", [False, True])
def test_special_values_counted(tmp_path, use_chunks):
    data = np.array([0.0, 1.0, np.nan, np.inf, -np.inf, -np.inf, 0.0, 3.0])
    s = make_node(tmp_path, data, chunks=(3,)).get_summary(use_chunks)
    assert s["count"] == 8
    assert (s["nan"], s["+inf"], s["-inf"], s["zero"]) == (1, 1, 2, 2)
    # Finite values only: 0, 1, 0, 3
    assert (s["min"], s["max"]) == (0.0, 3.0)
    assert s["mean"] == 1.0
    assert s["std"] == pytest.approx(np.std([0, 1, 0, 3]))
    assert s["median"] == 0.5


@pytest.mark.parametrize("use_chunks", [False, True])
def test_empty_dataset(tmp_path, use_chunks):
    node = make_node(tmp_path, np.empty(0), chunks=(4,), maxshape=(None,))
    assert node.is_chunked
    s = node.get_summary(use_chunks)
    assert s["count"] == 0
    assert np.isnan([s["min"], s["mean"], s["std"], s["median"]]).all()
    assert not s["approximate"]


def test_all_nan_chunked(tmp_path):
    s = make_node(tmp_path, np.full(6, np.nan), chunks=(2,)).get_summary()
    assert (s["count"], s["nan"]) == (6, 6)
    assert np.isnan(s["p95"])


def test_scalar_dataset(tmp_path):
    s = make_node(tmp_path, 4.5).get_summary()
    assert s["count"] == 1
    assert s["min"] == s["max"] == s["mean"] == s["median"] == 4.5
    assert s["std"] == 0.0


@pytest.mark.parametrize("use_chunks", [False, True])
def test_integer_data(tmp_path, use_chunks):
    data = np.array([200, 0, 255, 100], dtype=np.uint8)
    s = make_node(tmp_path, data, chunks=(3,)).get_summary(use_chunks)
    assert (s["min"], s["max"]) == (0, 255)
    assert s["min"].dtype == np.uint8
    # Accumulated in float64, so no uint8 overflow
    assert s["mean"] == 138.75
    assert s["zero"] == 1
    assert s["nan"] == s["+inf"] == 0


def test_group_returns_none(tmp_path):
    path = tmp_path / "g.h5"
    with h5py.File(path, "w") as hdf:
        hdf.create_group("g")
        root = Node("root", hdf, str(path))
        node = Node("g", hdf["g"], str(path), parent=root)
    assert node.get_summary() is None


def test_describe_marks_approximate_percentiles():
    s = dict.fromkeys(
        ["count", "nan", "+inf", "-inf", "zero", "min", "max", "mean"], 1
    )
    s.update(std=2, p5=3, median=4, p95=5, approximate=True)
    text = _describe_summary(s)
    assert "5% = ~3,  Median = ~4,  95% = ~5" in text
    assert "NaN = 1,  +inf = 1,  -inf = 1,  zero = 1" in text
    s["approximate"] = False
    assert "Median = 4," in _describe_summary(s)


@patch("h5forest.bindings.dataset_funcs.start_worker")
@patch("h5forest.bindings.dataset_funcs.prompt_for_dataset_operation")
@patch("h5forest.h5_forest.H5Forest")
def test_summary_binding_prints_summary(forest, prompt, thread):
    app = forest.return_value
    node = MagicMock(is_group=False, path="/d", ndim=1, dtype=np.dtype("f8"))
    node.get_summary.return_value = {
        "count": 3,
        "nan": 0,
        "+inf": 0,
        "-inf": 0,
        "zero": 0,
        "min": 1,
        "max": 3,
        "mean": 2.0,
        "std": 0.5,
        "p5": 1.1,
        "median": 2.0,
        "p95": 2.9,
        "approximate": False,
    }
    app.tree.get_current_node.return_value = node
    prompt.side_effect = lambda app, node, cb: cb(use_chunks=True)

    summary(MagicMock())
    thread.call_args[0][0]()

    node.get_summary.assert_called_once_with(use_chunks=True, select=None)
    message = app.print.call_args[0][0]
    assert message.startswith("/d: 3 values\n")
    assert "Median = 2.0" in message


@pytest.mark.parametrize("chunks", [None, (4, 3)])
def test_summary_of_one_column(tmp_path, chunks):
    """A 2-D summary can use a single column (as the S key does)."""
    import h5py

    from h5forest.node import Node

    data = np.column_stack([np.arange(10.0), np.full(10, 7.0), -np.ones(10)])
    path = tmp_path / "cols.h5"
    with h5py.File(path, "w") as hdf:
        hdf.create_dataset("d", data=data, chunks=chunks)
        root = Node("root", hdf, str(path))
        node = Node("d", hdf["d"], str(path), parent=root)

    with patch("h5forest.node.ProgressBar"):
        s = node.get_summary(select=1)
    assert s["count"] == 10
    assert s["min"] == s["max"] == s["median"] == 7.0
