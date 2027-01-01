"""Shared pytest fixtures for h5forest tests."""

import contextlib
import os
import tempfile
from types import SimpleNamespace
from unittest.mock import Mock, patch

import h5py
import matplotlib
import numpy as np
import pytest
from prompt_toolkit.application.current import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput

# Never use a GUI backend in tests: on Windows the default (TkAgg) objects can
# be garbage collected on a worker thread, crashing the interpreter at exit
matplotlib.use("Agg")


@pytest.fixture(scope="session", autouse=True)
def isolated_config_home(tmp_path_factory):
    """Point h5forest's config at a temporary home for the whole session.

    Without this, tests that build a real H5Forest read and rewrite the
    developer's own ~/.h5forest/config.yaml.
    """
    home = tmp_path_factory.mktemp("home")
    with patch("h5forest.config.Path.home", return_value=home):
        yield home


@pytest.fixture(scope="session", autouse=True)
def matplotlib_window_allowed():
    """Let the (patched) Matplotlib window "open" under the Agg backend."""
    with patch("h5forest.plotting.NON_INTERACTIVE_BACKENDS", set()):
        yield


@pytest.fixture(scope="session", autouse=True)
def ensure_test_fixtures():
    """Ensure test fixture files exist before running tests."""
    fixtures_dir = os.path.join(os.path.dirname(__file__), "fixtures")
    simple_path = os.path.join(fixtures_dir, "simple.h5")

    # Only create fixtures if they don't exist
    if not os.path.exists(simple_path):
        # Import the creation script
        import sys

        sys.path.insert(0, fixtures_dir)
        from create_fixtures import create_all_fixtures

        create_all_fixtures()
        sys.path.pop(0)

    yield


@pytest.fixture
def fixtures_dir():
    """Path to test fixtures directory."""
    return os.path.join(os.path.dirname(__file__), "fixtures")


@pytest.fixture
def simple_h5_file(fixtures_dir):
    """Path to simple test HDF5 file."""
    return os.path.join(fixtures_dir, "simple.h5")


@pytest.fixture
def complex_h5_file(fixtures_dir):
    """Path to complex test HDF5 file."""
    return os.path.join(fixtures_dir, "complex.h5")


@pytest.fixture
def attributes_h5_file(fixtures_dir):
    """Path to attributes test HDF5 file."""
    return os.path.join(fixtures_dir, "attributes.h5")


@pytest.fixture
def empty_h5_file(fixtures_dir):
    """Path to empty test HDF5 file."""
    return os.path.join(fixtures_dir, "empty.h5")


@pytest.fixture
def temp_h5_file():
    """Create a temporary HDF5 file for testing."""
    with tempfile.NamedTemporaryFile(suffix=".h5", delete=False) as tmp:
        filepath = tmp.name

    # Create a basic test file
    with h5py.File(filepath, "w") as f:
        f.attrs["test"] = True
        f.create_dataset("test_data", data=np.arange(10))
        group = f.create_group("test_group")
        group.create_dataset("nested_data", data=np.ones(5))

    yield filepath

    # Cleanup
    if os.path.exists(filepath):
        os.unlink(filepath)


@pytest.fixture(autouse=True)
def outside_tmux(monkeypatch):
    """Run every test as if outside tmux, wherever pytest was started.

    Inside tmux the kitty graphics escapes are wrapped for passthrough,
    which would change what the tests see.
    """
    monkeypatch.delenv("TMUX", raising=False)


@pytest.fixture(autouse=True, scope="function")
def mock_prompt_toolkit_io():
    """
    Fixture to mock prompt_toolkit I/O for all tests.

    This creates a pipe input and dummy output that can be used
    to simulate user input and capture output in tests without
    requiring a real terminal.
    """
    with create_pipe_input() as pipe_input:
        with create_app_session(input=pipe_input, output=DummyOutput()):
            yield pipe_input


@pytest.fixture
def mock_h5py_file():
    """Create a mock h5py File object for unit testing."""
    mock_file = Mock()
    mock_file.attrs = {"title": "Test File"}
    mock_file.keys.return_value = ["group1", "dataset1"]

    # Mock group
    mock_group = Mock()
    mock_group.name = "/group1"
    mock_group.attrs = {"description": "Test Group"}
    mock_group.keys.return_value = ["sub_dataset"]

    # Mock dataset
    mock_dataset = Mock()
    mock_dataset.name = "/dataset1"
    mock_dataset.shape = (100, 50)
    mock_dataset.dtype = np.float64
    mock_dataset.attrs = {"units": "meters"}
    mock_dataset.value = np.random.random((100, 50))

    def mock_getitem(key):
        items = {"group1": mock_group, "dataset1": mock_dataset}
        return items.get(key)

    mock_file.__getitem__ = mock_getitem

    return mock_file


@pytest.fixture
def mock_node_parent():
    """Create a mock parent Node for testing."""
    from h5forest.node import Node

    parent = Mock(spec=Node)
    parent.name = "parent"
    parent.depth = 0
    parent.path = "/parent"
    parent.children = []
    return parent


@pytest.fixture
def sample_numpy_arrays():
    """Provide various numpy arrays for testing."""
    return {
        "integers": np.arange(10),
        "floats": np.random.random(20),
        "matrix": np.random.random((5, 10)),
        "3d_array": np.random.random((3, 4, 5)),
        "strings": np.array(["hello", "world", "test"]),
        "booleans": np.array([True, False, True, False]),
    }


@pytest.fixture(autouse=True)
def reset_h5forest_singleton():
    """Reset the H5Forest singleton instance between tests."""
    from h5forest.h5_forest import H5Forest

    # Clear any existing instance
    if hasattr(H5Forest, "_instance"):
        H5Forest._instance = None

    yield

    # Clear instance after test
    if hasattr(H5Forest, "_instance"):
        H5Forest._instance = None


@pytest.fixture
def mock_terminal_size():
    """Mock terminal size for consistent testing."""
    with patch("h5forest.utils.get_window_size", return_value=(24, 80)):
        yield


@pytest.fixture
def suppress_matplotlib():
    """Suppress matplotlib GUI during tests."""
    import matplotlib

    matplotlib.use("Agg")  # Non-interactive backend
    yield


def add_config_mock(mock_app):
    """Add config mock to a mock app object.

    This helper function adds config mock attributes to make tests
    work with the new configuration system.

    Args:
        mock_app: Mock application object to add config to

    Returns:
        The mock app with config added
    """
    from unittest.mock import MagicMock

    # Default keymap values matching default_config.yaml
    default_keymaps = {
        ("normal_mode", "quit"): "q",
        ("normal_mode", "copy_path"): "c",
        ("normal_mode", "expand_attributes"): "A",
        ("normal_mode", "restore_tree"): "r",
        ("normal_mode", "next_match"): "n",
        ("normal_mode", "prev_match"): "N",
        ("normal_mode", "dismiss_message"): "escape",
        ("normal_mode", "help"): "?",
        ("tree_navigation", "move_up"): "up",
        ("tree_navigation", "move_down"): "down",
        ("tree_navigation", "move_left"): "left",
        ("tree_navigation", "move_right"): "right",
        ("tree_navigation", "expand"): "enter",
        ("tree_navigation", "expand/collapse"): "enter",
        ("jump_mode", "leader"): "g",
        ("jump_mode", "top"): "g",
        ("jump_mode", "bottom"): "G",
        ("jump_mode", "parent"): "p",
        ("jump_mode", "next_sibling"): "n",
        ("jump_mode", "jump_to_key"): "K",
        ("jump_mode", "back"): "[",
        ("jump_mode", "forward"): "]",
        ("dataset_mode", "leader"): "d",
        ("dataset_mode", "view_values"): "v",
        ("dataset_mode", "view_values_range"): "V",
        ("dataset_mode", "close_values"): "c",
        ("dataset_mode", "summary"): "S",
        ("dataset_mode", "export"): "E",
        ("dataset_mode", "copy_snippet"): "C",
        ("window_mode", "leader"): "w",
        ("window_mode", "grow_width"): ">",
        ("window_mode", "shrink_width"): "<",
        ("window_mode", "grow_height"): "+",
        ("window_mode", "shrink_height"): "-",
        ("window_mode", "reset_sizes"): "=",
        ("window_mode", "toggle_info"): "i",
        ("pane_navigation", "focus_tree"): "1",
        ("pane_navigation", "focus_attributes"): "2",
        ("pane_navigation", "focus_values"): "3",
        ("pane_navigation", "focus_plot"): "4",
        ("pane_navigation", "focus_hist"): "5",
        ("pane_navigation", "next_pane"): "tab",
        ("pane_navigation", "prev_pane"): "s-tab",
        ("plot_mode", "leader"): "p",
        ("plot_mode", "edit_config"): "e",
        ("plot_mode", "edit_entry"): "enter",
        ("plot_mode", "select_x"): "x",
        ("plot_mode", "select_y"): "y",
        ("plot_mode", "reset"): "r",
        ("plot_mode", "show_plot"): "p",
        ("plot_mode", "save_plot"): "P",
        ("plot_mode", "show_density"): "D",
        ("hist_mode", "leader"): "H",
        ("hist_mode", "edit_config"): "e",
        ("hist_mode", "edit_entry"): "enter",
        ("hist_mode", "select_data"): "enter",
        ("hist_mode", "select_weights"): "w",
        ("hist_mode", "reset"): "r",
        ("hist_mode", "show_hist"): "h",
        ("hist_mode", "save_hist"): "H",
        ("hist_mode", "add_overlay"): "a",
        ("hist_mode", "clear_overlay"): "c",
        ("search_mode", "leader"): "s",
        ("search_mode", "accept_search"): "enter",
        ("search_mode", "cancel_search"): "c-c",
        ("search_mode", "exit_search"): "escape",
    }

    def get_keymap_side_effect(mode, action):
        """Return default keymap or raise KeyError if not found."""
        key = (mode, action)
        if key in default_keymaps:
            return default_keymaps[key]
        raise KeyError(
            f"Keymap for '{mode}.{action}' not found in mock config."
        )

    mock_app.config = MagicMock()
    mock_app.config.get_keymap = MagicMock(side_effect=get_keymap_side_effect)
    mock_app.config.get_default_keymap = MagicMock(
        side_effect=lambda mode, action: default_keymaps.get((mode, action))
    )
    mock_app.config.is_vim_mode_enabled = MagicMock(return_value=False)
    mock_app.config.always_chunk_datasets = MagicMock(return_value=False)
    mock_app.config.large_dataset_gb = MagicMock(return_value=1.0)

    # State a MagicMock would otherwise report as truthy
    mock_app.flag_in_prompt = False
    mock_app.flag_help_visible = False
    mock_app.flag_plot_view_visible = False
    mock_app.scatter_plotter.busy = False
    mock_app.histogram_plotter.busy = False
    return mock_app


class _InlineThread:
    """Stand-in for threading.Thread that runs its target on start()."""

    def __init__(self, target, daemon=None):
        self.target = target

    def start(self):
        self.target()


_FAKE_THREADING = SimpleNamespace(Thread=_InlineThread)


@contextlib.contextmanager
def inline_range_wait(mock_app):
    """Run after_range's waiter thread and UI hand-off inline."""

    mock_app.call_in_ui.side_effect = lambda f, *a: f(*a)
    with (
        # Replace only this module's view of threading: patching
        # threading.Thread itself would also hit Matplotlib's own threads
        patch(
            "h5forest.bindings.utils.threading",
            SimpleNamespace(Thread=_InlineThread),
        ),
        patch("h5forest.bindings.utils.WaitIndicator"),
    ):
        yield
