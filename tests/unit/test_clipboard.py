"""Tests for copying HDF5 keys to the clipboard."""

import base64
import subprocess
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from h5forest.bindings.normal_funcs import copy_key, copy_to_clipboard

RUN = "h5forest.bindings.normal_funcs.subprocess.run"
SYSTEM = "h5forest.bindings.normal_funcs.platform.system"


def ok(*args, **kwargs):
    return SimpleNamespace(returncode=0)


def fail(*args, **kwargs):
    return SimpleNamespace(returncode=1)


@pytest.mark.parametrize(
    "system, command",
    [
        ("Darwin", ["pbcopy"]),
        ("Windows", ["clip"]),
        ("Linux", ["wl-copy"]),
    ],
)
def test_uses_platform_tool(system, command):
    output = MagicMock()
    with patch(SYSTEM, return_value=system), patch(RUN, side_effect=ok) as run:
        assert copy_to_clipboard("a/b", output) is True

    args, kwargs = run.call_args
    assert args[0] == command
    # clip wants UTF-16 with a BOM, everything else UTF-8
    expected = b"\xff\xfea\x00/\x00b\x00" if system == "Windows" else b"a/b"
    assert kwargs["input"] == expected
    # Never pipe output (xclip's forked child would hold it open forever)
    assert kwargs["stdout"] is subprocess.DEVNULL
    assert kwargs["stderr"] is subprocess.DEVNULL
    assert kwargs["timeout"]
    output.write_raw.assert_not_called()


def test_linux_falls_through_missing_failing_and_hanging_tools():
    """wl-copy missing, xclip times out, xsel fails: next tool each time."""
    calls = []

    def run(command, **kwargs):
        calls.append(command[0])
        if command[0] == "wl-copy":
            raise FileNotFoundError
        if command[0] == "xclip":
            raise subprocess.TimeoutExpired(command, 2)
        return fail()

    output = MagicMock()
    with patch(SYSTEM, return_value="Linux"), patch(RUN, side_effect=run):
        assert copy_to_clipboard("a/b", output) is False

    assert calls == ["wl-copy", "xclip", "xsel"]
    # Last resort: OSC 52 escape sequence to the terminal
    payload = base64.b64encode(b"a/b").decode()
    output.write_raw.assert_called_once_with(f"\x1b]52;c;{payload}\x07")
    output.flush.assert_called_once()


def _press_copy(path, copied=True):
    app = MagicMock()
    app.tree.get_current_node.return_value = SimpleNamespace(path=path)
    event = MagicMock()
    with (
        patch("h5forest.h5_forest.H5Forest", return_value=app),
        patch(
            "h5forest.bindings.normal_funcs.copy_to_clipboard",
            return_value=copied,
        ) as copy,
    ):
        copy_key(event)
    return app, copy


def test_copy_key_strips_leading_slashes():
    app, copy = _press_copy("//Group/Data")
    assert copy.call_args[0][0] == "Group/Data"
    app.print.assert_called_once_with("Copied Group/Data into the clipboard")


def test_copy_key_reports_osc52_fallback():
    app, _ = _press_copy("/Group/Data", copied=False)
    assert "OSC 52" in app.print.call_args[0][0]


def test_copy_key_refuses_root():
    app, copy = _press_copy("/")
    copy.assert_not_called()
    app.print.assert_called_once_with("The root group has no key to copy")
