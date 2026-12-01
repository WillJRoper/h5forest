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
