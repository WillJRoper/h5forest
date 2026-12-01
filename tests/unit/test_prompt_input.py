"""End-to-end tests for typing into prompts via real key presses."""

from unittest.mock import patch

from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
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
