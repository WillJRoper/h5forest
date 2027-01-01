"""Dataset hotkeys for the heatmap preview."""

from unittest.mock import MagicMock, patch

import pytest

from h5forest.config import ConfigManager
from tests.unit.test_column_selection import _nodes
from tests.unit.test_export import _file
from tests.unit.test_prompt_input import _run


@pytest.mark.parametrize(
    "name,keys,log", [("grid", "dm", False), ("cube", "dM[:, :, 1]\r", True)]
)
def test_heatmap_keys(tmp_path, name, keys, log):
    """Drive the real key bindings, including the N-D prompt."""
    seen = []

    def start(app):
        row = [n.name for n in app.tree.nodes_by_row].index(name)
        app.set_cursor_position(
            app.tree.tree_text,
            sum(len(t) + 1 for t in app.tree.tree_text_split[:row]),
        )

        def drawn(_):
            if app.flag_plot_view_visible and not seen:
                seen.append(app.plot_view_plotter.terminal_plot)
                app.app.exit()

        app.app.after_render += drawn

    with patch.object(
        ConfigManager, "get_plotting_backend", return_value="terminal"
    ):
        path = _file(tmp_path)
        if name == "cube":
            import h5py
            import numpy as np

            with h5py.File(path, "r+") as hdf:
                hdf["cube"][...] = np.arange(8).reshape(2, 2, 2)
        _run(path, start, keys, timeout=5)
    (sample,) = seen
    assert sample.log is log
    if name == "cube":
        assert sample.path == "/cube[0:2:1, 0:2:1, 1]"
    assert sample.values.shape == ((4, 3) if name == "grid" else (2, 2))
    assert sample.vmax == (11 if name == "grid" else 7)


@pytest.mark.parametrize(
    "name,answer,busy",
    [
        ("line", None, False),
        ("group", None, False),
        ("table", None, False),
        ("grid", None, True),
        ("cube", "bad", False),
        ("cube", "[:, :, :]", False),
        ("cube", "[0, 0, :]", False),
    ],
)
def test_heatmap_refuses_invalid_requests(tmp_path, name, answer, busy):
    """Do not start a reader for an unusable selection."""
    from h5forest.bindings.dataset_funcs import show_heatmap

    app = MagicMock()
    app.tree.get_current_node.return_value = _nodes(_file(tmp_path))[name]
    app.heatmap_plotter.busy = busy
    with patch("h5forest.h5_forest.H5Forest", return_value=app):
        show_heatmap(MagicMock())
        if answer is not None:
            app.user_input = answer
            app.input.call_args.args[1]()
    app.print.assert_called()
    app.heatmap_plotter.plot_and_show.assert_not_called()


def test_heatmap_checks_for_active_worker_after_prompt(tmp_path):
    """A second request cannot replace a worker that just started."""
    from h5forest.bindings.dataset_funcs import show_heatmap

    app = MagicMock()
    app.tree.get_current_node.return_value = _nodes(_file(tmp_path))["cube"]
    app.heatmap_plotter.busy = False
    with patch("h5forest.h5_forest.H5Forest", return_value=app):
        show_heatmap(MagicMock())
        app.heatmap_plotter.busy = True
        app.user_input = "[0]"
        app.input.call_args.args[1]()
    app.heatmap_plotter.plot_and_show.assert_not_called()
    assert "wait" in app.print.call_args.args[0]
    app.return_to_normal_mode.assert_called_once()
