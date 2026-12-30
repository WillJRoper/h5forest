"""Tests for the optional HDF5 path at startup."""

from unittest.mock import patch

import h5py
import pytest
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput

from h5forest.h5_forest import H5Forest, main


def start(app, path):
    """Run the pre-run callback without entering an interactive terminal."""
    with patch.object(app.app, "run", side_effect=lambda pre_run: pre_run()):
        app.run(path)


@pytest.fixture
def nested_file(tmp_path):
    path = str(tmp_path / "nested.h5")
    with h5py.File(path, "w") as hdf:
        group = hdf.create_group("first/second")
        group.create_dataset("data", data=[1, 2, 3]).attrs["units"] = "m"
        group.create_dataset("other", data=[4])
        hdf.create_dataset("sibling", data=[0])
    return path


@pytest.mark.parametrize("path", ["/first/second/data", "first/second/data"])
def test_start_at_dataset(nested_file, path):
    app = H5Forest(nested_file)
    start(app, path)
    selected = app.tree.nodes_by_row[app.current_row]
    assert selected.path == "/first/second/data"
    assert selected.is_under_cursor
    assert not app.tree.root.is_under_cursor
    assert "/first/second/data" in app.metadata_content.text
    assert "units" in app.attributes_content.text
    assert "/first/second/other" in [n.path for n in app.tree.nodes_by_row]


def test_start_at_group(nested_file):
    app = H5Forest(nested_file)
    start(app, "/first/second/")
    selected = app.tree.nodes_by_row[app.current_row]
    assert selected.path == "/first/second"
    assert selected.is_expanded
    assert [child.name for child in selected.children] == ["data", "other"]


@pytest.mark.parametrize("path", [None, "/", "/./"])
def test_start_at_root(nested_file, path):
    app = H5Forest(nested_file)
    start(app, path)
    assert app.current_row == 0
    assert app.tree.root.is_under_cursor
    assert "Cannot open HDF5 path" not in app.mini_buffer_content.text


@pytest.mark.parametrize(
    "path, component",
    [
        ("/first/missing/never_exists", "missing"),
        ("/first/second/data/extra", "extra"),
    ],
)
def test_missing_path_falls_back_to_root(nested_file, path, component):
    app = H5Forest(nested_file)
    start(app, path)
    assert app.tree.nodes_by_row[app.current_row] is app.tree.root
    assert path in app.mini_buffer_content.text
    assert f"failed at {component!r}" in app.mini_buffer_content.text
    assert "root" in app.mini_buffer_content.text
    assert [n.path for n in app.tree.nodes_by_row] == [
        "/",
        "/first",
        "/sibling",
    ]


@pytest.mark.parametrize("link", ["soft", "external"])
def test_start_through_link(tmp_path, nested_file, link):
    external = str(tmp_path / "external.h5")
    with h5py.File(external, "w") as hdf:
        hdf.create_dataset("group/data", data=[1])
    with h5py.File(nested_file, "a") as hdf:
        hdf["soft"] = h5py.SoftLink("/first/second")
        hdf["external"] = h5py.ExternalLink(external, "/group")
    app = H5Forest(nested_file)
    start(app, f"/{link}/data")
    node = app.tree.nodes_by_row[app.current_row]
    assert node.path == f"/{link}/data"
    assert node.is_dataset
    assert node.is_under_cursor


def test_start_at_literal_dotdot(tmp_path):
    path = str(tmp_path / "dotdot.h5")
    with h5py.File(path, "w") as hdf:
        hdf.create_dataset("group/../data", data=[1])
    app = H5Forest(path)
    start(app, "/group/../data")
    assert app.tree.prev_node.path == "/group/../data"


def test_start_at_broken_link(nested_file):
    with h5py.File(nested_file, "a") as hdf:
        hdf["broken"] = h5py.SoftLink("/does-not-exist")
    app = H5Forest(nested_file)
    start(app, "/broken")
    assert app.current_row == 0
    assert "/broken" in app.mini_buffer_content.text
    assert "root" in app.mini_buffer_content.text


def test_start_beyond_preload(tmp_path):
    path = str(tmp_path / "wide.h5")
    with h5py.File(path, "w") as hdf:
        for i in range(10):
            hdf.create_group(f"group{i}")
        for i in range(10):
            hdf["group9"].create_dataset(f"data{i}", data=[i])
    with (
        patch("h5forest.node.CHILD_PRELOAD", 2),
        create_pipe_input() as inp,
        create_app_session(input=inp, output=DummyOutput()),
    ):
        app = H5Forest(path)
        done = []

        def check_loaded():
            group = next(
                n for n in app.tree.root.children if n.name == "group9"
            )
            if len(app.tree.root.children) == len(group.children) == 10:
                done.append(True)
                app.app.exit()
            else:
                app.app.loop.call_later(0.01, check_loaded)

        def check_start():
            app.app.loop.call_later(
                3, lambda: app.app.future.done() or app.app.exit()
            )
            assert app.tree.prev_node.path == "/group9/data9"
            assert len(app.tree.root.children) == 3
            app.app.loop.call_later(0.01, check_loaded)

        app.app.pre_run_callables.append(check_start)
        app.run("/group9/data9")

    # Both real background loads finished without moving the selection or
    # dropping/duplicating any sibling.
    assert done
    assert app.tree.prev_node.path == "/group9/data9"
    assert app.tree.nodes_by_row[app.current_row] is app.tree.prev_node
    assert sorted(child.name for child in app.tree.root.children) == [
        f"group{i}" for i in range(10)
    ]
    group = next(n for n in app.tree.root.children if n.name == "group9")
    assert sorted(child.name for child in group.children) == [
        f"data{i}" for i in range(10)
    ]


def test_main_accepts_second_positional_argument(nested_file):
    with (
        patch("sys.argv", ["h5forest", nested_file, "/first/second/data"]),
        patch("sys.stdin.isatty", return_value=True),
        patch("sys.stdout.isatty", return_value=True),
        patch("h5forest.h5_forest.H5Forest") as forest,
    ):
        main()
    forest.return_value.run.assert_called_once_with("/first/second/data")
