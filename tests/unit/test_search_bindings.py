"""Tests for search mode keybindings."""

from unittest.mock import MagicMock, patch

import pytest
from prompt_toolkit.document import Document
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.widgets import Label

from h5forest.bindings.bindings import H5KeyBindings


def _init_search_bindings(app):
    """Initialize search bindings using H5KeyBindings class."""
    bindings = H5KeyBindings(app)
    bindings._init_search_bindings()

    # Return list of hotkeys matching old interface
    return [
        bindings.accept_search_label,
        bindings.cancel_search_label,
    ]


class TestSearchBindings:
    """Test cases for search mode keybindings."""

    @pytest.fixture
    def mock_app(self):
        """Create a mock H5Forest application for testing."""
        from tests.conftest import add_config_mock

        app = MagicMock()

        # Set up tree mock
        app.tree = MagicMock()
        app.tree.restore_tree = MagicMock()
        app.tree.get_tree_text = MagicMock(return_value="Mock tree text")
        app.tree.tree_text = "Mock tree text"

        # Set up mode management
        app.return_to_normal_mode = MagicMock()
        app.flag_search_mode = True

        # Set up search content
        app.search_content = MagicMock()
        app.search_content.text = "test query"

        # Set up tree buffer
        app.tree_buffer = MagicMock()
        app.tree_buffer.set_document = MagicMock()
        app.tree_buffer.document = Document(
            text="filtered tree", cursor_position=0
        )

        # Set up focus management
        app.shift_focus = MagicMock()
        app.tree_content = MagicMock()

        # Set up keybindings
        app.kb = KeyBindings()

        add_config_mock(app)
        return app

    @pytest.fixture
    def mock_event(self, mock_app):
        """Create a mock event for testing."""
        event = MagicMock()
        event.app = MagicMock()
        event.app.invalidate = MagicMock()
        return event

    @patch("h5forest.h5_forest.H5Forest")
    def test_init_search_bindings_returns_hotkeys(
        self, mock_h5forest_class, mock_app
    ):
        """Test that _init_search_bindings returns a list of Labels."""
        mock_h5forest_class.return_value = mock_app

        hot_keys = _init_search_bindings(mock_app)

        assert isinstance(hot_keys, list)
        assert len(hot_keys) == 2
        for item in hot_keys:
            assert isinstance(item, Label)

    @patch("h5forest.h5_forest.H5Forest")
    def test_exit_search_mode_restores_tree(
        self, mock_h5forest_class, mock_app, mock_event
    ):
        """Test that exit_search_mode restores the original tree."""
        mock_h5forest_class.return_value = mock_app
        # Initialize bindings to register the keybindings
        _init_search_bindings(mock_app)

        # Find the exit_search_mode handler
        # It should be bound to both 'escape' and 'c-c'
        escape_bindings = [
            b for b in mock_app.kb.bindings if "escape" in str(b.keys)
        ]
        assert len(escape_bindings) > 0

        # Get the handler function
        handler = escape_bindings[0].handler

        # Call the handler
        handler(mock_event)

        # Verify tree.restore_tree was called
        mock_app.tree.restore_tree.assert_called_once()

        # Verify the restored text is used as-is (not rebuilt)
        mock_app.tree.get_tree_text.assert_not_called()

        # Verify we returned to normal mode
        mock_app.return_to_normal_mode.assert_called_once()

        # Verify search buffer was cleared
        assert mock_app.search_content.text == ""

        # Verify tree buffer was updated
        mock_app.tree_buffer.set_document.assert_called_once()
        args, kwargs = mock_app.tree_buffer.set_document.call_args
        assert args[0].text == "Mock tree text"
        assert args[0].cursor_position == 0
        assert kwargs["bypass_readonly"] is True

        # Verify focus shifted to tree
        mock_app.shift_focus.assert_called_once_with(mock_app.tree_content)

        # Verify invalidate was called
        mock_event.app.invalidate.assert_called_once()

    @patch("h5forest.h5_forest.H5Forest")
    def test_exit_search_mode_bound_to_escape(
        self, mock_h5forest_class, mock_app
    ):
        """Test that exit_search_mode is bound to escape key."""
        mock_h5forest_class.return_value = mock_app
        _init_search_bindings(mock_app)

        # Check that escape key is bound
        escape_bindings = [
            b for b in mock_app.kb.bindings if "escape" in str(b.keys)
        ]
        assert len(escape_bindings) > 0

    @patch("h5forest.h5_forest.H5Forest")
    def test_exit_search_mode_bound_to_ctrl_c(
        self, mock_h5forest_class, mock_app
    ):
        """Test that exit_search_mode is bound to Ctrl-C."""
        mock_h5forest_class.return_value = mock_app
        _init_search_bindings(mock_app)

        # Check that c-c key is bound
        ctrl_c_bindings = [
            b for b in mock_app.kb.bindings if "c-c" in str(b.keys)
        ]
        assert len(ctrl_c_bindings) > 0

    @patch("h5forest.h5_forest.H5Forest")
    def test_accept_search_results_keeps_filtered_tree(
        self, mock_h5forest_class, mock_app, mock_event
    ):
        """Test that accept_search_results keeps the filtered tree."""
        mock_h5forest_class.return_value = mock_app
        # Initialize bindings
        _init_search_bindings(mock_app)

        # Find the accept_search_results handler
        # (enter key is represented as c-m)
        enter_bindings = [
            b for b in mock_app.kb.bindings if "c-m" in str(b.keys)
        ]
        assert len(enter_bindings) > 0

        # Get the handler function
        handler = enter_bindings[0].handler

        # Call the handler
        handler(mock_event)

        # Verify we returned to normal mode FIRST (before clearing buffer)
        mock_app.return_to_normal_mode.assert_called_once()

        # Verify search buffer was cleared
        assert mock_app.search_content.text == ""

        # Verify focus shifted to tree
        mock_app.shift_focus.assert_called_once_with(mock_app.tree_content)

        # Verify tree buffer was updated with current document
        # (keeping filtered view)
        mock_app.tree_buffer.set_document.assert_called_once()
        args, kwargs = mock_app.tree_buffer.set_document.call_args
        assert args[0] == mock_app.tree_buffer.document
        assert kwargs["bypass_readonly"] is True

        # Verify restore_tree was NOT called (we keep filtered results)
        mock_app.tree.restore_tree.assert_not_called()

        # Verify invalidate was called
        mock_event.app.invalidate.assert_called_once()

    @patch("h5forest.h5_forest.H5Forest")
    def test_accept_search_results_bound_to_enter(
        self, mock_h5forest_class, mock_app
    ):
        """Test that accept_search_results is bound to enter key."""
        mock_h5forest_class.return_value = mock_app
        _init_search_bindings(mock_app)

        # Check that enter key (c-m) is bound
        enter_bindings = [
            b for b in mock_app.kb.bindings if "c-m" in str(b.keys)
        ]
        assert len(enter_bindings) > 0

    @patch("h5forest.h5_forest.H5Forest")
    def test_exit_vs_accept_behavior_difference(
        self, mock_h5forest_class, mock_app, mock_event
    ):
        """Test the key difference between exit and accept."""
        mock_h5forest_class.return_value = mock_app
        _init_search_bindings(mock_app)

        # Test exit_search_mode
        escape_bindings = [
            b for b in mock_app.kb.bindings if "escape" in str(b.keys)
        ]
        exit_handler = escape_bindings[0].handler

        # Call exit handler
        exit_handler(mock_event)

        # Exit should call restore_tree
        assert mock_app.tree.restore_tree.called

        # Reset mocks
        mock_app.reset_mock()
        mock_event.reset_mock()

        # Test accept_search_results (enter key is c-m)
        enter_bindings = [
            b for b in mock_app.kb.bindings if "c-m" in str(b.keys)
        ]
        accept_handler = enter_bindings[0].handler

        # Call accept handler
        accept_handler(mock_event)

        # Accept should NOT call restore_tree
        assert not mock_app.tree.restore_tree.called

    @patch("h5forest.h5_forest.H5Forest")
    def test_handlers_wrapped_with_error_handler(
        self, mock_h5forest_class, mock_app
    ):
        """Test that the bindings class is properly initialized."""
        mock_h5forest_class.return_value = mock_app
        # With the refactored binding system, error handling is built
        # into the class
        bindings = H5KeyBindings(mock_app)
        assert bindings is not None
        assert hasattr(bindings, "bind_function")

    @patch("h5forest.h5_forest.H5Forest")
    def test_hotkeys_display_content(self, mock_h5forest_class, mock_app):
        """Test that hotkeys list contains correct labels."""
        mock_h5forest_class.return_value = mock_app
        hot_keys = _init_search_bindings(mock_app)

        # Should be a list of Labels

        assert len(hot_keys) == 2

        # All items should be Labels with text content
        for item in hot_keys:
            assert isinstance(item, Label)
            assert hasattr(item, "text")
            assert item.text is not None

    @patch("h5forest.h5_forest.H5Forest")
    def test_search_mode_filter_condition(self, mock_h5forest_class, mock_app):
        """Test that bindings are only active when flag_search_mode is True."""
        mock_h5forest_class.return_value = mock_app
        _init_search_bindings(mock_app)

        # All bindings should have a filter condition
        for binding in mock_app.kb.bindings:
            assert binding.filter is not None

    @patch("h5forest.h5_forest.H5Forest")
    def test_exit_search_mode_clears_buffer_text(
        self, mock_h5forest_class, mock_app, mock_event
    ):
        """Test that exit_search_mode clears the search buffer text."""
        mock_h5forest_class.return_value = mock_app
        # Set initial search text
        mock_app.search_content.text = "some search query"

        _init_search_bindings(mock_app)

        # Find and call the exit handler
        escape_bindings = [
            b for b in mock_app.kb.bindings if "escape" in str(b.keys)
        ]
        handler = escape_bindings[0].handler
        handler(mock_event)

        # Verify text was cleared
        assert mock_app.search_content.text == ""

    @patch("h5forest.h5_forest.H5Forest")
    def test_accept_search_results_clears_buffer_text(
        self, mock_h5forest_class, mock_app, mock_event
    ):
        """Test that accept_search_results clears the search buffer text."""
        mock_h5forest_class.return_value = mock_app
        # Set initial search text
        mock_app.search_content.text = "some search query"

        _init_search_bindings(mock_app)

        # Find and call the accept handler (enter key is c-m)
        enter_bindings = [
            b for b in mock_app.kb.bindings if "c-m" in str(b.keys)
        ]
        handler = enter_bindings[0].handler
        handler(mock_event)

        # Verify text was cleared
        assert mock_app.search_content.text == ""

    @patch("h5forest.h5_forest.H5Forest")
    def test_both_handlers_call_invalidate(
        self, mock_h5forest_class, mock_app, mock_event
    ):
        """Test that both handlers call event.app.invalidate()."""
        mock_h5forest_class.return_value = mock_app
        _init_search_bindings(mock_app)

        # Test exit handler
        escape_bindings = [
            b for b in mock_app.kb.bindings if "escape" in str(b.keys)
        ]
        exit_handler = escape_bindings[0].handler
        exit_handler(mock_event)
        assert mock_event.app.invalidate.called

        # Reset and test accept handler (enter key is c-m)
        mock_event.reset_mock()
        enter_bindings = [
            b for b in mock_app.kb.bindings if "c-m" in str(b.keys)
        ]
        accept_handler = enter_bindings[0].handler
        accept_handler(mock_event)
        assert mock_event.app.invalidate.called


def test_accept_with_no_matches_cancels_search(temp_h5_file):
    """Accepting an empty result restores the tree instead of emptying it."""
    from h5forest.bindings.search_funcs import accept_search_results
    from h5forest.h5_forest import H5Forest

    with patch("h5forest.h5_forest.get_window_size", return_value=(24, 80)):
        app = H5Forest(temp_h5_file)
    app.tree.get_all_paths()
    app.tree.unpack_thread.join()
    original = app.tree.tree_text
    app._flag_search_mode = True

    app.search_content.text = "zzzznotthere"
    app.tree.filter_tree("zzzznotthere")
    assert app.tree.nodes_by_row == []

    accept_search_results(MagicMock())

    assert app.tree.tree_text == original
    assert app.tree.nodes_by_row
    assert "No matches" in app.mini_buffer_content.text


def test_pending_search_ignored_after_accept(temp_h5_file):
    """A debounced search firing after accept must not refilter the tree."""
    from h5forest.h5_forest import H5Forest

    with patch("h5forest.h5_forest.get_window_size", return_value=(24, 80)):
        app = H5Forest(temp_h5_file)
    app.app = MagicMock()
    app.tree.filter_tree = MagicMock(return_value="")
    app._flag_search_mode = True

    with patch("h5forest.h5_forest.threading.Timer") as timer:
        app._on_search_text_changed(None)
        # User accepts before the timer fires
        app.return_to_normal_mode()
        timer.call_args[0][1]()  # timer fires
        app.app.loop.call_soon_threadsafe.call_args[0][0]()  # UI thread runs

    app.tree.filter_tree.assert_not_called()


def test_index_ready_after_cancel_does_not_reopen_search():
    """If search was left while the index built, its completion is ignored."""
    from types import SimpleNamespace

    from h5forest.bindings.search_funcs import search_leader_mode
    from tests.conftest import add_config_mock

    app = add_config_mock(MagicMock())
    app._flag_search_mode = False
    app.tree.index_building = True
    app.app.loop.call_soon_threadsafe.side_effect = lambda f, *a: f(*a)

    def user_leaves_search(*args, **kwargs):
        app._flag_search_mode = False

    app.tree.unpack_thread.join.side_effect = user_leaves_search

    class InlineThread:
        def __init__(self, target, daemon=None):
            self.target = target

        def start(self):
            self.target()

    with (
        patch("h5forest.h5_forest.H5Forest", return_value=app),
        patch(
            "h5forest.bindings.search_funcs.threading",
            SimpleNamespace(Thread=InlineThread),
        ),
        patch("h5forest.bindings.search_funcs.WaitIndicator"),
    ):
        search_leader_mode(MagicMock())

    # Focus went to the search box once (on entering), never again
    assert app.shift_focus.call_count == 1
    app.tree.filter_tree.assert_not_called()


def test_next_match_with_no_matches_shown():
    """With every match collapsed out of view, n says so and stays put."""
    from h5forest.bindings.search_funcs import next_match

    app = MagicMock()
    app.tree.filtered_node_rows = []
    with patch("h5forest.h5_forest.H5Forest", return_value=app):
        next_match(MagicMock())
    app.print.assert_called_once_with("No matches shown")
    app.set_cursor_position.assert_not_called()


def test_match_step_hotkey_only_with_search_results():
    """The n/N hotkey is listed only while a search filter is shown."""
    from tests.conftest import add_config_mock

    app = MagicMock()
    app.flag_in_prompt = False
    app.flag_normal_mode = True
    app.tree.original_tree_text = None
    # Nothing is being typed into the input line
    app.app.layout.has_focus = lambda c: c is not app.mini_buffer_content
    add_config_mock(app)
    bindings = H5KeyBindings(app)
    assert bindings.match_step_label not in (
        bindings.get_current_hotkeys().labels
    )
    app.tree.original_tree_text = "tree"
    assert bindings.match_step_label in bindings.get_current_hotkeys().labels


def test_accept_filters_text_typed_since_the_last_search(temp_h5_file):
    """Enter before the debounced search runs uses the current text."""
    from h5forest.bindings.search_funcs import accept_search_results
    from h5forest.h5_forest import H5Forest

    with patch("h5forest.h5_forest.get_window_size", return_value=(24, 80)):
        app = H5Forest(temp_h5_file)
    app.tree.get_all_paths()
    app.tree.unpack_thread.join()
    app._flag_search_mode = True

    # The last search to run matched, then more was typed
    app.tree.filter_tree("nested")
    assert app.tree.nodes_by_row
    app.search_content.text = "nestedzzz"

    accept_search_results(MagicMock())

    assert "No matches" in app.mini_buffer_content.text
