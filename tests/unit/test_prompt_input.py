"""End-to-end tests for typing into prompts via real key presses."""

from unittest.mock import patch

import pytest
from prompt_toolkit.application import create_app_session
from prompt_toolkit.formatted_text import to_plain_text
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.layout import walk
from prompt_toolkit.output import DummyOutput

from h5forest.config import ConfigManager


def _run(temp_h5_file, start, keys, vim_mode=False):
    """Run the app headless, call start(app) then feed keys."""
    from h5forest.h5_forest import H5Forest

    with (
        create_pipe_input() as inp,
        create_app_session(input=inp, output=DummyOutput()),
    ):
        with (
            patch.object(
                ConfigManager, "is_vim_mode_enabled", return_value=vim_mode
            ),
            patch(
                "h5forest.h5_forest.get_window_size", return_value=(40, 120)
            ),
        ):
            app = H5Forest(temp_h5_file)

        def begin():
            # Safety net so a regression fails the test instead of hanging
            app.app.loop.call_later(
                2, lambda: app.app.future.done() or app.app.exit()
            )
            start(app)
            inp.send_text(keys)

        app.app.pre_run_callables.append(begin)
        app.app.run()
        return app


def test_vim_keys_can_be_typed_into_prompt(temp_h5_file):
    """With vim mode on, h/j/k/l are text inside a prompt, not motions."""
    got = []

    def start(app):
        app.input(
            "Name:", lambda: (got.append(app.user_input), app.app.exit())
        )

    _run(temp_h5_file, start, "jkhl\r", vim_mode=True)
    assert got == ["jkhl"]


def test_failing_callback_restores_focus_and_bindings(temp_h5_file):
    """A raising callback is reported, focus returns, bindings are removed."""

    def boom():
        raise IndexError("bad input")

    def start(app):
        app._bindings_before = len(app.kb.bindings)
        app.input("Range:", boom)
        app.app.loop.call_later(
            0.2, lambda: app.app.future.done() or app.app.exit()
        )

    app = _run(temp_h5_file, start, "10\r")
    assert "bad input" in app.mini_buffer_content.text
    assert app.tree_has_focus
    assert len(app.kb.bindings) == app._bindings_before


def test_prompt_yn_removes_its_bindings(temp_h5_file):
    """Answering a y/n prompt leaves no temporary bindings behind."""
    answers = []

    def start(app):
        app._bindings_before = len(app.kb.bindings)
        app.prompt_yn(
            "Continue?",
            lambda: (answers.append("y"), app.app.exit()),
            lambda: answers.append("n"),
        )

    app = _run(temp_h5_file, start, "y")
    assert answers == ["y"]
    assert len(app.kb.bindings) == app._bindings_before


def test_print_from_worker_runs_on_ui_thread(temp_h5_file):
    """Messages printed by worker threads are applied on the UI thread."""
    import threading

    seen = []

    def start(app):
        original = app._show_message

        def record(text):
            seen.append(threading.current_thread() is threading.main_thread())
            original(text)
            app.app.exit()

        app._show_message = record
        threading.Thread(target=app.print, args=("from worker",)).start()

    app = _run(temp_h5_file, start, "")
    assert seen == [True]
    assert app.mini_buffer_content.text == "from worker"


def test_prompt_yn_escape_uses_on_cancel(temp_h5_file):
    """Escape calls on_cancel when given, instead of on_no."""
    answers = []

    def start(app):
        app.prompt_yn(
            "Continue?",
            lambda: answers.append("y"),
            lambda: answers.append("n"),
            on_cancel=lambda: (answers.append("cancel"), app.app.exit()),
        )

    _run(temp_h5_file, start, "\x1b")
    assert answers == ["cancel"]


def test_scatter_reads_off_ui_thread_and_draws_on_it(tmp_path):
    """Chunked scatter data is read in a worker, drawn and shown on the UI."""
    import threading

    import h5py
    import numpy as np

    path = tmp_path / "scatter.h5"
    with h5py.File(path, "w") as hdf:
        hdf.create_dataset("x", data=np.arange(1.0, 101.0), chunks=(10,))
        hdf.create_dataset("y", data=np.arange(1.0, 101.0), chunks=(10,))

    events = []

    def start(app):
        plotter = app.scatter_plotter
        nodes = {n.name: n for n in app.tree.root.children}
        plotter.set_x_key(nodes["x"])
        plotter.set_y_key(nodes["y"])

        original_prepare = plotter._prepare

        def prepare(*args):
            events.append(("read", threading.current_thread().name))
            return original_prepare(*args)

        def show():
            events.append(("show", threading.current_thread().name))
            app.app.exit()

        plotter._prepare = prepare
        plotter.show = show
        plotter.plot_and_show(plotter.plot_text, use_chunks=True)

    app = _run(str(path), start, "")
    assert events[0][0] == "read" and events[0][1] != "MainThread"
    assert events[1] == ("show", "MainThread")
    # Every point made it onto the figure, across all ten chunks
    offsets = [c.get_offsets() for c in app.scatter_plotter.ax.collections]
    assert len(offsets) == 10
    assert sum(len(o) for o in offsets) == 100


def test_message_while_typing_waits_until_input_done(temp_h5_file):
    """A message arriving mid-prompt neither clobbers the input nor is lost."""
    got = []

    def start(app):
        def done():
            got.append(app.user_input)
            app.app.loop.call_soon(app.app.exit)

        app.input("Name:", done)
        app.print("background result")

    app = _run(temp_h5_file, start, "abc\r")
    assert got == ["abc"]
    assert app.mini_buffer_content.text == "background result"


def test_large_root_loads_in_background(tmp_path):
    """Only the first root groups load up front; the rest stream in."""
    import h5py

    path = tmp_path / "many.h5"
    with h5py.File(path, "w") as hdf:
        for i in range(50):
            hdf.create_group(f"g{i:02d}")

    state = {}

    def start(app):
        state["initial"] = len(app.tree.nodes_by_row)
        app.set_cursor_position(app.tree.tree_text, 3 * 5)  # row 3
        state["row"] = app.current_row
        app.load_children_in_background(app.tree.root)

        def wait():
            if len(app.tree.nodes_by_row) == 51:
                app.app.exit()
            else:
                app.app.loop.call_later(0.01, wait)

        wait()

    with (
        patch("h5forest.node.CHILD_PRELOAD", 10),
        patch("h5forest.h5_forest.CHILD_LOAD_BATCH", 7),
    ):
        app = _run(str(path), start, "")

    assert state["initial"] == 11  # root + first 10 groups
    names = [n.name for n in app.tree.nodes_by_row[1:]]
    assert names == [f"g{i:02d}" for i in range(50)]
    assert app.tree_buffer.text == app.tree.tree_text
    assert app.current_row == state["row"]  # cursor did not jump


def test_quitting_mid_load_stops_the_loader(tmp_path):
    """run() joins the background root loader so exit cannot deadlock."""
    import h5py

    from h5forest.h5_forest import H5Forest

    path = tmp_path / "many.h5"
    with h5py.File(path, "w") as hdf:
        for i in range(200):
            hdf.create_group(f"g{i:03d}")

    seen = {}
    with (
        create_pipe_input() as inp,
        create_app_session(input=inp, output=DummyOutput()),
        patch("h5forest.node.CHILD_PRELOAD", 10),
        patch("h5forest.h5_forest.CHILD_LOAD_BATCH", 1),
        patch("h5forest.h5_forest.get_window_size", return_value=(40, 120)),
    ):
        app = H5Forest(str(path))

        def quit_now():
            seen["loader"] = app._loaders[0]
            app.app.exit()

        app.app.pre_run_callables.append(quit_now)
        app.run()

    assert seen["loader"] is not None
    assert not seen["loader"].is_alive()
    assert app._loaders == []


def test_prompt_opened_during_another_waits_its_turn(temp_h5_file):
    """A second input() (e.g. a background save) queues behind the first."""
    got = []

    def start(app):
        app._bindings_before = len(app.kb.bindings)
        app.input("First:", lambda: got.append(("first", app.user_input)))
        app.input(
            "Second:",
            lambda: (
                got.append(("second", app.user_input)),
                app.app.loop.call_soon(app.app.exit),
            ),
        )

    app = _run(temp_h5_file, start, "a\rb\r")
    assert got == [("first", "a"), ("second", "b")]
    assert app.tree_has_focus
    assert len(app.kb.bindings) == app._bindings_before


def test_mode_keys_ignored_while_yes_no_prompt_open(temp_h5_file):
    """'q' must not quit (or leave a mode) mid-question."""
    answers = []

    def start(app):
        app.prompt_yn(
            "Continue?",
            lambda: (answers.append("y"), app.app.exit()),
            lambda: answers.append("n"),
        )

    app = _run(temp_h5_file, start, "qy")
    assert answers == ["y"]
    assert not app.flag_in_prompt


def _big_group_file(tmp_path, n):
    import h5py

    path = tmp_path / "biggroup.h5"
    with h5py.File(path, "w") as hdf:
        for i in range(n):
            hdf.create_group(f"A/a{i:03d}")
        hdf.create_group("Z")
    return str(path)


def test_expanded_group_loads_in_background_keeping_cursor(tmp_path):
    """Expanding a huge group shows its first children, streams the rest
    in after them, and keeps the cursor on the same node below."""
    state = {}

    def start(app):
        names = [n.name for n in app.tree.nodes_by_row]
        a_row = names.index("A")
        a = app.tree.nodes_by_row[a_row]
        app.set_cursor_position(app.tree.update_tree_text(a, a_row), 0)
        state["shown"] = len(a.children)

        # Put the cursor on Z, below the rows that are about to arrive
        z_row = [n.name for n in app.tree.nodes_by_row].index("Z")
        app.set_cursor_position(
            app.tree.tree_text,
            sum(len(t) + 1 for t in app.tree.tree_text_split[:z_row]),
        )
        app.load_children_in_background(a)

        def wait():
            if len(a.children) == 50 and not app._loaders[0].is_alive():
                app.app.exit()
            else:
                app.app.loop.call_later(0.01, wait)

        wait()

    with (
        patch("h5forest.node.CHILD_PRELOAD", 10),
        patch("h5forest.h5_forest.CHILD_LOAD_BATCH", 7),
    ):
        app = _run(_big_group_file(tmp_path, 50), start, "")

    assert state["shown"] == 10
    names = [n.name for n in app.tree.nodes_by_row[1:]]
    assert names == ["A"] + [f"a{i:03d}" for i in range(50)] + ["Z"]
    assert app.tree_buffer.text == app.tree.tree_text
    assert app.tree.get_current_node(app.current_row).name == "Z"


def test_collapsing_mid_load_discards_late_batches(tmp_path):
    """Rows for a group collapsed while loading never reappear."""

    def start(app):
        names = [n.name for n in app.tree.nodes_by_row]
        a_row = names.index("A")
        a = app.tree.nodes_by_row[a_row]
        app.set_cursor_position(app.tree.update_tree_text(a, a_row), 0)
        app.load_children_in_background(a)
        app.tree.close_node(a, a_row)  # user collapses straight away
        app.set_cursor_position(app.tree.tree_text, 0)
        app.app.loop.call_later(0.3, app.app.exit)

    with (
        patch("h5forest.node.CHILD_PRELOAD", 10),
        patch("h5forest.h5_forest.CHILD_LOAD_BATCH", 1),
    ):
        app = _run(_big_group_file(tmp_path, 200), start, "")

    names = [n.name for n in app.tree.nodes_by_row[1:]]
    assert names == ["A", "Z"]
    a = app.tree.nodes_by_row[1]
    assert a.children == [] and not a.is_expanded


def test_scale_toggle_waits_for_range_without_blocking_ui(temp_h5_file):
    """Toggling a scale while the range is computed does not freeze the UI;
    the toggle is applied once the range arrives."""
    import threading

    from h5forest.bindings.plot_funcs import plot_toggle_x_scale
    from h5forest.plotting import PlotThread

    release = threading.Event()
    state = {}

    def start(app):
        plotter = app.scatter_plotter
        app.plot_content.text = plotter.plot_text

        def compute():
            release.wait(5)
            plotter.x_min, plotter.x_max = 1.0, 10.0

        plotter.assignx_thread = PlotThread(target=compute)
        plotter.assignx_thread.start()

        plot_toggle_x_scale(None)
        # The handler returned straight away: the UI loop is still free
        state["returned"] = "linear" in app.plot_content.text.split("\n")[4]
        release.set()

        def wait():
            if "log" in app.plot_content.text.split("\n")[4]:
                app.app.exit()
            else:
                app.app.loop.call_later(0.01, wait)

        wait()

    app = _run(temp_h5_file, start, "")
    assert state["returned"] is True
    assert app.plot_content.text.split("\n")[4] == "x-scale:     log"
    assert app.scatter_plotter.assignx_thread is None


def _press(temp_h5_file, keys, setup=lambda app: None):
    """Run a fresh app, apply setup, press keys, then exit shortly after."""
    from h5forest.h5_forest import H5Forest

    H5Forest._instance = None

    def start(app):
        setup(app)
        app.app.loop.call_later(
            0.2, lambda: app.app.future.done() or app.app.exit()
        )

    return _run(temp_h5_file, start, keys)


def _show_values(app):
    app.flag_values_visible = True


def test_number_keys_focus_panes(temp_h5_file):
    """1-5 focus their pane; plot/histogram enter their mode."""
    app = _press(temp_h5_file, "2")
    assert app.app.layout.has_focus(app.attributes_content)
    assert app.flag_normal_mode

    app = _press(temp_h5_file, "3", _show_values)
    assert app.app.layout.has_focus(app.values_content)

    # 4 enters plotting mode in the plot pane, 1 goes back to the tree
    app = _press(temp_h5_file, "41")
    assert app.tree_has_focus
    assert app.flag_normal_mode


def test_number_key_refuses_hidden_pane(temp_h5_file):
    """A hidden pane is not focused; the user is told why."""
    app = _press(temp_h5_file, "3")
    assert app.tree_has_focus
    assert "No values are shown" in app.mini_buffer_content.text

    # Refused from window mode too, which then ends
    app = _press(temp_h5_file, "w3")
    assert app.tree_has_focus
    assert "No values are shown" in app.mini_buffer_content.text
    assert app.flag_normal_mode


def test_plot_and_hist_keys_open_their_pane(temp_h5_file):
    """4/5 open a hidden plot/histogram pane, like window mode p/h."""
    app = _press(temp_h5_file, "4")
    assert app.plot_config_has_focus
    assert app.flag_plotting_mode

    app = _press(temp_h5_file, "5")
    assert app.histogram_config_has_focus
    assert app.flag_hist_mode


def test_tab_cycles_visible_panes(temp_h5_file):
    """Tab/Shift-Tab cycle visible panes in order, wrapping."""
    app = _press(temp_h5_file, "\t\t", _show_values)
    assert app.app.layout.has_focus(app.values_content)

    # Plot and histogram are hidden, so the next pane wraps to the tree
    app = _press(temp_h5_file, "\t\t\t", _show_values)
    assert app.tree_has_focus

    # Backwards from the tree wraps past the hidden panes to values
    app = _press(temp_h5_file, "\x1b[Z", _show_values)
    assert app.app.layout.has_focus(app.values_content)
    app = _press(temp_h5_file, "\x1b[Z\x1b[Z")
    assert app.tree_has_focus


def test_digits_type_into_prompt(temp_h5_file):
    """Pane keys are plain text while typing into a prompt."""
    got = []

    def start(app):
        app.input(
            "Range:", lambda: (got.append(app.user_input), app.app.exit())
        )

    _run(temp_h5_file, start, "1 5\r")
    assert got == ["1 5"]


def test_pane_titles_and_hotkey(temp_h5_file):
    """Panes are numbered and normal mode advertises the pane keys."""
    app = _press(temp_h5_file, "")
    assert app.tree_frame.title == "[1] HDF5 File Tree"
    app.value_title.update_title("Values: /data")
    titles = [
        to_plain_text(c.content.text())
        for c in walk(app.values_frame)
        if callable(getattr(getattr(c, "content", None), "text", None))
    ]
    assert " [3] Values: /data " in titles
    labels = app.bindings.get_current_hotkeys().labels
    assert app.bindings.panes_label in labels
    assert "1-5/Tab → Panes" in app.bindings.panes_label.text


def _match_file(tmp_path):
    """Objects with a "hit" attribute: g1/m1, g2/m2 and m3."""
    import h5py

    path = tmp_path / "matches.h5"
    with h5py.File(path, "w") as hdf:
        hdf.create_dataset("g1/aaa", data=[1])
        for name in ("g1/m1", "g2/m2", "m3"):
            hdf.create_dataset(name, data=[1]).attrs["hit"] = 1
    return str(path)


def _step_through(tmp_path, stages):
    """Feed each stage's keys once the previous stage's condition holds,
    recording the cursor node and message after each stage."""
    seen = []

    def start(app):
        def step(i, before):
            # Poll rather than sleep: searching is debounced and indexed in
            # the background, so slow machines need longer
            if i and not stages[i - 1][1](app, before):
                app.app.loop.call_later(0.01, step, i, before)
                return
            if i:
                row = app.current_row
                seen.append(
                    (
                        app.tree.nodes_by_row[row].name,
                        app.mini_buffer_content.text,
                    )
                )
            if i == len(stages):
                app.app.exit()
                return
            before = app.mini_buffer_content.text
            app.app.input.send_text(stages[i][0])
            step(i + 1, before)

        step(0, None)

    _run(_match_file(tmp_path), start, "")
    return seen


def test_n_and_N_step_between_accepted_matches(tmp_path):
    """n/N cycle through the matches with wrap, also after a group in the
    filtered view is collapsed and re-expanded (shifting rows)."""

    def g1(app):
        return next(n for n in app.tree.nodes_by_row if n.name == "g1")

    def stepped(app, before):
        # Each step's message differs from the one before it
        msg = app.mini_buffer_content.text
        return msg.startswith("Match") and msg != before

    seen = _step_through(
        tmp_path,
        [
            (
                "s@hit",
                lambda app, _: (
                    app.flag_search_mode
                    and len(app.tree.matched_paths) == 3
                    and app.tree_buffer.text == app.tree.tree_text
                ),
            ),
            ("\r", lambda app, _: app.flag_normal_mode),
        ]
        + [(key, stepped) for key in "nnnnNN"]
        + [
            ("\x1b[A" * 3, lambda app, _: app.current_row == 1),
            ("\r", lambda app, _: not g1(app).is_expanded),
            ("\r", lambda app, _: g1(app).is_expanded),
            ("n", stepped),
            ("n", stepped),
        ],
    )
    assert [s[1] for s in seen[2:8]] == [
        "Match 1/3",
        "Match 2/3",
        "Match 3/3",
        "Match 1/3",
        "Match 3/3",
        "Match 2/3",
    ]
    assert [s[0] for s in seen[2:8]] == ["m1", "m2", "m3", "m1", "m3", "m2"]
    # Re-opening g1 shows its non-matching child aaa above m1
    assert seen[8][0] == "g1"
    assert seen[11:] == [("m1", "Match 1/3"), ("m2", "Match 2/3")]


def test_n_does_nothing_without_a_search_filter(tmp_path):
    """Outside a filtered view n is unbound: cursor and message unchanged."""

    def start(app):
        app.welcome = app.mini_buffer_content.text
        app.app.loop.call_later(0.2, app.app.exit)

    app = _run(_match_file(tmp_path), start, "nN")
    assert app.current_row == 0
    assert app.mini_buffer_content.text == app.welcome


def _check_after(app, delay, check):
    """Run check(app) after delay seconds, then exit the app."""
    app.app.loop.call_later(delay, lambda: (check(app), app.app.exit()))


def test_help_page_shows_live_keys_and_blocks_mode_keys(temp_h5_file):
    """'?' opens the help page; remapped keys show and mode keys are dead."""
    seen = []
    original = ConfigManager.get_keymap

    def remapped(self, mode, action):
        if (mode, action) == ("dataset_mode", "view_values"):
            return "z"
        return original(self, mode, action)

    def check(app):
        seen.append(
            (
                app.flag_help_visible,
                app.app.layout.has_focus(app.help_content),
                app._flag_dataset_mode,
                [x.text for x in app.bindings.get_current_hotkeys().labels],
            )
        )

    with patch.object(ConfigManager, "get_keymap", remapped):
        app = _run(
            temp_h5_file, lambda app: _check_after(app, 0.5, check), "?d"
        )
    assert seen == [(True, True, False, ["?/q/ESC → Close Help"])]
    text = app.help_content.text
    for mode in ("Normal", "Tree navigation", "Goto", "Dataset", "Window"):
        assert f"\n{mode}\n" in f"\n{text}\n"
    for mode in ("Plot", "Histogram", "Search"):
        assert f"\n{mode}\n" in text
    assert "z → Show Values" in text
    assert "ESC/Ctrl+C → Cancel" in text


# A lone Esc is only acted on once prompt_toolkit's key timeout (1s) passes
@pytest.mark.parametrize(
    "close_key, delay", [("?", 0.5), ("q", 0.5), ("\x1b", 1.8)]
)
def test_help_page_closes_back_to_tree(temp_h5_file, close_key, delay):
    """?, q and Esc close help (q does not quit) and refocus the tree."""
    seen = []

    def check(app):
        seen.append((app.flag_help_visible, app.tree_has_focus))

    _run(
        temp_h5_file,
        lambda app: _check_after(app, delay, check),
        "?" + close_key,
    )
    assert seen == [(False, True)]


def test_help_key_shown_in_normal_mode_hotkeys(temp_h5_file):
    """The normal mode hotkeys advertise the help key."""
    app = _run(temp_h5_file, lambda app: app.app.exit(), "")
    labels = [x.text for x in app.bindings.get_current_hotkeys().labels]
    assert "? → Help" in labels


def test_help_page_mentions_vim_motions(temp_h5_file):
    """With vim mode on, the help page lists the h/j/k/l motions too."""
    app = _run(temp_h5_file, lambda app: app.app.exit(), "", vim_mode=True)
    assert "↑/↓/←/→ → Move (or k/j/h/l)" in app.bindings.get_help_text()
