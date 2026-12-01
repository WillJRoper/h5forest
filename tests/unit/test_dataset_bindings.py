"""Tests for dataset mode keybindings."""

from unittest.mock import MagicMock, patch

import pytest
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.widgets import Label

from h5forest.bindings.bindings import H5KeyBindings
from h5forest.bindings.dataset_funcs import _leave_dataset_mode


def _init_dataset_bindings(app):
    """Initialize dataset bindings using H5KeyBindings class."""
    bindings = H5KeyBindings(app)
    bindings._init_dataset_bindings()

    # Return list of hotkeys matching old interface
    return [
        bindings.view_values_label,
        bindings.view_range_label,
        bindings.close_values_label,
        bindings.min_max_label,
        bindings.mean_label,
        bindings.std_label,
        bindings.exit_mode_label,
    ]


class TestDatasetBindings:
    """Test cases for dataset mode keybindings."""

    @pytest.fixture
    def mock_app(self):
        """Create a mock H5Forest application for testing."""
        from tests.conftest import add_config_mock

        app = MagicMock()
        app.flag_dataset_mode = True
        app.tree = MagicMock()
        app.current_row = 0
        app.value_title = MagicMock()
        app.value_title.update_title = MagicMock()
        app.values_content = MagicMock()
        app.values_content.text = ""
        app.flag_values_visible = False
        app.return_to_normal_mode = MagicMock()
        app.default_focus = MagicMock()
        app.print = MagicMock()
        app.input = MagicMock()
        app.user_input = ""
        app.kb = KeyBindings()
        app.app = MagicMock()
        app.app.loop = MagicMock()
        # Add config mock
        add_config_mock(app)

        return app

    @pytest.fixture
    def mock_event(self):
        """Create a mock event for testing."""
        return MagicMock()

    @patch("h5forest.h5_forest.H5Forest")
    def test_init_dataset_bindings_returns_hotkeys(
        self, mock_h5forest_class, mock_app
    ):
        """Test that _init_dataset_bindings returns a list of Labels."""
        mock_h5forest_class.return_value = mock_app

        hot_keys = _init_dataset_bindings(mock_app)
        assert isinstance(hot_keys, list)
        assert len(hot_keys) == 7
        for item in hot_keys:
            assert isinstance(item, Label)

    @patch("h5forest.h5_forest.H5Forest")
    def test_show_values(self, mock_h5forest_class, mock_app, mock_event):
        """Test showing dataset values."""
        mock_h5forest_class.return_value = mock_app
        _init_dataset_bindings(mock_app)
        node = MagicMock()
        node.is_group = False
        node.path = "/dataset"
        node.get_value_text = MagicMock(return_value="value text")
        mock_app.tree.get_current_node = MagicMock(return_value=node)
        bindings = [
            b
            for b in mock_app.kb.bindings
            if b.keys == ("v",) and b.filter is not None
        ]
        handler = bindings[0].handler
        handler(mock_event)
        assert mock_app.values_content.text == "value text"
        assert mock_app.flag_values_visible is True
        mock_app.value_title.update_title.assert_called_once()

    @patch("h5forest.h5_forest.H5Forest")
    def test_show_values_with_group(
        self, mock_h5forest_class, mock_app, mock_event
    ):
        """Test showing values with group node (should fail)."""
        mock_h5forest_class.return_value = mock_app
        _init_dataset_bindings(mock_app)
        node = MagicMock()
        node.is_group = True
        node.path = "/group"
        mock_app.tree.get_current_node = MagicMock(return_value=node)
        bindings = [
            b
            for b in mock_app.kb.bindings
            if b.keys == ("v",) and b.filter is not None
        ]
        handler = bindings[0].handler
        handler(mock_event)
        mock_app.print.assert_called_once_with("/group is not a Dataset")

    @patch("h5forest.h5_forest.H5Forest")
    def test_show_values_empty_text(
        self, mock_h5forest_class, mock_app, mock_event
    ):
        """Test showing values when text is empty."""
        mock_h5forest_class.return_value = mock_app
        _init_dataset_bindings(mock_app)
        node = MagicMock()
        node.is_group = False
        node.get_value_text = MagicMock(return_value="")
        mock_app.tree.get_current_node = MagicMock(return_value=node)
        bindings = [
            b
            for b in mock_app.kb.bindings
            if b.keys == ("v",) and b.filter is not None
        ]
        handler = bindings[0].handler
        handler(mock_event)
        assert mock_app.flag_values_visible is False

    @patch("h5forest.h5_forest.H5Forest")
    def test_show_values_in_range(
        self, mock_h5forest_class, mock_app, mock_event
    ):
        """Test showing values in a range."""
        mock_h5forest_class.return_value = mock_app
        _init_dataset_bindings(mock_app)
        node = MagicMock()
        node.is_group = False
        node.path = "/dataset"
        node.shape = (100,)
        node.get_value_text = MagicMock(return_value="range values")
        mock_app.tree.get_current_node = MagicMock(return_value=node)
        bindings = [
            b
            for b in mock_app.kb.bindings
            if b.keys == ("V",) and b.filter is not None
        ]
        handler = bindings[0].handler
        handler(mock_event)
        mock_app.input.assert_called_once()
        callback = mock_app.input.call_args[0][1]
        mock_app.user_input = "10 - 20"
        callback()
        node.get_value_text.assert_called_once_with(index=(slice(10, 20),))
        assert mock_app.values_content.text == "range values"

    @patch("h5forest.h5_forest.H5Forest")
    def test_show_values_in_range_numpy_syntax(
        self, mock_h5forest_class, mock_app, mock_event
    ):
        """Numpy-style index expressions are parsed and passed through."""
        mock_h5forest_class.return_value = mock_app
        _init_dataset_bindings(mock_app)
        node = MagicMock()
        node.is_group = False
        node.path = "/dataset"
        node.shape = (300, 4)
        node.get_value_text = MagicMock(return_value="values")
        mock_app.tree.get_current_node = MagicMock(return_value=node)
        bindings = [
            b
            for b in mock_app.kb.bindings
            if b.keys == ("V",) and b.filter is not None
        ]
        bindings[0].handler(mock_event)
        callback = mock_app.input.call_args[0][1]
        mock_app.user_input = "[100:200, 0]"
        callback()
        node.get_value_text.assert_called_once_with(index=(slice(100, 200), 0))
        assert mock_app.flag_values_visible is True

    @patch("h5forest.h5_forest.H5Forest")
    def test_show_values_in_range_invalid_input(
        self, mock_h5forest_class, mock_app, mock_event
    ):
        """Test showing values in range with invalid input."""
        mock_h5forest_class.return_value = mock_app
        _init_dataset_bindings(mock_app)
        node = MagicMock()
        node.is_group = False
        node.shape = (100,)
        mock_app.tree.get_current_node = MagicMock(return_value=node)
        bindings = [
            b
            for b in mock_app.kb.bindings
            if b.keys == ("V",) and b.filter is not None
        ]
        handler = bindings[0].handler
        handler(mock_event)
        callback = mock_app.input.call_args[0][1]
        mock_app.user_input = "invalid"
        callback()
        mock_app.print.assert_called_once_with(
            "Invalid index (invalid): 'invalid' is not an integer"
        )
        mock_app.default_focus.assert_called_once()
        mock_app.return_to_normal_mode.assert_called_once()
        node.get_value_text.assert_not_called()

    @patch("h5forest.h5_forest.H5Forest")
    def test_show_values_in_range_with_group(
        self, mock_h5forest_class, mock_app, mock_event
    ):
        """Test showing values in range with group node (should fail)."""
        mock_h5forest_class.return_value = mock_app
        _init_dataset_bindings(mock_app)
        node = MagicMock()
        node.is_group = True
        node.path = "/group"
        mock_app.tree.get_current_node = MagicMock(return_value=node)
        bindings = [
            b
            for b in mock_app.kb.bindings
            if b.keys == ("V",) and b.filter is not None
        ]
        handler = bindings[0].handler
        handler(mock_event)
        mock_app.print.assert_called_once_with("/group is not a Dataset")
        mock_app.input.assert_not_called()

    @patch("h5forest.h5_forest.H5Forest")
    def test_show_values_in_range_empty_text(
        self, mock_h5forest_class, mock_app, mock_event
    ):
        """Test showing values in range when text is empty."""
        mock_h5forest_class.return_value = mock_app
        _init_dataset_bindings(mock_app)
        node = MagicMock()
        node.is_group = False
        node.path = "/dataset"
        node.shape = (100,)
        node.get_value_text = MagicMock(return_value="")
        mock_app.tree.get_current_node = MagicMock(return_value=node)
        bindings = [
            b
            for b in mock_app.kb.bindings
            if b.keys == ("V",) and b.filter is not None
        ]
        handler = bindings[0].handler
        handler(mock_event)
        callback = mock_app.input.call_args[0][1]
        mock_app.user_input = "10 - 20"
        callback()
        node.get_value_text.assert_called_once_with(index=(slice(10, 20),))
        # Should return early without setting flag_values_visible
        assert mock_app.flag_values_visible is False

    @patch("h5forest.h5_forest.H5Forest")
    def test_close_values(self, mock_h5forest_class, mock_app, mock_event):
        """Test closing value pane."""
        mock_h5forest_class.return_value = mock_app
        _init_dataset_bindings(mock_app)
        mock_app.flag_values_visible = True
        mock_app.values_content.text = "some values"
        bindings = [
            b
            for b in mock_app.kb.bindings
            if b.keys == ("c",) and b.filter is not None
        ]
        handler = bindings[0].handler
        handler(mock_event)
        assert mock_app.flag_values_visible is False
        assert mock_app.values_content.text == ""
        mock_app.return_to_normal_mode.assert_called_once()

    @patch("h5forest.h5_forest.H5Forest")
    @patch("h5forest.bindings.dataset_funcs.prompt_for_dataset_operation")
    @patch("threading.Thread")
    def test_minimum_maximum(
        self,
        mock_thread,
        mock_prompt,
        mock_h5forest_class,
        mock_app,
        mock_event,
    ):
        """Test getting minimum and maximum values."""
        mock_h5forest_class.return_value = mock_app
        # Make the prompt call the callback immediately
        mock_prompt.side_effect = lambda app, node, callback: callback(
            use_chunks=False
        )

        _init_dataset_bindings(mock_app)
        node = MagicMock()
        node.is_group = False
        node.dtype.names = None  # not compound
        node.dtype.kind = "f"
        node.path = "/dataset"
        node.get_min_max = MagicMock(return_value=(0, 100))
        mock_app.tree.get_current_node = MagicMock(return_value=node)
        bindings = [
            b
            for b in mock_app.kb.bindings
            if b.keys == ("m",) and b.filter is not None
        ]
        handler = bindings[0].handler
        handler(mock_event)
        mock_thread.assert_called_once()
        assert mock_thread.call_args[1]["daemon"] is True
        # Call the thread function to test it
        thread_func = mock_thread.call_args[1]["target"]
        thread_func()
        mock_app.call_in_ui.assert_called_once_with(
            _leave_dataset_mode, mock_app
        )
        mock_app.print.assert_called_once()

    @patch("h5forest.h5_forest.H5Forest")
    def test_minimum_maximum_with_group(
        self, mock_h5forest_class, mock_app, mock_event
    ):
        """Test min/max with group node (should fail)."""
        mock_h5forest_class.return_value = mock_app
        _init_dataset_bindings(mock_app)
        node = MagicMock()
        node.is_group = True
        node.path = "/group"
        mock_app.tree.get_current_node = MagicMock(return_value=node)
        bindings = [
            b
            for b in mock_app.kb.bindings
            if b.keys == ("m",) and b.filter is not None
        ]
        handler = bindings[0].handler
        handler(mock_event)
        mock_app.print.assert_called_once_with("/group is not a Dataset")

    @patch("h5forest.h5_forest.H5Forest")
    @patch("h5forest.bindings.dataset_funcs.prompt_for_dataset_operation")
    @patch("threading.Thread")
    def test_mean(
        self,
        mock_thread,
        mock_prompt,
        mock_h5forest_class,
        mock_app,
        mock_event,
    ):
        """Test getting mean value."""
        mock_h5forest_class.return_value = mock_app
        # Make the prompt call the callback immediately
        mock_prompt.side_effect = lambda app, node, callback: callback(
            use_chunks=False
        )

        _init_dataset_bindings(mock_app)
        node = MagicMock()
        node.is_group = False
        node.dtype.names = None  # not compound
        node.dtype.kind = "f"
        node.path = "/dataset"
        node.get_mean = MagicMock(return_value=50.0)
        mock_app.tree.get_current_node = MagicMock(return_value=node)
        bindings = [
            b
            for b in mock_app.kb.bindings
            if b.keys == ("M",) and b.filter is not None
        ]
        handler = bindings[0].handler
        handler(mock_event)
        mock_thread.assert_called_once()
        # Call the thread function
        thread_func = mock_thread.call_args[1]["target"]
        thread_func()
        mock_app.call_in_ui.assert_called_once_with(
            _leave_dataset_mode, mock_app
        )
        mock_app.print.assert_called_once()

    @patch("h5forest.h5_forest.H5Forest")
    def test_mean_with_group(self, mock_h5forest_class, mock_app, mock_event):
        """Test mean with group node (should fail)."""
        mock_h5forest_class.return_value = mock_app
        _init_dataset_bindings(mock_app)
        node = MagicMock()
        node.is_group = True
        node.path = "/group"
        mock_app.tree.get_current_node = MagicMock(return_value=node)
        bindings = [
            b
            for b in mock_app.kb.bindings
            if b.keys == ("M",) and b.filter is not None
        ]
        handler = bindings[0].handler
        handler(mock_event)
        mock_app.print.assert_called_once_with("/group is not a Dataset")

    @patch("h5forest.h5_forest.H5Forest")
    @patch("h5forest.bindings.dataset_funcs.prompt_for_dataset_operation")
    @patch("threading.Thread")
    def test_std(
        self,
        mock_thread,
        mock_prompt,
        mock_h5forest_class,
        mock_app,
        mock_event,
    ):
        """Test getting standard deviation."""
        mock_h5forest_class.return_value = mock_app
        # Make the prompt call the callback immediately
        mock_prompt.side_effect = lambda app, node, callback: callback(
            use_chunks=False
        )

        _init_dataset_bindings(mock_app)
        node = MagicMock()
        node.is_group = False
        node.dtype.names = None  # not compound
        node.dtype.kind = "f"
        node.path = "/dataset"
        node.get_std = MagicMock(return_value=15.0)
        mock_app.tree.get_current_node = MagicMock(return_value=node)
        bindings = [
            b
            for b in mock_app.kb.bindings
            if b.keys == ("s",) and b.filter is not None
        ]
        handler = bindings[0].handler
        handler(mock_event)
        mock_thread.assert_called_once()
        # Call the thread function
        thread_func = mock_thread.call_args[1]["target"]
        thread_func()
        mock_app.call_in_ui.assert_called_once_with(
            _leave_dataset_mode, mock_app
        )
        mock_app.print.assert_called_once()

    @patch("h5forest.h5_forest.H5Forest")
    def test_std_with_group(self, mock_h5forest_class, mock_app, mock_event):
        """Test std with group node (should fail)."""
        mock_h5forest_class.return_value = mock_app
        _init_dataset_bindings(mock_app)
        node = MagicMock()
        node.is_group = True
        node.path = "/group"
        mock_app.tree.get_current_node = MagicMock(return_value=node)
        bindings = [
            b
            for b in mock_app.kb.bindings
            if b.keys == ("s",) and b.filter is not None
        ]
        handler = bindings[0].handler
        handler(mock_event)
        mock_app.print.assert_called_once_with("/group is not a Dataset")

    @patch("h5forest.h5_forest.H5Forest")
    def test_all_keys_bound(self, mock_h5forest_class, mock_app):
        """Test that all expected keys are bound."""
        mock_h5forest_class.return_value = mock_app
        _init_dataset_bindings(mock_app)
        for key in ["v", "V", "c", "m", "M", "s", "S"]:
            bindings = [b for b in mock_app.kb.bindings if key in str(b.keys)]
            assert len(bindings) > 0, f"Key '{key}' not bound"


def test_late_statistic_leaves_other_modes_alone():
    """A result arriving after the user moved on does not reset the mode."""
    app = MagicMock()
    app._flag_dataset_mode = False
    _leave_dataset_mode(app)
    app.return_to_normal_mode.assert_not_called()

    app._flag_dataset_mode = True
    _leave_dataset_mode(app)
    app.return_to_normal_mode.assert_called_once()
