"""End-to-end tests for typing into prompts via real key presses."""

import re
from unittest.mock import Mock, PropertyMock, patch

import pytest
from prompt_toolkit.application import create_app_session
from prompt_toolkit.formatted_text import to_plain_text
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.layout import walk
from prompt_toolkit.output import DummyOutput

from h5forest.config import ConfigManager


def _run(temp_h5_file, start, keys, vim_mode=False, timeout=2):
    """Run the app headless, call start(app) then feed keys.

    The app is stopped after ``timeout`` seconds if it has not exited.
    """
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
                timeout, lambda: app.app.future.done() or app.app.exit()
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
        plotter.backend = "matplotlib"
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
    # Every point of all ten chunks made it onto the figure, in one call
    offsets = [c.get_offsets() for c in app.scatter_plotter.ax.collections]
    assert len(offsets) == 1
    assert len(offsets[0]) == 100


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


@pytest.mark.parametrize("end", ["\r", "\x1b"])
def test_typed_text_does_not_linger_after_a_prompt(temp_h5_file, end):
    """Enter or Esc clears what was typed from the message box."""

    def start(app):
        app.input("Name:", lambda: None)

        # A lone Esc is only handled after prompt_toolkit's escape timeout,
        # so wait for the prompt to end rather than a fixed delay
        def exit_when_done():
            if app.app.layout.has_focus(app.mini_buffer_content):
                app.app.loop.call_later(0.02, exit_when_done)
            else:
                app.app.exit()

        app.app.loop.call_later(0.02, exit_when_done)

    app = _run(temp_h5_file, start, "Group2" + end, timeout=5)
    assert not app.app.layout.has_focus(app.mini_buffer_content)
    assert app.mini_buffer_content.text == ""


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


def test_pane_titles(temp_h5_file):
    """Panes are numbered in their titles (the keys are on the help page,
    not in the hotkeys panel)."""
    app = _press(temp_h5_file, "")
    assert app.tree_frame.title == "[1] HDF5 File Tree"
    app.value_title.update_title("Values: /data")
    titles = [
        to_plain_text(c.content.text())
        for c in walk(app.values_frame)
        if callable(getattr(getattr(c, "content", None), "text", None))
    ]
    assert " [3] Values: /data " in titles
    labels = [x.text for x in app.bindings.get_current_hotkeys().labels]
    assert not any("Pane" in text for text in labels)
    assert "1 → Tree" in app.bindings.get_help_text()


def _names(app):
    """Return the displayed node names, for readable assertions."""
    return [n.name for n in app.tree.nodes_by_row]


def test_goto_back_and_forward_keys(temp_h5_file):
    """[ returns to where a goto jump came from and ] redoes it, all in
    one visit to goto mode (it stays open until q)."""
    app = _run(temp_h5_file, lambda app: None, "gG[][q")

    assert app.current_row == 0  # back at the top after the last g[
    assert app.jump_forward == [app.tree.nodes_by_row[-1]]
    assert app.jump_back == []


def test_new_jump_after_back_truncates_forward(temp_h5_file):
    """A fresh jump after going back clears the forward history."""
    app = _run(temp_h5_file, lambda app: None, "gG[Gq")
    assert app.jump_forward == []
    assert app.jump_back == [app.tree.nodes_by_row[0]]


def test_goto_mode_stays_open_until_q(temp_h5_file):
    """Several jumps can be made without pressing g again."""
    seen = []

    def check(app):
        seen.append((app.flag_jump_mode, app.current_row))

    _run(
        temp_h5_file,
        lambda app: _check_after(app, 0.5, check),
        "gGg",
    )
    assert seen == [(True, 0)]


def test_goto_back_with_no_history_reports(temp_h5_file):
    """Going back with nothing recorded says so and does not move."""
    app = _run(temp_h5_file, lambda app: None, "g[q")
    assert "No back history" in app.mini_buffer_content.text
    assert app.current_row == 0


def test_goto_back_skips_nodes_no_longer_displayed(temp_h5_file):
    """History entries hidden by a collapsed parent are dropped."""

    def start(app):
        tree = app.tree
        row = _names(app).index("test_group")
        group = tree.nodes_by_row[row]
        tree.update_tree_text(group, row)  # expand test_group
        nested = group.children[0]
        # Pretend we jumped from the nested dataset, then the root
        app.jump_back[:] = [nested, tree.root]
        tree.close_node(group, row)  # collapse it again
        app.set_cursor_position(tree.tree_text, len(tree.tree_text))

    app = _run(temp_h5_file, start, "g[g[q")

    assert app.current_row == 0  # landed on the root, nested was skipped
    assert app.jump_back == []
    assert "No back history" in app.mini_buffer_content.text


def test_jump_history_is_capped(temp_h5_file):
    """Only the most recent HISTORY_LIMIT locations are kept."""
    from h5forest.bindings import jump_funcs

    with patch.object(jump_funcs, "HISTORY_LIMIT", 2):
        app = _run(temp_h5_file, lambda app: None, "gGgggGggq")

    assert len(app.jump_back) == 2


def test_parent_next_and_key_jumps_are_recorded(temp_h5_file):
    """Every goto jump records the node it left, in order."""

    def start(app):
        row = _names(app).index("test_data")
        pos = sum(len(t) + 1 for t in app.tree.tree_text_split[:row])
        app.set_cursor_position(app.tree.tree_text, pos)

    app = _run(temp_h5_file, start, "gngpgKtest_d\rq")

    root = app.tree.root.name
    assert [n.name for n in app.jump_back] == ["test_data", "test_group", root]
    assert app.tree.nodes_by_row[app.current_row].name == "test_data"


def _cursor_to(app, name):
    """Put the cursor on the displayed node called name."""
    row = _names(app).index(name)
    pos = sum(len(t) + 1 for t in app.tree.tree_text_split[:row])
    app.set_cursor_position(app.tree.tree_text, pos)


def _at_cursor(app):
    return app.tree.nodes_by_row[app.current_row].name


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


def _steps(app, steps):
    """Run (ready, action) pairs in order, each once ready() holds.

    Keys sent from actions are handled before the next step starts, so slow
    CI runners can't race the checks. The app exits after the last step (or
    via _run's safety net if a step never becomes ready).
    """
    if not steps:
        app.app.exit()
        return
    ready, action = steps[0]
    if ready():
        action()
        steps = steps[1:]
    app.app.loop.call_later(0.02, lambda: _steps(app, steps))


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
        # Every page's keys are in the plain text version
        text = app.bindings.get_help_text()
    assert seen == [
        (
            True,
            True,
            False,
            ["Tab/Shift+Tab → Next/Previous Page", "?/q/ESC → Close Help"],
        )
    ]
    # The overlay shows the first page, in styled columns
    fragments = sum(app.help_lexer.lines, [])
    headings = {t for style, t in fragments if style == "class:help.heading"}
    assert headings == {"Normal", "Tree navigation", "Panes", "Search"}
    assert app.help_content.text.startswith("Normal")
    assert ("class:help.key", " ? ") in fragments
    for mode in ("Normal", "Tree navigation", "Goto", "Dataset", "Window"):
        assert f"\n{mode}\n" in f"\n{text}\n"
    for mode in ("Plot", "Histogram", "Search"):
        assert f"\n{mode}\n" in text
    assert "z → Show Values" in text
    assert "ESC/Ctrl+C → Cancel" in text
    # The remap is listed against its default, and the setup is reported
    assert (
        "\nYour key changes\n  z → dataset_mode.view_values (default v)\n"
        in text
    )
    setup = text.split("\nSetup\n")[1]
    assert f"Config: {ConfigManager().config_path}" in setup
    assert "Plot backend: terminal" in setup
    assert "Versions: h5forest " in setup


@pytest.mark.parametrize(
    "keys, page",
    [
        ("?", 0),
        ("p?", 2),
        ("H?", 2),
        ("g?", 1),
        ("?\t", 1),
        ("?\t\t\t", 3),
        ("?\t\t\t\t", 0),
        ("?\x1b[Z", 3),
    ],
)
def test_help_overlay_pages(temp_h5_file, keys, page):
    """Help opens at the current mode's page; Tab/Shift+Tab page through
    (wrapping round), with the tabs in the title and the panes behind."""
    from h5forest.help_page import HELP_PAGES

    seen = []

    def check(app):
        seen.append(
            (
                app.help_page,
                app.help_content.text.split("\n")[0],
                app.app.layout.has_focus(app.help_content),
                app.tree_content in app.app.layout.visible_windows,
            )
        )

    _run(temp_h5_file, lambda app: _check_after(app, 0.5, check), keys)
    ((shown, first_line, focused, tree_drawn),) = seen
    assert shown == page
    assert first_line.startswith(HELP_PAGES[page][1][0])
    assert focused and tree_drawn


def test_help_page_with_default_config(temp_h5_file):
    """With the defaults in use there are no key changes to list."""
    with patch.object(
        ConfigManager, "using_defaults", new_callable=PropertyMock
    ) as defaults:
        defaults.return_value = True
        app = _run(temp_h5_file, lambda app: app.app.exit(), "")
        text = app.bindings.get_help_text()
    assert "Your key changes" not in text
    assert "Config: packaged defaults (user config not used)" in text


def test_help_page_with_no_key_changes(temp_h5_file):
    with (
        patch.object(
            ConfigManager, "using_defaults", new_callable=PropertyMock
        ) as defaults,
        patch.object(ConfigManager, "changed_keymaps", return_value=[]),
    ):
        defaults.return_value = False
        app = _run(temp_h5_file, lambda app: app.app.exit(), "")
        text = app.bindings.get_help_text()
    assert "\nYour key changes\n  (none)\n" in text


@pytest.mark.parametrize("close_key", ["?", "q", "\x1b"])
def test_help_page_closes_back_to_tree(temp_h5_file, close_key):
    """?, q and Esc close help (q does not quit) and refocus the tree."""
    seen = []

    def start(app):
        send = app.app.input.send_text
        # Each step waits for the last key to act (a lone Esc waits for
        # prompt_toolkit's escape timeout, which slow CI runners stretch)
        _steps(
            app,
            [
                (lambda: True, lambda: send("?")),
                (lambda: app.flag_help_visible, lambda: send(close_key)),
                (
                    lambda: not app.flag_help_visible,
                    lambda: seen.append(app.tree_has_focus),
                ),
            ],
        )

    _run(temp_h5_file, start, "")
    assert seen == [True]


def test_help_key_shown_in_normal_mode_hotkeys(temp_h5_file):
    """The normal mode hotkeys advertise the help key."""
    app = _run(temp_h5_file, lambda app: app.app.exit(), "")
    labels = [x.text for x in app.bindings.get_current_hotkeys().labels]
    assert "? → Help" in labels


@pytest.mark.parametrize("leader", ["d", "w", "g"])
def test_help_opens_from_leader_modes(temp_h5_file, leader):
    """'?' works in leader modes too (and is advertised there); closing the
    help lands back in normal mode on the tree."""
    seen = []

    def start(app):
        def labels():
            return [x.text for x in app.bindings.get_current_hotkeys().labels]

        send = app.app.input.send_text
        _steps(
            app,
            [
                (lambda: True, lambda: send(leader)),
                (
                    lambda: not app.flag_normal_mode,
                    lambda: (seen.append("? → Help" in labels()), send("?")),
                ),
                (lambda: app.flag_help_visible, lambda: send("?")),
                (
                    lambda: not app.flag_help_visible,
                    lambda: seen.append(
                        (app.flag_normal_mode, app.tree_has_focus)
                    ),
                ),
            ],
        )

    _run(temp_h5_file, start, "")
    assert seen == [True, (True, True)]


def test_escape_acts_without_a_second_press(temp_h5_file):
    """A lone Esc is acted on after a short wait, not prompt_toolkit's
    default 1.5s, so a key typed next is not swallowed with it (Esc then q
    used to quit from the help page)."""
    app = _run(temp_h5_file, lambda app: app.app.exit(), "")
    assert app.app.ttimeoutlen <= 0.1
    assert app.app.timeoutlen <= 0.1


@pytest.mark.parametrize("leader", ["d", "w", "g", "p", "H"])
def test_escape_leaves_leader_modes(temp_h5_file, leader):
    """Esc leaves a leader mode like q does, refocusing the tree."""
    seen = []

    def start(app):
        send = app.app.input.send_text
        _steps(
            app,
            [
                (lambda: True, lambda: send(leader)),
                (lambda: not app.flag_normal_mode, lambda: send("\x1b")),
                (
                    lambda: app.flag_normal_mode,
                    lambda: seen.append(app.tree_has_focus),
                ),
            ],
        )

    _run(temp_h5_file, start, "")
    assert seen == [True]


def test_escape_leaves_mode_before_dismissing_message(temp_h5_file):
    """With a message shown in a leader mode, the first Esc leaves the
    mode and the second dismisses the message."""
    seen = []

    def start(app):
        send = app.app.input.send_text

        def message():
            return app.mini_buffer_content.text

        _steps(
            app,
            [
                (lambda: True, lambda: (app.print("hello"), send("d"))),
                (lambda: app.flag_dataset_mode, lambda: send("\x1b")),
                (
                    lambda: app.flag_normal_mode,
                    lambda: (seen.append(message()), send("\x1b")),
                ),
                (lambda: not message(), lambda: seen.append("dismissed")),
            ],
        )

    _run(temp_h5_file, start, "")
    assert seen == ["hello", "dismissed"]


def test_hist_mode_enter_selects_datasets_and_opens_groups(tmp_path):
    """In histogram mode Enter selects a dataset but still opens a group."""
    import h5py
    import numpy as np

    path = tmp_path / "hist_enter.h5"
    with h5py.File(path, "w") as hdf:
        hdf["a"] = np.arange(6.0)
        hdf["g/x"] = np.ones(3)

    seen = []

    def start(app):
        send = app.app.input.send_text

        def group():
            return app.tree.get_current_node(app.current_row)

        _steps(
            app,
            [
                (lambda: True, lambda: send("H\x1b[B\r")),
                (
                    lambda: app.histogram_plotter.data_assigned,
                    lambda: send("\x1b[B\r"),
                ),
                (
                    lambda: group().is_group and group().is_expanded,
                    lambda: seen.append(group().path),
                ),
            ],
        )

    app = _run(str(path), start, "")
    assert seen == ["/g"]
    assert app.flag_hist_mode


def test_q_types_into_search(temp_h5_file):
    """q is search text, not the key that leaves a mode."""
    seen = []
    _run(
        temp_h5_file,
        lambda app: _check_after(
            app,
            0.5,
            lambda app: seen.append(
                (app.flag_search_mode, app.search_content.text)
            ),
        ),
        "squ",
    )
    assert seen == [(True, "qu")]


def test_q_types_into_prompt_and_hotkeys_show_confirm(temp_h5_file):
    """q is prompt text (it used to abort the prompt), and while typing the
    hotkeys show only how to confirm or cancel."""
    seen = []

    def start(app):
        app.input("Name:", lambda: seen.append(app.user_input))
        seen.append(
            [x.text for x in app.bindings.get_current_hotkeys().labels]
        )
        _check_after(app, 0.5, lambda app: None)

    _run(temp_h5_file, start, "aqb\r")
    assert seen == [["Enter → Confirm   ESC → Cancel"], "aqb"]


def test_goto_mode_shows_next_sibling_key(temp_h5_file):
    """Goto mode advertises its next sibling key."""
    seen = []
    _run(
        temp_h5_file,
        lambda app: _check_after(
            app,
            0.4,
            lambda app: seen.extend(
                x.text for x in app.bindings.get_current_hotkeys().labels
            ),
        ),
        "g",
    )
    assert "n → Go to Next Sibling" in seen


def test_left_and_right_walk_the_hierarchy(temp_h5_file):
    """Right opens a group then steps into it; left goes back to the
    parent, closes an open group, then climbs to the root."""
    right, left, down = "\x1b[C", "\x1b[D", "\x1b[B"
    seen = []

    def start(app):
        def record():
            node = app.tree.get_current_node(app.current_row)
            seen.append((node.path, node.is_group and node.is_expanded))

        def press(key, drawn):
            drawn.append(app.app.render_counter)
            app.app.input.send_text(key)

        steps = []
        for key in [down, down, right, right, left, left, left]:
            drawn = []
            steps.append((lambda: True, lambda k=key, d=drawn: press(k, d)))
            # Each key redraws the tree once it has been handled
            steps.append(
                (lambda d=drawn: app.app.render_counter > d[0], record)
            )
        _steps(app, steps)

    _run(temp_h5_file, start, "")
    assert seen[2:] == [
        ("/test_group", True),  # right: open the group
        ("/test_group/nested_data", False),  # right: first child
        ("/test_group", True),  # left: back to the parent
        ("/test_group", False),  # left: close it
        ("/", True),  # left: up to the root
    ]


def test_help_page_mentions_vim_motions(temp_h5_file):
    """With vim mode on, the help page lists the h/j/k/l motions too."""
    app = _run(temp_h5_file, lambda app: app.app.exit(), "", vim_mode=True)
    assert "↑/↓/←/→ → Move (or k/j/h/l)" in app.bindings.get_help_text()


def _when(app, cond, then):
    """Call then(app) once cond(app) holds, polling the event loop."""

    def poll():
        if cond(app):
            then(app)
        else:
            app.app.loop.call_later(0.02, poll)

    poll()


@pytest.mark.parametrize("close_key", ["q", "\x1b"])
def test_terminal_scatter_opens_and_closes_plot_view(tmp_path, close_key):
    """'pp' draws the scatter in the plot view; q/Esc close it again."""
    import h5py
    import numpy as np

    path = tmp_path / "scatter.h5"
    with h5py.File(path, "w") as hdf:
        hdf.create_dataset("x", data=np.arange(1.0, 101.0))
        hdf.create_dataset("y", data=np.arange(1.0, 101.0) ** 2)

    seen = []

    def opened(app):
        plotter = app.scatter_plotter
        seen.append(
            (
                app.app.layout.has_focus(app.plot_view_content),
                [x.text for x in app.bindings.get_current_hotkeys().labels],
                "y vs /" in plotter.render(60, 15),
            )
        )
        # "r" would reset the plot if the view did not block it
        app.app.input.send_text("r" + close_key)
        _when(app, lambda a: not a.flag_plot_view_visible, closed)

    def closed(app):
        plotter = app.scatter_plotter
        seen.append(
            (
                app.tree_has_focus,
                plotter.terminal_plot,
                plotter.data_assigned,
                app.flag_plotting_mode,
            )
        )
        app.app.exit()

    def start(app):
        nodes = {n.name: n for n in app.tree.root.children}
        app.scatter_plotter.set_x_key(nodes["x"])
        app.plot_content.text = app.scatter_plotter.set_y_key(nodes["y"])
        app.app.loop.call_later(
            4, lambda: app.app.future.done() or app.app.exit()
        )
        _when(app, lambda a: a.flag_plot_view_visible, opened)

    with patch.object(
        ConfigManager, "get_plotting_backend", return_value="terminal"
    ):
        app = _run(str(path), start, "pp")
    assert app.scatter_plotter.backend == "terminal"
    assert app.scatter_plotter.fig is None
    assert seen == [
        (True, ["q/ESC → Close Plot"], True),
        (True, None, True, True),
    ]


def test_kitty_scatter_shows_an_image_and_deletes_it_on_close(tmp_path):
    """With the kitty backend 'pp' sends an image; closing deletes it."""
    import h5py
    import numpy as np
    from prompt_toolkit.output import ColorDepth

    path = tmp_path / "scatter.h5"
    with h5py.File(path, "w") as hdf:
        hdf.create_dataset("x", data=np.arange(1.0, 101.0))
        hdf.create_dataset("y", data=np.arange(1.0, 101.0) ** 2)

    sent = []
    seen = []

    def shown(app):
        seen.append(
            (
                app.app.layout.has_focus(app.plot_view_content),
                app.scatter_plotter.fig is not None,
                "".join(sent).count("a=T,U=1,f=100"),
                "a=d" in "".join(sent),
            )
        )
        app.app.input.send_text("q")
        _when(app, lambda a: not a.flag_plot_view_visible, closed)

    def closed(app):
        image_id = re.search(r"a=T,U=1,f=100,i=(\d+)", "".join(sent))[1]
        seen.append((app.tree_has_focus, f"a=d,d=I,i={image_id}," in sent[-1]))
        app.app.exit()

    def start(app):
        nodes = {n.name: n for n in app.tree.root.children}
        app.scatter_plotter.set_x_key(nodes["x"])
        app.plot_content.text = app.scatter_plotter.set_y_key(nodes["y"])
        # The image goes out with the first draw of the open view
        _when(app, lambda a: a.scatter_plotter._kitty_image, shown)

    with (
        patch.object(
            ConfigManager, "get_plotting_backend", return_value="kitty"
        ),
        patch.object(
            DummyOutput, "write_raw", lambda self, data: sent.append(data)
        ),
    ):
        # Matplotlib's first render in a process can be slow
        app = _run(str(path), start, "pp", timeout=10)
    assert app.app.color_depth == ColorDepth.TRUE_COLOR
    assert app.scatter_plotter.fig is None
    assert seen == [(True, True, 1, False), (True, True)]


def test_opening_the_plot_view_redraws_the_screen(temp_h5_file):
    """The view is drawn as soon as it opens, without waiting for a key.

    It is opened from a background plot's hand-off, which nothing else
    follows with a redraw.
    """
    plotter = Mock()
    plotter.view.return_value = "plot"

    def start(app):
        def open_view():
            app.open_plot_view(plotter)
            _when(app, lambda a: plotter.view.called, lambda a: a.app.exit())

        # Wait until the app is idle so no pending redraw can help
        app.app.loop.call_later(0.3, open_view)

    _run(temp_h5_file, start, "")

    plotter.view.assert_called()


def test_run_frees_an_image_left_showing(temp_h5_file):
    """Leaving with the plot view open still deletes the terminal's image."""
    app = _run(temp_h5_file, lambda app: None, "q")
    app.plot_view_plotter = Mock()

    with patch.object(app.app, "run"):
        app.run()
    app.plot_view_plotter.end_view.assert_not_called()

    app.flag_plot_view_visible = True
    with patch.object(app.app, "run", side_effect=KeyboardInterrupt):
        with pytest.raises(KeyboardInterrupt):
            app.run()
    app.plot_view_plotter.end_view.assert_called_once_with()


def test_plot_view_panel_shows_only_close_key(tmp_path):
    """The drawn hotkey panel switches to the plot view's close key and
    title (it used to keep the plotting mode keys until a key press)."""
    import h5py
    import numpy as np

    path = tmp_path / "scatter.h5"
    with h5py.File(path, "w") as hdf:
        hdf["x"] = np.arange(1.0, 11.0)
        hdf["y"] = np.arange(1.0, 11.0)

    seen = []

    def start(app):
        nodes = {n.name: n for n in app.tree.root.children}
        app.scatter_plotter.set_x_key(nodes["x"])
        app.plot_content.text = app.scatter_plotter.set_y_key(nodes["y"])

        # Check the panel as drawn by the first render showing the view
        def drawn(_):
            if app.flag_plot_view_visible and not seen:
                seen.append(
                    (
                        app.mode_title.title,
                        [x.text for x in app.hotkeys_frame.body.labels],
                    )
                )
                app.app.future.done() or app.app.exit()

        app.app.after_render += drawn
        # Drawing the plot can take a while on a loaded machine
        app.app.loop.call_later(
            4, lambda: app.app.future.done() or app.app.exit()
        )

    with patch.object(
        ConfigManager, "get_plotting_backend", return_value="terminal"
    ):
        _run(str(path), start, "pp")
    assert seen == [("Plot View", ["q/ESC → Close Plot"])]


def test_select_data_then_weights_by_key(tmp_path):
    """In histogram mode w picks weights: data first, lengths must match,
    a 2D dataset asks for its column."""
    import h5py
    import numpy as np

    path = tmp_path / "weights.h5"
    with h5py.File(path, "w") as hdf:
        hdf["a"] = np.arange(6.0)
        hdf["b"] = np.ones(3)
        hdf["t"] = np.ones((6, 2))

    printed = []

    def start(app):
        show = app.print
        app.print = lambda text, *a, **k: (
            printed.append(text),
            show(text, *a, **k),
        )

        def wait():
            if "weights" in app.histogram_plotter.plot_params:
                app.app.exit()
            else:
                app.app.loop.call_later(0.01, wait)

        wait()

    down = "\x1b[B"
    app = _run(str(path), start, f"Hw{down}\r{down}w{down}w1\r")

    assert printed[:2] == [
        "Please select a dataset first (Enter)",
        "Cannot use /b as weights: it has 3 values but /a has 6",
    ]
    node, column = app.histogram_plotter.plot_params["weights"]
    assert (node.path, column) == ("/t", 1)
    assert app.hist_content.text.split("\n")[5] == "weights:     /t[:, 1]"


def test_density_key_plots_binned_counts(tmp_path):
    """In plot mode, D after picking x and y shows a 2D density map."""
    import h5py
    import numpy as np
    from matplotlib.collections import QuadMesh

    path = tmp_path / "density.h5"
    with h5py.File(path, "w") as hdf:
        hdf["x"] = np.arange(50.0)
        hdf["y"] = np.arange(50.0) ** 2

    def start(app):
        show.side_effect = app.app.exit

    down = "\x1b[B"
    with (
        patch("h5forest.plotting.plt.show") as show,
        patch.object(
            ConfigManager, "get_plotting_backend", return_value="matplotlib"
        ),
    ):
        app = _run(str(path), start, f"p{down}x{down}yD")

    show.assert_called_once()
    plotter = app.scatter_plotter
    (mesh,) = [c for c in plotter.ax.collections if isinstance(c, QuadMesh)]
    assert mesh.get_array().shape == (100, 100)
    assert mesh.get_array().sum() == 50
    assert plotter.fig.axes[1].get_ylabel() == "Count"
    plotter.close()


def test_help_page_lists_every_hotkey(temp_h5_file):
    """Every hotkey label appears on the help page, so it can't drift."""
    from prompt_toolkit.widgets import Label

    app = _run(temp_h5_file, lambda app: app.app.exit(), "")
    help_text = app.bindings.get_help_text()
    # Context-only labels (prompts, toggles back, the help page itself)
    skip = {
        "close_help_label",
        "help_pages_label",
        "close_plot_view_label",
        "prompt_answer_label",
        "text_input_label",
        "shrink_attrs_label",
        "exit_edit_label",
        "exit_plot_edit_label",
    }
    missing = [
        name
        for name, label in vars(app.bindings).items()
        if isinstance(label, Label)
        and name not in skip
        and label.text not in help_text
    ]
    assert missing == []


def test_search_with_no_matches_below_the_first_row(temp_h5_file):
    """A search that empties the tree must not crash the cursor update."""
    app = _press(temp_h5_file, "\x1b[Bszzz")
    assert app.tree.height == 0
    assert app.metadata_content.text == ""


def test_moving_past_the_last_row_keeps_its_details(temp_h5_file):
    """Down on the last row stays there with its metadata still shown."""
    app = _press(temp_h5_file, "\x1b[B" * 10)
    last = app.tree.nodes_by_row[-1]
    assert app.current_row == app.tree.height - 1
    assert app.tree_buffer.document.cursor_position_col == 0
    assert last.path.split("/")[-1] in app.metadata_content.text


def test_closing_values_from_the_values_pane_refocuses_the_tree(
    temp_h5_file,
):
    """'c' with the values pane focused moves focus back to the tree."""
    from h5forest.bindings.dataset_funcs import close_values

    def setup(app):
        _show_values(app)
        app.app.layout.focus(app.values_content)
        close_values(None)

    app = _press(temp_h5_file, "", setup=setup)
    assert not app.flag_values_visible
    assert app.tree_has_focus
