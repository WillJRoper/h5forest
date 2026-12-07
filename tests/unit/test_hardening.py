"""Regression tests for problems found by QA testing (round 3)."""

import os
import threading
import warnings
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

import h5py
import numpy as np
import pytest

from h5forest.errors import PluginError, handle_plugins
from h5forest.node import Node, _share_count, selection_label
from h5forest.tree import Tree

BAD = b"bad\xffname"


@pytest.fixture
def bad_names(tmp_path):
    """A file with a group and a dataset whose names are not UTF-8."""
    path = str(tmp_path / "names.h5")
    with h5py.File(path, "w") as hdf:
        group = hdf.create_group("names")
        h5py.h5g.create(group.id, BAD)
        group[BAD].attrs["a"] = 1
        group[BAD].create_dataset("inner", data=np.arange(3))
        group.create_dataset("ok", data=np.arange(4.0))
        group.attrs.create(b"key\xff", 5)
        h5py.h5d.create(
            group.id,
            b"ds\xff",
            h5py.h5t.NATIVE_INT64,
            h5py.h5s.create_simple((3,)),
        )
    return path


def _child(node, name):
    """Return the child of ``node`` called ``name``, opening ``node``."""
    if not node.children:
        node.open_node()
    return next(c for c in node.children if c.name == name)


def _root(path):
    with h5py.File(path, "r") as hdf:
        return Node("root", hdf, path)


class TestNonUtf8Names:
    def test_objects_open_and_read_through_raw_bytes(self, bad_names):
        names = _child(_root(bad_names), "names")
        group = _child(names, "bad�name")
        assert group.h5path == b"/names/" + BAD
        assert group.attrs == {"a": 1}
        assert _child(group, "inner").get_value_text().strip()
        dataset = _child(names, "ds�")
        assert dataset.get_summary()["count"] == 3
        # A str parent joined to a str key stays text
        assert _child(names, "ok").h5path == "/names/ok"

    def test_attribute_names_decoded(self, bad_names):
        names = _child(_root(bad_names), "names")
        assert "key�" in names.attrs

    def test_search_index_is_text(self, bad_names):
        tree = Tree(bad_names)
        tree.get_all_paths()
        tree.unpack_thread.join()
        assert "names/bad�name" in tree.all_node_paths
        assert all(isinstance(p, str) for p in tree.all_node_paths)
        tree.get_all_attrs()
        tree.attr_thread.join()
        assert "names" in tree.attr_names["key�"]
        assert "bad" in tree.filter_tree("bad")


class TestUnreadableNodes:
    def test_attrs_that_cannot_be_opened_are_shown_and_retried(self, tmp_path):
        path = str(tmp_path / "gone.h5")
        with h5py.File(path, "w") as hdf:
            hdf.create_group("g").attrs["a"] = 1
        node = _child(_root(path), "g")
        os.remove(path)
        assert "<unreadable>" in node.attrs
        assert node.get_attr_text().startswith("<unreadable>")
        assert node._attrs is None and node._attr_text is None

    def test_attribute_keys_are_escaped(self, tmp_path):
        path = str(tmp_path / "keys.h5")
        with h5py.File(path, "w") as hdf:
            hdf.attrs["two\nlines"] = 1
        assert _root(path).get_attr_text() == "two\\nlines: 1\n"

    def test_child_that_cannot_be_listed_shows_its_link(self, tmp_path):
        path = str(tmp_path / "f.h5")
        with h5py.File(path, "w") as hdf:
            hdf.create_group("a")
        root = _root(path)
        link = Mock()
        with (
            patch(
                "h5forest.node.Node",
                side_effect=[RuntimeError("bad symbol table"), link],
            ),
            h5py.File(path, "r") as hdf,
        ):
            assert root._make_child(hdf, "a") is link

    def test_tagged_opaque_is_unsupported(self, tmp_path):
        path = str(tmp_path / "opaque.h5")
        with h5py.File(path, "w") as hdf:
            tid = h5py.h5t.create(h5py.h5t.OPAQUE, 4)
            tid.set_tag(b"my tag")
            h5py.h5d.create(hdf.id, b"op", tid, h5py.h5s.create_simple((2,)))
            hdf["plain"] = np.void(b"abc")
        root = _root(path)
        assert _child(root, "op").datatype == "unsupported HDF5 type"
        assert _child(root, "plain").datatype == "|V3"

    def test_file_problem_reports_an_unlistable_root(self, tmp_path):
        from h5forest.h5_forest import file_problem

        path = str(tmp_path / "f.h5")
        h5py.File(path, "w").close()
        hdf = MagicMock()
        hdf.__enter__.return_value = hdf
        hdf.__iter__.side_effect = RuntimeError("ring type mismatch")
        with patch("h5forest.h5_forest.h5py.File", return_value=hdf):
            problem = file_problem(path)
        assert problem == (
            f"{path}: cannot read the root group: ring type mismatch"
        )


def test_share_count_gives_short_axes_first():
    assert _share_count((1_000_000, 3), 1000) == [333, 3]
    assert _share_count((3, 1_000_000), 1000) == [3, 333]
    assert _share_count((1, 10**6), 1000) == [1, 1000]
    assert _share_count((0, 5), 1000) == [0, 5]


@patch("h5forest.h5_forest.H5Forest")
def test_summary_near_float_max(forest, tmp_path):
    path = str(tmp_path / "big.h5")
    with h5py.File(path, "w") as hdf:
        hdf["d"] = np.array([1e308, 1e308, -1e308])
        hdf.create_dataset("c", data=np.array([1e308, -1e308] * 4), chunks=2)
    root = _root(path)
    for name in ("d", "c"):
        s = _child(root, name).get_summary(use_chunks=True)
        values = [s["mean"], s["std"], s["p5"], s["median"], s["p95"]]
        assert np.isfinite(values).all(), (name, s)
    s = _child(root, "d").get_summary()
    assert s["mean"] == pytest.approx(1e308 / 3)
    assert s["std"] == pytest.approx(np.sqrt(8 / 9) * 1e308)
    assert s["p5"] == pytest.approx(-0.8e308)


def test_selection_label_escapes_control_characters():
    assert selection_label("/a\nb") == "/a\\nb"
    assert selection_label("/a\tb", 1) == "/a\\tb[:, 1]"


@pytest.mark.parametrize(
    "message, plugin",
    [
        ("Can't read data (filter returned failure during read)", False),
        ("Can't read data (required filter 'blosc' is not registered)", True),
        ("can't open directory (/usr/lib/hdf5/plugin)", True),
    ],
)
def test_missing_filter_hint_only_for_missing_filters(message, plugin):
    @handle_plugins
    def read():
        raise OSError(message)

    with pytest.raises(PluginError if plugin else ValueError) as info:
        read()
    assert (info.type is PluginError) is plugin


class TestCallInUi:
    def _app(self, loop):
        from h5forest.h5_forest import H5Forest

        return SimpleNamespace(app=SimpleNamespace(loop=loop)), H5Forest

    def _from_worker(self, loop):
        app, cls = self._app(loop)
        calls = []
        thread = threading.Thread(
            target=cls.call_in_ui, args=(app, calls.append, 1)
        )
        thread.start()
        thread.join()
        return calls

    def test_dropped_once_the_loop_is_gone(self):
        assert self._from_worker(None) == []

    def test_dropped_when_the_loop_has_closed(self):
        loop = Mock()
        loop.call_soon_threadsafe.side_effect = RuntimeError("closed")
        assert self._from_worker(loop) == []

    def test_runs_directly_on_the_main_thread(self):
        app, cls = self._app(None)
        calls = []
        cls.call_in_ui(app, calls.append, 1)
        assert calls == [1]


class TestWorkers:
    def test_cancel_stops_progress_and_workers_are_joined(self):
        from h5forest import progress

        started, finished = threading.Event(), []

        def chunked_read():
            pb = progress.ProgressBar.__new__(progress.ProgressBar)
            pb.update_progress = lambda step: None
            started.set()
            try:
                while True:
                    pb.advance()
            except progress.Cancelled:
                finished.append(True)

        progress.start_worker(chunked_read)
        progress.start_worker(thread=_FailingThread(target=lambda: None))
        started.wait(5)
        progress.stop_workers()
        assert finished == [True]
        assert progress._workers == []
        assert not progress.CANCEL.is_set()


class _FailingThread(threading.Thread):
    """A thread whose join raises, like PlotThread after a failure."""

    def join(self, timeout=None):
        super().join(timeout)
        raise RuntimeError("worker failed")


class TestSearchBeforeIndexReady:
    def _app(self, ready):
        from tests.conftest import add_config_mock

        app = add_config_mock(MagicMock())
        app.search_timer = None
        app._flag_search_mode = True
        app._search_accept_pending = False
        app.search_content.text = "needle"
        app.tree.search_ready.return_value = ready
        return app

    def test_accept_waits_for_the_index(self):
        from h5forest.bindings.search_funcs import accept_search_results

        app = self._app(ready=False)
        with patch("h5forest.h5_forest.H5Forest", return_value=app):
            accept_search_results(MagicMock())
        assert app._search_accept_pending
        app.return_to_normal_mode.assert_not_called()

    def test_pending_accept_finishes_when_ready(self):
        from h5forest.bindings.search_funcs import finish_pending_accept

        app = self._app(ready=True)
        app._search_accept_pending = True
        with patch("h5forest.h5_forest.H5Forest", return_value=app):
            finish_pending_accept(app)
        assert not app._search_accept_pending
        app.return_to_normal_mode.assert_called_once()

    def test_search_ready(self, temp_h5_file):
        tree = Tree(temp_h5_file)
        assert tree.search_ready("") and tree.search_ready("@")
        assert tree.search_ready("x")
        assert not tree.search_ready("@x")
        tree.unpack_thread = Mock(is_alive=Mock(return_value=True))
        assert not tree.search_ready("x")


# --- Prompts and focus, driven through a real headless app ---------------


def _run(path, start, keys="", timeout=3):
    from tests.unit.test_prompt_input import _run as run

    return run(path, start, keys, timeout=timeout)


def _later(app, delay, func):
    app.app.loop.call_later(delay, func)


def test_esc_on_a_panel_edit_stays_in_the_mode(temp_h5_file):
    seen = {}

    def start(app):
        app._flag_normal_mode = False
        app._flag_plotting_mode = True
        app.shift_focus(app.plot_content)
        app.input("x-axis", lambda: None)

        def check():
            seen["plot"] = app._flag_plotting_mode
            seen["normal"] = app._flag_normal_mode
            seen["focus"] = app.app.layout.has_focus(app.plot_content)
            app.app.exit()

        def wait():
            if app.app.layout.has_focus(app.mini_buffer_content):
                _later(app, 0.05, wait)
            else:
                check()

        _later(app, 0.05, wait)

    _run(temp_h5_file, start, "\x1b")
    assert seen == {"plot": True, "normal": False, "focus": True}


def test_yes_no_question_from_a_prompt_takes_focus(temp_h5_file):
    seen = []

    def start(app):
        def ask():
            app.prompt_yn("Sure?", lambda: None, lambda: None)
            seen.append(app.app.layout.has_focus(app.mini_buffer_content))
            app._pending_message = "held"
            app.app.exit()

        app.input("Column:", ask)

    app = _run(temp_h5_file, start, "1\r")
    assert seen == [False]
    assert app.tree_has_focus


def test_yes_no_answer_shows_held_messages(temp_h5_file):
    def start(app):
        app.prompt_yn("Sure?", app.app.exit, lambda: None)
        app._pending_message = "summary done"

    app = _run(temp_h5_file, start, "y")
    assert app.mini_buffer_content.text == "summary done"


def test_empty_input_line_is_shown_while_typing(temp_h5_file):
    from prompt_toolkit.layout import walk

    seen = []

    def start(app):
        app.input("Name:", lambda: None)
        seen.append(app.mini_buffer.filter())
        app.default_focus()
        seen.append(app.mini_buffer.filter())
        app.app.exit()

    app = _run(temp_h5_file, start)
    assert seen == [True, False]
    assert app.mini_buffer in list(walk(app.app.layout.container))


class TestOpenPlotView:
    def _app(self, temp_h5_file):
        from h5forest.h5_forest import H5Forest

        with patch(
            "h5forest.h5_forest.get_window_size", return_value=(24, 80)
        ):
            return H5Forest(temp_h5_file)

    def test_waits_for_an_open_prompt(self, temp_h5_file):
        app = self._app(temp_h5_file)
        plotter = Mock()
        app._flag_in_prompt = True
        app.open_plot_view(plotter)
        assert not app.flag_plot_view_visible
        app._flag_in_prompt = False
        app._run_queued_prompt()
        assert app.flag_plot_view_visible
        assert app.plot_view_plotter is plotter

    def test_closes_help_and_replaces_an_open_view(self, temp_h5_file):
        app = self._app(temp_h5_file)
        first, second = Mock(), Mock()
        app.flag_help_visible = True
        app.shift_focus(app.help_content)
        app.open_plot_view(first)
        assert not app.flag_help_visible
        assert app._focus_before_plot_view is app.tree_content
        app.open_plot_view(second)
        first.end_view.assert_called_once()
        assert app._focus_before_plot_view is app.tree_content
        assert app.plot_view_plotter is second


def test_enter_on_the_blank_panel_row_does_nothing():
    from h5forest.bindings.utils import edit_panel_entry

    app = Mock()
    plotter = Mock()
    plotter.get_row.return_value = ""
    content = Mock()
    edit_panel_entry(app, plotter, content)
    app.input.assert_not_called()


def test_failed_goto_next_keeps_the_highlight(temp_h5_file):
    from h5forest.bindings.jump_funcs import goto_next
    from h5forest.h5_forest import H5Forest

    with patch("h5forest.h5_forest.get_window_size", return_value=(24, 80)):
        app = H5Forest(temp_h5_file)
    # Open the group so the last row is a child, then sit on the root
    app.tree.update_tree_text(app.tree.nodes_by_row[2], 2)
    app.set_cursor_position(app.tree.tree_text, 0)
    goto_next(Mock())
    highlighted = [n for n in app.tree.nodes_by_row if n.is_under_cursor]
    assert highlighted == [app.tree.nodes_by_row[0]]


def test_help_panes_section_has_no_exit_mode(temp_h5_file):
    from h5forest.h5_forest import H5Forest

    with patch("h5forest.h5_forest.get_window_size", return_value=(24, 80)):
        app = H5Forest(temp_h5_file)
    text = app.bindings.get_help_text()
    panes = text.split("Panes\n")[1].split("\n\n")[0]
    assert "Exit Mode" not in panes


# --- Plotting -------------------------------------------------------------


def test_log_bin_edges_keep_the_data_extremes():
    from h5forest.plotting import _bin_edges

    edges = _bin_edges(5, 8, 50, "log")
    assert (edges[0], edges[-1]) == (5.0, 8.0)
    assert np.histogram([5.0, 6.0, 8.0], edges)[0].sum() == 3


def test_merge_bins():
    from h5forest.plotting import _merge_bins

    hist, edges = _merge_bins(np.arange(10.0), np.arange(11.0), 3)
    assert list(hist) == [6, 22, 17]
    assert list(edges) == [0, 4, 8, 10]
    hist, edges = _merge_bins(np.ones(4), np.arange(5.0), 10)
    assert len(hist) == 4 and len(edges) == 5


@pytest.mark.parametrize(
    "label, safe",
    [("plain", "plain"), ("$N$", "$N$"), ("a$_$", r"a\$_\$"), ("/x$", "/x$")],
)
def test_math_safe_labels(label, safe):
    from h5forest.plotting import _math_safe

    assert _math_safe(label) == safe


@patch("h5forest.h5_forest.H5Forest")
def test_show_without_a_window_backend_is_refused(forest):
    from h5forest.plotting import Plotter

    with (
        patch("h5forest.plotting.NON_INTERACTIVE_BACKENDS", {"agg"}),
        patch("h5forest.plotting.plt.get_backend", return_value="agg"),
        patch("h5forest.plotting.plt.show") as show,
    ):
        Plotter().show()
    show.assert_not_called()
    message = forest.return_value.print.call_args[0][0]
    assert message.startswith("Error: No Matplotlib window")


@patch("h5forest.h5_forest.H5Forest")
@patch("h5forest.node.ProgressBar", MagicMock())
@patch("h5forest.plotting.ProgressBar", MagicMock())
def test_small_weights_do_not_overflow(forest, tmp_path):
    from h5forest.plotting import HistogramPlotter

    path = str(tmp_path / "w.h5")
    data = np.arange(1000.0)
    with h5py.File(path, "w") as hdf:
        hdf["d"] = data
        hdf["w"] = np.full(1000, 255, dtype=np.uint8)
    root = _root(path)
    plotter = HistogramPlotter()
    plotter.set_data_key(_child(root, "d"))
    plotter.set_weights_key(_child(root, "w"))
    plotter.compute_hist(plotter.plot_text)
    plotter._join_thread("compute_hist_thread")
    assert plotter.hist.sum() == 255 * 1000


class TestReselectingAnAxis:
    @staticmethod
    def _node(result, gate=None):
        def get_min_max(select=None):
            if gate is not None:
                gate.wait(5)
            if isinstance(result, Exception):
                raise result
            return result

        node = Mock(ndim=1, shape=(5,), path="/n")
        node.get_min_max = get_min_max
        return node

    @patch("h5forest.h5_forest.H5Forest")
    def test_old_axis_result_and_error_are_dropped(self, forest):
        from h5forest.plotting import ScatterPlotter

        gate = threading.Event()
        plotter = ScatterPlotter()
        plotter.set_x_key(self._node(ValueError("bad"), gate))
        old = plotter.assignx_thread
        plotter.set_x_key(self._node((1.0, 2.0)))
        plotter._join_thread("assignx_thread")
        gate.set()
        # Range reads only start when a plot needs them: the replaced
        # selection's never runs (nor reports its error)
        assert old.ident is None
        assert (plotter.x_min, plotter.x_max) == (1.0, 2.0)

    @patch("h5forest.h5_forest.H5Forest")
    def test_old_data_result_is_dropped(self, forest):
        from h5forest.plotting import HistogramPlotter

        gate = threading.Event()
        plotter = HistogramPlotter()
        plotter.set_data_key(self._node((0.0, 9.0), gate))
        old = plotter.assign_data_thread
        plotter.set_data_key(self._node((1.0, 2.0)))
        plotter._join_thread("assign_data_thread")
        gate.set()
        assert old.ident is None
        assert (plotter.x_min, plotter.x_max) == (1.0, 2.0)

    @patch("h5forest.h5_forest.H5Forest")
    def test_stale_prepare_says_nothing(self, forest):
        from h5forest.plotting import ScatterPlotter

        plotter = ScatterPlotter()
        plotter.x_min = plotter.x_max = None

        def reselected(name):
            plotter.generation += 1

        plotter._join_thread = reselected
        assert plotter._prepare(plotter.plot_text, False) is None
        forest.return_value.print.assert_not_called()


# --- Dataset mode ---------------------------------------------------------


def test_export_read_errors_are_reported(tmp_path):
    from tests.unit.test_export import _export, _message

    path = str(tmp_path / "gone.h5")
    with h5py.File(path, "w") as hdf:
        hdf["d"] = np.arange(3.0)
    node = _child(_root(path), "d")
    os.remove(path)
    app, _ = _export(node, "", str(tmp_path / "out.npy"))
    assert _message(app).startswith("Error: Cannot read dataset:")


@pytest.mark.filterwarnings("ignore:metadata on a dtype")
def test_export_that_cannot_be_written_leaves_no_file(tmp_path):
    from tests.unit.test_export import _export, _message

    path = str(tmp_path / "refs.h5")
    with h5py.File(path, "w") as hdf:
        hdf["a"] = 1
        hdf["ref"] = np.array([hdf["a"].ref], dtype=h5py.ref_dtype)
    out = tmp_path / "ref.npy"
    app, _ = _export(_child(_root(path), "ref"), "", str(out))
    assert _message(app).startswith(f"Error: cannot write {out}:")
    assert not out.exists()


def test_default_export_name_is_escaped(tmp_path):
    from tests.unit.test_export import _export

    path = str(tmp_path / "ctrl.h5")
    with h5py.File(path, "w") as hdf:
        hdf["a\nb"] = np.arange(3.0)
    out = str(tmp_path / "out.npy")
    _, prompts = _export(_child(_root(path), "a\nb"), "", out)
    assert prompts[1][1].endswith("a\\nb.npy")


def test_failed_summary_leaves_dataset_mode():
    from h5forest.bindings.dataset_funcs import summary
    from tests.conftest import add_config_mock

    app = add_config_mock(MagicMock())
    app.call_in_ui.side_effect = lambda f, *a: f(*a)
    node = MagicMock(is_group=False, path="/d", ndim=1, dtype=np.dtype("f8"))
    node.get_summary.side_effect = ValueError("Cannot read dataset: gone")
    app.tree.get_current_node.return_value = node
    with (
        patch("h5forest.h5_forest.H5Forest", return_value=app),
        patch(
            "h5forest.bindings.dataset_funcs.prompt_for_dataset_operation",
            side_effect=lambda app, node, cb: cb(use_chunks=False),
        ),
        patch("h5forest.bindings.dataset_funcs.start_worker") as worker,
    ):
        app._flag_dataset_mode = True
        app._prompt_active.return_value = False
        summary(MagicMock())
        worker.call_args[0][0]()
    app.return_to_normal_mode.assert_called_once()
    assert app.print.call_args[0][0] == "Error: Cannot read dataset: gone"


# --- Round 4 --------------------------------------------------------------


def test_join_keeps_a_thread_stored_meanwhile():
    from h5forest.plotting import Plotter

    plotter = Plotter()
    newer = Mock()

    def reselect():
        plotter.assignx_thread = newer

    plotter.assignx_thread = Mock(join=reselect)
    plotter._join_thread("assignx_thread")
    assert plotter.assignx_thread is newer
    plotter._join_thread("assignx_thread")
    assert plotter.assignx_thread is None


def test_non_utf8_attribute_values_are_read(tmp_path):
    path = str(tmp_path / "attr.h5")
    with h5py.File(path, "w") as hdf:
        hdf.create_group("g").attrs.create(b"units\xfe", b"km")
    assert _child(_root(path), "g").attrs == {"units�": "km"}


def test_external_link_to_a_non_utf8_path_is_a_link_row(tmp_path):
    path = str(tmp_path / "ext.h5")
    with h5py.File(path, "w") as hdf:
        group = hdf.create_group("g")
        group["a"] = 1
        group.id.links.create_external(b"bad", b"other.h5", b"/no\xffpe")
        group["z"] = 2
    group = _child(_root(path), "g")
    group.open_node()
    kinds = [(c.name, c.kind) for c in group.children]
    assert kinds == [
        ("a", "Dataset"),
        ("bad", "Broken link"),
        ("z", "Dataset"),
    ]


def test_attribute_count_that_cannot_be_read():
    obj = MagicMock()
    obj.attrs.__len__.side_effect = RuntimeError("bad checksum")
    node = Node("x", obj, "f.h5")
    assert node.has_attrs  # read (and reported) when shown


def test_keys_typed_into_a_prompt_over_help_are_text(temp_h5_file):
    def start(app):
        app.flag_help_visible = True
        app.shift_focus(app.help_content)
        app.input("Save to:", app.app.exit)

    app = _run(temp_h5_file, start, "q?\r")
    assert app.user_input == "q?"
    assert app.flag_help_visible


def test_vim_motions_run_before_keys_typed_after_them(temp_h5_file):
    from tests.unit.test_prompt_input import _run as run

    def start(app):
        _later(app, 1, app.app.exit)

    app = run(temp_h5_file, start, "jj\r", vim_mode=True)
    group = app.tree.root.children[1]
    assert group.name == "test_group" and group.is_expanded
    assert app.tree.root.is_expanded


def test_held_message_waits_for_a_queued_prompt(temp_h5_file):
    seen = []

    def start(app):
        def first():
            app._pending_message = "summary done"
            app._queued_prompts.append(lambda: app.input("Save to:", second))

        def second():
            seen.append(app.mini_buffer_content.text)
            app.app.exit()

        app.input("nbins", first)

    app = _run(temp_h5_file, start, "6\rout.png\r")
    assert app.mini_buffer_content.text == "summary done"


class TestWaitIndicatorFrames:
    def _indicator(self, active=None):
        from h5forest.utils import WaitIndicator

        app = MagicMock()
        app.app.layout.has_focus.return_value = False
        app.print.side_effect = lambda t: setattr(
            app.mini_buffer_content, "text", t
        )
        indicator = WaitIndicator(app, "Working...", active=active)
        indicator.running = True
        return app, indicator

    def test_stops_drawing_over_another_message(self):
        app, indicator = self._indicator()
        app.mini_buffer_content.text = "older message"
        indicator._show_frame("⠋")
        assert app.mini_buffer_content.text == "⠋ Working..."
        app.mini_buffer_content.text = "Error: refused"
        indicator._show_frame("⠙")
        assert app.mini_buffer_content.text == "Error: refused"

    def test_clears_itself_once_inactive(self):
        app, indicator = self._indicator(active=lambda: False)
        app.mini_buffer_content.text = "⠋ Working..."
        indicator._show_frame("⠙")
        assert app.mini_buffer_content.text == ""


@patch("h5forest.h5_forest.H5Forest")
@patch("h5forest.plotting.ProgressBar", MagicMock())
def test_scatter_reads_chunks_of_y_when_only_y_is_chunked(forest, tmp_path):
    from h5forest.plotting import ScatterPlotter

    path = str(tmp_path / "mixed.h5")
    with h5py.File(path, "w") as hdf:
        hdf["x"] = np.arange(10.0)
        hdf.create_dataset("y", data=np.arange(10.0), chunks=(4,))
    root = _root(path)
    plotter = ScatterPlotter()
    plotter.plot_params = {
        "x": (_child(root, "x"), None),
        "y": (_child(root, "y"), None),
    }
    sizes = [len(x) for x, _ in plotter._read_pairs(use_chunks=True)]
    assert sizes == [4, 4, 2]


class TestIndexWalk:
    @pytest.fixture
    def linked(self, tmp_path):
        path = str(tmp_path / "links.h5")
        with h5py.File(path, "w") as hdf:
            hdf.create_group("a/b")
            hdf["a/b/d"] = 1
            hdf["alias"] = hdf["a"]  # hard link: walked once
            hdf["soft"] = h5py.SoftLink("/a")
            hdf["a/loop"] = hdf["a"]  # hard link cycle
        return path

    def test_matches_visit(self, linked):
        names = []
        with h5py.File(linked, "r") as hdf:
            hdf.visit(names.append)
            walked = [name for name, _ in Tree(linked)._walk(hdf)]
        assert sorted(walked) == sorted(names)

    def test_stops_when_asked(self, linked):
        tree = Tree(linked)
        tree.stop_indexing = True
        with h5py.File(linked, "r") as hdf:
            assert list(tree._walk(hdf)) == []
            tree.stop_indexing = False
            walk = tree._walk(hdf)
            next(walk)
            tree.stop_indexing = True  # part way through a group
            assert list(walk) == []

    def test_errors_are_recorded_and_reported_once(self, temp_h5_file):
        from h5forest.bindings.search_funcs import report_index_error

        tree = Tree(temp_h5_file)
        group = MagicMock()
        group.keys.side_effect = RuntimeError("visitation failed")
        assert list(tree._walk(group)) == []
        app = MagicMock(tree=tree)
        report_index_error(app)
        report_index_error(app)
        app.print.assert_called_once_with(
            "Search index incomplete: visitation failed"
        )

    def test_unreadable_child_and_attributes_are_skipped(self, temp_h5_file):
        tree = Tree(temp_h5_file)
        with h5py.File(temp_h5_file, "r") as hdf:
            with patch.object(
                h5py.Group, "__getitem__", side_effect=KeyError("gone")
            ):
                assert list(tree._walk(hdf)) == []
        assert tree.index_error == "gone"
        tree.index_error = None
        with patch(
            "h5forest.tree.attr_value_text", side_effect=OSError("bad attr")
        ):
            tree.get_all_attrs()
            tree.attr_thread.join()
        assert tree.index_error == "bad attr"


def test_search_into_a_wide_group_loads_only_matches(tmp_path):
    path = str(tmp_path / "wide.h5")
    with h5py.File(path, "w") as hdf:
        group = hdf.create_group("big")
        for i in range(50):
            group.create_group(f"c{i:02d}")
        group.create_group("needle")
    tree = Tree(path)
    tree.get_all_paths()
    tree.unpack_thread.join()
    assert "needle" in tree.filter_tree("needle")
    big = tree.root.children[0]
    assert [c.name for c in big.children] == ["needle"]
    tree.restore_tree()
    assert not big.children


def test_leaving_an_empty_search_refills_the_panes(temp_h5_file):
    from h5forest.bindings.search_funcs import exit_search_mode

    app = MagicMock()
    with patch("h5forest.h5_forest.H5Forest", return_value=app):
        exit_search_mode(MagicMock())
    app.cursor_moved_action.assert_called_once_with(None)


def test_panel_stays_shown_while_editing_a_row(temp_h5_file):
    seen = []

    def start(app):
        app._flag_normal_mode = False
        app._flag_plotting_mode = True
        app.shift_focus(app.plot_content)
        app.input("x-axis", lambda: None)
        seen.append(app.plot_frame.filter())
        app.app.exit()

    _run(temp_h5_file, start)
    assert seen == [True]


def test_copy_snippet_uses_raw_bytes_for_non_utf8_names(bad_names):
    from h5forest.bindings.dataset_funcs import copy_snippet

    node = _child(_child(_root(bad_names), "names"), "ds�")
    app = MagicMock()
    app.tree.get_current_node.return_value = node
    with (
        patch("h5forest.h5_forest.H5Forest", return_value=app),
        patch("h5forest.bindings.dataset_funcs.copy_and_report") as copy,
    ):
        copy_snippet(MagicMock())
    snippet = copy.call_args[0][1]
    assert "f[b'/names/ds\\xff'][...]" in snippet
    namespace = {}
    exec(snippet, namespace)
    assert list(namespace["data"]) == [0, 0, 0]


def test_refusals_escape_control_characters():
    from h5forest.bindings.utils import refuse_non_values

    app = Mock()
    refuse_non_values(app, Mock(is_group=True, path="/a\nb"))
    app.print.assert_called_once_with("/a\\nb is not a Dataset")


# --- Round 5 ---------------------------------------------------------------


def _two_children(tmp_path):
    path = str(tmp_path / "two.h5")
    with h5py.File(path, "w") as hdf:
        hdf["g/alpha"] = np.arange(3)
        hdf["g/beta"] = np.arange(3)
    tree = Tree(path)
    tree.get_all_paths()
    tree.unpack_thread.join()
    return tree


def test_changing_the_query_finds_children_the_last_one_skipped(tmp_path):
    tree = _two_children(tmp_path)
    assert "alpha" in tree.filter_tree("alpha")
    assert "beta" in tree.filter_tree("beta")
    assert tree.matched_paths == {"/g/beta"}


def test_a_search_opened_group_the_user_closes_stays_theirs(tmp_path):
    tree = _two_children(tmp_path)
    tree.filter_tree("alpha")
    group = tree.root.children[0]
    tree.close_node(group, tree.nodes_by_row.index(group))
    assert group not in tree.search_opened_nodes
    group.open_node()
    tree.restore_tree()
    assert group.children


class TestAppendWhileFiltered:
    def _filtered(self, tmp_path):
        tree = _two_children(tmp_path)
        tree.filter_tree("alpha")
        return tree, tree.root.children[0]

    def test_root_children_wait_for_the_search_to_end(self, tmp_path):
        tree, _ = self._filtered(tmp_path)
        assert tree.append_children(tree.root, [Mock()]) is None

    def test_partly_shown_group_waits(self, tmp_path):
        tree, group = self._filtered(tmp_path)
        group.children.append(Mock())  # loaded but not shown
        assert tree.append_children(group, [Mock()]) is None

    def test_fully_shown_group_grows(self, tmp_path):
        tree, group = self._filtered(tmp_path)
        new = Mock(depth=group.depth + 1)
        new.to_tree_text.return_value = "new"
        assert tree.append_children(group, [new]) == 3
        assert tree.nodes_by_row[3] is new

    def test_hidden_group_waits(self, tmp_path):
        tree, group = self._filtered(tmp_path)
        assert tree.append_children(Mock(children=[]), [Mock()]) is None


def test_editing_after_an_early_enter_cancels_the_accept():
    from h5forest.h5_forest import H5Forest

    app = MagicMock(_flag_search_mode=True, _search_accept_pending=True)
    app.search_timer = None
    H5Forest._on_search_text_changed(app, None)
    app.search_timer.cancel()
    assert not app._search_accept_pending


def test_keys_pressed_quickly_after_esc_act_alone(temp_h5_file):
    from tests.unit.test_prompt_input import _run as run

    errors = []

    def start(app):
        app.app.loop.set_exception_handler(lambda loop, c: errors.append(c))
        _later(app, 1, app.app.exit)

    # Esc - and Esc 0 used to set a repeat count that crashed Down
    app = run(temp_h5_file, start, "\x1b-\x1b[B\x1b0\x1b[B")
    assert not errors and app.current_row == 2


@pytest.fixture
def odd_types(tmp_path):
    path = str(tmp_path / "odd.h5")
    tagged = h5py.h5t.create(h5py.h5t.OPAQUE, 4)
    tagged.set_tag(b"t")
    compound = h5py.h5t.create(h5py.h5t.COMPOUND, 8)
    compound.insert(b"x", 0, h5py.h5t.NATIVE_INT32)
    compound.insert(b"y", 4, tagged)
    bad_field = h5py.h5t.create(h5py.h5t.COMPOUND, 4)
    bad_field.insert(b"f\xff", 0, h5py.h5t.NATIVE_INT32)
    space = h5py.h5s.create_simple((2,))
    with h5py.File(path, "w") as hdf:
        for name, tid in [
            (b"vlen", h5py.h5t.vlen_create(tagged)),
            (b"array", h5py.h5t.array_create(tagged, (2,))),
            (b"compound", compound),
            (b"bad_field", bad_field),
        ]:
            h5py.h5d.create(hdf.id, name, tid, space)
        hdf["plain"] = np.zeros(2, dtype=[("a", "i4"), ("b", "f8")])
    return path


def test_types_built_from_tagged_opaque_are_unsupported(odd_types):
    root = _root(odd_types)
    root.open_node()
    types = {c.name: c.datatype for c in root.children}
    for name in ("vlen", "array", "compound", "bad_field"):
        assert types[name] == "unsupported HDF5 type"
    assert types["plain"] != "unsupported HDF5 type"


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs FIFOs")
def test_external_link_to_a_fifo_is_a_link_row(tmp_path):
    os.mkfifo(tmp_path / "pipe.h5")
    path = str(tmp_path / "f.h5")
    with h5py.File(path, "w") as hdf:
        hdf["e"] = h5py.ExternalLink("pipe.h5", "/x")
    root = _root(path)
    root.open_node()
    assert root.children[0].kind == "Broken link"


class TestFailedReadsLeaveDatasetMode:
    def _app(self):
        app = MagicMock()
        node = app.tree.get_current_node.return_value
        node.is_group = False
        node.shape = (3,)
        node.datatype = "int64"
        node.get_value_text.side_effect = ValueError("Cannot read dataset")
        return app

    def test_v(self):
        from h5forest.bindings.dataset_funcs import show_values

        app = self._app()
        with patch("h5forest.h5_forest.H5Forest", return_value=app):
            show_values(MagicMock())
        app.return_to_normal_mode.assert_called_once()
        assert "Cannot read dataset" in app.print.call_args[0][0]

    def test_capital_v(self):
        from h5forest.bindings.dataset_funcs import show_values_in_range

        app = self._app()
        app.user_input = "0:2"
        with patch("h5forest.h5_forest.H5Forest", return_value=app):
            show_values_in_range(MagicMock())
            with pytest.raises(ValueError):
                app.input.call_args[0][1]()
        app.return_to_normal_mode.assert_called_once()


def test_selected_empty_string_is_shown_quoted(tmp_path):
    path = str(tmp_path / "s.h5")
    with h5py.File(path, "w") as hdf:
        hdf["s"] = np.array(["a", ""], dtype=h5py.string_dtype())
    text = _child(_root(path), "s").get_value_text(index=(1,))
    assert text.startswith("''\n\nShowing 1/2")


@patch("h5forest.h5_forest.H5Forest")
@patch("h5forest.node.ProgressBar", MagicMock())
@patch("h5forest.plotting.ProgressBar", MagicMock())
def test_weights_needing_a_missing_filter_say_so(forest, tmp_path):
    from h5forest.plotting import HistogramPlotter

    path = str(tmp_path / "w.h5")
    with h5py.File(path, "w") as hdf:
        hdf["d"] = np.arange(10.0)
        hdf["w"] = np.ones(10)
    root = _root(path)
    plotter = HistogramPlotter()
    plotter.set_data_key(_child(root, "d"))
    plotter.set_weights_key(_child(root, "w"))
    plotter._join_thread("assign_data_thread")
    missing = OSError("can't open directory (/plugin)")
    with patch.object(h5py.Dataset, "__getitem__", side_effect=missing):
        plotter.compute_hist(plotter.plot_text)
        with pytest.raises(PluginError):
            plotter._join_thread("compute_hist_thread")


def test_copy_snippet_keeps_emoji_names(tmp_path):
    from h5forest.bindings.dataset_funcs import copy_snippet

    path = str(tmp_path / "e.h5")
    with h5py.File(path, "w") as hdf:
        hdf["data_\U0001f600"] = np.arange(3)
    app = MagicMock()
    root = _root(path)
    root.open_node()
    app.tree.get_current_node.return_value = root.children[0]
    with (
        patch("h5forest.h5_forest.H5Forest", return_value=app),
        patch("h5forest.bindings.dataset_funcs.copy_and_report") as copy,
    ):
        copy_snippet(MagicMock())
    namespace = {}
    exec(copy.call_args[0][1], namespace)
    assert list(namespace["data"]) == [0, 1, 2]


class TestFieldPrompt:
    FIELDS = ("a\nb", " sp", "s")

    def _answer(self, text):
        from h5forest.bindings.utils import prompt_select

        app = MagicMock()
        node = MagicMock(path="/c")
        node.dtype = np.dtype([(f, "i4") for f in self.FIELDS])
        done = Mock()
        prompt_select(app, node, done)
        app.user_input = text
        app.input.call_args[0][1]()
        return app, done

    def test_names_can_be_typed_as_shown_or_with_spaces(self):
        assert self._answer("a\\nb")[1].call_args[0][0] == "a\nb"
        assert self._answer(" sp")[1].call_args[0][0] == " sp"
        assert self._answer(" s ")[1].call_args[0][0] == "s"

    def test_refusal_is_escaped(self):
        app, done = self._answer("z\tz")
        done.assert_not_called()
        message = app.print.call_args[0][0]
        assert "\n" not in message and "\t" not in message
        assert "z\\tz" in message and "a\\nb" in message

    def test_non_numeric_field_is_escaped(self):
        from h5forest.bindings.utils import prompt_select

        app = MagicMock()
        node = MagicMock(path="/c")
        node.dtype = np.dtype([("t\tx", "S3")])
        prompt_select(app, node, Mock())
        app.user_input = "t\\tx"
        app.input.call_args[0][1]()
        assert "t\\tx" in app.print.call_args[0][0]


def test_cancelled_prompt_during_search_returns_to_it(temp_h5_file):
    seen = []

    def start(app):
        def ask():
            # e.g. a plot finishing in the background asks where to save
            app.input("Save to:", lambda: None)
            app.app.input.send_text("\x1b")
            _later(app, 0.5, finish)

        def finish():
            has_focus = app.app.layout.has_focus(app.search_content)
            seen.append((app.flag_search_mode, has_focus))
            app.app.exit()

        _later(app, 0.3, ask)

    _run(temp_h5_file, start, "s")
    assert seen == [(True, True)]


def test_copied_key_message_is_escaped():
    from h5forest.bindings.normal_funcs import copy_key

    app = MagicMock()
    app.tree.get_current_node.return_value = Mock(path="/a\nb")
    with (
        patch("h5forest.h5_forest.H5Forest", return_value=app),
        patch("h5forest.bindings.normal_funcs.copy_and_report") as copy,
    ):
        copy_key(MagicMock())
    assert copy.call_args[0][1] == "a\nb"
    assert copy.call_args[0][3] == "a\\nb"


def test_string_attribute_values_and_full_chunks_are_shown(tmp_path):
    path = str(tmp_path / "a.h5")
    with h5py.File(path, "w") as hdf:
        hdf.create_dataset("d", data=np.arange(4), chunks=(4,))
        hdf["d"].attrs["note"] = "v\nw"
    node = _child(_root(path), "d")
    assert "note: v\\nw" in node.get_attr_text()
    assert "Chunks:             (4,)" in node.get_meta_text()


def test_start_up_errors_escape_the_path(tmp_path):
    from h5forest.h5_forest import file_problem

    # The reason varies (Windows refuses the name itself); the control
    # character must not reach the terminal
    problem = file_problem(str(tmp_path / "x\x1b[2J"))
    assert "x\\x1b[2J: " in problem and "\x1b" not in problem
    assert file_problem(str(tmp_path)).endswith("is a directory")


def test_prompt_over_help_shows_input_keys(temp_h5_file):
    seen = []

    def start(app):
        app.flag_help_visible = True
        app.input("Save to:", lambda: None)
        bindings = app.bindings
        seen.append(bindings.get_mode_title())
        labels = bindings.get_current_hotkeys().labels
        seen.append(labels == [bindings.text_input_label])
        app.app.exit()

    _run(temp_h5_file, start)
    assert seen == ["Input", True]


def test_plotting_with_an_axis_missing_says_so(temp_h5_file):
    def start(app):
        app._flag_normal_mode = False
        app._flag_plotting_mode = True
        _later(app, 0.5, app.app.exit)

    app = _run(temp_h5_file, start, "D")
    assert "Please select both" in app.mini_buffer_content.text


# --- Round 6 ---------------------------------------------------------------


def test_non_utf8_links_that_cannot_be_opened_are_link_rows(tmp_path):
    from h5forest.h5_forest import file_problem

    path = str(tmp_path / "links.h5")
    with h5py.File(path, "w") as hdf:
        hdf.id.links.create_soft(b"d\xe9mo", b"/nope")
        group = hdf.create_group("grp")
        group.create_group("a")
        group.id.links.create_external(b"r\xe9s", b"missing.h5", b"/x")
    assert file_problem(path) is None
    root = _root(path)
    assert _child(root, "d�mo").kind == "Broken link"
    group = _child(root, "grp")
    assert _child(group, "r�s").kind == "Broken link"
    assert _child(group, "a").kind == "Group"


def test_attribute_names_differing_in_invalid_bytes_are_all_shown(tmp_path):
    path = str(tmp_path / "attrs.h5")
    with h5py.File(path, "w") as hdf:
        for name in (b"bad\xff1", b"bad\xfe1"):
            h5py.h5a.create(
                hdf.id, name, h5py.h5t.NATIVE_INT32, h5py.h5s.create(0)
            )
    assert len(_root(path).attrs) == 2


def test_field_labels_stay_on_one_line():
    assert selection_label("/c", "y\n") == '/c["y\\n"]'


@patch("h5forest.node.ProgressBar", MagicMock())
def test_summary_sample_is_not_tied_to_seed_zero_data(tmp_path):
    path = str(tmp_path / "r.h5")
    with h5py.File(path, "w") as hdf:
        data = np.random.default_rng(0).random(1_000_000)
        hdf.create_dataset("r", data=data, chunks=(10_000,))
    summary = _child(_root(path), "r").get_summary(use_chunks=True)
    assert abs(summary["median"] - 0.5) < 0.02


def test_long_strings_are_clipped_when_shown(tmp_path):
    path = str(tmp_path / "s.h5")
    with h5py.File(path, "w") as hdf:
        hdf.create_dataset(
            "s", data=["y" * 5000] * 3, dtype=h5py.string_dtype()
        )
        hdf.create_dataset("o", data=np.full(3, 7.0))
        hdf["thousand"] = np.arange(1000)
    root = _root(path)
    assert len(_child(root, "s").get_value_text()) < 4000
    assert "…" in _child(root, "s").get_value_text()
    assert "Showing" not in _child(root, "thousand").get_value_text()

    from h5forest.node import _clip_strings

    clipped = _clip_strings(np.array([b"ab" * 600], dtype=object))
    assert clipped[0].endswith(b"...")


class TestIndexOpenFailure:
    def test_paths_are_retried_after_a_failed_open(self, temp_h5_file):
        tree = Tree(temp_h5_file)
        locked = OSError("unable to lock file")
        with patch("h5forest.tree.h5py.File", side_effect=locked):
            tree.get_all_paths()
            tree.unpack_thread.join()
        assert tree.index_error.startswith("cannot open the file")
        assert not tree.paths_initialized and not tree.all_node_paths
        tree.get_all_paths()
        tree.unpack_thread.join()
        assert tree.all_node_paths and tree.index_error is None

    def test_attribute_index_reports_a_failed_open(self, temp_h5_file):
        tree = Tree(temp_h5_file)
        with patch("h5forest.tree.h5py.File", side_effect=OSError("gone")):
            tree.get_all_attrs()
            tree.attr_thread.join()
        assert tree.attrs_ready
        assert tree.index_error == "cannot open the file: gone"
        # The next search builds it again
        tree.get_all_paths()
        tree.unpack_thread.join()
        assert tree.index_error is None and not tree.attrs_ready
        tree.get_all_attrs()
        tree.attr_thread.join()
        assert tree.attrs_ready and tree.index_error is None


def test_search_ignores_leading_slashes(tmp_path):
    tree = _two_children(tmp_path)
    tree.filter_tree("/g/alpha")
    assert tree.matched_paths == {"/g/alpha"}
    assert tree.search_ready("/")


def test_group_matched_by_its_attribute_is_left_to_the_user(tmp_path):
    path = str(tmp_path / "a.h5")
    with h5py.File(path, "w") as hdf:
        hdf.create_group("alpha/c1")
        hdf["alpha"].attrs["unit"] = 1
    tree = Tree(path)
    tree.get_all_attrs()
    tree.attr_thread.join()
    tree.get_all_paths()
    tree.unpack_thread.join()
    tree.filter_tree("@unit")
    assert tree.matched_paths == {"/alpha"}
    assert all(n.name != "alpha" for n in tree.search_opened_nodes)


def test_constant_huge_values_get_distinct_bin_edges():
    from h5forest.plotting import _bin_edges

    edges = _bin_edges(2.0**60, 2.0**60, 3, "linear")
    assert np.all(np.diff(edges) > 0)


class TestFailedDraw:
    @staticmethod
    def _plot(draw):
        from h5forest.plotting import ScatterPlotter

        plotter = ScatterPlotter()
        plotter._prepare = Mock(return_value="data")
        plotter.close = Mock()
        then = Mock()
        with (
            patch("h5forest.h5_forest.H5Forest") as forest,
            patch("h5forest.utils.WaitIndicator", MagicMock()),
            patch(
                "h5forest.plotting.start_worker",
                lambda target, **kwargs: target(),
            ),
        ):
            forest.return_value.call_in_ui = lambda f, *a: f(*a)
            plotter._plot_in_background("", False, then, draw=draw)
        return plotter, then

    def test_raising_draw_closes_the_figure(self):
        plotter, then = self._plot(Mock(side_effect=ValueError("bad")))
        plotter.close.assert_called_once()
        then.assert_not_called()

    def test_refused_draw_closes_the_figure(self):
        plotter, then = self._plot(Mock(return_value=False))
        plotter.close.assert_called_once()

    def test_drawn_plot_is_kept(self):
        plotter, then = self._plot(Mock(return_value=True))
        plotter.close.assert_not_called()
        then.assert_called_once()


class TestStartDirectory:
    def test_falls_back_to_home(self):
        from h5forest.utils import start_dir

        with patch("os.getcwd", side_effect=FileNotFoundError):
            assert start_dir() == os.path.expanduser("~")

    @patch("h5forest.h5_forest.H5Forest")
    def test_plot_save_falls_back_to_home(self, forest):
        from pathlib import Path

        from h5forest.plotting import Plotter

        with patch("h5forest.plotting.Path.cwd", side_effect=OSError):
            Plotter().save()
        start = forest.return_value.input.call_args[1]["mini_buffer_text"]
        assert start == str(Path.home()) + "/"


def test_save_over_help_leaves_focus_to_the_prompt():
    from h5forest.plotting import Plotter

    plotter = Plotter()
    plotter.fig = Mock()
    with patch("h5forest.h5_forest.H5Forest") as forest:
        app = forest.return_value
        app.flag_help_visible = True
        app.user_input = "x.png"
        plotter.save()
        app.input.call_args[0][1]()
    app.default_focus.assert_not_called()


@pytest.mark.skipif(os.name == "nt", reason="POSIX paths and errors")
def test_copy_snippet_opens_non_utf8_file_paths_by_bytes():
    from h5forest.bindings.dataset_funcs import copy_snippet

    app = MagicMock()
    app.tree.get_current_node.return_value = Mock(
        is_group=False, path="/d", h5path="/d", filepath="/tmp/r\udce9s.h5"
    )
    with (
        patch("h5forest.h5_forest.H5Forest", return_value=app),
        patch("h5forest.bindings.dataset_funcs.copy_and_report") as copy,
    ):
        copy_snippet(MagicMock())
    assert "h5py.File(b'/tmp/r\\xe9s.h5'" in copy.call_args[0][1]


def test_empty_file_argument():
    from h5forest.h5_forest import file_problem

    assert file_problem("") == "no file given"


class TestFocusAfterSearchEnds:
    def test_queued_items_after_a_plot_view_still_open(self, temp_h5_file):
        seen = []

        def start(app):
            app._queued_prompts = [
                lambda: seen.append("view"),
                lambda: app.input("Save to:", lambda: None),
            ]
            app._run_queued_prompt()
            seen.append(app._prompt_active())
            app.app.exit()

        _run(temp_h5_file, start)
        assert seen == ["view", True]

    def test_hidden_search_box_is_never_focused(self, temp_h5_file):
        seen = []

        def start(app):
            app.shift_focus(app.search_content)
            seen.append(app.app.layout.has_focus(app.tree_content))
            app.app.exit()

        _run(temp_h5_file, start)
        assert seen == [True]

    def test_index_finishing_leaves_an_open_prompt_alone(self, temp_h5_file):
        seen = []
        walk = Tree._walk

        def slow_walk(self, hdf):
            import time

            time.sleep(0.6)
            yield from walk(self, hdf)

        def start(app):
            def ask():
                long_prompt = "Field of /d (" + ", ".join(["f"] * 80) + "):"
                app.input(long_prompt, lambda: None)
                _later(app, 1.2, check)

            def check():
                seen.append(app.app.layout.has_focus(app.mini_buffer_content))
                app.app.exit()

            _later(app, 0.2, ask)

        with patch.object(Tree, "_walk", slow_walk):
            _run(temp_h5_file, start, "s", timeout=4)
        assert seen == [True]


# --- Round 7 ---------------------------------------------------------------


def test_damaged_child_list_is_a_clean_error(tmp_path):
    path = str(tmp_path / "g.h5")
    with h5py.File(path, "w") as hdf:
        hdf.create_group("links").create_group("a")
    group = _child(_root(path), "links")
    with patch.object(h5py.Group, "keys", side_effect=OSError("checksum")):
        with pytest.raises(ValueError, match="cannot list the children"):
            group.open_node()


def test_utf8_in_ascii_fixed_strings_is_shown(tmp_path):
    path = str(tmp_path / "s.h5")
    with h5py.File(path, "w") as hdf:
        hdf["s"] = np.array(["héllo".encode()], dtype="S10")
    assert "héllo" in _child(_root(path), "s").get_value_text()


def test_vlen_of_compounds_holding_vlen_data_is_unsupported(tmp_path):
    path = str(tmp_path / "v.h5")
    inner = [("s", h5py.string_dtype()), ("i", "i4")]
    with h5py.File(path, "w") as hdf:
        hdf.create_dataset("bad", (2,), h5py.vlen_dtype(np.dtype(inner)))
        hdf.create_dataset(
            "ok", (2,), h5py.vlen_dtype(np.dtype([("a", "f4"), ("i", "i4")]))
        )
    root = _root(path)
    assert _child(root, "bad").datatype == "unsupported HDF5 type"
    assert _child(root, "ok").datatype != "unsupported HDF5 type"


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs FIFOs")
def test_fifo_link_next_to_a_linked_file_is_not_opened(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    os.mkfifo(tmp_path / "b" / "pipe.h5")
    with h5py.File(tmp_path / "b" / "B.h5", "w") as hdf:
        hdf["to_pipe"] = h5py.ExternalLink("pipe.h5", "/x")
    path = str(tmp_path / "a" / "A.h5")
    with h5py.File(path, "w") as hdf:
        hdf["toB"] = h5py.ExternalLink(str(tmp_path / "b" / "B.h5"), "/")
    linked = _child(_root(path), "toB")
    assert _child(linked, "to_pipe").kind == "Broken link"


def test_long_compound_and_opaque_values_are_clipped():
    from h5forest.node import _clip_strings

    rows = np.empty(2, dtype=[("i", "i4"), ("s", h5py.string_dtype())])
    rows["s"] = ["x" * 5000, "y"]
    assert len(str(_clip_strings(rows))) < 1200
    assert _clip_strings(np.zeros((2, 2), "V2000")).shape == (2, 2)
    assert len(str(_clip_strings(np.zeros(2, "V2000")))) < 9000


def test_message_box_counts_wide_characters(temp_h5_file):
    seen = []

    def start(app):
        with patch(
            "h5forest.h5_forest.get_window_size", return_value=(24, 42)
        ):
            seen.append(app._message_lines("中" * 30))
        app.app.exit()

    _run(temp_h5_file, start)
    assert seen == [2]


def test_prompt_opened_from_a_prompt_returns_focus(temp_h5_file):
    seen = []

    def start(app):
        app.shift_focus(app.metadata_content)
        app.input("first", lambda: app.input("second", lambda: None))
        _later(app, 0.5, check)

    def check():
        from h5forest.h5_forest import H5Forest

        app = H5Forest()
        seen.append(app.app.layout.has_focus(app.metadata_content))
        app.app.exit()

    _run(temp_h5_file, start, "\r\r")
    assert seen == [True]


@patch("h5forest.plotting.Path.cwd")
@patch("h5forest.h5_forest.H5Forest")
def test_save_finishing_while_searching_keeps_the_search(forest, cwd):
    from h5forest.plotting import Plotter

    cwd.return_value = "/tmp"
    app = forest.return_value
    app.configure_mock(
        user_input="/tmp/x.png",
        flag_help_visible=False,
        flag_plot_view_visible=False,
        _flag_plotting_mode=False,
        _flag_hist_mode=False,
        _flag_search_mode=True,
    )
    plotter = Plotter()
    plotter.fig = Mock()
    plotter.save()
    app.input.call_args[0][1]()
    app.return_to_normal_mode.assert_not_called()


def test_ctrl_o_leaves_the_tree_alone(temp_h5_file):
    seen = []

    def start(app):
        text = app.tree_buffer.text

        def check():
            seen.append(app.tree_buffer.text == text)
            app.app.exit()

        _later(app, 0.5, check)

    _run(temp_h5_file, start, "\x0f\x1a\x11")
    assert seen == [True]


class TestLargeUnchunkedPlots:
    def test_range_is_read_only_when_the_plot_needs_it(self):
        from h5forest.plotting import HistogramPlotter

        node = Mock(ndim=1, shape=(5,), path="/n")
        node.get_min_max = Mock(return_value=(1.0, 2.0))
        with patch("h5forest.h5_forest.H5Forest"):
            plotter = HistogramPlotter()
            plotter.set_data_key(node)
        node.get_min_max.assert_not_called()
        plotter._join_thread("assign_data_thread")
        assert (plotter.x_min, plotter.x_max) == (1.0, 2.0)

    def test_empty_chunked_scatter_reads_one_empty_pair(self, tmp_path):
        from h5forest.plotting import ScatterPlotter

        path = str(tmp_path / "e.h5")
        with h5py.File(path, "w") as hdf:
            hdf.create_dataset(
                "e", data=np.zeros(0), chunks=(10,), maxshape=(None,)
            )
        node = _child(_root(path), "e")
        with patch("h5forest.h5_forest.H5Forest"):
            plotter = ScatterPlotter()
            plotter.plot_params = {"x": (node, None), "y": (node, None)}
            pairs = list(plotter._read_pairs(use_chunks=True))
        assert [len(x) for x, _ in pairs] == [0]


def test_float32_summary_has_no_float64_noise():
    from h5forest.bindings.dataset_funcs import _describe_summary

    low, high = np.float32(0.1), np.float32(0.3)
    text = _describe_summary(
        {
            "approximate": False,
            "count": 2,
            "nan": 0,
            "+inf": 0,
            "-inf": 0,
            "zero": 0,
            "min": low,
            "max": high,
            "mean": float(low),
            "std": 0.1,
            "p5": float(low),
            "median": float(low),
            "p95": 0.3,
        }
    )
    assert "Min = 0.1,  Max = 0.3" in text
    assert "Mean = 0.1," in text


@pytest.fixture
def fresh_config():
    """Let ConfigManager (a singleton) load again, and reset it after."""
    from h5forest.config import ConfigManager

    ConfigManager._instance = None
    ConfigManager._initialized = False
    yield
    ConfigManager._instance = None
    ConfigManager._initialized = False


@pytest.mark.usefixtures("fresh_config")
def test_newer_config_with_an_unknown_empty_mode_loads(tmp_path, monkeypatch):
    from h5forest.config import ConfigManager

    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / ".h5forest").mkdir()
    (tmp_path / ".h5forest" / "config.yaml").write_text(
        'version: "99.0.0"\nconfiguration:\n  vim_mode: true\n'
        "keymaps:\n  future_mode:\n  normal_mode:\n    future: [1]\n"
    )
    # A real release: a build without git tags has no comparable version,
    # and would prune the unknown entries instead
    with (
        patch("h5forest.config.Path.home", return_value=tmp_path),
        patch("h5forest.config.__version__", "2.1.1"),
    ):
        config = ConfigManager()
    # Unknown entries are kept, not used
    assert config._config["keymaps"]["normal_mode"]["future"] == [1]


@pytest.mark.usefixtures("fresh_config")
class TestConfigWrite:
    def _manager(self, tmp_path, text):
        from h5forest.config import ConfigManager

        (tmp_path / ".h5forest").mkdir()
        path = tmp_path / ".h5forest" / "config.yaml"
        path.write_text(text)
        return ConfigManager, path

    def test_failed_write_leaves_the_file_whole(self, tmp_path):
        manager, path = self._manager(
            tmp_path,
            'version: "2.0.0"\nkeymaps:\n  plot_mode:\n    show_plot: o\n',
        )
        before = path.read_text()
        with (
            patch("h5forest.config.Path.home", return_value=tmp_path),
            patch("ruamel.yaml.YAML.dump", side_effect=OSError("full")),
            pytest.warns(UserWarning, match="Failed to write"),
        ):
            manager()
        assert path.read_text() == before
        assert os.listdir(path.parent) == ["config.yaml"]

    @pytest.mark.skipif(os.name == "nt", reason="POSIX permissions")
    def test_read_only_config_is_not_rewritten(self, tmp_path):
        manager, path = self._manager(tmp_path, 'version: "2.0.0"\n')
        path.chmod(0o444)
        before = path.read_text()
        with patch("h5forest.config.Path.home", return_value=tmp_path):
            manager()
        assert path.read_text() == before


def test_text_scale_is_capped():
    from h5forest.config import ConfigManager

    assert not ConfigManager._is_plotting_value_valid(
        "kitty", "text_scale", 1000
    )
    assert ConfigManager._is_plotting_value_valid("kitty", "text_scale", 2)


@pytest.mark.skipif(
    os.name == "nt" or getattr(os, "geteuid", lambda: 0)() == 0,
    reason="POSIX permissions",
)
def test_unsearchable_directory_says_permission_denied(tmp_path):
    from h5forest.h5_forest import file_problem

    locked = tmp_path / "locked"
    locked.mkdir()
    (locked / "f.h5").write_bytes(b"")
    locked.chmod(0)
    try:
        assert "permission denied" in file_problem(str(locked / "f.h5"))
    finally:
        locked.chmod(0o755)


def test_export_with_no_file_name_says_so(tmp_path):
    from tests.unit.test_export import _export, _message

    path = str(tmp_path / "d.h5")
    with h5py.File(path, "w") as hdf:
        hdf["d"] = np.arange(3.0)
    app, _ = _export(_child(_root(path), "d"), "", "  ")
    assert _message(app) == "Export cancelled: no file name given"


def test_vlen_types_are_found_inside_arrays_and_compounds():
    from h5forest.node import _holds_vlen

    def tid(dtype):
        return h5py.h5t.py_create(np.dtype(dtype), logical=True)

    assert _holds_vlen(tid([("v", h5py.vlen_dtype("i4"))]))
    assert _holds_vlen(tid([("a", h5py.string_dtype(), (2,))]))
    assert not _holds_vlen(tid([("a", "f4", (2,))]))


@pytest.mark.skipif(os.name == "nt", reason="POSIX paths and errors")
def test_symlink_loop_is_named(tmp_path):
    from h5forest.h5_forest import file_problem

    os.symlink(tmp_path / "b", tmp_path / "a")
    os.symlink(tmp_path / "a", tmp_path / "b")
    assert "symbolic links" in file_problem(str(tmp_path / "a"))


# --- Round 8 ---------------------------------------------------------------


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs FIFOs")
def test_links_reaching_a_fifo_another_way_are_not_opened(tmp_path):
    os.mkfifo(tmp_path / "fifo.h5")
    with h5py.File(tmp_path / "other.h5", "w") as hdf:
        hdf.create_group("g")
    path = str(tmp_path / "soft.h5")
    with h5py.File(path, "w") as hdf:
        hdf["ext"] = h5py.ExternalLink("fifo.h5", "/")
        hdf["soft_to_ext"] = h5py.SoftLink("/ext")
        group = hdf.create_group("g")
        group["e"] = h5py.ExternalLink("fifo.h5", "/")
        group["s"] = h5py.SoftLink("e")
        hdf["good"] = h5py.ExternalLink("other.h5", "/g")
        hdf["soft_good"] = h5py.SoftLink("/good")
        hdf.id.links.create_external(b"bad\xff", b"other.h5", b"/")
    chain = str(tmp_path / "chain.h5")
    with h5py.File(chain, "w") as hdf:
        hdf["c"] = h5py.ExternalLink(path, "/soft_to_ext")
        hdf["ok"] = h5py.ExternalLink(path, "/soft_good")
    root = _root(path)
    assert _child(root, "soft_to_ext").kind == "Broken link"
    assert _child(_child(root, "g"), "s").kind == "Broken link"
    assert _child(root, "soft_good").kind == "Group"
    # A valid external link with a non-UTF-8 name is not called broken
    assert _child(root, "bad�").kind == "Group"
    chained = _root(chain)
    assert _child(chained, "c").kind == "Broken link"
    assert _child(chained, "ok").kind == "Group"


def test_single_strings_and_fixed_width_fields_are_clipped():
    from h5forest.node import _clip_strings

    assert len(_clip_strings("c" * 5000)) == 1001
    assert _clip_strings(b"c" * 5000).endswith(b"...")
    rows = np.zeros(3, dtype=[("x", "f8"), ("s", "S5000"), ("v", "V5000")])
    assert len(str(_clip_strings(rows))) < 30000


class TestLargeUnchunkedWithAlwaysChunk:
    def test_plot_asks(self):
        from h5forest.dataset_prompts import prompt_for_chunking_preference
        from tests.unit.test_dataset_prompts import FakeApp, make_node

        app, cb = FakeApp(always_chunk=True), MagicMock()
        prompt_for_chunking_preference(app, [make_node(chunked=False)], cb)
        assert "Proceed with load?" in app.prompts[0][0]

    def test_statistics_ask(self):
        from h5forest.dataset_prompts import prompt_for_dataset_operation
        from tests.unit.test_dataset_prompts import FakeApp, make_node

        app, cb = FakeApp(always_chunk=True), MagicMock()
        prompt_for_dataset_operation(app, make_node(chunked=False), cb)
        assert "Proceed with load?" in app.prompts[0][0]

    def test_one_dataset_on_both_axes_counts_once(self):
        from h5forest.dataset_prompts import prompt_for_chunking_preference
        from tests.unit.test_dataset_prompts import FakeApp, make_node

        node = make_node(chunked=False, nbytes=6 * 10**8)
        app, cb = FakeApp(), MagicMock()
        prompt_for_chunking_preference(app, [node, node], cb)
        cb.assert_called_once_with(use_chunks=False)


@patch("h5forest.h5_forest.H5Forest")
def test_failed_range_read_is_tried_again(forest):
    from h5forest.plotting import HistogramPlotter

    node = Mock(ndim=1, shape=(5,), path="/n")
    node.get_min_max = Mock(side_effect=[OSError("locked"), (1.0, 2.0)])
    plotter = HistogramPlotter()
    plotter.set_data_key(node)
    with pytest.raises(OSError):
        plotter._join_thread("assign_data_thread")
    plotter._join_thread("assign_data_thread")
    assert (plotter.x_min, plotter.x_max) == (1.0, 2.0)


@patch("h5forest.h5_forest.H5Forest")
def test_stale_histogram_refusal_is_silent(forest):
    from h5forest.plotting import HistogramPlotter

    plotter = HistogramPlotter()
    plotter.hist = np.zeros(3)
    plotter.compute_hist_thread = Mock()

    def reselect(name):
        plotter.generation += 1

    plotter._join_thread = reselect
    text = "\n".join(["data: /d", "nbins: 5", "x-label: x", "x: linear"])
    assert plotter._prepare(text + "\ny-scale:    log", False) is None
    forest.return_value.print.assert_not_called()


@patch("h5forest.plotting.Path.cwd")
@patch("h5forest.h5_forest.H5Forest")
def test_scatter_save_finishing_in_histogram_mode_keeps_it(forest, cwd):
    from h5forest.plotting import ScatterPlotter

    cwd.return_value = "/tmp"
    app = forest.return_value
    app.configure_mock(
        user_input="/tmp/x.png",
        flag_help_visible=False,
        flag_plot_view_visible=False,
        _flag_plotting_mode=False,
        _flag_hist_mode=True,
    )
    plotter = ScatterPlotter()
    plotter.fig = Mock()
    plotter.save()
    app.input.call_args[0][1]()
    app.return_to_normal_mode.assert_not_called()


def test_workers_started_together_are_all_tracked():
    from h5forest import progress

    gate = threading.Event()
    starters = [
        threading.Thread(
            target=lambda: [
                progress.start_worker(gate.wait) for _ in range(50)
            ]
        )
        for _ in range(4)
    ]
    for t in starters:
        t.start()
    for t in starters:
        t.join()
    assert len([t for t in progress._workers if t.is_alive()]) == 200
    gate.set()
    progress.stop_workers()


def test_quitting_joins_workers_started_by_workers():
    from h5forest import progress

    done = []

    def inner():
        import time

        time.sleep(0.2)
        done.append(1)

    progress.start_worker(lambda: progress.start_worker(inner))
    progress.stop_workers()
    assert done == [1]


def test_search_ended_behind_a_prompt_leaves_its_focus():
    from h5forest.bindings.search_funcs import exit_search_mode

    with patch("h5forest.h5_forest.H5Forest") as forest:
        app = forest.return_value
        app.app.layout.has_focus.return_value = False
        exit_search_mode(MagicMock())
    app.shift_focus.assert_not_called()


def test_esc_on_a_prompt_does_not_bring_back_an_ended_search(temp_h5_file):
    seen = []

    def start(app):
        app._flag_normal_mode = False
        app._flag_search_mode = True
        app.input("Save to:", lambda: None)
        # The search is accepted behind the prompt
        app._flag_search_mode = False
        app._flag_normal_mode = True

        def check():
            seen.append(app._flag_search_mode)
            app.app.exit()

        _later(app, 0.6, check)

    _run(temp_h5_file, start, "\x1b")
    assert seen == [False]


@pytest.mark.usefixtures("fresh_config")
@pytest.mark.skipif(os.name == "nt", reason="POSIX permissions")
def test_writable_config_in_read_only_directory_is_updated(tmp_path):
    from h5forest.config import ConfigManager

    folder = tmp_path / ".h5forest"
    folder.mkdir()
    path = folder / "config.yaml"
    path.write_text('version: "2.0.0"\n')
    folder.chmod(0o555)
    try:
        with (
            patch("h5forest.config.Path.home", return_value=tmp_path),
            warnings.catch_warnings(),
        ):
            warnings.simplefilter("error")
            ConfigManager()
        assert 'version: "2.0.0"' not in path.read_text()
    finally:
        folder.chmod(0o755)


def test_bare_at_with_spaces_is_not_an_attribute_search(tmp_path):
    tree = _two_children(tmp_path)
    assert tree.search_ready("@  ")
    tree.filter_tree("@  ")
    assert not tree.attrs_ready


def test_hard_link_back_to_the_root_is_not_indexed(tmp_path):
    path = str(tmp_path / "h.h5")
    with h5py.File(path, "w") as hdf:
        hdf.create_group("links")["root"] = hdf["/"]
    tree = Tree(path)
    with h5py.File(path, "r") as hdf:
        assert [name for name, _ in tree._walk(hdf)] == ["links"]


def test_closed_stdin_gets_a_one_line_error(temp_h5_file):
    from h5forest.h5_forest import main

    with (
        patch("sys.argv", ["h5forest", temp_h5_file]),
        patch("sys.stdin", None),
        pytest.raises(SystemExit) as exit_info,
    ):
        main()
    assert exit_info.value.code == 1


@pytest.mark.skipif(os.name == "nt", reason="POSIX paths and errors")
def test_other_path_errors_are_named(tmp_path):
    from h5forest.h5_forest import file_problem

    (tmp_path / "f.h5").write_bytes(b"")
    assert "not a directory" in file_problem(str(tmp_path / "f.h5" / "x"))


@patch("h5forest.node.ProgressBar", MagicMock())
def test_chunked_mean_has_no_rounding_noise(tmp_path):
    path = str(tmp_path / "m.h5")
    with h5py.File(path, "w") as hdf:
        hdf.create_dataset("a", data=np.arange(20.0), chunks=(3,))
        hdf.create_dataset("b", data=np.arange(14) % 2 == 0, chunks=(7,))
    root = _root(path)
    assert _child(root, "a").get_summary(use_chunks=True)["mean"] == 9.5
    assert _child(root, "b").get_summary(use_chunks=True)["mean"] == 0.5


def test_unreadable_attribute_message_has_no_quotes():
    from h5forest.node import _error_text

    assert _error_text(KeyError("Conversion failed")) == "Conversion failed"
    assert _error_text(OSError("x")) == "x"


def test_crowded_short_terminal_still_fits(temp_h5_file):
    seen = []

    def start(app):
        app.flag_values_visible = True
        app.flag_expanded_attrs = True
        app.scatter_plotter.plot_params["x"] = 1
        app.histogram_plotter.plot_params["data"] = 1
        app.bottom_panel_height = 20
        app.print("\n".join(f"line {i}" for i in range(9)))

        def check():
            seen.append(app.layout.container.preferred_height(80, 24).min)
            app.app.exit()

        _later(app, 0.3, check)

    size = patch("h5forest.h5_forest.get_window_size", return_value=(24, 80))
    with size, patch("h5forest.utils.get_window_size", return_value=(24, 80)):
        _run(temp_h5_file, start)
    assert seen[0] <= 24


def test_quitting_ignores_a_failed_plot_worker():
    from h5forest import progress
    from h5forest.plotting import PlotThread

    gate = threading.Event()

    def fail():
        gate.wait(5)
        raise ValueError("bad")

    progress.start_worker(fail, PlotThread)
    gate.set()
    progress.stop_workers()
    assert progress._workers == []


# --- Round 9 ---------------------------------------------------------------

needs_fifo = pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="FIFOs")


class TestWhereHdf5LooksForLinkedFiles:
    @needs_fifo
    def test_absolute_link_falls_back_to_the_bare_name(self, tmp_path):
        os.mkfifo(tmp_path / "pipe.h5")
        path = str(tmp_path / "main.h5")
        with h5py.File(path, "w") as hdf:
            hdf["link"] = h5py.ExternalLink("/no/such/dir/pipe.h5", "/x")
        assert _child(_root(path), "link").kind == "Broken link"

    @needs_fifo
    def test_the_holding_file_directory_comes_first(
        self, tmp_path, monkeypatch
    ):
        (tmp_path / "sub").mkdir()
        os.mkfifo(tmp_path / "sub" / "x.h5")
        with h5py.File(tmp_path / "x.h5", "w") as hdf:
            hdf.create_group("x")
        path = str(tmp_path / "sub" / "main.h5")
        with h5py.File(path, "w") as hdf:
            hdf["rel"] = h5py.ExternalLink("x.h5", "/x")
        monkeypatch.chdir(tmp_path)
        assert _child(_root(path), "rel").kind == "Broken link"

    @needs_fifo
    def test_the_prefix_variable_is_searched(self, tmp_path, monkeypatch):
        (tmp_path / "pre").mkdir()
        os.mkfifo(tmp_path / "pre" / "y.h5")
        path = str(tmp_path / "main.h5")
        with h5py.File(path, "w") as hdf:
            hdf["p"] = h5py.ExternalLink("y.h5", "/x")
        monkeypatch.setenv("HDF5_EXT_PREFIX", str(tmp_path / "pre"))
        assert _child(_root(path), "p").kind == "Broken link"

    def test_an_unopenable_file_is_skipped_like_hdf5(self, tmp_path):
        from h5forest.node import _leads_to_special_file

        (tmp_path / "bad.h5").write_bytes(b"not hdf5")
        path = str(tmp_path / "main.h5")
        with h5py.File(path, "w") as hdf:
            hdf["b"] = h5py.ExternalLink("bad.h5", "/x")
        with h5py.File(path, "r") as hdf:
            assert not _leads_to_special_file(hdf, "b")


@needs_fifo
def test_data_stored_in_a_fifo_is_refused(tmp_path):
    from h5forest.bindings.utils import refuse_non_values

    os.mkfifo(tmp_path / "raw.bin")
    with h5py.File(tmp_path / "src.h5", "w") as hdf:
        hdf["d"] = np.arange(4.0)
    path = str(tmp_path / "f.h5")
    with h5py.File(path, "w") as hdf:
        hdf.create_dataset(
            "ext", (10,), "f8", external=[(str(tmp_path / "raw.bin"), 0, 80)]
        )
        layout = h5py.VirtualLayout(shape=(4,), dtype="f8")
        layout[:] = h5py.VirtualSource(str(tmp_path / "src.h5"), "d", (4,))
        hdf.create_virtual_dataset("vds", layout)
        hdf["ok"] = np.arange(3.0)
    os.remove(tmp_path / "src.h5")
    os.mkfifo(tmp_path / "src.h5")
    root = _root(path)
    app = MagicMock()
    for name in ("ext", "vds"):
        assert refuse_non_values(app, _child(root, name))
    assert "not a regular file" in app.print.call_args[0][0]
    assert not _child(root, "ok").in_special_file


def test_long_double_from_another_platform_is_unsupported(tmp_path):
    path = str(tmp_path / "ld.h5")
    tid = h5py.h5t.IEEE_F64LE.copy()
    tid.set_size(16)
    tid.set_precision(80)
    tid.set_fields(79, 64, 15, 0, 64)
    with h5py.File(path, "w") as hdf:
        h5py.h5d.create(hdf.id, b"ld", tid, h5py.h5s.create_simple((3,)))
    with patch("h5py.Dataset.dtype", property(lambda self: _raise())):
        node = _child(_root(path), "ld")
    assert node.kind == "Dataset"
    assert node.datatype == "unsupported HDF5 type"


def _raise():
    raise ValueError("Insufficient precision in available types")


@patch("h5forest.node.ProgressBar", MagicMock())
def test_summary_mean_is_exact_and_bounded(tmp_path):
    path = str(tmp_path / "m.h5")
    big = np.full(200, np.nan)
    big[0], big[100:] = -1.7e308, 1.7e308
    with h5py.File(path, "w") as hdf:
        hdf["m"] = [1.0, 26.0]
        hdf.create_dataset("big", data=big, chunks=(100,))
    root = _root(path)
    assert _child(root, "m").get_summary()["mean"] == 13.5
    mean = _child(root, "big").get_summary(use_chunks=True)["mean"]
    assert np.isfinite(mean) and mean > 1.6e308


def test_one_compound_row_is_clipped_not_crashed():
    from h5forest.node import _clip_strings

    rows = np.array(
        [(1, "hi")], dtype=[("a", "i4"), ("s", h5py.string_dtype())]
    )
    assert str(_clip_strings(rows[0])) == "(1, 'hi')"


def test_unchunked_data_is_confirmed_after_choosing_chunks():
    from h5forest.dataset_prompts import prompt_for_chunking_preference
    from tests.unit.test_dataset_prompts import FakeApp, make_node

    app, cb = FakeApp(), MagicMock()
    nodes = [make_node(chunked=True), make_node(chunked=False)]
    prompt_for_chunking_preference(app, nodes, cb)
    app.answer("y")
    assert "Proceed with load?" in app.prompts[0][0]
    cb.assert_not_called()
    app.answer("y")
    cb.assert_called_once_with(use_chunks=True)


def test_log_bin_edges_over_a_narrow_range_increase():
    from h5forest.plotting import _bin_edges

    data = 1.7e18 + np.arange(0, 10000, 100)
    edges = _bin_edges(data.min(), data.max(), 50, "log")
    assert np.all(np.diff(edges) >= 0)
    np.histogram(data, edges)


def test_bins_need_ascii_digits():
    from h5forest.plotting import _parse_bins

    with pytest.raises(ValueError):
        _parse_bins("١٢", 100, "nbins")


@pytest.mark.usefixtures("fresh_config")
def test_yaml_11_directive_does_not_break_the_defaults(tmp_path):
    from h5forest.config import ConfigManager

    (tmp_path / ".h5forest").mkdir()
    path = tmp_path / ".h5forest" / "config.yaml"
    path.write_text("%YAML 1.1\n---\nconfiguration:\n  vim_mode: false\n")
    with patch("h5forest.config.Path.home", return_value=tmp_path):
        config = ConfigManager()
    assert config.get("keymaps.normal_mode.next_match") == "n"
    assert config.get("keymaps.plot_mode.select_y") == "y"
    assert "%YAML" not in path.read_text()


@pytest.mark.usefixtures("fresh_config")
def test_missing_home_is_not_created(tmp_path):
    from h5forest.config import ConfigManager

    home = tmp_path / "nohome"
    with (
        patch("h5forest.config.Path.home", return_value=home),
        warnings.catch_warnings(),
    ):
        warnings.simplefilter("ignore")
        ConfigManager()
    assert not home.exists()


def test_attribute_index_has_its_own_indicator():
    from h5forest.bindings.search_funcs import watch_attr_index

    gate = threading.Event()
    thread = threading.Thread(target=gate.wait)
    thread.start()
    app = MagicMock(_attr_index_watched=None)
    app.tree.attr_thread = thread
    with patch("h5forest.bindings.search_funcs.WaitIndicator") as indicator:
        watch_attr_index(app)
        watch_attr_index(app)
        gate.set()
        thread.join()
    assert indicator.call_count == 1


def test_failed_index_is_named_when_a_search_finds_nothing():
    from h5forest.bindings.search_funcs import accept_search_results

    with (
        patch("h5forest.h5_forest.H5Forest") as forest,
        patch("h5forest.bindings.search_funcs.exit_search_mode"),
    ):
        app = forest.return_value
        app.search_timer = None
        app.tree.search_ready.return_value = True
        app.tree.nodes_by_row = []
        app.tree.index_error = "cannot open the file: locked"
        accept_search_results(MagicMock())
    assert "locked" in app.print.call_args[0][0]


def test_slash_before_at_waits_for_the_attribute_index(tmp_path):
    tree = _two_children(tmp_path)
    assert not tree.search_ready("/@redshift")


def test_cannot_open_error_is_cleared_on_any_retry(tmp_path):
    tree = _two_children(tmp_path)
    tree.index_error = "cannot open the file: locked"
    tree.get_all_paths()
    assert tree.index_error is None


def test_a_squeezed_out_pane_is_not_focused():
    from h5forest.bindings import window_funcs

    with patch("h5forest.h5_forest.H5Forest") as forest:
        app = forest.return_value
        app.flag_values_visible = True
        app.values_frame.filter.return_value = True
        app.app.layout.visible_windows = [app.tree_content.window]
        window_funcs.focus_pane(2)
    app.shift_focus.assert_not_called()
    assert "too small" in app.print.call_args[0][0]


def test_file_path_is_made_absolute_at_start(temp_h5_file, monkeypatch):
    from h5forest.h5_forest import main

    monkeypatch.chdir(os.path.dirname(temp_h5_file))
    with (
        patch("sys.argv", ["h5forest", os.path.basename(temp_h5_file)]),
        patch("sys.stdin.isatty", return_value=True),
        patch("sys.stdout.isatty", return_value=True),
        patch("h5forest.h5_forest.H5Forest") as forest,
    ):
        main()
    assert os.path.isabs(forest.call_args[0][0])


def test_exact_field_name_wins():
    from h5forest.bindings.utils import prompt_select

    node = MagicMock(path="/c", dtype=np.dtype([("a", "f8"), (" a", "f8")]))
    app, done = MagicMock(user_input=" a"), MagicMock()
    prompt_select(app, node, done)
    app.input.call_args[0][1]()
    done.assert_called_once_with(" a")


def test_histogram_weights_count_towards_the_large_read_size():
    from h5forest.bindings import hist_funcs

    app = MagicMock()
    plotter = app.histogram_plotter
    plotter.busy = False
    data, weights = MagicMock(), MagicMock()
    plotter.plot_params = {"data": (data, None), "weights": (weights, None)}
    with (
        patch.object(hist_funcs, "_app", return_value=app),
        patch.object(hist_funcs, "prompt_for_chunking_preference") as ask,
    ):
        hist_funcs._plot_hist(save=False)
    assert ask.call_args[0][1] == [data, weights]


def test_unreadable_storage_layout_is_not_a_special_file():
    from h5forest.node import _storage_in_special_file

    dataset = MagicMock()
    dataset.id.get_create_plist.side_effect = RuntimeError("damaged")
    assert _storage_in_special_file(dataset) is False


def test_release_numbers_ignore_dev_and_local_parts():
    from h5forest.config import _release

    assert _release("0.1.dev1+gc56346d4c") == (0, 1)
    assert _release("2.1.1.dev3+g123") == (2, 1, 1)
    assert _release("v2.0.0") == (2, 0, 0)
    assert _release(None) == ()


def test_a_build_without_tags_still_updates_old_configs():
    from h5forest.config import _is_newer_config

    with patch("h5forest.config.__version__", "0.1.dev1+gc56346d4c"):
        assert not _is_newer_config("2.0.0")
    with patch("h5forest.config.__version__", "2.1.1"):
        assert _is_newer_config("9.0.0") and not _is_newer_config("2.0.0")
