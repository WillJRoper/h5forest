"""Tests for the dataset prompt workflows."""

from unittest.mock import MagicMock

import pytest

from h5forest.dataset_prompts import (
    prompt_for_chunking_preference,
    prompt_for_dataset_operation,
)


class FakeApp:
    """Minimal app that queues y/n prompts so tests can answer them."""

    def __init__(self, always_chunk=False, large_gb=1.0):
        self.config = MagicMock()
        self.config.always_chunk_datasets.return_value = always_chunk
        self.config.large_dataset_gb.return_value = large_gb
        self.prompts = []
        self.messages = []
        self.return_to_normal_mode = MagicMock()
        self.default_focus = MagicMock()

    def prompt_yn(self, prompt, on_yes, on_no, on_cancel=None):
        self.prompts.append((prompt, on_yes, on_no, on_cancel or on_no))

    def print(self, *args):
        self.messages.append(" ".join(map(str, args)))

    def answer(self, key):
        """Answer the oldest pending prompt with 'y', 'n' or 'escape'."""
        _, on_yes, on_no, on_cancel = self.prompts.pop(0)
        {"y": on_yes, "n": on_no, "escape": on_cancel}[key]()


def make_node(chunked=True, nbytes=2 * 10**9, shape=(1000,), chunks=(100,)):
    node = MagicMock()
    node.is_chunked = chunked
    node.nbytes = nbytes
    node.shape = shape
    node.chunks = chunks if chunked else shape
    return node


@pytest.fixture(params=["preference", "operation"])
def workflow(request):
    """Run each shared behaviour through both public entry points."""
    if request.param == "preference":
        return lambda app, node, cb: prompt_for_chunking_preference(
            app, [node], cb
        )
    return prompt_for_dataset_operation


def test_always_chunk_skips_prompts(workflow):
    app, cb = FakeApp(always_chunk=True), MagicMock()
    workflow(app, make_node(), cb)
    cb.assert_called_once_with(use_chunks=True)
    assert app.prompts == []


@pytest.mark.parametrize("chunked", [False, True])
def test_small_dataset_runs_directly(workflow, chunked):
    """Below large_dataset_gb nothing is asked: it is loaded in one go."""
    app, cb = FakeApp(), MagicMock()
    workflow(app, make_node(chunked=chunked, nbytes=10**6), cb)
    cb.assert_called_once_with(use_chunks=False)
    assert app.prompts == []


def test_threshold_comes_from_config(workflow):
    """A lower large_dataset_gb makes the same dataset ask."""
    app, cb = FakeApp(large_gb=0.0005), MagicMock()
    workflow(app, make_node(nbytes=10**6), cb)
    cb.assert_not_called()
    assert "chunk by chunk" in app.prompts[0][0]


def test_chunk_by_chunk(workflow):
    app, cb = FakeApp(), MagicMock()
    workflow(app, make_node(), cb)
    assert "2.00 GB, 10 chunks" in app.prompts[0][0]
    app.answer("y")
    cb.assert_called_once_with(use_chunks=True)


def test_load_all(workflow):
    app, cb = FakeApp(), MagicMock()
    workflow(app, make_node(), cb)
    app.answer("n")
    app.answer("y")
    cb.assert_called_once_with(use_chunks=False)


@pytest.mark.parametrize("answers", [["n", "n"], ["escape"], ["n", "escape"]])
def test_abort(workflow, answers):
    """Declining both, or Escape at any point, aborts without a 2nd ask."""
    app, cb = FakeApp(), MagicMock()
    workflow(app, make_node(), cb)
    for key in answers:
        app.answer(key)
    cb.assert_not_called()
    assert app.prompts == []
    assert app.messages == ["Operation aborted."]


def test_large_unchunked_dataset_asks_before_loading():
    app, cb = FakeApp(), MagicMock()
    prompt_for_dataset_operation(
        app, make_node(chunked=False, nbytes=2 * 10**9), cb
    )
    assert "2.00 GB" in app.prompts[0][0]
    app.answer("y")
    cb.assert_called_once_with(use_chunks=False)


def test_large_unchunked_dataset_can_be_declined():
    app, cb = FakeApp(), MagicMock()
    prompt_for_dataset_operation(app, make_node(chunked=False), cb)
    app.answer("n")
    cb.assert_not_called()
    assert app.messages == ["Operation aborted."]
    app.return_to_normal_mode.assert_called_once()


def test_large_chunked_dataset_load_all_asks_once():
    """Choosing to load it all is not confirmed a second time."""
    app, cb = FakeApp(), MagicMock()
    prompt_for_dataset_operation(app, make_node(), cb)
    app.answer("n")  # not chunk by chunk
    app.answer("y")  # load all
    cb.assert_called_once_with(use_chunks=False)
    assert app.prompts == []


def test_statistics_honour_load_all(tmp_path):
    """use_chunks=False reads the dataset in one go (no progress bar)."""
    from unittest.mock import patch

    import h5py
    import numpy as np

    from h5forest.node import Node

    path = tmp_path / "d.h5"
    with h5py.File(path, "w") as hdf:
        hdf.create_dataset("d", data=np.arange(100.0), chunks=(10,))
        root = Node("root", hdf, str(path))
        node = Node("d", hdf["d"], str(path), parent=root)

    with patch("h5forest.node.ProgressBar") as progress:
        assert node.get_min_max(use_chunks=False) == (0.0, 99.0)
        s = node.get_summary(use_chunks=False)
        assert s["mean"] == 49.5
        assert np.isclose(s["std"], np.arange(100).std())
        progress.assert_not_called()
        node.get_summary(use_chunks=True)
        progress.assert_called_once()


def test_large_unchunked_plot_data_asks_before_loading():
    app, cb = FakeApp(), MagicMock()
    prompt_for_chunking_preference(app, [make_node(chunked=False)], cb)
    assert "Proceed with load?" in app.prompts[0][0]
    app.answer("n")
    cb.assert_not_called()
    assert app.messages == ["Operation aborted."]
    prompt_for_chunking_preference(app, [make_node(chunked=False)], cb)
    app.answer("y")
    cb.assert_called_once_with(use_chunks=False)


def test_zero_limit_never_asks_about_chunks_for_unchunked_data():
    app, cb = FakeApp(large_gb=0), MagicMock()
    prompt_for_chunking_preference(app, [make_node(chunked=False)], cb)
    assert "chunk" not in app.prompts[0][0].lower()
