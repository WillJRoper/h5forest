"""A module containing utility functions and classes for the HDF5 viewer."""

import os
import re
import shutil
import threading
import time

from prompt_toolkit.layout import ConditionalContainer, HSplit, VSplit
from prompt_toolkit.layout.containers import Window
from prompt_toolkit.layout.controls import FormattedTextControl


class DynamicTitle:
    """
    A class to represent a dynamic title for the application.

    This can be used to update any title in the application dynamically.

    Attributes:
         title (str): The title to display.
    """

    def __init__(self, initial_title="Initial Title"):
        """
        Initialise the title.

        Args:
            initial_title (str): The initial title to display.
        """
        self.title = initial_title

    def __call__(self):
        """Return the current title."""
        return self.title

    def update_title(self, new_title):
        """
        Update the title.

        Args:
            new_title (str): The new title to display.
        """
        self.title = new_title


def start_dir():
    """Return the directory to suggest saving in (the working directory).

    The home directory if the working directory was deleted meanwhile.
    """
    try:
        return os.getcwd()
    except OSError:
        return os.path.expanduser("~")


def get_window_size():
    """
    Get the terminal window size in lines and characters.

    Returns:
        tuple: The number of lines and characters in the terminal window.
    """
    size = shutil.get_terminal_size()
    return size.lines, size.columns


class DynamicLabelLayout:
    """
    A layout container that dynamically arranges labels across multiple rows.

    This class wraps a list of labels or a callable that returns labels,
    and distributes them across multiple rows based on available terminal
    width. It ensures labels don't overlap and adjusts on window resize.

    Attributes:
        labels (list or callable): List of Label widgets, or a callable that
            returns a list of Labels when called.
        padding (int): Space between labels (default: 1).
        min_rows (int): Minimum number of rows to display (default: 1).
        pinned (int): Number of trailing labels kept visible when the rows
            are capped on a short terminal (default: 0).
    """

    def __init__(self, labels, padding=5, min_rows=1, pinned=0):
        """
        Initialize the dynamic label layout.

        Args:
            labels (list or callable): List of Label widgets, or a callable
                that returns a list of Labels when called.
            padding (int): Space between labels (default: 1).
            min_rows (int): Minimum number of rows (default: 1).
        """
        self.labels = labels
        self.padding = padding
        self.min_rows = min_rows
        self.pinned = pinned

    def _estimate_label_width(self, label):
        """
        Estimate the display width of a label.

        Args:
            label: A Label or ConditionalContainer widget.

        Returns:
            int: Estimated width in characters.
        """
        # For ConditionalContainer, get the inner label
        if isinstance(label, ConditionalContainer):
            inner = label.content
            # Extract text from Label widget
            if hasattr(inner, "text"):
                text = inner.text
            else:
                # Fallback estimate
                return 20
        else:
            # Direct Label widget
            if hasattr(label, "text"):
                text = label.text
            else:
                return 20

        # Add padding to the text length
        return len(text) + self.padding

    def _distribute_labels(self, available_width):
        """
        Distribute labels evenly across rows in a grid layout.

        This method calculates how many labels can fit per row, then
        distributes labels left-to-right, top-to-bottom to create
        aligned columns.

        Args:
            available_width (int): Terminal width in characters.

        Returns:
            list: List of lists, each containing labels for one row.
        """
        if available_width <= 0:
            available_width = 80  # Fallback width

        if not self.labels:
            # Return empty rows matching min_rows
            return [[] for _ in range(self.min_rows)]

        # Calculate maximum label width to ensure all labels fit
        label_widths = [
            self._estimate_label_width(label) for label in self.labels
        ]
        max_label_width = max(label_widths) if label_widths else 20

        # Calculate how many labels can fit per row based on max width
        # All labels will be padded to max_label_width, so we can fit:
        # available_width // max_label_width labels per row
        labels_per_row = max(1, available_width // max_label_width)

        # Distribute labels evenly across rows in grid fashion
        rows = []
        for i in range(0, len(self.labels), labels_per_row):
            row = self.labels[i : i + labels_per_row]
            rows.append(row)

        # Ensure minimum number of rows
        while len(rows) < self.min_rows:
            rows.append([])

        return rows

    def _get_label_text(self, label):
        """
        Extract text from a label or conditional container.

        Args:
            label: A Label or ConditionalContainer widget.

        Returns:
            str: The label's text content.
        """
        if isinstance(label, ConditionalContainer):
            inner = label.content
            if hasattr(inner, "text"):
                return inner.text
            return ""
        else:
            if hasattr(label, "text"):
                return label.text
            return ""

    def _create_padded_label(self, label, width):
        """
        Create a label padded to a specific width.

        Args:
            label: Original Label or ConditionalContainer.
            width: Target width in characters.

        Returns:
            Label with padded text (no conditional wrapping).
        """
        from prompt_toolkit.widgets import Label

        text = self._get_label_text(label)
        # Pad with spaces to reach target width
        padded_text = text.ljust(width)

        # Always return a regular Label without ConditionalContainer wrapping.
        # This ensures proper grid alignment without gaps from hidden labels.
        # Note: DynamicLabelLayout receives pre-filtered labels and does not
        # perform conditional visibility itself; any filtering is done at a
        # higher level.
        return Label(padded_text)

    def __pt_container__(self):
        """
        Generate the prompt_toolkit container dynamically.

        This method is called by prompt_toolkit during rendering, allowing
        the layout to adjust to the current terminal size.

        Returns:
            HSplit: Container with labels arranged in multiple rows.
        """
        terminal_rows, available_width = get_window_size()

        # Get current labels (call if callable, otherwise use as-is)
        current_labels = (
            self.labels() if callable(self.labels) else self.labels
        )

        # prompt_toolkit asks for the container many times per key press and
        # redraw (every layout walk); only rebuild when something changed
        key = (
            available_width,
            terminal_rows,
            tuple(self._get_label_text(label) for label in current_labels),
        )
        if key == getattr(self, "_cache_key", None):
            return self._cache_container
        self._cache_key = key
        self._cache_container = self._build_container(
            current_labels, available_width, terminal_rows
        )
        return self._cache_container

    def _build_container(
        self, current_labels, available_width, terminal_rows=None
    ):
        """Build the rows of padded labels (see ``__pt_container__``)."""
        from prompt_toolkit.widgets import Label

        # Temporarily store current labels for distribution
        original_labels = self.labels
        self.labels = current_labels

        # Distribute labels across rows
        rows = self._distribute_labels(available_width)

        # On a short terminal cap the rows so the hotkeys don't crowd out the
        # tree, replacing the overflow with a count (pinned labels such as
        # help and quit stay visible)
        max_rows = max(2, (terminal_rows or 0) // 8)
        if terminal_rows is not None and len(rows) > max_rows:
            per_row = max(len(row) for row in rows)
            split = len(current_labels) - self.pinned
            head, tail = current_labels[:split], current_labels[split:]
            keep = max(0, max_rows * per_row - 1 - len(tail))
            # The count label can widen the columns, so drop more if needed
            while True:
                more = Label(f"… +{len(head) - keep} more")
                self.labels = head[:keep] + [more] + tail
                rows = self._distribute_labels(available_width)
                if len(rows) <= max_rows or keep == 0:
                    break
                keep -= 1
            rows = rows[:max_rows]

        # Restore original labels reference
        self.labels = original_labels

        if not rows or all(not row for row in rows):
            # All rows are empty
            row_containers = []
            for _ in range(self.min_rows):
                row_containers.append(
                    Window(
                        FormattedTextControl(text=""),
                        height=1,
                    )
                )
            return HSplit(row_containers)

        # Calculate max label width for padding (for grid alignment)
        # Find the width needed for the widest label
        max_text_width = 0
        for row in rows:
            for label in row:
                text = self._get_label_text(label)
                max_text_width = max(max_text_width, len(text))

        # Add padding to account for spacing between labels
        column_width = max_text_width + self.padding

        # Find the maximum row length to ensure all rows have same count
        max_row_length = (
            max(len(row) for row in rows if row) if any(rows) else 0
        )

        # Create VSplit for each row with padded labels
        row_containers = []
        for row in rows:
            if row:
                # Pad all labels in this row to the same width
                padded_labels = [
                    self._create_padded_label(label, column_width)
                    for label in row
                ]

                # Pad row with empty labels to match max_row_length
                while len(padded_labels) < max_row_length:
                    from prompt_toolkit.widgets import Label

                    padded_labels.append(Label(" " * column_width))

                row_containers.append(VSplit(padded_labels))
            else:
                # Empty row - add empty labels matching max_row_length
                if max_row_length > 0:
                    from prompt_toolkit.widgets import Label

                    empty_labels = [
                        Label(" " * column_width)
                        for _ in range(max_row_length)
                    ]
                    row_containers.append(VSplit(empty_labels))
                else:  # pragma: no cover
                    # No labels at all - add an empty window
                    # This branch is unreachable: if any row is non-empty
                    # (required to pass line 244), max_row_length will be > 0
                    row_containers.append(
                        Window(
                            FormattedTextControl(text=""),
                            height=1,
                        )
                    )

        return HSplit(row_containers)


class WaitIndicator:
    """
    A reusable spinning wait indicator for blocking operations.

    This class provides a pulsing animated spinner with custom message
    to show users that the application is working on a task.

    Usage:
        indicator = WaitIndicator(app, "Loading data...")
        indicator.start()
        # ... do blocking work ...
        indicator.stop()

    Or use as a context manager:
        with WaitIndicator(app, "Loading data..."):
            # ... do blocking work ...
    """

    # Braille spinner characters for smooth animation
    SPINNER_CHARS = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]

    def __init__(self, app, message, update_interval=0.1, active=None):
        """
        Initialize the wait indicator.

        Args:
            app: The H5Forest application instance
            message (str): The message to display (e.g., "Loading data...")
            update_interval (float): Seconds between animation updates
                (default: 0.1)
            active (callable, optional): Frames are only drawn while this
                returns True (e.g. while the user is still searching).
        """
        self.app = app
        self.message = message
        self.update_interval = update_interval
        self.running = False
        self.thread = None
        self.active = active
        self._drawn = False

    def _animate(self):
        """Run the animation loop in a background thread."""
        idx = 0
        while self.running:
            char = self.SPINNER_CHARS[idx % len(self.SPINNER_CHARS)]
            self.app.call_in_ui(self._show_frame, char)
            idx += 1
            time.sleep(self.update_interval)

        self.app.call_in_ui(self._clear_frame)

    def _show_frame(self, char):
        """Show a frame unless the operation has already finished."""
        # Frames are queued onto the prompt-toolkit event loop. The operation
        # may finish before a queued frame gets its turn, so check again here
        # rather than letting an old spinner overwrite the final result.
        # Skip frames while the user is typing in the mini buffer: they
        # would be held until the prompt ends and then left there for good
        typing = self.app.app.layout.has_focus(self.app.mini_buffer_content)
        if not self.running or typing:
            return
        if self.active is not None and not self.active():
            # What we were waiting for no longer matters to the user
            self._clear_frame()
            return
        # Once something else is shown (an error, a refusal, a result) stop
        # drawing over it; the first frame may replace an older message
        if self._drawn and not self._is_frame(
            self.app.mini_buffer_content.text
        ):
            return
        self._drawn = True
        self.app.print(f"{char} {self.message}")

    def _is_frame(self, text):
        """Return whether ``text`` is a frame of a wait indicator."""
        return text[:1] in self.SPINNER_CHARS and text[1:2] == " "

    def _clear_frame(self):
        """Clear only this indicator, preserving newer status messages."""
        # Errors use the same mini buffer as the spinner. Only remove text that
        # is definitely one of our own frames, otherwise an error reported by
        # the worker would disappear just as the wait indicator stopped.
        text = self.app.mini_buffer_content.text
        is_indicator = any(
            text == f"{char} {self.message}" for char in self.SPINNER_CHARS
        )
        if is_indicator:
            self.app.print("")

    def start(self):
        """Start the spinning indicator."""
        if self.running:
            return  # Already running

        self.running = True
        self._drawn = False
        self.thread = threading.Thread(target=self._animate, daemon=True)
        self.thread.start()

    def stop(self):
        """Stop the spinning indicator."""
        self.running = False
        if self.thread:
            self.thread.join(timeout=1.0)  # Wait up to 1 second
            self.thread = None

    def __enter__(self):
        """Context manager entry - start the indicator."""
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit - stop the indicator."""
        self.stop()
        return False  # Don't suppress exceptions


# The original "start-end" range form, e.g. "10-20" or "10 - 20"
_LEGACY_RANGE = re.compile(r"^\s*(\d+)\s*-\s*(\d+)\s*$")


def parse_index(text, shape):
    """
    Parse a numpy-style index expression without evaluating it.

    Accepts e.g. "[100:200, 0]", "100:200", "[::1000]", "[5]", "[:, 2]"
    or "[-10:]" (brackets optional), plus the legacy "start-end" form.
    Fewer indices than axes leaves the trailing axes whole, as in numpy.

    Args:
        text (str): The expression typed by the user.
        shape (tuple): The shape of the dataset being indexed.

    Returns:
        tuple: One int or slice per index given.

    Raises:
        ValueError: If the expression is malformed or doesn't fit shape.
    """
    legacy = _LEGACY_RANGE.match(text)
    if legacy:
        text = f"{legacy[1]}:{legacy[2]}"
    text = text.strip()
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1].strip()
    # A scalar dataset has nothing to index, so nothing selects its value
    if not shape and not text:
        return ()
    parts = [part.strip() for part in text.split(",")]
    if len(parts) > len(shape):
        raise ValueError(
            f"{len(parts)} indices given for a {len(shape)}-D dataset"
        )

    def to_int(bit):
        """Parse one index, with a readable error if it is not an integer."""
        try:
            value = int(bit)
        except ValueError:
            raise ValueError(f"'{bit}' is not an integer") from None
        # HDF5 selections are 64 bit
        if not -(2**63) <= value < 2**63:
            raise ValueError(f"{bit} is too large")
        return value

    index = []
    for part, dim in zip(parts, shape):
        if ":" not in part:
            i = to_int(part)
            if not -dim <= i < dim:
                raise ValueError(f"index {i} out of range for axis of {dim}")
            index.append(i)
            continue
        bits = part.split(":")
        if len(bits) > 3:
            raise ValueError(f"'{part}' is not a valid slice")
        start, stop, step = [
            to_int(b) if b.strip() else None for b in bits
        ] + [None] * (3 - len(bits))
        if step is not None and step < 1:
            raise ValueError("slice step must be positive")
        index.append(slice(start, stop, step))
    return tuple(index)
