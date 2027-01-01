"""Unit tests for h5forest.h5_forest module - H5Forest main application."""

import os
import threading
import time
from unittest.mock import MagicMock, Mock, patch

import pytest
from prompt_toolkit.document import Document
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.mouse_events import MouseEventType


@pytest.fixture(autouse=True)
def mock_window_size():
    """Mock get_window_size for all tests in this module."""
    with patch("h5forest.h5_forest.get_window_size", return_value=(24, 80)):
        yield


class TestH5ForestSingleton:
    """Test H5Forest singleton pattern."""

    def test_singleton_creates_single_instance(self, temp_h5_file):
        """Test that H5Forest implements singleton pattern."""
        from h5forest.h5_forest import H5Forest

        # Create first instance
        app1 = H5Forest(temp_h5_file)
        # Create second instance
        app2 = H5Forest(temp_h5_file)

        # Should be the same instance
        assert app1 is app2

    def test_singleton_only_initializes_once(self, temp_h5_file):
        """Test that singleton only calls _init once."""
        from h5forest.h5_forest import H5Forest

        with patch.object(H5Forest, "_init") as mock_init:
            # Create first instance
            H5Forest(temp_h5_file)
            # Create second instance
            H5Forest(temp_h5_file)

            # _init should only be called once
            assert mock_init.call_count == 1


class TestH5ForestInitialization:
    """Test H5Forest initialization."""

    def test_init_creates_tree(self, temp_h5_file):
        """Test that initialization creates a Tree object."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        assert app.tree is not None
        assert hasattr(app.tree, "root")

    def test_init_creates_tree_processor(self, temp_h5_file):
        """Test that initialization creates a TreeProcessor."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        assert app.tree_processor is not None
        assert app.tree_processor.tree == app.tree

    def test_init_sets_flags(self, temp_h5_file):
        """Test that initialization sets all flags correctly."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        # Check all flags are set
        assert app.flag_values_visible is False
        assert app.flag_progress_bar is False
        assert app.flag_expanded_attrs is False
        assert app._flag_normal_mode is True
        assert app._flag_jump_mode is False
        assert app._flag_dataset_mode is False
        assert app._flag_window_mode is False
        assert app._flag_plotting_mode is False
        assert app._flag_hist_mode is False
        assert app._flag_search_mode is False

    def test_init_creates_keybindings(self, temp_h5_file):
        """Test that initialization creates KeyBindings."""
        from h5forest.bindings.bindings import H5KeyBindings
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        assert isinstance(app.kb, KeyBindings)
        assert hasattr(app, "bindings")
        assert isinstance(app.bindings, H5KeyBindings)
        assert app.bindings.get_current_hotkeys() is not None

    def test_init_creates_plotters(self, temp_h5_file):
        """Test that initialization creates plotter objects."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        assert app.scatter_plotter is not None
        assert app.histogram_plotter is not None

    def test_init_passes_density_config(self, temp_h5_file):
        """Test the density plotting section reaches the scatter plotter."""
        from h5forest.config import ConfigManager
        from h5forest.h5_forest import H5Forest

        options = ConfigManager.get_plotting_options

        def fake(self, section):
            if section == "density":
                return {"bins": 7, "log_color": False, "colormap": "magma"}
            return options(self, section)

        with patch.object(ConfigManager, "get_plotting_options", fake):
            app = H5Forest(temp_h5_file)

        assert app.scatter_plotter.density_config["bins"] == 7
        assert app.scatter_plotter.density_config["colormap"] == "magma"

    def test_init_creates_text_areas(self, temp_h5_file):
        """Test that initialization creates all text areas."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        assert app.tree_buffer is not None
        assert app.tree_content is not None
        assert app.metadata_content is not None
        assert app.attributes_content is not None
        assert app.values_content is not None
        assert app.mini_buffer_content is not None
        assert app.progress_bar_content is not None
        assert app.plot_content is not None
        assert app.hist_content is not None

    def test_init_creates_frames(self, temp_h5_file):
        """Test that initialization creates all frames."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        assert app.tree_frame is not None
        assert app.metadata_frame is not None
        assert app.attrs_frame is not None
        assert app.values_frame is not None
        assert app.plot_frame is not None
        assert app.hist_frame is not None

    @pytest.mark.parametrize(
        "rows, expected", [(12, 4), (24, 6), (40, 10), (100, 10)]
    )
    def test_info_panels_scale_with_terminal_height(
        self, temp_h5_file, rows, expected
    ):
        """Metadata and attributes take a quarter of the terminal height,
        clamped to 4-10 rows."""
        from prompt_toolkit.layout.containers import to_container

        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        with patch(
            "h5forest.h5_forest.get_window_size", return_value=(rows, 250)
        ):
            for frame in (app.metadata_frame, app.attrs_frame):
                height = to_container(frame).preferred_height(40, 100)
                assert height.preferred == expected

    def test_init_creates_application(self, temp_h5_file):
        """Test that initialization creates Application object."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        assert app.app is not None
        assert app.layout is not None

    def test_prev_row_initialized_to_none(self, temp_h5_file):
        """Test that prev_row is initialized to None."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        assert app.prev_row is None

    def test_user_input_initialized_to_none(self, temp_h5_file):
        """Test that user_input is initialized to None."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        assert app.user_input is None


class TestH5ForestRun:
    """Test H5Forest run method."""

    def test_run_calls_app_run(self, temp_h5_file):
        """Test that run method calls app.run()."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app.app.run = MagicMock()

        app.run()

        app.app.run.assert_called_once()


class TestH5ForestProperties:
    """Test H5Forest property methods."""

    def test_current_row_property(self, temp_h5_file):
        """Test current_row property."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        # Create simple text: "a\nb\nc" (3 rows)
        # Row 0: "a" (position 0)
        # Row 1: "b" (position 2, after "a\n")
        # Row 2: "c" (position 4, after "a\nb\n")
        text = "a\nb\nc"
        # Position cursor at row 2 (position 4)
        doc = Document(text, cursor_position=4)
        app.tree_buffer.set_document(doc, bypass_readonly=True)

        assert app.current_row == 2

    def test_current_column_property(self, temp_h5_file):
        """Test current_column property."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        # Set cursor at column 10 of first line
        text = "0123456789ABCDEFGHIJ"
        doc = Document(text, cursor_position=10)
        app.tree_buffer.set_document(doc, bypass_readonly=True)

        assert app.current_column == 10

    def test_current_position_property(self, temp_h5_file):
        """Test current_position property."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        # Set cursor at position 100
        text = "x" * 200
        doc = Document(text, cursor_position=100)
        app.tree_buffer.set_document(doc, bypass_readonly=True)

        assert app.current_position == 100

    def test_current_column_property_with_multiline(self, temp_h5_file):
        """Test current_column property with multiline text.

        Covers lines 266-271.
        """
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        # Create multiline text and position cursor at a specific column
        text = "First line here\nSecond line with more text\nThird line"
        # Position cursor at column 5 of second line
        # (after "First line here\n")
        cursor_pos = len("First line here\n") + 5
        doc = Document(text, cursor_position=cursor_pos)
        app.tree_buffer.set_document(doc, bypass_readonly=True)

        # Access the property - this should execute lines 266-271
        column = app.current_column

        # Verify the column is correct
        assert column == 5

        # Also verify the document was accessed correctly
        assert app.tree_buffer.document.cursor_position_col == column

    def test_current_position_property_with_multiline(self, temp_h5_file):
        """Test current_position property to cover line 281."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        # Create multiline text and position cursor
        text = "Line 1\nLine 2\nLine 3"
        cursor_pos = len("Line 1\nLine ")
        doc = Document(text, cursor_position=cursor_pos)
        app.tree_buffer.set_document(doc, bypass_readonly=True)

        # Access the property - this should execute line 281
        position = app.current_position

        # Verify the position is correct
        assert position == cursor_pos
        assert position == app.tree_buffer.document.cursor_position

    def test_flag_normal_mode_property_true(self, temp_h5_file):
        """Test flag_normal_mode property when mini buffer not focused."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app._flag_normal_mode = True
        app.app.layout.has_focus = MagicMock(return_value=False)

        assert app.flag_normal_mode is True

    def test_flag_normal_mode_property_false_when_focused(self, temp_h5_file):
        """Test flag_normal_mode property when mini buffer is focused."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app._flag_normal_mode = True
        app.app.layout.has_focus = MagicMock(return_value=True)

        assert app.flag_normal_mode is False

    def test_flag_jump_mode_property_true(self, temp_h5_file):
        """Test flag_jump_mode property when mini buffer not focused."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app._flag_jump_mode = True
        app.app.layout.has_focus = MagicMock(return_value=False)

        assert app.flag_jump_mode is True

    def test_flag_jump_mode_property_false_when_focused(self, temp_h5_file):
        """Test flag_jump_mode property when mini buffer is focused."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app._flag_jump_mode = True
        app.app.layout.has_focus = MagicMock(return_value=True)

        assert app.flag_jump_mode is False

    def test_flag_dataset_mode_property_true(self, temp_h5_file):
        """Test flag_dataset_mode property when mini buffer not focused."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app._flag_dataset_mode = True
        app.app.layout.has_focus = MagicMock(return_value=False)

        assert app.flag_dataset_mode is True

    def test_flag_dataset_mode_property_false_when_focused(self, temp_h5_file):
        """Test flag_dataset_mode property when mini buffer is focused."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app._flag_dataset_mode = True
        app.app.layout.has_focus = MagicMock(return_value=True)

        assert app.flag_dataset_mode is False

    def test_flag_window_mode_property_true(self, temp_h5_file):
        """Test flag_window_mode property when mini buffer not focused."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app._flag_window_mode = True
        app.app.layout.has_focus = MagicMock(return_value=False)

        assert app.flag_window_mode is True

    def test_flag_window_mode_property_false_when_focused(self, temp_h5_file):
        """Test flag_window_mode property when mini buffer is focused."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app._flag_window_mode = True
        app.app.layout.has_focus = MagicMock(return_value=True)

        assert app.flag_window_mode is False

    def test_flag_plotting_mode_property_true(self, temp_h5_file):
        """Test flag_plotting_mode property when mini buffer not focused."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app._flag_plotting_mode = True
        app.app.layout.has_focus = MagicMock(return_value=False)

        assert app.flag_plotting_mode is True

    def test_flag_plotting_mode_property_false_when_focused(
        self, temp_h5_file
    ):
        """Test flag_plotting_mode property when mini buffer is focused."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app._flag_plotting_mode = True
        app.app.layout.has_focus = MagicMock(return_value=True)

        assert app.flag_plotting_mode is False

    def test_flag_hist_mode_property_true(self, temp_h5_file):
        """Test flag_hist_mode property when mini buffer not focused."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app._flag_hist_mode = True
        app.app.layout.has_focus = MagicMock(return_value=False)

        assert app.flag_hist_mode is True

    def test_flag_hist_mode_property_false_when_focused(self, temp_h5_file):
        """Test flag_hist_mode property when mini buffer is focused."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app._flag_hist_mode = True
        app.app.layout.has_focus = MagicMock(return_value=True)

        assert app.flag_hist_mode is False

    def test_flag_search_mode_property_true(self, temp_h5_file):
        """Test flag_search_mode property when search buffer is focused."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app._flag_search_mode = True
        app.app.layout.has_focus = MagicMock(return_value=True)

        assert app.flag_search_mode is True

    def test_flag_search_mode_property_false_when_not_focused(
        self, temp_h5_file
    ):
        """Test flag_search_mode property when search buffer not focused."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app._flag_search_mode = True
        app.app.layout.has_focus = MagicMock(return_value=False)

        assert app.flag_search_mode is False


class TestH5ForestModeManagement:
    """Test H5Forest mode management."""

    def test_return_to_normal_mode(self, temp_h5_file):
        """Test return_to_normal_mode resets all flags."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        # Set some flags to non-normal state
        app._flag_normal_mode = False
        app._flag_jump_mode = True
        app._flag_dataset_mode = True
        app._flag_window_mode = True
        app._flag_plotting_mode = True
        app._flag_hist_mode = True
        app._flag_search_mode = True

        # Return to normal mode
        app.return_to_normal_mode()

        # Check all flags reset
        assert app._flag_normal_mode is True
        assert app._flag_jump_mode is False
        assert app._flag_dataset_mode is False
        assert app._flag_window_mode is False
        assert app._flag_plotting_mode is False
        assert app._flag_hist_mode is False
        assert app._flag_search_mode is False


class TestH5ForestCursorOperations:
    """Test H5Forest cursor operations."""

    def test_set_cursor_position(self, temp_h5_file):
        """Test set_cursor_position updates cursor."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        text = "line1\nline2\nline3"
        new_pos = 10

        app.set_cursor_position(text, new_pos)

        # Verify document was updated
        assert app.tree_buffer.document.text == text
        assert app.tree_buffer.document.cursor_position == new_pos

    def test_cursor_moved_action_successful(self, temp_h5_file):
        """Test cursor_moved_action when node exists."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        # Use the actual tree nodes that were created
        if len(app.tree.nodes_by_row) > 0:
            # Create mock event
            mock_event = Mock()

            # The cursor starts at row 0, so cursor_moved_action should work

            # Call cursor_moved_action
            app.cursor_moved_action(mock_event)

            # Metadata should still be set (might be same as initial)
            assert app.metadata_content.text is not None
            assert app.attributes_content.text is not None

    def test_cursor_moved_action_index_error(self, temp_h5_file):
        """Test cursor_moved_action when IndexError occurs."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        # Mock tree to raise IndexError
        app.tree.get_current_node = MagicMock(side_effect=IndexError)
        app.tree.tree_text = "line1\nline2\nline3"
        app.tree.tree_text_split = ["line1", "line2", "line3"]
        # Mock the height property
        with patch.object(
            type(app.tree),
            "height",
            new_callable=lambda: property(lambda self: 3),
        ):
            # Mock set_cursor_position
            app.set_cursor_position = MagicMock()

            # Create mock event
            mock_event = Mock()

            # Call cursor_moved_action
            app.cursor_moved_action(mock_event)

            # The cursor goes to the start of the last row, whose move
            # handler fills the panels (so they are not cleared here)
            app.set_cursor_position.assert_called_once_with(
                app.tree.tree_text, new_cursor_pos=12
            )
            assert app.metadata_content.text != ""


class TestH5ForestLayout:
    """Test H5Forest layout functionality."""

    def test_layout_with_values_visible(self, temp_h5_file):
        """Test layout when values are visible."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        # Enable values and trigger layout rebuild
        app.flag_values_visible = True
        app._init_layout()

        # Verify layout still exists
        assert app.layout is not None
        assert app.tree_frame is not None
        assert app.values_frame is not None

    def test_layout_with_plotting_mode(self, temp_h5_file):
        """Test layout when plotting mode is active."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        # Enable plotting mode and trigger layout rebuild
        app._flag_plotting_mode = True
        app._init_layout()

        # Verify layout components exist
        assert app.layout is not None
        assert app.plot_frame is not None

    def test_layout_with_scatter_plot(self, temp_h5_file):
        """Test layout when scatter plot exists."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        # Add data to scatter plotter and rebuild layout
        app.scatter_plotter.x_data = [1, 2, 3]
        app.scatter_plotter.y_data = [1, 2, 3]
        app._init_layout()

        # Verify scatter plotter exists and has the attributes
        assert hasattr(app.scatter_plotter, "x_data")
        assert hasattr(app.scatter_plotter, "y_data")

    def test_layout_with_hist_mode(self, temp_h5_file):
        """Test layout when histogram mode is active."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        # Enable hist mode and trigger layout rebuild
        app._flag_hist_mode = True
        app._init_layout()

        # Verify layout components exist
        assert app.layout is not None
        assert app.hist_frame is not None

    def test_layout_with_histogram(self, temp_h5_file):
        """Test layout when histogram exists."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        # Verify histogram plotter exists
        assert app.histogram_plotter is not None

    def test_layout_with_expanded_attrs(self, temp_h5_file):
        """Test layout when attributes are expanded."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        # Enable expanded attrs and trigger layout rebuild
        app.flag_expanded_attrs = True
        app._init_layout()

        # Verify layout components exist
        assert app.layout is not None
        assert app.expanded_attrs_frame is not None

    def test_tree_width_calculation(self, temp_h5_file):
        """Test tree_width closure with different visibility flags."""
        from unittest.mock import patch

        from h5forest.h5_forest import H5Forest

        # Mock get_window_size to return known values
        with patch("h5forest.h5_forest.get_window_size") as mock_size:
            mock_size.return_value = (20, 40)  # 20 rows, 40 columns

            # Test with flag_values_visible
            app = H5Forest(temp_h5_file)
            app.flag_values_visible = True
            app._init_layout()
            # Width function is stored in container
            width_func = app.tree_frame.container.width
            assert callable(width_func)
            width = width_func()
            assert width == 20  # 40 columns // 2

            # Test with flag_plotting_mode (property accessor)
            app = H5Forest(temp_h5_file)
            app._flag_plotting_mode = True
            app._init_layout()
            width_func = app.tree_frame.container.width
            assert callable(width_func)
            width = width_func()
            assert width == 20

            # Test with scatter_plotter having data (len > 0)
            app = H5Forest(temp_h5_file)
            app.scatter_plotter.plot_params = {"x": "test"}
            app._init_layout()
            width_func = app.tree_frame.container.width
            assert callable(width_func)
            width = width_func()
            assert width == 20

            # Test with flag_hist_mode (property accessor)
            app = H5Forest(temp_h5_file)
            app._flag_hist_mode = True
            app._init_layout()
            width_func = app.tree_frame.container.width
            assert callable(width_func)
            width = width_func()
            assert width == 20

            # Test with histogram_plotter having data
            app = H5Forest(temp_h5_file)
            app.histogram_plotter.plot_params = {"data": "test"}
            app._init_layout()
            width_func = app.tree_frame.container.width
            assert callable(width_func)
            width = width_func()
            assert width == 20

            # Test with flag_expanded_attrs
            app = H5Forest(temp_h5_file)
            app.flag_expanded_attrs = True
            app._init_layout()
            width_func = app.tree_frame.container.width
            assert callable(width_func)
            width = width_func()
            assert width == 20

            # Test default case (all flags false, full width)
            app = H5Forest(temp_h5_file)
            # Don't set flags - they should default to False
            app._init_layout()
            width_func = app.tree_frame.container.width
            assert callable(width_func)
            width = width_func()
            # Should be full width when no split conditions are met
            assert width >= 20  # At least half width

    def test_tree_width_calculation_with_mocked_layout(self, temp_h5_file):
        """Test tree_width function branches with properly mocked layout.

        This test ensures all elif branches are covered by mocking the
        app.layout.has_focus() method so that flag properties work correctly.
        """
        from unittest.mock import MagicMock, patch

        from h5forest.h5_forest import H5Forest

        # Mock get_window_size to return known values
        with patch("h5forest.h5_forest.get_window_size") as mock_size:
            mock_size.return_value = (20, 40)  # 20 rows, 40 columns

            # Test elif branch for flag_plotting_mode
            app = H5Forest(temp_h5_file)
            app._flag_plotting_mode = True
            # Mock layout.has_focus to return False so property returns True
            app.app.layout.has_focus = MagicMock(return_value=False)
            app._init_layout()
            width_func = app.tree_frame.container.width
            width = width_func()
            assert width == 20  # Should be half width

            # Test elif branch for flag_hist_mode
            app = H5Forest(temp_h5_file)
            # Ensure all earlier flags are False
            app.flag_values_visible = False
            app._flag_plotting_mode = False
            app.scatter_plotter.plot_params = {}  # Ensure empty
            app._flag_hist_mode = True
            app.app.layout.has_focus = MagicMock(return_value=False)
            app._init_layout()
            width_func = app.tree_frame.container.width
            width = width_func()
            assert width == 20  # Should be half width

            # Test elif branch for flag_expanded_attrs
            app = H5Forest(temp_h5_file)
            # Ensure all earlier flags are False
            app.flag_values_visible = False
            app._flag_plotting_mode = False
            app._flag_hist_mode = False
            app.scatter_plotter.plot_params = {}
            app.histogram_plotter.plot_params = {}
            app.flag_expanded_attrs = True
            app.app.layout.has_focus = MagicMock(return_value=False)
            app._init_layout()
            width_func = app.tree_frame.container.width
            width = width_func()
            assert width == 20  # Should be half width

            # Test else branch (all flags False)
            app = H5Forest(temp_h5_file)
            # Explicitly ensure all flags are False
            app.flag_values_visible = False
            app._flag_plotting_mode = False
            app._flag_hist_mode = False
            app.flag_expanded_attrs = False
            app.scatter_plotter.plot_params = {}
            app.histogram_plotter.plot_params = {}
            app.app.layout.has_focus = MagicMock(return_value=False)
            app._init_layout()
            width_func = app.tree_frame.container.width
            width = width_func()
            assert width == 40  # Should be full width


class TestH5ForestPrintAndInput:
    """Test H5Forest print and input methods."""

    def test_print_single_string(self, temp_h5_file):
        """Test print with a single string argument."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app.app.invalidate = MagicMock()

        app.print("Hello, World!")

        assert app.mini_buffer_content.text == "Hello, World!"
        app.app.invalidate.assert_called_once()

    def test_print_multiple_args(self, temp_h5_file):
        """Test print joins multiple arguments with spaces."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app.app.invalidate = MagicMock()

        app.print("Hello", "World", 123)

        assert app.mini_buffer_content.text == "Hello World 123"

    def test_message_persists_until_dismissed(self, temp_h5_file):
        """Test messages stay visible until the dismiss key is pressed."""
        from h5forest.bindings.normal_funcs import dismiss_message
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app.app.invalidate = MagicMock()

        app.print("Important result")
        time.sleep(0.1)
        assert app.mini_buffer_content.text == "Important result"
        assert app.bindings.filter_message_shown()

        dismiss_message(MagicMock())

        assert app.mini_buffer_content.text == ""
        assert not app.bindings.filter_message_shown()

    def test_input_setup(self, temp_h5_file):
        """Test input method sets up correctly."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app.shift_focus = MagicMock()
        app.app.invalidate = MagicMock()

        # Store current focus

        # Mock callback
        callback = MagicMock()

        # Call input
        app.input("Enter value:", callback, mini_buffer_text="default")

        # Verify setup
        assert app.user_input is None
        assert app.input_buffer_content.text == "Enter value:"
        assert app.mini_buffer_content.document.text == "default"
        assert app.mini_buffer_content.document.cursor_position == len(
            "default"
        )
        app.shift_focus.assert_called_once_with(app.mini_buffer_content)

    def test_input_on_enter(self, temp_h5_file):
        """Test input method setup."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        # Count bindings before
        initial_bindings = len(app.kb.bindings)

        # Create a simple callback
        def test_callback():
            pass

        # Set up input - this should add enter and escape bindings
        app.input("Test:", test_callback)

        # Should have added bindings (2: enter and escape)
        assert len(app.kb.bindings) >= initial_bindings + 2

        # Verify input was set up
        assert app.input_buffer_content.text == "Test:"
        assert app.user_input is None

    def test_input_callback_execution(self, temp_h5_file):
        """Test that input callback is executed on enter."""

        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        # Track if callback was called
        callback_executed = []

        def test_callback():
            callback_executed.append(app.user_input)

        # Store initial binding count
        initial_bindings = len(app.kb.bindings)

        # Set up input - this adds the on_enter binding
        app.input("Enter value:", test_callback)

        # Verify bindings were added
        assert len(app.kb.bindings) > initial_bindings

        # Simulate typing
        app.mini_buffer_content.text = "test_value"

        # Mock has_focus to return True for mini_buffer_content
        def mock_has_focus(widget):
            return widget == app.mini_buffer_content

        app.app.layout.has_focus = mock_has_focus

        # Find the newly added bindings (last 2: enter and escape)
        new_bindings = app.kb.bindings[initial_bindings:]

        # Find the enter binding from new bindings
        # The "enter" key might be represented differently
        on_enter_binding = None
        for binding in new_bindings:
            # Check for enter, c-m (Control-M, which is enter), or return
            if binding.keys in [("enter",), ("c-m",), ("<enter>",)]:
                on_enter_binding = binding
                break

        # If not found, just take the first new binding with a filter
        if on_enter_binding is None:
            for binding in new_bindings:
                if binding.filter is not None:
                    on_enter_binding = binding
                    break

        # Assert we found the binding
        msg = (
            f"Enter binding not found. Keys: {[b.keys for b in new_bindings]}"
        )
        assert on_enter_binding is not None, msg

        # Verify filter exists and passes
        assert on_enter_binding.filter is not None
        assert on_enter_binding.filter()

        # Call the on_enter handler
        mock_event = Mock()
        on_enter_binding.handler(mock_event)

        # Verify on_enter was executed (lines 785-791)
        assert app.user_input == "test_value"  # Line 785
        assert app.input_buffer_content.text == ""  # Line 788
        assert len(callback_executed) == 1  # Line 791
        assert callback_executed[0] == "test_value"

    def test_input_on_escape(self, temp_h5_file):
        """Test input method on_esc callback."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app.return_to_normal_mode = MagicMock()
        app.shift_focus = MagicMock()

        # Store current focus

        # Set up input
        callback = MagicMock()
        app.input("Test:", callback)

        # Find the on_esc handler (escape binding)
        esc_bindings = [b for b in app.kb.bindings if b.keys == ("escape",)]
        assert len(esc_bindings) > 0

        # Get the last escape binding (the one added by input)
        esc_binding = esc_bindings[-1]

        # Create mock event
        mock_event = Mock()

        # Call the handler
        esc_binding.handler(mock_event)

        # Verify
        assert app.input_buffer_content.text == ""
        app.return_to_normal_mode.assert_called_once()
        # shift_focus called once in input(), once in on_esc
        assert app.shift_focus.call_count == 2

    def test_prompt_yes_no_yes_response(self, temp_h5_file):
        """Test prompt_yn method with 'y' response."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app.app.invalidate = MagicMock()

        # Track callbacks
        yes_called = []
        no_called = []

        def on_yes():
            yes_called.append(True)

        def on_no():
            no_called.append(True)

        # Store initial binding count
        initial_bindings = len(app.kb.bindings)

        # Call prompt_yn
        app.prompt_yn("Continue?", on_yes, on_no)

        # Verify prompt was set
        assert app.input_buffer_content.text == "Continue?"
        assert app.mini_buffer_content.text == ""

        # Verify bindings were added (y, n, escape)
        assert len(app.kb.bindings) >= initial_bindings + 3

        # Find the 'y' binding
        new_bindings = app.kb.bindings[initial_bindings:]
        y_binding = None
        for binding in new_bindings:
            if "y" in binding.keys:
                y_binding = binding
                break

        assert y_binding is not None

        # Simulate pressing 'y'
        mock_event = Mock()
        y_binding.handler(mock_event)

        # Verify yes callback was called
        assert len(yes_called) == 1
        assert len(no_called) == 0
        # Verify prompt was cleared
        assert app.input_buffer_content.text == ""

    def test_prompt_yes_no_no_response(self, temp_h5_file):
        """Test prompt_yn method with 'n' response."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app.app.invalidate = MagicMock()

        # Track callbacks
        yes_called = []
        no_called = []

        def on_yes():
            yes_called.append(True)

        def on_no():
            no_called.append(True)

        initial_bindings = len(app.kb.bindings)

        # Call prompt_yn
        app.prompt_yn("Delete?", on_yes, on_no)

        # Find the 'n' binding
        new_bindings = app.kb.bindings[initial_bindings:]
        n_binding = None
        for binding in new_bindings:
            if "n" in binding.keys:
                n_binding = binding
                break

        assert n_binding is not None

        # Simulate pressing 'n'
        mock_event = Mock()
        n_binding.handler(mock_event)

        # Verify no callback was called
        assert len(yes_called) == 0
        assert len(no_called) == 1

    def test_prompt_yes_no_escape_response(self, temp_h5_file):
        """Test prompt_yn method with escape key (treated as 'no')."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app.app.invalidate = MagicMock()

        # Track callbacks
        yes_called = []
        no_called = []

        def on_yes():
            yes_called.append(True)

        def on_no():
            no_called.append(True)

        initial_bindings = len(app.kb.bindings)

        # Call prompt_yn
        app.prompt_yn("Continue?", on_yes, on_no)

        # Find the escape binding
        new_bindings = app.kb.bindings[initial_bindings:]
        esc_binding = None
        for binding in new_bindings:
            if "escape" in binding.keys:
                esc_binding = binding
                break

        assert esc_binding is not None

        # Simulate pressing escape
        mock_event = Mock()
        esc_binding.handler(mock_event)

        # Verify no callback was called (escape is treated as no)
        assert len(yes_called) == 0
        assert len(no_called) == 1


class TestH5ForestFocusManagement:
    """Test H5Forest focus management."""

    def test_default_focus(self, temp_h5_file):
        """Test default_focus shifts focus to tree."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app.app.layout.focus = MagicMock()

        app.default_focus()

        app.app.layout.focus.assert_called_once_with(app.tree_content)

    def test_shift_focus(self, temp_h5_file):
        """Test shift_focus shifts focus to specified area."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app.app.layout.focus = MagicMock()

        target_area = Mock()
        app.shift_focus(target_area)

        app.app.layout.focus.assert_called_once_with(target_area)


class TestH5ForestMouseHandler:
    """Test H5Forest mouse handler creation."""

    def test_create_mouse_handler_on_mouse_up(self, temp_h5_file):
        """Test mouse handler focuses content on mouse up."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        # Create handler for a test area
        test_area = Mock()
        handler = app._create_mouse_handler(test_area)

        # Create mock mouse event
        mock_event = Mock()
        mock_event.event_type = MouseEventType.MOUSE_UP

        # Mock get_app
        with patch("h5forest.h5_forest.get_app") as mock_get_app:
            mock_layout = Mock()
            mock_get_app.return_value.layout = mock_layout

            # Call handler
            handler(mock_event)

            # Verify focus was called
            mock_layout.focus.assert_called_once_with(test_area)

    def test_create_mouse_handler_ignores_other_events(self, temp_h5_file):
        """Test mouse handler ignores non-MOUSE_UP events."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        test_area = Mock()
        handler = app._create_mouse_handler(test_area)

        # Create mock mouse event with different type
        mock_event = Mock()
        mock_event.event_type = MouseEventType.MOUSE_DOWN

        # Mock get_app
        with patch("h5forest.h5_forest.get_app") as mock_get_app:
            mock_layout = Mock()
            mock_get_app.return_value.layout = mock_layout

            # Call handler
            handler(mock_event)

            # Verify focus was NOT called
            mock_layout.focus.assert_not_called()


class TestH5ForestSearchTextChanged:
    """Test H5Forest search text changed handler."""

    def test_on_search_text_changed_filters_tree(self, temp_h5_file):
        """Test _on_search_text_changed filters tree."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app._flag_search_mode = True

        # Mock tree filter - it will be called during text assignment
        # so we need to reset it after
        app.tree.filter_tree = MagicMock(return_value="filtered text")

        # Setting text will trigger the handler via on_text_changed
        app.search_content.text = "search query"

        # Reset the mock after the automatic call
        app.tree.filter_tree.reset_mock()

        # Create mock event
        mock_event = Mock()

        # Mock app.app.loop for thread-safe calls
        app.app = MagicMock()
        app.app.loop = MagicMock()

        # Mock threading.Timer to execute immediately (debouncing uses timers)
        with patch("h5forest.h5_forest.threading.Timer") as mock_timer:
            # Make Timer execute the target function immediately
            def mock_timer_constructor(*args, **kwargs):
                target = kwargs.get("target") or args[1]
                mock_instance = MagicMock()

                def start():
                    target()  # Execute immediately instead of after delay

                mock_instance.start = start
                mock_instance.cancel = MagicMock()
                mock_instance.daemon = True
                return mock_instance

            mock_timer.side_effect = mock_timer_constructor

            # Mock get_app
            with patch("h5forest.h5_forest.get_app") as mock_get_app:
                mock_get_app.return_value.invalidate = MagicMock()

                # Call handler
                app._on_search_text_changed(mock_event)

                # The timer hands the search to the UI thread (here the
                # test thread, so it runs straight away)
                # Verify filter was called with the search query
                app.tree.filter_tree.assert_called_with("search query")

            # Verify document was updated
            assert app.tree_buffer.document.text == "filtered text"
            assert app.tree_buffer.document.cursor_position == 0

            # Verify invalidate was called
            mock_get_app.return_value.invalidate.assert_called()

    def test_on_search_text_changed_ignores_when_not_in_search_mode(
        self, temp_h5_file
    ):
        """Test _on_search_text_changed does nothing when not in search."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app._flag_search_mode = False

        # Mock tree filter
        app.tree.filter_tree = MagicMock()

        # Create mock event
        mock_event = Mock()

        # Call handler
        app._on_search_text_changed(mock_event)

        # Verify filter was NOT called
        app.tree.filter_tree.assert_not_called()

    def test_on_search_text_changed_cancels_previous_timer(self, temp_h5_file):
        """Test that typing multiple times cancels previous timer."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)
        app._flag_search_mode = True
        app.tree.filter_tree = MagicMock(return_value="filtered")
        app.search_content.text = "query"

        # Mock app.app.loop
        app.app = MagicMock()
        app.app.loop = MagicMock()

        # Track created timers
        timers = []

        with patch("h5forest.h5_forest.threading.Timer") as mock_timer:

            def create_timer(*args, **kwargs):
                timer = MagicMock()
                timer.cancel = MagicMock()
                timer.start = MagicMock()
                timer.daemon = True
                timers.append(timer)
                return timer

            mock_timer.side_effect = create_timer

            # Simulate rapid typing - call handler multiple times
            mock_event = Mock()
            app._on_search_text_changed(mock_event)
            app._on_search_text_changed(mock_event)
            app._on_search_text_changed(mock_event)

            # Should have created 3 timers
            assert len(timers) == 3

            # First two timers should have been cancelled
            timers[0].cancel.assert_called_once()
            timers[1].cancel.assert_called_once()

            # Last timer should not be cancelled
            timers[2].cancel.assert_not_called()

            # All timers should have been started
            for timer in timers:
                timer.start.assert_called_once()


class TestH5ForestMain:
    """Test main entry point function."""

    def test_main_with_no_args(self):
        """Test main function with no arguments."""
        from h5forest.h5_forest import main

        with patch("sys.argv", ["h5forest"]):
            # argparse exits with code 2 on argument errors
            with pytest.raises(SystemExit) as exc_info:
                main()

            # Verify exit code (argparse uses 2 for argument errors)
            assert exc_info.value.code == 2

    def test_main_with_too_many_args(self):
        """Test main function with too many arguments."""
        from h5forest.h5_forest import main

        with patch("sys.argv", ["h5forest", "file.h5", "/group", "extra"]):
            # argparse exits with code 2 on argument errors
            with pytest.raises(SystemExit) as exc_info:
                main()

            # Verify exit code (argparse uses 2 for argument errors)
            assert exc_info.value.code == 2

    def test_main_with_valid_file(self, temp_h5_file):
        """Test main function with valid file."""
        import sys

        from h5forest.h5_forest import H5Forest, main

        stdout, stderr = sys.stdout, sys.stderr
        seen = []
        with (
            patch("sys.argv", ["h5forest", temp_h5_file]),
            patch("sys.stdin.isatty", return_value=True),
            patch("sys.stdout.isatty", return_value=True),
        ):
            with patch.object(
                H5Forest,
                "run",
                side_effect=lambda *args: seen.append(
                    (sys.stdout, sys.stderr)
                ),
            ) as mock_run:
                main()

                # Verify run was called
                mock_run.assert_called_once()
        # Stray prints (h5py, plotext) cannot reach the terminal meanwhile
        assert seen[0][0] is not stdout and seen[0][1] is not stderr
        assert (sys.stdout, sys.stderr) == (stdout, stderr)

    def test_main_needs_a_terminal_for_output(self, temp_h5_file, capsys):
        """Output redirected to a file is refused like piped input."""
        from h5forest.h5_forest import main

        with (
            patch("sys.argv", ["h5forest", temp_h5_file]),
            patch("sys.stdin.isatty", return_value=True),
            patch("sys.stdout.isatty", return_value=False),
            pytest.raises(SystemExit) as exit_info,
        ):
            main()
        assert exit_info.value.code == 1

    def test_main_needs_a_terminal(self, temp_h5_file, capsys):
        """Piped input gets a one line error, not a prompt_toolkit trace."""
        from h5forest.h5_forest import main

        with (
            patch("sys.argv", ["h5forest", temp_h5_file]),
            patch("sys.stdin.isatty", return_value=False),
            pytest.raises(SystemExit) as exit_info,
        ):
            main()
        assert exit_info.value.code == 1
        assert "needs to run in a terminal" in capsys.readouterr().err

    def test_module_runs_main(self):
        """``python -m h5forest.h5_forest`` runs the command line entry."""
        import runpy
        import warnings

        with patch("sys.argv", ["h5forest", "--version"]):
            with warnings.catch_warnings():
                # runpy warns that the module is already imported
                warnings.simplefilter("ignore", RuntimeWarning)
                with pytest.raises(SystemExit) as exc_info:
                    runpy.run_module("h5forest.h5_forest", run_name="__main__")
        assert exc_info.value.code == 0


class TestH5ForestIntegration:
    """Integration tests for H5Forest."""

    def test_full_initialization_flow(self, temp_h5_file):
        """Test complete initialization creates functioning app."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        # Verify all major components exist and are connected
        assert app.tree is not None
        assert app.tree_processor.tree == app.tree
        assert app.app is not None
        assert app.layout is not None

        # Verify tree buffer has content
        assert app.tree_buffer.document.text != ""

        # Verify keybindings are registered
        assert len(app.kb.bindings) > 0

    def test_metadata_updates_on_cursor_move(self, temp_h5_file):
        """Test metadata updates when cursor moves."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        # Get initial metadata

        # Simulate cursor movement
        if len(app.tree.nodes_by_row) > 1:
            mock_event = Mock()

            # Move cursor to row 1
            text = "\n".join(
                [f"line {i}" for i in range(len(app.tree.nodes_by_row))]
            )
            doc = Document(text, cursor_position=len("line 0\n"))
            app.tree_buffer.set_document(doc, bypass_readonly=True)

            app.cursor_moved_action(mock_event)

            # Metadata should be updated (might be same or different)
            assert app.metadata_content.text is not None


class TestH5ForestPropertiesAdditional:
    """Test H5Forest properties for complete coverage."""

    def test_flag_in_prompt_property(self, temp_h5_file):
        """Test the flag_in_prompt property."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        # Test default value
        assert app.flag_in_prompt is False

        # Test setting the value
        app._flag_in_prompt = True
        assert app.flag_in_prompt is True

    def test_dataset_values_has_content_property(self, temp_h5_file):
        """Test the dataset_values_has_content property."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        # Initially has default text "Values here..."
        assert app.dataset_values_has_content is True

        # Clear the text
        app.values_content.text = ""
        assert app.dataset_values_has_content is False

        # Set some text
        app.values_content.text = "Some dataset values"
        assert app.dataset_values_has_content is True

    def test_histogram_config_has_focus_property(self, temp_h5_file):
        """Test the histogram_config_has_focus property."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        # Mock the layout focus check
        with patch.object(
            app.app.layout, "has_focus", return_value=False
        ) as mock_focus:
            assert app.histogram_config_has_focus is False
            mock_focus.assert_called_once_with(app.hist_content)

        # Test when it has focus
        with patch.object(
            app.app.layout, "has_focus", return_value=True
        ) as mock_focus:
            assert app.histogram_config_has_focus is True
            mock_focus.assert_called_once_with(app.hist_content)

    def test_plot_config_has_focus_property(self, temp_h5_file):
        """Test the plot_config_has_focus property."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        # Mock the layout focus check
        with patch.object(
            app.app.layout, "has_focus", return_value=False
        ) as mock_focus:
            assert app.plot_config_has_focus is False
            mock_focus.assert_called_once_with(app.plot_content)

        # Test when it has focus
        with patch.object(
            app.app.layout, "has_focus", return_value=True
        ) as mock_focus:
            assert app.plot_config_has_focus is True
            mock_focus.assert_called_once_with(app.plot_content)

    def test_refresh_method(self, temp_h5_file):
        """Test the refresh method updates hotkeys and mode title."""
        from h5forest.h5_forest import H5Forest

        app = H5Forest(temp_h5_file)

        # Mock the methods that should be called
        with (
            patch.object(app, "update_hotkeys_panel") as mock_hotkeys,
            patch.object(app, "update_mode_title") as mock_title,
        ):
            # Call refresh
            app.refresh(app.app)

            # Verify both methods were called
            mock_hotkeys.assert_called_once()
            mock_title.assert_called_once()


def test_layout_widths_follow_terminal_resize(temp_h5_file):
    """Panel widths are recomputed from the current terminal size."""
    from h5forest.h5_forest import H5Forest

    app = H5Forest(temp_h5_file)
    app.flag_values_visible = True

    with patch("h5forest.h5_forest.get_window_size", return_value=(24, 80)):
        assert (
            app.tree_frame.__pt_container__().preferred_width(200).preferred
            == 40
        )
    with patch("h5forest.h5_forest.get_window_size", return_value=(24, 120)):
        assert (
            app.tree_frame.__pt_container__().preferred_width(200).preferred
            == 60
        )


def _tree_width(app, cols=100):
    """Return the tree's preferred width for a terminal ``cols`` wide."""
    with patch("h5forest.h5_forest.get_window_size", return_value=(40, cols)):
        return app.tree_frame.__pt_container__().preferred_width(200).preferred


def _bottom_height(app):
    """Return the preferred heights of the metadata and attributes frames."""
    from prompt_toolkit.layout.containers import to_container

    return {
        to_container(f).preferred_height(50, 100).preferred
        for f in (app.metadata_frame, app.attrs_frame.content)
    }


def _press(app, key):
    """Run the window mode handler bound to ``key``."""
    (binding,) = [
        b for b in app.kb.bindings if b.keys == (key,) and b.filter()
    ]
    with patch(
        "h5forest.bindings.window_funcs.get_window_size",
        return_value=(40, 100),
    ):
        binding.handler(MagicMock())


@pytest.fixture
def window_app(temp_h5_file):
    """An app in window mode with the values panel shown."""
    from h5forest.h5_forest import H5Forest

    app = H5Forest(temp_h5_file)
    app._flag_normal_mode = False
    app._flag_window_mode = True
    app.flag_values_visible = True
    return app


def test_resize_right_panel_width(window_app):
    """'>'/'<' widen/narrow the right panel in 10% steps, clamped."""
    app = window_app
    assert _tree_width(app) == 50

    _press(app, ">")
    assert _tree_width(app) == 40
    # Still in window mode so the key can be pressed again
    assert app.flag_window_mode

    for _ in range(10):
        _press(app, ">")
    assert _tree_width(app) == 20

    for _ in range(10):
        _press(app, "<")
    assert _tree_width(app) == 80

    # The expanded attributes panel takes the right-hand share too
    app.flag_values_visible = False
    app.flag_expanded_attrs = True
    with patch("h5forest.h5_forest.get_window_size", return_value=(40, 100)):
        frame = app.expanded_attrs_frame.content
        assert frame.preferred_width(200).preferred == 20


def test_resize_bottom_row_height(window_app):
    """'+'/'-' grow/shrink the metadata/attributes row, clamped."""
    app = window_app
    # Default for the module's 24 line terminal is a quarter of it
    assert _bottom_height(app) == {6}

    _press(app, "+")
    assert _bottom_height(app) == {8}
    assert app.flag_window_mode

    # At most half the (40 line) terminal
    for _ in range(20):
        _press(app, "+")
    assert _bottom_height(app) == {20}

    for _ in range(20):
        _press(app, "-")
    assert _bottom_height(app) == {3}


def test_reset_panel_sizes(window_app):
    """'=' restores the default pane sizes."""
    app = window_app
    _press(app, ">")
    _press(app, "-")
    _press(app, "=")
    assert _tree_width(app) == 50
    assert _bottom_height(app) == {6}
    # Back to following the terminal height
    assert app.bottom_panel_height is None
    assert app.flag_window_mode


def test_toggle_info_row(window_app):
    """'i' hides/shows the metadata/attributes row, refusing focus on it."""
    app = window_app
    app.shift_focus(app.attributes_content)
    _press(app, "i")
    assert app.flag_info_hidden
    assert app.app.layout.has_focus(app.tree_content)
    assert app.flag_window_mode

    # Hidden attributes can't be focused, unless expanded to the right
    with patch.object(app, "print") as mock_print:
        _press(app, "2")
    mock_print.assert_called_once()
    assert app.app.layout.has_focus(app.tree_content)
    app.flag_expanded_attrs = True
    app._flag_normal_mode = False
    app._flag_window_mode = True
    _press(app, "2")
    assert app.app.layout.has_focus(app.attributes_content)

    # Expanded attributes stay focused when the row is shown and hidden
    app._flag_normal_mode = False
    app._flag_window_mode = True
    _press(app, "i")
    _press(app, "i")
    assert app.app.layout.has_focus(app.attributes_content)
    assert app.flag_info_hidden


def test_resize_without_right_panel(window_app):
    """With no right panel the tree stays full width; the size is kept."""
    app = window_app
    app.flag_values_visible = False
    _press(app, "<")
    assert _tree_width(app) == 100

    app.flag_values_visible = True
    assert _tree_width(app) == 60


def test_window_mode_shows_resize_hotkeys(window_app):
    """The resize keys are listed in the window mode hotkeys."""
    texts = [
        label.text
        for label in window_app.bindings.get_current_hotkeys().labels
    ]
    assert ">/< → Wider/Narrower" in texts
    assert "+/- → Taller/Shorter" in texts
    assert "= → Reset Sizes" in texts
    assert "i → Hide/Show Info" in texts


def test_hotkey_panel_kept_when_hotkeys_unchanged(temp_h5_file):
    """Redraws reuse the hotkey panel unless the set of hotkeys changes."""
    from h5forest.h5_forest import H5Forest

    app = H5Forest(temp_h5_file)
    app.update_hotkeys_panel()
    panel = app.hotkeys_frame.body
    app.update_hotkeys_panel()
    assert app.hotkeys_frame.body is panel

    app._flag_normal_mode = False
    app._flag_dataset_mode = True
    app.update_hotkeys_panel()
    assert app.hotkeys_frame.body is not panel


class TestBackgroundChildLoading:
    """H5Forest.load_children_in_background edge cases (no event loop)."""

    @staticmethod
    def _app(tmp_path, n=30):
        import h5py

        from h5forest.h5_forest import H5Forest

        path = tmp_path / "many.h5"
        with h5py.File(path, "w") as hdf:
            for i in range(n):
                hdf.create_group(f"g{i:02d}")
        with patch("h5forest.node.CHILD_PRELOAD", 10):
            return H5Forest(str(path))

    @staticmethod
    def _load(app, node):
        """Run the loader inline, returning its queued UI callbacks."""
        from types import SimpleNamespace

        class InlineThread:
            def __init__(self, target, daemon=None):
                self.target = target

            def start(self):
                self.target()

            def is_alive(self):
                return False

        queued = []
        app.call_in_ui = lambda f, *a: queued.append((f, a))
        with patch(
            "h5forest.h5_forest.threading",
            SimpleNamespace(Thread=InlineThread, Lock=threading.Lock),
        ):
            app.load_children_in_background(node)
        return queued

    def test_nothing_to_load_starts_no_thread(self, tmp_path):
        app = self._app(tmp_path, n=3)
        assert self._load(app, app.tree.root) == []
        assert app._loaders == []

    def test_batches_for_a_collapsed_group_are_dropped(self, tmp_path):
        app = self._app(tmp_path)
        queued = self._load(app, app.tree.root)
        assert queued
        app.tree.root.generation += 1  # collapsed after batches queued
        rows = len(app.tree.nodes_by_row)
        for func, args in queued:
            func(*args)
        assert len(app.tree.nodes_by_row) == rows

    def test_batches_during_a_search_filter_change_nothing_shown(
        self, tmp_path
    ):
        app = self._app(tmp_path)
        queued = self._load(app, app.tree.root)
        app.tree.original_tree_text = app.tree.tree_text  # filter active
        text = app.tree_buffer.text
        for func, args in queued:
            func(*args)
        assert app.tree_buffer.text == text
        assert len(app.tree.root.children) == 30  # attached for restore


def test_plotting_config_warnings_are_shown_in_message_box(temp_h5_file):
    """Warnings from validating plotting options reach the user too."""
    import warnings

    from h5forest.config import ConfigManager
    from h5forest.h5_forest import H5Forest

    def warn_backend(self):
        warnings.warn("bad plotting backend")
        return "terminal"

    with patch.object(ConfigManager, "get_plotting_backend", warn_backend):
        app = H5Forest(temp_h5_file)

    assert "bad plotting backend" in app.mini_buffer_content.text


def test_config_warnings_are_shown_in_message_box(temp_h5_file):
    """Warnings from loading the config appear in the mini buffer."""
    import warnings

    from h5forest.config import ConfigManager
    from h5forest.h5_forest import H5Forest

    def warn_then_load(use_default=False):
        warnings.warn("config looked odd")
        return ConfigManager(use_default=True)

    with patch("h5forest.h5_forest.ConfigManager", side_effect=warn_then_load):
        app = H5Forest(temp_h5_file)

    assert "config looked odd" in app.mini_buffer_content.text


@pytest.mark.parametrize(
    "rows, cols, stacked", [(24, 80, False), (40, 80, False), (41, 80, True)]
)
def test_is_stacked(rows, cols, stacked):
    """Panes stack when the terminal is visually taller than wide."""
    from h5forest.h5_forest import is_stacked

    with patch(
        "h5forest.h5_forest.get_window_size", return_value=(rows, cols)
    ):
        assert is_stacked() is stacked


def test_stacked_layout(temp_h5_file):
    """A tall, narrow terminal stacks the panes at full width, halving the
    info pane heights and hiding an empty right-hand panel."""
    from h5forest.h5_forest import H5Forest

    app = H5Forest(temp_h5_file)
    panes = app.layout.container.children[0].content
    top, info = (c.content for c in panes.children)

    with patch("h5forest.h5_forest.get_window_size", return_value=(60, 70)):
        assert type(top.get_container()).__name__ == "HSplit"
        assert type(info.get_container()).__name__ == "HSplit"
        assert _tree_width(app, cols=70) == 70
        app.flag_values_visible = True
        assert (
            app.tree_frame.__pt_container__().preferred_width(200).preferred
            == 70
        )
        # Default 10 line row split between the two stacked panes
        assert _bottom_height(app) == {5}
        # The right-hand panel only takes space when it shows something
        right = top.get_container().children[1]
        assert right.filter()
        app.flag_values_visible = False
        assert not right.filter()
        # Expanded attributes take the full width too
        app.flag_expanded_attrs = True
        frame = app.expanded_attrs_frame.content
        assert frame.preferred_width(200).preferred == 70

    with patch("h5forest.h5_forest.get_window_size", return_value=(24, 80)):
        assert type(top.get_container()).__name__ == "VSplit"
        assert type(info.get_container()).__name__ == "VSplit"


def test_plot_render_error_is_shown_in_the_pane():
    """A failing render is drawn as text, not raised into the event loop."""
    from h5forest.h5_forest import PlotControl

    def render(width, height):
        raise TypeError("numpy boolean subtract")

    content = PlotControl(render).create_content(40, 10)
    text = "".join(t for _, t, *_ in content.get_line(0))
    assert text == "Cannot draw this plot: numpy boolean subtract"


@pytest.mark.parametrize(
    "make, expected",
    [
        (lambda p: None, "no such file"),
        (lambda p: p.mkdir(), "is a directory"),
        (lambda p: p.write_text("hello"), "not an HDF5 file"),
        (lambda p: p.write_bytes(b""), "not an HDF5 file"),
    ],
)
def test_file_problem(tmp_path, make, expected):
    """Files that cannot be opened get a one line reason."""
    from h5forest.h5_forest import file_problem

    path = tmp_path / "f.h5"
    make(path)
    assert file_problem(str(path)).endswith(expected)


def test_file_problem_unreadable(temp_h5_file):
    """A file without read permission says so."""
    from h5forest.h5_forest import file_problem

    with patch("h5forest.h5_forest.os.access", return_value=False):
        assert file_problem(temp_h5_file).endswith("permission denied")


def test_file_problem_locked(temp_h5_file):
    """A file locked by another writer gets the locking hint."""
    from h5forest.h5_forest import file_problem

    error = OSError("Unable to open file (unable to lock file, errno = 35)")
    with patch("h5forest.h5_forest.h5py.File", side_effect=error):
        assert "HDF5_USE_FILE_LOCKING=FALSE" in file_problem(temp_h5_file)


def test_file_problem_truncated(tmp_path, temp_h5_file):
    """A damaged HDF5 file reports HDF5's own reason."""
    from h5forest.h5_forest import file_problem

    path = tmp_path / "cut.h5"
    data = open(temp_h5_file, "rb").read()
    path.write_bytes(data[: len(data) // 2])
    assert "cannot open" in file_problem(str(path))


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes")
def test_file_problem_pipe(tmp_path):
    """A named pipe is refused before HDF5 tries (and hangs) reading it."""
    from h5forest.h5_forest import file_problem

    path = tmp_path / "pipe.h5"
    os.mkfifo(path)
    assert file_problem(str(path)).endswith("not a regular file")


def test_file_problem_none_for_a_good_file(temp_h5_file):
    """A readable HDF5 file has no problem."""
    from h5forest.h5_forest import file_problem

    assert file_problem(temp_h5_file) is None


def test_main_exits_cleanly_on_a_bad_file(tmp_path, capsys):
    """main() reports a bad path in one line and exits non-zero."""
    from h5forest.h5_forest import main

    with (
        patch("sys.argv", ["h5forest", str(tmp_path / "nope.h5")]),
        pytest.raises(SystemExit) as exit_info,
    ):
        main()
    assert exit_info.value.code == 1
    assert capsys.readouterr().err.startswith("h5forest: error: ")


def test_message_box_grows_for_wrapped_lines(temp_h5_file):
    """A long one line message wraps, so the box counts wrapped lines."""
    from h5forest.h5_forest import H5Forest

    app = H5Forest(temp_h5_file)
    with patch("h5forest.h5_forest.get_window_size", return_value=(40, 42)):
        app.mini_buffer_content.text = "x" * 100 + "\nshort"
        assert app._message_lines() == 4  # 40 wide: 3 lines, then 1


def test_messages_held_while_typing_are_all_kept(temp_h5_file):
    """Two messages arriving during a prompt are both shown after it."""
    from h5forest.h5_forest import H5Forest

    app = H5Forest(temp_h5_file)
    with patch.object(app.app.layout, "has_focus", return_value=True):
        app._show_message("Summary done")
        app._show_message("Exported 3 values")
    app._show_pending_message()
    assert app.mini_buffer_content.text == "Summary done\nExported 3 values"
