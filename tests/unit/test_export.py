"""Tests for exporting dataset selections and copying h5py snippets."""

import json
import os
from unittest.mock import MagicMock, patch

import h5py
import numpy as np
import pytest

from h5forest.bindings.dataset_funcs import copy_snippet, export_values
from tests.unit.test_column_selection import _nodes
from tests.unit.test_prompt_input import _run

TABLE = np.zeros(4, dtype=[("x", "f8"), ("id", "i4")])
TABLE["x"] = np.arange(4.0)
LINE = np.arange(20.0)
GRID = np.arange(12.0).reshape(4, 3)
CUBE = np.zeros((2, 2, 2))


def _file(tmp_path):
    path = tmp_path / "data.h5"
    with h5py.File(path, "w") as hdf:
        hdf.create_dataset("line", data=LINE, chunks=(5,))
        hdf.create_dataset("grid", data=GRID)
        hdf.create_dataset("cube", data=CUBE)
        hdf.create_dataset("table", data=TABLE)
        hdf.create_dataset("names", data=[b"ab", b"cd"])
        hdf.create_group("group")
    return str(path)


def _export(node, index_text, path_text=None):
    """Press export on ``node`` and answer its prompts."""
    app = MagicMock()
    app.tree.get_current_node.return_value = node
    prompts = []
    app.input.side_effect = lambda prompt, cb, mini_buffer_text="": (
        prompts.append((cb, mini_buffer_text))
    )
    with patch("h5forest.h5_forest.H5Forest", return_value=app):
        export_values(MagicMock())
        if prompts:
            app.user_input = index_text
            prompts[0][0]()
        if len(prompts) > 1:
            app.user_input = path_text
            prompts[1][0]()
    return app, prompts


def _message(app):
    return app.print.call_args[0][0]


def test_export_whole_dataset_to_npy(tmp_path):
    node = _nodes(_file(tmp_path))["line"]
    out = tmp_path / "out.npy"
    app, prompts = _export(node, "", str(out))
    assert prompts[1][1] == os.path.join(os.getcwd(), "line.npy")
    np.testing.assert_array_equal(np.load(out), LINE)
    assert _message(app) == f"Exported 20 values to {out}"
    app.return_to_normal_mode.assert_called()


def test_export_slice_to_npy(tmp_path):
    node = _nodes(_file(tmp_path))["grid"]
    out = tmp_path / "out.npy"
    _export(node, "[1:3, 2]", str(out))
    np.testing.assert_array_equal(np.load(out), GRID[1:3, 2])


@pytest.mark.parametrize("ext, delimiter", [(".csv", ","), (".txt", None)])
def test_export_2d_slice_as_text(tmp_path, ext, delimiter):
    node = _nodes(_file(tmp_path))["grid"]
    out = tmp_path / f"out{ext}"
    app, _ = _export(node, "[::2]", str(out))
    got = np.loadtxt(out, delimiter=delimiter)
    np.testing.assert_array_equal(got, GRID[::2])
    assert _message(app) == f"Exported 6 values to {out}"


def test_export_whole_1d_as_csv(tmp_path):
    node = _nodes(_file(tmp_path))["line"]
    out = tmp_path / "out.csv"
    _export(node, "", str(out))
    np.testing.assert_array_equal(np.loadtxt(out, delimiter=","), LINE)


def test_export_compound_to_npy(tmp_path):
    node = _nodes(_file(tmp_path))["table"]
    out = tmp_path / "out.npy"
    _export(node, "[1:]", str(out))
    got = np.load(out)
    assert got.dtype == TABLE.dtype
    np.testing.assert_array_equal(got, TABLE[1:])


@pytest.mark.parametrize("name", ["cube", "table", "names"])
def test_text_export_refused_for_non_1d_2d_numeric(tmp_path, name):
    node = _nodes(_file(tmp_path))[name]
    out = tmp_path / "out.csv"
    app, _ = _export(node, "", str(out))
    assert "as text" in _message(app)
    assert not out.exists()


def test_text_export_refused_for_single_value(tmp_path):
    """A single element is 0D, which savetxt cannot write."""
    node = _nodes(_file(tmp_path))["line"]
    out = tmp_path / "out.txt"
    app, _ = _export(node, "[3]", str(out))
    assert "as text" in _message(app)
    assert not out.exists()


def test_export_refuses_unknown_extension(tmp_path):
    node = _nodes(_file(tmp_path))["line"]
    out = tmp_path / "out.dat"
    app, _ = _export(node, "", str(out))
    assert _message(app) == f"Cannot export to {out}: use .npy, .csv or .txt"
    assert not out.exists()


def test_export_expands_home(tmp_path, monkeypatch):
    # Windows expands ~ from USERPROFILE, not HOME
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    node = _nodes(_file(tmp_path))["line"]
    app, _ = _export(node, "[:5]", "~/out.npy")
    np.testing.assert_array_equal(np.load(tmp_path / "out.npy"), LINE[:5])
    assert _message(app) == f"Exported 5 values to {tmp_path / 'out.npy'}"


def test_export_refuses_large_selection(tmp_path):
    node = _nodes(_file(tmp_path))["line"]
    with patch("h5forest.bindings.dataset_funcs.EXPORT_LIMIT", 10 * 8):
        app, prompts = _export(node, "[:11]")
    assert len(prompts) == 1  # never asked for a path
    assert "export limit" in _message(app)
    app.return_to_normal_mode.assert_called()

    # Exactly at the limit is fine
    with patch("h5forest.bindings.dataset_funcs.EXPORT_LIMIT", 10 * 8):
        _, prompts = _export(node, "[:10]", str(tmp_path / "out.npy"))
    assert len(prompts) == 2


def test_export_invalid_index(tmp_path):
    node = _nodes(_file(tmp_path))["line"]
    app, prompts = _export(node, "[a]")
    assert len(prompts) == 1
    assert _message(app).startswith("Invalid index ([a]):")
    app.return_to_normal_mode.assert_called()


@pytest.mark.parametrize("handler", [export_values, copy_snippet])
def test_groups_are_refused(tmp_path, handler):
    node = _nodes(_file(tmp_path))["group"]
    app = MagicMock()
    app.tree.get_current_node.return_value = node
    with patch("h5forest.h5_forest.H5Forest", return_value=app):
        handler(MagicMock())
    app.print.assert_called_once_with("/group is not a Dataset")
    app.input.assert_not_called()


def _snippet(node, copied=True):
    app = MagicMock()
    app.tree.get_current_node.return_value = node
    with (
        patch("h5forest.h5_forest.H5Forest", return_value=app),
        patch(
            "h5forest.bindings.normal_funcs.copy_to_clipboard",
            return_value=copied,
        ) as copy,
    ):
        copy_snippet(MagicMock())
    return app, copy


def test_copy_snippet(tmp_path, monkeypatch):
    path = _file(tmp_path)
    monkeypatch.chdir(tmp_path)
    node = _nodes("data.h5")["line"]  # relative path made absolute
    app, copy = _snippet(node)
    snippet = copy.call_args[0][0]
    assert snippet == (
        "import h5py\n\n"
        # Quoted and escaped (Windows backslashes) as valid Python
        f'with h5py.File({json.dumps(str(path))}, "r") as f:\n'
        '    data = f["/line"][...]\n'
    )
    app.print.assert_called_once_with(
        "Copied a snippet for /line into the clipboard"
    )
    app.return_to_normal_mode.assert_called()

    # And it really reads the dataset
    scope = {}
    exec(snippet, scope)
    np.testing.assert_array_equal(scope["data"], LINE)


def test_copy_snippet_reports_osc52_fallback(tmp_path):
    app, _ = _snippet(_nodes(_file(tmp_path))["line"], copied=False)
    assert "OSC 52" in _message(app)


def test_export_via_key_presses(tmp_path, monkeypatch):
    """d then E, Enter (whole dataset), Enter (default path in cwd)."""
    path = _file(tmp_path)
    monkeypatch.chdir(tmp_path)
    out = tmp_path / "grid.npy"

    def start(app):
        names = [n.name for n in app.tree.nodes_by_row]
        row = names.index("grid")
        app.set_cursor_position(
            app.tree.tree_text,
            sum(len(t) + 1 for t in app.tree.tree_text_split[:row]),
        )

        def poll():
            if "Exported" in app.mini_buffer_content.text:
                app.app.exit()
            else:
                app.app.loop.call_later(0.01, poll)

        poll()

    app = _run(path, start, "dE\r\r")
    np.testing.assert_array_equal(np.load(out), GRID)
    assert app.mini_buffer_content.text == f"Exported 12 values to {out}"
    assert app.flag_normal_mode


def test_export_csv_keeps_large_integers_exact(tmp_path):
    """Integers are written as integers, not rounded floats."""
    path = tmp_path / "ids.h5"
    ids = np.array([2**63 - 1, -(2**63), 7], dtype="i8")
    with h5py.File(path, "w") as hdf:
        hdf["ids"] = ids
        hdf["big"] = np.array([2**64 - 1], dtype="u8")
    nodes = _nodes(str(path))
    for name, values in (("ids", ids), ("big", [2**64 - 1])):
        out = tmp_path / f"{name}.csv"
        _export(nodes[name], "", str(out))
        assert [int(v) for v in out.read_text().split()] == list(values)


def test_empty_dataset_is_refused(tmp_path):
    """A dataset with no dataspace has nothing to export."""
    path = tmp_path / "empty.h5"
    with h5py.File(path, "w") as hdf:
        hdf["e"] = h5py.Empty("f8")
    app, prompts = _export(_nodes(str(path))["e"], "")
    assert not prompts
    assert _message(app) == "/e is empty (it has no dataspace)"


def test_export_to_upper_case_npy_writes_that_file(tmp_path):
    """np.save would add .npy to a name ending .NPY."""
    node = _nodes(_file(tmp_path))["line"]
    out = tmp_path / "UP.NPY"
    _export(node, "", str(out))
    assert out.exists()
    assert not (tmp_path / "UP.NPY.npy").exists()


def test_export_write_errors_are_reported(tmp_path):
    """A missing folder gives a clean error and leaves Dataset mode."""
    node = _nodes(_file(tmp_path))["line"]
    app, _ = _export(node, "", str(tmp_path / "missing" / "out.csv"))
    assert _message(app).startswith("Error: cannot write")
    app.return_to_normal_mode.assert_called()
