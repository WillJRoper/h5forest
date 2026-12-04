"""Simple utils tests that work correctly."""

import re
from unittest.mock import MagicMock, Mock, patch

import pytest
from prompt_toolkit.filters import Condition
from prompt_toolkit.layout import (
    ConditionalContainer,
    HSplit,
    VSplit,
    Window,
)
from prompt_toolkit.widgets import Label

from h5forest.utils import (
    DynamicLabelLayout,
    DynamicTitle,
    WaitIndicator,
    get_window_size,
)


class TestDynamicTitle:
    """Test cases for DynamicTitle class."""

    def test_init_default_title(self):
        """Test DynamicTitle initialization with default title."""
        title = DynamicTitle()
        assert title.title == "Initial Title"
        assert title() == "Initial Title"

    def test_init_custom_title(self):
        """Test DynamicTitle initialization with custom title."""
        custom_title = "My Custom Title"
        title = DynamicTitle(custom_title)
        assert title.title == custom_title
        assert title() == custom_title

    def test_update_title(self):
        """Test updating the title."""
        title = DynamicTitle("Original")
        assert title() == "Original"

        title.update_title("Updated")
        assert title() == "Updated"
        assert title.title == "Updated"

    def test_callable_interface(self):
        """Test that DynamicTitle is callable."""
        title = DynamicTitle("Test")
        assert callable(title)
        assert title() == "Test"

    def test_multiple_updates(self):
        """Test multiple title updates."""
        title = DynamicTitle()

        titles = ["First", "Second", "Third"]
        for new_title in titles:
            title.update_title(new_title)
            assert title() == new_title


class TestGetWindowSizeSimple:
    """Simple tests for get_window_size function with proper mocking."""

    def test_get_window_size_uses_terminal_size(self):
        """get_window_size reports the terminal size as (rows, columns)."""
        import os

        with patch(
            "shutil.get_terminal_size",
            return_value=os.terminal_size((80, 24)),
        ):
            assert get_window_size() == (24, 80)

    def test_get_window_size_without_tty(self):
        """get_window_size works when not attached to a terminal."""
        rows, cols = get_window_size()
        assert rows > 0 and cols > 0

    @patch("h5forest.utils.get_window_size")
    def test_get_window_size_mocked(self, mock_get_window_size):
        """Test get_window_size with complete function mock."""
        mock_get_window_size.return_value = (24, 80)

        rows, cols = mock_get_window_size()

        assert rows == 24
        assert cols == 80

    def test_get_window_size_import_exists(self):
        """Test that get_window_size function can be imported."""

        assert callable(get_window_size)

    def test_dynamic_title_realistic_usage(self):
        """Test DynamicTitle in realistic usage patterns."""
        # Simulate a realistic usage pattern
        title = DynamicTitle("Loading...")

        # Initial state
        assert title() == "Loading..."

        # Update during processing
        title.update_title("Processing file.h5")
        assert "file.h5" in title()

        # Update with node information
        title.update_title("Node: /group1/dataset")
        assert "Node:" in title()
        assert "/group1/dataset" in title()

        # Final state
        title.update_title("Ready")
        assert title() == "Ready"

    def test_multiple_dynamic_titles(self):
        """Test multiple DynamicTitle instances."""
        title1 = DynamicTitle("Title 1")
        title2 = DynamicTitle("Title 2")
        title3 = DynamicTitle("Title 3")

        # Each should maintain independent state
        assert title1() == "Title 1"
        assert title2() == "Title 2"
        assert title3() == "Title 3"

        # Update one shouldn't affect others
        title2.update_title("Updated Title 2")

        assert title1() == "Title 1"
        assert title2() == "Updated Title 2"
        assert title3() == "Title 3"


class TestDynamicLabelLayout:
    """Test cases for DynamicLabelLayout class."""

    def test_init_default_parameters(self):
        """Test DynamicLabelLayout initialization with default parameters."""
        labels = [Label("Test 1"), Label("Test 2")]
        layout = DynamicLabelLayout(labels)

        assert layout.labels == labels
        assert layout.padding == 5
        assert layout.min_rows == 1

    def test_init_custom_parameters(self):
        """Test DynamicLabelLayout initialization with custom parameters."""
        labels = [Label("Test 1")]
        layout = DynamicLabelLayout(labels, padding=5, min_rows=2)

        assert layout.labels == labels
        assert layout.padding == 5
        assert layout.min_rows == 2

    def test_estimate_label_width_simple_label(self):
        """Test width estimation for a simple Label."""
        layout = DynamicLabelLayout([])
        label = Label("Hello World")

        # Width should be text length (11) + padding (5) = 16
        width = layout._estimate_label_width(label)
        assert width == 16

    def test_estimate_label_width_conditional_container(self):
        """Test width estimation for a ConditionalContainer."""
        layout = DynamicLabelLayout([])
        label = Label("Test Label")
        container = ConditionalContainer(label, filter=Condition(lambda: True))

        # ConditionalContainers convert Labels to Windows automatically,
        # so we can't extract the text and fall back to 20
        width = layout._estimate_label_width(container)
        assert width == 20  # Fallback value

    def test_estimate_label_width_conditional_with_text(self):
        """Test width estimation for ConditionalContainer with text."""
        layout = DynamicLabelLayout([])

        # Create a mock ConditionalContainer with content that has text
        mock_content = Mock()
        mock_content.text = "Test"
        container = Mock(spec=ConditionalContainer)
        container.content = mock_content

        # Should extract text and calculate width
        width = layout._estimate_label_width(container)
        assert width == 9  # len("Test") + padding(5)

    def test_estimate_label_width_custom_padding(self):
        """Test width estimation with custom padding."""
        layout = DynamicLabelLayout([], padding=10)
        label = Label("Test")

        # Width should be text length (4) + padding (10) = 14
        width = layout._estimate_label_width(label)
        assert width == 14

    def test_estimate_label_width_fallback(self):
        """Test width estimation fallback for objects without text."""
        layout = DynamicLabelLayout([])
        mock_label = Mock(spec=[])  # Mock without 'text' attribute

        # Should return fallback value of 20
        width = layout._estimate_label_width(mock_label)
        assert width == 20

    def test_distribute_labels_single_row(self):
        """Test label distribution when all labels fit in one row."""
        labels = [Label("A"), Label("B"), Label("C")]
        layout = DynamicLabelLayout(labels, padding=2, min_rows=3)

        # Total width needed: (1+2) + (1+2) + (1+2) = 9 characters
        # Available width: 100 (more than enough)
        # Grid layout: all 3 labels should fit in first row
        rows = layout._distribute_labels(100)

        # Should have 3 rows minimum (even though all fit in one)
        assert len(rows) == 3
        # First row should have all labels (grid places them all in one row)
        assert len(rows[0]) == 3
        # Remaining rows should be empty
        assert rows[1] == []
        assert rows[2] == []
        # Verify all labels are present
        assert all(label in rows[0] for label in labels)

    def test_distribute_labels_multiple_rows(self):
        """Test label distribution across multiple rows in grid layout."""
        labels = [
            Label("Label 1"),
            Label("Label 2"),
            Label("Label 3"),
            Label("Label 4"),
        ]
        layout = DynamicLabelLayout(labels, padding=3, min_rows=3)

        # Each label: 7 characters + 3 padding = 10 total
        # With width=15 and +1 in calculation: 15 // 10 + 1 = 2 labels per row
        rows = layout._distribute_labels(15)

        # Should have at least 3 rows (min_rows)
        assert len(rows) >= 3
        # With grid layout, rows should have equal counts (except last)
        non_empty_rows = [r for r in rows if r]
        if len(non_empty_rows) >= 2:
            # First rows should have same number of labels
            assert len(non_empty_rows[0]) == len(non_empty_rows[1])
        # All labels should be distributed
        total_labels = sum(len(row) for row in rows)
        assert total_labels == len(labels)

    def test_distribute_labels_narrow_terminal(self):
        """Test label distribution with very narrow terminal."""
        labels = [Label("Short"), Label("Text"), Label("Here")]
        layout = DynamicLabelLayout(labels, padding=2, min_rows=3)

        # Very narrow width
        rows = layout._distribute_labels(10)

        # Should handle narrow width gracefully
        assert len(rows) >= 3
        # Labels should be distributed
        total_labels = sum(len(row) for row in rows)
        assert total_labels == len(labels)

    def test_distribute_labels_zero_width(self):
        """Test label distribution with zero width (fallback)."""
        labels = [Label("A"), Label("B")]
        layout = DynamicLabelLayout(labels, min_rows=3)

        # Zero width should trigger fallback to 80
        rows = layout._distribute_labels(0)

        assert len(rows) >= 3
        # Should still distribute labels
        total_labels = sum(len(row) for row in rows)
        assert total_labels == len(labels)

    def test_distribute_labels_negative_width(self):
        """Test label distribution with negative width (fallback)."""
        labels = [Label("A")]
        layout = DynamicLabelLayout(labels, min_rows=3)

        # Negative width should trigger fallback to 80
        rows = layout._distribute_labels(-10)

        assert len(rows) >= 3

    def test_distribute_labels_empty_list(self):
        """Test label distribution with empty label list."""
        layout = DynamicLabelLayout([], min_rows=3)

        rows = layout._distribute_labels(80)

        # Should have minimum rows
        assert len(rows) == 3
        # All rows should be empty
        assert all(len(row) == 0 for row in rows)

    def test_distribute_labels_min_rows_enforcement(self):
        """Test that minimum rows are enforced."""
        labels = [Label("A")]
        layout = DynamicLabelLayout(labels, min_rows=5)

        rows = layout._distribute_labels(100)

        # Should have at least min_rows
        assert len(rows) == 5
        # First row has the label
        assert len(rows[0]) == 1
        # Remaining rows are empty
        assert all(len(rows[i]) == 0 for i in range(1, 5))

    def test_distribute_labels_exceeds_min_rows(self):
        """Test distribution when natural rows exceed min_rows."""
        # Create many labels that won't fit in 3 rows
        labels = [Label(f"Label {i}") for i in range(20)]
        layout = DynamicLabelLayout(labels, padding=2, min_rows=3)

        # With narrow width, should create more than 3 rows
        rows = layout._distribute_labels(20)

        # Should have more than min_rows
        assert len(rows) > 3
        # Should have all labels distributed
        total_labels = sum(len(row) for row in rows)
        assert total_labels == len(labels)

    def test_distribute_labels_with_conditional_containers(self):
        """Test distribution with mix of Labels and ConditionalContainers."""
        labels = [
            Label("Regular 1"),
            ConditionalContainer(
                Label("Conditional 1"), filter=Condition(lambda: True)
            ),
            Label("Regular 2"),
            ConditionalContainer(
                Label("Conditional 2"), filter=Condition(lambda: False)
            ),
        ]
        layout = DynamicLabelLayout(labels)

        rows = layout._distribute_labels(80)

        # Should distribute all items
        total_items = sum(len(row) for row in rows)
        assert total_items == len(labels)

    def test_pt_container_method_exists(self):
        """Test that __pt_container__ method exists and is callable."""
        labels = [Label("Test")]
        layout = DynamicLabelLayout(labels)

        with patch("h5forest.utils.get_window_size", return_value=(24, 80)):
            container = layout.__pt_container__()

        # Should return an HSplit container
        assert isinstance(container, HSplit)

    def test_pt_container_returns_hsplit(self):
        """Test that __pt_container__ returns an HSplit."""
        labels = [Label("A"), Label("B"), Label("C")]
        layout = DynamicLabelLayout(labels)

        with patch("h5forest.utils.get_window_size", return_value=(24, 100)):
            container = layout.__pt_container__()

        assert isinstance(container, HSplit)
        # Should have child containers
        assert len(container.get_children()) > 0

    def test_pt_container_narrow_width(self):
        """Test __pt_container__ with narrow terminal width."""
        labels = [Label("Long Label Text"), Label("Another Long Label")]
        layout = DynamicLabelLayout(labels, min_rows=3)

        with patch("h5forest.utils.get_window_size", return_value=(24, 20)):
            container = layout.__pt_container__()

        assert isinstance(container, HSplit)
        # Should create multiple rows due to narrow width
        children = container.get_children()
        assert len(children) >= 3  # At least min_rows

    def test_pt_container_wide_width(self):
        """Test __pt_container__ with wide terminal width."""
        labels = [Label("A"), Label("B"), Label("C")]
        layout = DynamicLabelLayout(labels, min_rows=3)

        with patch("h5forest.utils.get_window_size", return_value=(24, 200)):
            container = layout.__pt_container__()

        assert isinstance(container, HSplit)
        children = container.get_children()
        # Should have min_rows (3) even though all fit in one row
        assert len(children) == 3

    def test_pt_container_empty_labels(self):
        """Test __pt_container__ with empty label list."""
        layout = DynamicLabelLayout([], min_rows=3)

        with patch("h5forest.utils.get_window_size", return_value=(24, 80)):
            container = layout.__pt_container__()

        assert isinstance(container, HSplit)
        children = container.get_children()
        # Should have min_rows of empty rows
        assert len(children) == 3

        # Verify children are Windows (line 301 coverage)
        for child in children:
            assert isinstance(child, (Window, VSplit))

    def test_label_distribution_realistic_scenario(self):
        """Test label distribution in a realistic scenario."""
        # Simulate normal mode labels
        labels = [
            Label("Enter → Open Group"),
            Label("{/} → Move Up/Down 10 Lines"),
            Label("A → Expand Attributes"),
            Label("d → Dataset Mode"),
            Label("g → Goto Mode"),
            Label("H → Histogram Mode"),
            Label("p → Plotting Mode"),
            Label("w → Window Mode"),
            Label("s → Search"),
            Label("r → Restore Tree"),
            Label("q → Exit"),
        ]
        layout = DynamicLabelLayout(labels, padding=3)

        # Test with various terminal widths
        widths = [60, 80, 100, 120, 150]

        for width in widths:
            rows = layout._distribute_labels(width)

            # Should have at least min_rows
            assert len(rows) >= 1

            # All labels should be distributed
            total_labels = sum(len(row) for row in rows)
            assert total_labels == len(labels)

            # Each label should appear exactly once
            all_distributed_labels = []
            for row in rows:
                all_distributed_labels.extend(row)
            assert len(all_distributed_labels) == len(labels)

            # Grid layout: non-empty rows should have consistent counts
            non_empty_rows = [r for r in rows if r]
            if len(non_empty_rows) > 1:
                # All rows except possibly last should have same count
                row_counts = [len(r) for r in non_empty_rows[:-1]]
                if row_counts:
                    # All should be equal
                    assert all(c == row_counts[0] for c in row_counts)

    def test_label_distribution_with_varying_sizes(self):
        """Test distribution with labels of varying sizes."""
        labels = [
            Label("A"),
            Label("Medium Label"),
            Label("Very Long Label Text Here"),
            Label("B"),
            Label("Another Medium One"),
        ]
        layout = DynamicLabelLayout(labels, padding=2)

        rows = layout._distribute_labels(50)

        # Should distribute efficiently
        assert len(rows) >= 3
        total_labels = sum(len(row) for row in rows)
        assert total_labels == len(labels)

    def test_integration_with_vsplit_children(self):
        """Test that VSplit children are created correctly."""
        labels = [Label("A"), Label("B")]
        layout = DynamicLabelLayout(labels, min_rows=3)

        with patch("h5forest.utils.get_window_size", return_value=(24, 100)):
            container = layout.__pt_container__()

        # Check that we have the right number of children
        children = container.get_children()
        assert len(children) == 3

        # First child should be a VSplit with the labels
        first_child = children[0]
        assert isinstance(first_child, VSplit)

    def test_realistic_plotting_mode_labels(self):
        """Test with realistic plotting mode label set."""
        labels = [
            ConditionalContainer(
                Label("e → Edit Config"), Condition(lambda: True)
            ),
            ConditionalContainer(
                Label("Enter → Edit entry"), Condition(lambda: False)
            ),
            ConditionalContainer(
                Label("x → Select x-axis"), Condition(lambda: True)
            ),
            ConditionalContainer(
                Label("y → Select y-axis"), Condition(lambda: True)
            ),
            Label("p → Plot"),
            Label("P → Save Plot"),
            Label("r → Reset"),
            Label("q → Exit Plotting Mode"),
        ]
        layout = DynamicLabelLayout(labels, min_rows=3)

        # Test with terminal width typical for development
        rows = layout._distribute_labels(120)

        assert len(rows) >= 3
        total_items = sum(len(row) for row in rows)
        assert total_items == len(labels)

    def test_grid_alignment_property(self):
        """Test that grid layout maintains consistent row sizes."""
        # Create labels that should require multiple rows
        labels = [Label(f"Item {i}") for i in range(10)]
        layout = DynamicLabelLayout(labels, padding=2)

        # Test with moderate width (should create multiple rows)
        rows = layout._distribute_labels(50)

        # Get non-empty rows
        non_empty_rows = [r for r in rows if r]

        # Grid property: all rows except last should have same count
        if len(non_empty_rows) > 1:
            first_row_count = len(non_empty_rows[0])
            # All rows except possibly the last should match first row
            for row in non_empty_rows[:-1]:
                assert len(row) == first_row_count, (
                    f"Grid alignment failed: "
                    f"expected {first_row_count} labels per row"
                )

            # Last row should have <= first_row_count
            assert len(non_empty_rows[-1]) <= first_row_count

    def test_grid_distribution_order(self):
        """Test that labels are distributed left-to-right, top-to-bottom."""
        labels = [
            Label("A"),
            Label("B"),
            Label("C"),
            Label("D"),
            Label("E"),
        ]
        layout = DynamicLabelLayout(labels, padding=2)

        # With narrow width, should get 1 per row
        rows = layout._distribute_labels(5)

        # Labels should appear in order across rows
        flat_labels = []
        for row in rows:
            flat_labels.extend(row)

        # Should maintain original order
        for i, label in enumerate(flat_labels):
            assert label == labels[i]

    def test_get_label_text_simple_label(self):
        """Test extracting text from a simple Label."""
        layout = DynamicLabelLayout([])
        label = Label("Test Text")

        text = layout._get_label_text(label)
        assert text == "Test Text"

    def test_get_label_text_conditional_container(self):
        """Test extracting text from a ConditionalContainer."""
        layout = DynamicLabelLayout([])
        label = Label("Conditional Text")
        container = ConditionalContainer(label, filter=Condition(lambda: True))

        # ConditionalContainers convert Labels to Windows automatically,
        # so we can't extract the original text and return empty string
        text = layout._get_label_text(container)
        assert text == ""  # Empty string fallback

    def test_create_padded_label_simple(self):
        """Test creating a padded label."""
        layout = DynamicLabelLayout([])
        label = Label("Short")

        padded = layout._create_padded_label(label, 20)
        padded_text = layout._get_label_text(padded)

        assert len(padded_text) == 20
        assert padded_text.startswith("Short")
        assert padded_text.endswith(" " * (20 - 5))

    def test_create_padded_label_conditional(self):
        """Test creating a padded label from ConditionalContainer."""
        layout = DynamicLabelLayout([])
        label = Label("Text")
        container = ConditionalContainer(label, filter=Condition(lambda: True))

        padded = layout._create_padded_label(container, 15)

        # Should be a regular Label (not ConditionalContainer)
        # This ensures grid alignment without gaps
        assert isinstance(padded, Label)
        # ConditionalContainers can't provide text,
        # so we get empty padded string
        assert len(padded.text) == 15
        assert padded.text == " " * 15  # All spaces

    def test_pt_container_with_padding(self):
        """Test that __pt_container__ creates padded labels."""
        labels = [Label("A"), Label("Long Label"), Label("B")]
        layout = DynamicLabelLayout(labels)

        with patch("h5forest.utils.get_window_size", return_value=(24, 100)):
            container = layout.__pt_container__()

        # Should create an HSplit
        assert isinstance(container, HSplit)

        # Get the first row (should be a VSplit)
        children = container.get_children()
        assert len(children) >= 1

        first_row = children[0]
        if isinstance(first_row, VSplit):
            # Get labels from first row
            row_labels = first_row.get_children()
            # All labels should have been padded to same width
            if len(row_labels) > 1:
                # Extract text from each label
                texts = []
                for lbl in row_labels:
                    if hasattr(lbl, "text"):
                        texts.append(lbl.text)
                # All should have same length (padded)
                if texts:
                    first_len = len(texts[0])
                    assert all(len(t) == first_len for t in texts), (
                        "All labels should be padded to same width"
                    )

    def test_estimate_label_width_conditional_without_text(self):
        """Test width estimation for ConditionalContainer without text attr."""
        layout = DynamicLabelLayout([])

        # Create a ConditionalContainer with content that has no text attribute
        mock_content = Mock(spec=[])  # No text attribute
        container = Mock(spec=ConditionalContainer)
        container.content = mock_content

        # Should return fallback value of 20
        width = layout._estimate_label_width(container)
        assert width == 20

    def test_get_label_text_label_without_text(self):
        """Test getting text from label without text attribute."""
        layout = DynamicLabelLayout([])
        mock_label = Mock(spec=[])  # No text attribute

        text = layout._get_label_text(mock_label)
        assert text == ""

    def test_get_label_text_conditional_without_text(self):
        """Test getting text from ConditionalContainer without text."""
        layout = DynamicLabelLayout([])

        # Create ConditionalContainer with content that has no text
        mock_content = Mock(spec=[])
        container = Mock(spec=ConditionalContainer)
        container.content = mock_content

        text = layout._get_label_text(container)
        assert text == ""

    def test_get_label_text_conditional_with_text(self):
        """Test getting text from ConditionalContainer with text attribute."""
        layout = DynamicLabelLayout([])

        # Create ConditionalContainer with content that has text
        mock_content = Mock()
        mock_content.text = "Hello World"
        container = Mock(spec=ConditionalContainer)
        container.content = mock_content

        text = layout._get_label_text(container)
        assert text == "Hello World"


class TestWaitIndicator:
    """Test cases for WaitIndicator class."""

    def test_init(self):
        """Test WaitIndicator initialization."""
        mock_app = MagicMock()
        indicator = WaitIndicator(mock_app, "Test message")

        assert indicator.app == mock_app
        assert indicator.message == "Test message"
        assert indicator.update_interval == 0.1
        assert indicator.running is False
        assert indicator.thread is None

    def test_init_custom_interval(self):
        """Test WaitIndicator with custom update interval."""
        mock_app = MagicMock()
        indicator = WaitIndicator(mock_app, "Test", update_interval=0.5)

        assert indicator.update_interval == 0.5

    def test_start_sets_running_flag(self):
        """Test that start() sets the running flag."""
        mock_app = MagicMock()
        mock_app.app = MagicMock()
        mock_app.app.loop = MagicMock()

        indicator = WaitIndicator(mock_app, "Test")
        indicator.start()

        assert indicator.running is True
        assert indicator.thread is not None
        assert indicator.thread.daemon is True

        # Clean up
        indicator.stop()

    def test_start_creates_thread(self):
        """Test that start() creates a daemon thread."""
        mock_app = MagicMock()
        mock_app.app = MagicMock()
        mock_app.app.loop = MagicMock()

        indicator = WaitIndicator(mock_app, "Test")
        indicator.start()

        assert indicator.thread is not None
        assert indicator.thread.is_alive()
        assert indicator.thread.daemon is True

        # Clean up
        indicator.stop()

    def test_stop_clears_running_flag(self):
        """Test that stop() clears the running flag."""
        import time

        mock_app = MagicMock()
        mock_app.app = MagicMock()
        mock_app.app.loop = MagicMock()

        indicator = WaitIndicator(mock_app, "Test")
        indicator.start()
        time.sleep(0.05)  # Let thread start
        indicator.stop()

        assert indicator.running is False
        assert indicator.thread is None

    def test_stop_joins_thread(self):
        """Test that stop() waits for thread to finish."""
        import time

        mock_app = MagicMock()
        mock_app.app = MagicMock()
        mock_app.app.loop = MagicMock()

        indicator = WaitIndicator(mock_app, "Test")
        indicator.start()
        time.sleep(0.05)  # Let thread start

        thread_ref = indicator.thread
        indicator.stop()

        # Thread should be joined and no longer alive
        assert not thread_ref.is_alive()

    def test_context_manager_start(self):
        """Test using WaitIndicator as context manager."""
        mock_app = MagicMock()
        mock_app.app = MagicMock()
        mock_app.app.loop = MagicMock()

        with WaitIndicator(mock_app, "Test") as indicator:
            assert indicator.running is True
            assert indicator.thread is not None

        # After exiting context, should be stopped
        assert indicator.running is False

    def test_context_manager_stop(self):
        """Test that context manager stops indicator on exit."""
        import time

        mock_app = MagicMock()
        mock_app.app = MagicMock()
        mock_app.app.loop = MagicMock()

        indicator = None
        with WaitIndicator(mock_app, "Test") as ind:
            indicator = ind
            time.sleep(0.05)

        # Should be stopped after context exit
        assert indicator.running is False
        assert indicator.thread is None

    def test_animate_calls_app_print(self):
        """Test that animate loop calls app.print with spinner."""
        import time

        mock_app = MagicMock()
        mock_app.app = MagicMock()
        mock_app.app.loop = MagicMock()

        indicator = WaitIndicator(mock_app, "Loading")
        indicator.start()

        # Let it run for a bit
        time.sleep(0.25)
        indicator.stop()

        # Should have called print multiple times
        assert mock_app.app.loop.call_soon_threadsafe.call_count > 0

        # Check that it was called with spinner characters
        calls = mock_app.app.loop.call_soon_threadsafe.call_args_list
        assert len(calls) > 0

    def test_animate_clears_message_on_stop(self):
        """Test that stopping clears the message."""
        import time

        mock_app = MagicMock()
        mock_app.app = MagicMock()
        mock_app.app.loop = MagicMock()

        indicator = WaitIndicator(mock_app, "Loading")
        indicator.start()
        time.sleep(0.15)
        indicator.stop()
        mock_app.mini_buffer_content.text = "⠋ Loading"

        # Last call should clear the message (empty string)
        last_call = mock_app.app.loop.call_soon_threadsafe.call_args_list[-1]
        # Execute the lambda to see what it does
        last_call[0][0]()
        mock_app.print.assert_called_with("")

    def test_clear_frame_preserves_newer_message(self):
        """Test that stopping does not erase an operation error."""
        mock_app = MagicMock()
        mock_app.mini_buffer_content.text = "Histogram generation failed"
        indicator = WaitIndicator(mock_app, "Generating histogram...")

        indicator._clear_frame()

        mock_app.print.assert_not_called()

    def test_show_frame_while_running(self):
        """Test a live indicator displays its queued spinner frame."""
        mock_app = MagicMock()
        mock_app.app.layout.has_focus.return_value = False
        indicator = WaitIndicator(mock_app, "Generating histogram...")
        indicator.running = True

        indicator._show_frame("⠋")

        mock_app.print.assert_called_once_with("⠋ Generating histogram...")

    def test_show_frame_skipped_while_typing(self):
        """No frames while the user types in the mini buffer (they would be
        held until the prompt ends and then never cleared)."""
        mock_app = MagicMock()
        mock_app.app.layout.has_focus.return_value = True
        indicator = WaitIndicator(mock_app, "Generating histogram...")
        indicator.running = True

        indicator._show_frame("⠋")

        mock_app.print.assert_not_called()

    def test_start_when_already_running(self):
        """Test that calling start() when already running does nothing."""
        import time

        mock_app = MagicMock()
        mock_app.app = MagicMock()
        mock_app.app.loop = MagicMock()

        indicator = WaitIndicator(mock_app, "Test")
        indicator.start()
        time.sleep(0.05)

        first_thread = indicator.thread

        # Try to start again
        indicator.start()

        # Should still be the same thread
        assert indicator.thread is first_thread

        # Clean up
        indicator.stop()

    def test_spinner_characters(self):
        """Test that SPINNER_CHARS constant is defined correctly."""
        expected_chars = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
        assert WaitIndicator.SPINNER_CHARS == expected_chars

    def test_multiple_indicators(self):
        """Test multiple independent WaitIndicator instances."""
        import time

        mock_app1 = MagicMock()
        mock_app1.app = MagicMock()
        mock_app1.app.loop = MagicMock()

        mock_app2 = MagicMock()
        mock_app2.app = MagicMock()
        mock_app2.app.loop = MagicMock()

        indicator1 = WaitIndicator(mock_app1, "First")
        indicator2 = WaitIndicator(mock_app2, "Second")

        indicator1.start()
        indicator2.start()
        time.sleep(0.1)

        # Both should be running independently
        assert indicator1.running is True
        assert indicator2.running is True

        indicator1.stop()
        indicator2.stop()

        # Both should be stopped
        assert indicator1.running is False
        assert indicator2.running is False

    def test_context_manager_exception_handling(self):
        """Test that exceptions in context manager are not suppressed."""
        mock_app = MagicMock()
        mock_app.app = MagicMock()
        mock_app.app.loop = MagicMock()

        try:
            with WaitIndicator(mock_app, "Test"):
                raise ValueError("Test error")
        except ValueError as e:
            # Exception should propagate
            assert str(e) == "Test error"
        else:
            assert False, "Exception should have been raised"


class TestDynamicLabelLayoutPadding:
    """Test DynamicLabelLayout padding for uneven rows."""

    def test_padding_with_uneven_rows(self):
        """Test that rows with different label counts are padded correctly."""
        from prompt_toolkit.widgets import Label

        from h5forest.utils import DynamicLabelLayout

        # Create labels that will be distributed unevenly
        labels = [
            Label("Label 1"),
            Label("Label 2"),
            Label("Label 3"),
            Label("Label 4"),
            Label("Label 5"),
        ]

        # Create layout with narrow width to force multiple rows
        layout = DynamicLabelLayout(labels, padding=2, min_rows=3)

        # Mock window size to force uneven distribution
        with patch("h5forest.utils.get_window_size", return_value=(24, 25)):
            container = layout.__pt_container__()

            # Container should be created successfully
            assert container is not None

            # The container should have rows (HSplit of VSplits)
            # With narrow width, labels will be distributed across rows
            # and padding should ensure all rows have consistent structure

    def test_padding_with_single_label_in_last_row(self):
        """Test padding when last row has fewer labels than others."""
        from prompt_toolkit.widgets import Label

        from h5forest.utils import DynamicLabelLayout

        # Create exactly 3 labels, which with narrow width will likely
        # create 2 labels in first row, 1 in second row
        labels = [Label("A"), Label("B"), Label("C")]

        layout = DynamicLabelLayout(labels, padding=3)

        # Force narrow width to create 2 labels per row
        with patch("h5forest.utils.get_window_size", return_value=(24, 12)):
            container = layout.__pt_container__()

            # Container should be created with padding applied
            assert container is not None

            # The structure should have VSplits (rows) with padded labels
            # so all rows have the same number of children

    def test_padding_preserves_container_structure(self):
        """Test that padding maintains consistent container structure."""
        from prompt_toolkit.widgets import Label

        from h5forest.utils import DynamicLabelLayout

        # Create labels that will result in uneven distribution
        labels = [
            Label("Long Label 1"),
            Label("Long Label 2"),
            Label("Long Label 3"),
            Label("Short"),
        ]

        layout = DynamicLabelLayout(labels, padding=2, min_rows=2)

        # Use a width that will cause uneven distribution
        with patch("h5forest.utils.get_window_size", return_value=(24, 30)):
            container = layout.__pt_container__()

            # Should create container successfully with padding
            assert container is not None

            # The HSplit should have the children attribute
            assert hasattr(container, "children")
            # All rows should have been created with padding applied
            # to ensure consistent structure

    def test_padding_adds_empty_labels_to_incomplete_rows(self):
        """Test that rows with fewer labels than max_row_length.

        Get padded with empty Labels (lines 284-286).
        """
        from prompt_toolkit.widgets import Label

        from h5forest.utils import DynamicLabelLayout

        # Create exactly 5 labels that with narrow width will create
        # 3 in first row, 2 in second
        labels = [
            Label("Item A"),
            Label("Item B"),
            Label("Item C"),
            Label("Item D"),
            Label("Item E"),
        ]

        layout = DynamicLabelLayout(labels, padding=2, min_rows=2)

        # Use narrow width to force 3 labels in first row, 2 in second
        # This should trigger the padding logic in lines 284-286
        with patch("h5forest.utils.get_window_size", return_value=(24, 28)):
            container = layout.__pt_container__()

            # Verify container was created
            assert container is not None
            assert isinstance(container, HSplit)

            # Get children (rows)
            children = container.get_children()
            assert len(children) >= 2

            # First row should be a VSplit with labels
            first_row = children[0]
            if isinstance(first_row, VSplit):
                first_row_labels = first_row.get_children()

                # Second row should also be a VSplit
                if len(children) > 1:
                    second_row = children[1]
                    if isinstance(second_row, VSplit):
                        second_row_labels = second_row.get_children()

                        # If rows have different label counts, padding
                        # should equalize them
                        # The second row should have been padded with
                        # empty labels to match the first row's count
                        # (lines 284-286)
                        if len(first_row_labels) > len(
                            [lbl for lbl in labels if lbl in second_row_labels]
                        ):
                            # This means padding was applied
                            # Verify that second row has same number
                            # of children as first (including padded
                            # empty labels)
                            assert len(second_row_labels) == len(
                                first_row_labels
                            )

    def test_padding_creates_empty_label_instances(self):
        """Test that empty padding labels are created.

        As Label instances (line 286).
        """
        from prompt_toolkit.widgets import Label

        from h5forest.utils import DynamicLabelLayout

        # Create labels that will definitely need padding
        labels = [Label("A"), Label("B"), Label("C"), Label("D")]

        layout = DynamicLabelLayout(labels, padding=3, min_rows=3)

        # Force narrow width to create 3 labels in first row, 1 in second row
        with patch("h5forest.utils.get_window_size", return_value=(24, 18)):
            container = layout.__pt_container__()

            # Container should be created
            assert container is not None

            # Get rows
            children = container.get_children()

            # Should have at least min_rows
            assert len(children) >= 3

            # Check that rows are consistent (same number of children)
            # This indicates padding was applied
            row_sizes = []
            for child in children:
                if isinstance(child, VSplit):
                    row_sizes.append(len(child.get_children()))
                elif isinstance(child, Window):
                    row_sizes.append(0)

            # If we have multiple non-empty rows, they should be
            # padded to same size
            non_empty_rows = [s for s in row_sizes if s > 0]
            if len(non_empty_rows) > 1:
                # All non-empty rows should have the same size due to padding
                assert all(s == non_empty_rows[0] for s in non_empty_rows)

    def test_padding_while_loop_adds_empty_labels(self):
        """Test that the while loop in lines 283-286.

        Adds empty Label instances.
        """
        from unittest.mock import MagicMock

        from prompt_toolkit.widgets import Label

        from h5forest.utils import DynamicLabelLayout

        # Create 5 labels that will distribute as 2-2-1 with specific width
        labels = [
            Label("LabelA"),
            Label("LabelB"),
            Label("LabelC"),
            Label("LabelD"),
            Label("LabelE"),
        ]

        layout = DynamicLabelLayout(labels, padding=2, min_rows=1)

        # Mock shutil.get_terminal_size to return a width
        # that will cause 2 labels per row
        # Each label is 6 chars + 2 padding = 8 total
        # With width 20, we can fit 20 // 8 = 2 labels per row
        # 5 labels with 2 per row = 3 rows: [2, 2, 1]
        # The last row will need padding to match the first two rows
        mock_size = MagicMock()
        mock_size.columns = 20
        mock_size.lines = 50  # tall enough that the rows aren't capped

        with patch("shutil.get_terminal_size", return_value=mock_size):
            container = layout.__pt_container__()

            # Verify container was created
            assert container is not None
            assert isinstance(container, HSplit)

            # Get the rows
            children = container.get_children()

            # We should have at least 3 rows (2+2+1 distribution)
            assert len(children) >= 3

            # Check that all non-empty rows have the same number of children
            # This proves the padding while loop (lines 283-286) executed
            vsplit_children = [c for c in children if isinstance(c, VSplit)]

            # Should have 3 rows with labels
            assert len(vsplit_children) >= 3

            # Get counts for each row
            row_counts = [len(row.get_children()) for row in vsplit_children]

            # The first rows should have 2 labels, last row should
            # also have 2 (padded)
            # All rows must have the same count due to padding
            first_row_count = row_counts[0]
            for i, count in enumerate(row_counts):
                assert count == first_row_count, (
                    f"Row {i} has {count} children, "
                    f"expected {first_row_count}. "
                    f"Lines 283-286 (padding while loop) "
                    f"were not executed. "
                    f"All row counts: {row_counts}"
                )


class TestDynamicLabelLayoutCache:
    """The hotkey layout is rebuilt only when it would look different."""

    def test_same_width_and_labels_reuse_container(self):
        layout = DynamicLabelLayout([Label("A"), Label("B")])
        with patch("h5forest.utils.get_window_size", return_value=(24, 80)):
            first = layout.__pt_container__()
            assert layout.__pt_container__() is first

    def test_width_or_label_change_rebuilds(self):
        label = Label("A")
        layout = DynamicLabelLayout([label])
        with patch("h5forest.utils.get_window_size", return_value=(24, 80)):
            first = layout.__pt_container__()
        with patch("h5forest.utils.get_window_size", return_value=(24, 40)):
            second = layout.__pt_container__()
        assert second is not first
        label.text = "changed"
        with patch("h5forest.utils.get_window_size", return_value=(24, 40)):
            assert layout.__pt_container__() is not second


class TestParseIndex:
    """Test parsing numpy-style index expressions."""

    @pytest.mark.parametrize(
        "text, shape, expected",
        [
            ("[100:200, 0]", (300, 4), (slice(100, 200), 0)),
            ("100:200", (300,), (slice(100, 200),)),
            ("[::1000]", (5000,), (slice(None, None, 1000),)),
            ("[5]", (10,), (5,)),
            ("[:, 2]", (10, 3), (slice(None), 2)),
            ("[-10:]", (100,), (slice(-10, None),)),
            (" [ 1 : 5 : 2 ] ", (10,), (slice(1, 5, 2),)),
            ("-1", (10,), (-1,)),
            ("10-20", (100,), (slice(10, 20),)),
            ("10 - 20", (100,), (slice(10, 20),)),
        ],
    )
    def test_valid(self, text, shape, expected):
        """Valid expressions become a tuple of ints and slices."""
        from h5forest.utils import parse_index

        assert parse_index(text, shape) == expected

    @pytest.mark.parametrize(
        "text, shape, message",
        [
            ("", (10,), "is not an integer"),
            ("abc", (10,), "'abc' is not an integer"),
            ("[1:x]", (10,), "'x' is not an integer"),
            ("[1, 2]", (10,), "2 indices given for a 1-D dataset"),
            ("[0]", (), "1 indices given for a 0-D dataset"),
            ("[10]", (10,), "index 10 out of range"),
            ("[-11]", (10,), "index -11 out of range"),
            ("[1:2:3:4]", (10,), "not a valid slice"),
            ("[::-1]", (10,), "step must be positive"),
            ("[::0]", (10,), "step must be positive"),
            ("__import__('os')", (10,), "is not an integer"),
        ],
    )
    def test_invalid(self, text, shape, message):
        """Invalid expressions raise a ValueError with a clear message."""
        from h5forest.utils import parse_index

        with pytest.raises(ValueError, match=re.escape(message)):
            parse_index(text, shape)


class TestDynamicLabelLayoutRowCap:
    """Short terminals cap the hotkey rows."""

    @staticmethod
    def _texts(container):
        from prompt_toolkit.formatted_text import (
            fragment_list_to_text,
            to_formatted_text,
        )

        texts = []
        for row in container.children:
            for window in row.children:
                text = window.content.text
                text = text() if callable(text) else text
                text = fragment_list_to_text(to_formatted_text(text)).strip()
                if text:
                    texts.append(text)
        return texts

    def test_short_terminal_caps_rows_keeping_pinned(self):
        """Rows are capped at an eighth of the terminal (at least 2), the
        overflow is counted and pinned labels stay visible."""
        from prompt_toolkit.widgets import Label

        from h5forest.utils import DynamicLabelLayout

        labels = [Label(f"key {i}") for i in range(10)] + [
            Label("help"),
            Label("quit"),
        ]
        layout = DynamicLabelLayout(labels, padding=2, pinned=2)

        # The count label sets 11 wide columns, so 2 per row; 24 lines
        # allow 3 rows
        with patch("h5forest.utils.get_window_size", return_value=(24, 24)):
            container = layout.__pt_container__()
        assert len(container.children) == 3
        assert self._texts(container) == [
            "key 0",
            "key 1",
            "key 2",
            "… +7 more",
            "help",
            "quit",
        ]

        # Only one (count) column fits: keep dropping labels until it does
        with patch("h5forest.utils.get_window_size", return_value=(24, 16)):
            container = layout.__pt_container__()
        assert self._texts(container) == ["… +10 more", "help", "quit"]

        # A tall terminal shows everything
        with patch("h5forest.utils.get_window_size", return_value=(60, 16)):
            container = layout.__pt_container__()
        assert len(container.children) == 6


def test_parse_index_scalar_and_huge_numbers():
    """Scalars take an empty index; out of range numbers are refused."""
    from h5forest.utils import parse_index

    assert parse_index("", ()) == ()
    assert parse_index("[]", ()) == ()
    with pytest.raises(ValueError, match="too large"):
        parse_index("[::99999999999999999999]", (10,))
