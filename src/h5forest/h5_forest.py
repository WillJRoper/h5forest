"""The main application for the HDF5 Forest.

This application provides a CLI application for exploring HDF5 files. This is
enabled by the h5forest entry point set up when the package is installed.

Example Usage:
    h5forest /path/to/file.hdf5

"""

import argparse
import contextlib
import errno
import os
import sys
import threading
import warnings

import h5py
from prompt_toolkit import Application
from prompt_toolkit.application import get_app
from prompt_toolkit.buffer import Buffer
from prompt_toolkit.document import Document
from prompt_toolkit.filters import Condition
from prompt_toolkit.formatted_text import ANSI, to_formatted_text
from prompt_toolkit.formatted_text.utils import split_lines
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import (
    ConditionalContainer,
    DynamicContainer,
    Float,
    FloatContainer,
    HSplit,
    VSplit,
)
from prompt_toolkit.layout.containers import Window
from prompt_toolkit.layout.controls import (
    BufferControl,
    UIContent,
    UIControl,
)
from prompt_toolkit.layout.dimension import Dimension
from prompt_toolkit.layout.layout import Layout
from prompt_toolkit.mouse_events import MouseEventType
from prompt_toolkit.output import ColorDepth
from prompt_toolkit.utils import get_cwidth
from prompt_toolkit.widgets import Frame, TextArea

from h5forest._version import __version__
from h5forest.bindings import H5KeyBindings
from h5forest.config import ConfigManager
from h5forest.errors import error_handler
from h5forest.help_page import FragmentLexer, tab_bar
from h5forest.node import escape_controls
from h5forest.plotting import HistogramPlotter, ScatterPlotter
from h5forest.progress import stop_workers
from h5forest.styles import make_style
from h5forest.tree import Tree, TreeProcessor
from h5forest.utils import DynamicTitle, get_window_size

# Children inserted per UI update when loading a huge group in the background
CHILD_LOAD_BATCH = 1000

# Default pane sizes (window mode can change them for the session): the
# right-hand panel's share of the terminal width (percent) and the height of
# the metadata/attributes row (lines, including the frame border)
DEFAULT_RIGHT_PANEL_PERCENT = 50


def default_bottom_panel_height():
    """Return the default metadata/attributes row height.

    A quarter of the terminal, between 4 and 10 lines (frame border
    included), so small terminals keep room for the tree.
    """
    return max(4, min(10, get_window_size()[0] // 4))


def is_stacked():
    """Return whether panes should be stacked rather than side by side.

    True when the terminal is visually taller than it is wide (cells are
    roughly twice as tall as they are wide), e.g. a vertical tmux split.
    """
    rows, cols = get_window_size()
    return cols < 2 * rows


class PlotControl(UIControl):
    """Show ``render(width, height)``'s ANSI text, rebuilt at every size."""

    def __init__(self, render):
        """Store the ``render(width, height)`` callable that makes the text."""
        self.render = render

    def create_content(self, width, height):
        """Render the ANSI text for this size into prompt_toolkit lines."""
        # This runs on every redraw, so an error escaping here would crash
        # the event loop again and again: show it in the pane instead
        try:
            text = self.render(width, height)
        except Exception as e:
            text = f"Cannot draw this plot: {e}"
        lines = list(split_lines(to_formatted_text(ANSI(text))))
        return UIContent(get_line=lines.__getitem__, line_count=len(lines))


class _EagerEscapeBindings(KeyBindings):
    """Key bindings where Esc never waits to start an Alt/Meta sequence.

    prompt_toolkit's default Emacs bindings use Esc as a prefix (Esc - and
    Esc <digit> set a repeat count), so a key pressed quickly after Esc was
    swallowed or, with a count left set, crashed Down. h5forest has no
    multi-key bindings, so every Esc binding is eager.
    """

    def add(self, *keys, **kwargs):
        """Register a binding, eager when it is a lone Esc."""
        if keys == ("escape",):
            kwargs.setdefault("eager", True)
        return super().add(*keys, **kwargs)


class H5Forest:
    """The main application for the HDF5 Forest.

    This class is a singleton. Any attempt to create a new instance will
    return the existing instance. This makes the instance available globally.

    Attributes:
        tree (Tree):
            The tree object representing the HDF5 file. Each Group or
            Dataset in the HDF5 file is represented by a Node object.
        flag_values_visible (bool):
            A flag to control the visibility of the values text area.
        _flag_normal_mode (bool):
            A flag to control the normal mode of the application.
        _flag_jump_mode (bool):
            A flag to control the jump mode of the application.
        _flag_dataset_mode (bool):
            A flag to control the dataset mode of the application.
        _flag_window_mode (bool):
            A flag to control the window mode of the application.
        _flag_plotting_mode (bool):
            A flag to control the plotting mode of the application.
        _flag_hist_mode (bool):
            A flag to control the histogram mode of the application.
        _flag_search_mode (bool):
            A flag to control the search mode of the application.
        config (ConfigManager):
            The configuration manager for the application.
        tree_processor (TreeProcessor):
            The tree processor for rendering the tree.
        mode_title (DynamicTitle):
            A dynamic title for the mode hotkeys panel.
        scatter_plotter (ScatterPlotter):
            The scatter plotter for hexbin plots.
        histogram_plotter (HistogramPlotter):
            The histogram plotter for histogram plots.
        tree_buffer (Buffer):
            The buffer for the tree text area.
        jump_keys (VSplit):
            The hotkeys for the jump mode.
        dataset_keys (VSplit):
            The hotkeys for the dataset mode.
        window_keys (VSplit):
            The hotkeys for the window mode.
        kb (KeyBindings):
            The keybindings for the application.
        value_title (DynamicTitle):
            A dynamic title for the values text area.
        tree_content (TextArea):
            The text area for the tree.
        metadata_content (TextArea):
            The text area for the metadata.
        attributes_content (TextArea):
            The text area for the attributes.
        values_content (TextArea):
            The text area for the values.
        mini_buffer_content (TextArea):
            The text area for the mini buffer.
        hot_keys (VSplit):
            The hotkeys for the application.
        prev_row (int):
            The previous row the cursor was on. This means we can avoid
            updating the metadata and attributes when the cursor hasn't moved.
        tree_frame (Frame):
            The frame for the tree text area.
        metadata_frame (Frame):
            The frame for the metadata text area.
        attrs_frame (Frame):
            The frame for the attributes text area.
        values_frame (Frame):
            The frame for the values text area.
        mini_buffer (Frame):
            The frame for the mini buffer text area.
        layout (Layout):
            The layout of the application.
        user_input (str):
            A container for the user input from the most recent mini buffer.
        app (Application):
            The main application object.
    """

    # Singleton instance
    _instance = None

    def __new__(cls, *args, **kwargs):
        """Create a new instance of the class.

        This method ensures that only one instance of the class is created.

        This method takes precedence over the usual __init__ method.
        """
        if cls._instance is None:
            cls._instance = super(H5Forest, cls).__new__(cls)
            # Call the init method explicitly to initialize the instance
            cls._instance._init(*args, **kwargs)
        return cls._instance

    def _init(self, hdf5_filepath, use_default_config=False):
        """Initialise the application.

        Constructs all the frames necessary for the app, builds the HDF5 tree
        (populating only the root), and populates the Layout.

        Args:
            hdf5_filepath (str):
                The path to the HDF5 file to be explored.
            use_default_config (bool):
                Whether to use the default configuration or load the users.
        """
        # Load configuration and the plotting options it validates, keeping
        # any warnings to show in the TUI (stderr is hidden behind the full
        # screen interface)
        with warnings.catch_warnings(record=True) as config_warnings:
            warnings.simplefilter("always")
            self.config = ConfigManager(use_default=use_default_config)

            # Pull every plotting section through ConfigManager's validation
            # before constructing either plotter. Both plotters receive the
            # same mapping because figure and save options are shared, while
            # each subclass picks out its own scatter or histogram section.
            # Keeping this plumbing here also means plotting.py never needs to
            # know where config files live.
            plotting_config = {
                section: self.config.get_plotting_options(section)
                for section in (
                    "figure",
                    "scatter",
                    "histogram",
                    "density",
                    "save",
                    "kitty",
                )
            }
            plotting_config["backend"] = self.config.get_plotting_backend()
            self.scatter_plotter = ScatterPlotter(plotting_config)
            self.histogram_plotter = HistogramPlotter(plotting_config)

        # We do, set up the Tree with the file
        # This will parse the root of the HDF5 file ready to populate the
        # tree text area
        self.tree = Tree(hdf5_filepath)

        # Set up the tree processor
        self.tree_processor = TreeProcessor(self.tree)

        # Define flags we need to control behaviour
        self.flag_values_visible = False
        self.flag_progress_bar = False
        self.flag_expanded_attrs = False
        self.flag_help_visible = False
        self.flag_plot_view_visible = False

        self.flag_info_hidden = False

        # Pane sizes, adjusted from window mode
        self.right_panel_percent = DEFAULT_RIGHT_PANEL_PERCENT
        # None follows the terminal height until window mode resizes it
        self.bottom_panel_height = None

        # Define the leader key mode flags
        # NOTE: These must be unset when the leader mode is exited, and in
        # _flag_normal_mode when the escape key is pressed
        self._flag_normal_mode = True
        self._flag_jump_mode = False
        self._flag_dataset_mode = False
        self._flag_window_mode = False
        self._flag_plotting_mode = False
        self._flag_hist_mode = False
        self._flag_search_mode = False
        # Enter was pressed on a search before its index was ready
        self._search_accept_pending = False
        self._flag_in_prompt = False  # Track if we're in a prompt_yn dialog

        # Timer for debouncing search input
        self.search_timer = None

        # Goto mode jump history (Node objects, see jump_funcs)
        self.jump_back = []
        self.jump_forward = []

        # Attributes for dynamic titles
        self.value_title = DynamicTitle("Values")
        self.mode_title = DynamicTitle("Normal Mode")

        # Set up the text areas that will populate the layout
        self.tree_buffer = None
        self.tree_content = None
        self.metadata_content = None
        self.attributes_content = None
        self.values_content = None
        self.mini_buffer_content = None
        # A message that arrived while the user was typing in the mini buffer
        self._pending_message = None
        # Threads loading the children of huge groups in the background
        self._loaders = []
        self._loaders_stopped = False
        # Prompts waiting for the current prompt to end (see input)
        self._queued_prompts = []
        # Where the open text prompt returns focus, and its modes (see input)
        self._prompt_return = (None, (False, False, False))
        self.progress_bar_content = None
        self.plot_content = None
        self.hist_content = None
        self._init_text_areas()

        # We need to hang on to some information to avoid over the
        # top computations running in the background for threaded functions
        self.prev_row = None

        # Set up the layout
        self.tree_frame = None
        self.metadata_frame = None
        self.attrs_frame = None
        self.values_frame = None
        self.plot_frame = None
        self.hist_frame = None
        self.layout = None
        self._init_layout()

        # Initialise a container for user input
        self.user_input = None

        # Set up the main application
        self.kb = _EagerEscapeBindings()
        # Swallow an Esc nothing else wants (added first, so any other
        # active Esc binding wins)
        self.kb.add("escape")(lambda event: None)
        # prompt_toolkit's default Emacs bindings would reset read-only
        # panes (Ctrl-O), insert a raw control character (Ctrl-Z) or eat
        # the next key (Ctrl-Q)
        for key in ("c-o", "c-z", "c-q"):
            self.kb.add(key)(lambda event: None)
        self.app = Application(
            layout=self.layout,
            key_bindings=self.kb,
            full_screen=True,
            mouse_support=False,
            # Recompute the hotkeys and mode title just before each draw:
            # state can change after the redraw was requested (the plot view
            # opening did), leaving them stale until the next key press
            before_render=lambda app: self.refresh(app),
            refresh_interval=None,
            style=make_style(self.config.cursor_style()),
            # A kitty image is named by the exact colour of its cells, which
            # fewer colours would round to another image's
            color_depth=(
                ColorDepth.TRUE_COLOR
                if self.scatter_plotter.backend == "kitty"
                else None
            ),
        )
        # prompt_toolkit waits 0.5s to tell a lone Esc from an Alt sequence,
        # then 1s more because its default bindings use Esc as a prefix, so
        # Esc felt dead and a following key was handled with it (Esc, q on
        # the help page quit the app). h5forest has no multi-key bindings.
        # ponytail: fixed 0.1s, may split escape sequences on very laggy SSH
        self.app.ttimeoutlen = 0.1
        self.app.timeoutlen = 0.1

        # Set up the app bindings (this must be done after the app is created
        # because we need to pass the app instance to the bindings)
        self.bindings = H5KeyBindings(self)
        self.bindings._init_bindings()

        # Surface config problems where the user will actually see them
        if config_warnings:
            self.print(
                "\n".join(str(w.message).strip() for w in config_warnings)
            )

        # Update everything to start in a good state
        self.update_hotkeys_panel()
        self.update_mode_title()
        self.app.invalidate()

    def run(self, start_path=None):
        """Run the application, optionally selecting an HDF5 path."""
        try:
            self.app.run(pre_run=lambda: self._prepare_startup(start_path))
        finally:
            self.stop_loaders()
            # Do not leave an image behind in the terminal's memory
            if self.flag_plot_view_visible:
                self.plot_view_plotter.end_view()
                self.app.output.flush()

    def _prepare_startup(self, start_path):
        """Select the starting node before any background loads begin."""
        root = self.tree.root
        node = root
        opened = [root]

        if start_path is not None:
            component = "/"
            try:
                for name in start_path.split("/"):
                    if name in ("", "."):
                        continue
                    component = name
                    if node.has_children and not node.is_expanded:
                        node.open_lazily()
                        opened.append(node)
                    node = node.load_named_child(name)
                    if node.kind == "Broken link":
                        raise KeyError(name)

                if node.has_children and not node.is_expanded:
                    node.open_lazily()
                    opened.append(node)
            except (KeyError, OSError, RuntimeError, ValueError):
                for group in reversed(opened[1:]):
                    group.close_node()
                opened = [root]
                node = root
                self.print(
                    f"Cannot open HDF5 path {escape_controls(start_path)!r}; "
                    f"failed at {escape_controls(component)!r}; "
                    "showing the root."
                )

            text = self.tree.get_tree_text()
            row = self.tree.nodes_by_row.index(node)
            position = sum(
                len(line) + 1 for line in self.tree.tree_text_split[:row]
            )
            self.set_cursor_position(text, position)
            # No cursor event is emitted if the position has not changed.
            self.cursor_moved_action(None)

        for group in opened:
            self.load_children_in_background(group)

    def stop_loaders(self):
        """Stop background loads and indexing and wait for them to finish.

        A daemon thread frozen part way through an h5py call at interpreter
        shutdown deadlocks HDF5's own clean up, so quitting while a large
        group is still loading would hang without this.
        """
        self._loaders_stopped = True
        for thread in self._loaders:
            thread.join(timeout=5)
        self._loaders = []
        self.tree.stop_index_threads()
        stop_workers()

    def load_children_in_background(self, node):
        """Load the children ``node.open_node`` skipped, without blocking.

        Groups can have hundreds of thousands of children. Only the first
        ``h5forest.node.CHILD_PRELOAD`` are read when a group is opened (the
        root at start-up, or one the user expands); the rest are read here
        in a worker thread and inserted in batches on the UI thread. Must
        be called with the event loop running.

        Args:
            node (Node):
                The group that was just opened.
        """
        if not node.unloaded_keys:
            return
        tree = self.tree
        generation = node.generation
        batches = node.load_remaining_children(CHILD_LOAD_BATCH)

        def stale():
            # The group was collapsed (or rebuilt), or the app is quitting
            """Return whether these children are no longer wanted."""
            return generation != node.generation or self._loaders_stopped

        def insert(nodes):
            """Add a batch of children to the tree, keeping the cursor put."""
            if stale():
                return
            cursor = self.tree_buffer.cursor_position
            row = tree.append_children(node, nodes)
            if row is None:
                return
            # Rows inserted above the cursor push its text down: move the
            # cursor with it so it stays on the same node
            if row <= self.current_row:
                cursor += sum(len(n.to_tree_text()) + 1 for n in nodes)
            self.set_cursor_position(tree.tree_text, cursor)

        # Each insert costs time in proportion to the whole tree, so batches
        # read while an insert is waiting for the UI join it: a huge group
        # gets a few big inserts, not hundreds that queue up back to back
        pending = []
        lock = threading.Lock()
        scheduled = [False]

        def flush():
            """Insert everything read so far (UI thread)."""
            with lock:
                nodes = pending[:]
                pending.clear()
                scheduled[0] = False
            insert(nodes)

        @error_handler
        def work():
            """Read the remaining children in batches for the UI."""
            try:
                for nodes in batches:
                    if stale():
                        return
                    with lock:
                        pending.extend(nodes)
                        need_flush = not scheduled[0]
                        scheduled[0] = True
                    if need_flush:
                        self.call_in_ui(flush)
            finally:
                # Close the file the generator holds open, in this thread
                batches.close()

        thread = threading.Thread(target=work, daemon=True)
        self._loaders = [t for t in self._loaders if t.is_alive()]
        self._loaders.append(thread)
        thread.start()

    @property
    def current_row(self):
        """Return the row under the cursor.

        Returns:
            int:
                The row under the cursor.
        """
        # Get the tree content
        doc = self.tree_buffer.document

        # Get the current cursor row
        current_row = doc.cursor_position_row

        return current_row

    @property
    def current_column(self):
        """Return the column under the cursor.

        Returns:
            int:
                The column under the cursor.
        """
        # Get the tree content
        doc = self.tree_buffer.document

        # Get the current cursor row
        current_col = doc.cursor_position_col

        return current_col

    @property
    def current_position(self):
        """Return the current position in the tree.

        Returns:
            int:
                The current position in the tree.
        """
        return self.tree_buffer.document.cursor_position

    @property
    def flag_normal_mode(self):
        """Return the normal mode flag.

        This accounts for whether we are awaiting user input in the mini
        buffer.

        Returns:
            bool:
                The flag for normal mode.
        """
        return self._flag_normal_mode and not self.app.layout.has_focus(
            self.mini_buffer_content
        )

    @property
    def flag_jump_mode(self):
        """Return the jump mode flag.

        This accounts for whether we are awaiting user input in the mini
        buffer.

        Returns:
            bool:
                The flag for jump mode.
        """
        return self._flag_jump_mode and not self.app.layout.has_focus(
            self.mini_buffer_content
        )

    @property
    def flag_dataset_mode(self):
        """Return the dataset mode flag.

        This accounts for whether we are awaiting user input in the mini
        buffer.

        Returns:
            bool:
                The flag for dataset mode.
        """
        return self._flag_dataset_mode and not self.app.layout.has_focus(
            self.mini_buffer_content
        )

    @property
    def flag_window_mode(self):
        """Return the window mode flag.

        This accounts for whether we are awaiting user input in the mini
        buffer.

        Returns:
            bool:
                The flag for window mode.
        """
        return self._flag_window_mode and not self.app.layout.has_focus(
            self.mini_buffer_content
        )

    @property
    def flag_plotting_mode(self):
        """Return the plotting mode flag.

        This accounts for whether we are awaiting user input in the mini
        buffer.

        Returns:
            bool:
                The flag for plotting mode.
        """
        return self._flag_plotting_mode and not self.app.layout.has_focus(
            self.mini_buffer_content
        )

    @property
    def flag_hist_mode(self):
        """Return the histogram mode flag.

        This accounts for whether we are awaiting user input in the mini
        buffer.

        Returns:
            bool:
                The flag for histogram mode.
        """
        return self._flag_hist_mode and not self.app.layout.has_focus(
            self.mini_buffer_content
        )

    @property
    def flag_search_mode(self):
        """Return the search mode flag.

        This accounts for whether we are in search mode and the search
        buffer has focus.

        Returns:
            bool:
                The flag for search mode.
        """
        return self._flag_search_mode and self.app.layout.has_focus(
            self.search_content
        )

    @property
    def flag_in_prompt(self):
        """Return whether we are currently in a yes/no prompt.

        Returns:
            bool:
                The flag for being in a yes/no prompt.
        """
        return self._flag_in_prompt

    @property
    def tree_has_focus(self):
        """Return whether the tree content has focus.

        Returns:
            bool:
                True if the tree content has focus, False otherwise.
        """
        return self.app.layout.has_focus(self.tree_content)

    @property
    def dataset_values_has_content(self):
        """Return whether the dataset values content has any text.

        Returns:
            bool:
                True if the values content has text, False otherwise.
        """
        return len(self.values_content.text) > 0

    @property
    def histogram_config_has_focus(self):
        """Return whether the histogram configuration has focus.

        Returns:
            bool:
                True if the histogram configuration has focus, False otherwise.
        """
        return self.app.layout.has_focus(self.hist_content)

    @property
    def plot_config_has_focus(self):
        """Return whether the plot configuration has focus.

        Returns:
            bool:
                True if the plot configuration has focus, False otherwise.
        """
        return self.app.layout.has_focus(self.plot_content)

    def return_to_normal_mode(self):
        """Return to normal mode."""
        self._flag_normal_mode = True
        self._flag_jump_mode = False
        self._flag_dataset_mode = False
        self._flag_window_mode = False
        self._flag_plotting_mode = False
        self._flag_hist_mode = False
        self._flag_search_mode = False
        self._flag_in_prompt = False  # Track if we're in a prompt_yn dialog

    def _init_text_areas(self):
        """Initialise the content for each frame."""
        # Buffer for the tree content itself
        self.tree_buffer = Buffer(
            on_cursor_position_changed=self.cursor_moved_action,
            read_only=True,
        )

        # Set the text of the buffer
        self.tree_buffer.set_document(
            Document(
                text=self.tree.get_tree_text(),
                cursor_position=0,
            ),
            bypass_readonly=True,
        )

        self.tree_content = Window(
            content=BufferControl(
                buffer=self.tree_buffer,
                input_processors=[self.tree_processor],
                focusable=True,
            ),
        )
        self.tree_content.content.mouse_handler = self._create_mouse_handler(
            self.tree_content
        )

        # Get the root node, we'll need to to populate the initial metadata
        # and attributes
        root_node = self.tree.root

        self.metadata_content = TextArea(
            text="Metadata details here...",
            scrollbar=False,
            focusable=False,
            read_only=True,
        )
        self.metadata_content.text = root_node.get_meta_text()

        self.attributes_content = TextArea(
            text="Attributes here...",
            read_only=True,
            scrollbar=True,
            focusable=True,
        )
        self.attributes_content.text = root_node.get_attr_text()
        self.attributes_content.control.mouse_handler = (
            self._create_mouse_handler(self.attributes_content)
        )

        self.values_content = TextArea(
            text="Values here...",
            read_only=True,
            scrollbar=True,
            focusable=False,
        )

        self.mini_buffer_content = TextArea(
            text=f"Welcome to h5forest! (v{__version__})",
            scrollbar=False,
            focusable=True,
            read_only=False,
        )

        self.input_buffer_content = TextArea(
            text="",
            scrollbar=False,
            focusable=False,
            read_only=True,
        )

        self.progress_bar_content = TextArea(
            text="",
            scrollbar=False,
            focusable=False,
            read_only=True,
        )

        # A buffer that will be used for searching
        self.search_content = TextArea(
            text="",
            scrollbar=False,
            focusable=True,
            read_only=False,
            height=1,
            multiline=False,
        )
        # Attach on_text_changed handler for real-time search
        self.search_content.buffer.on_text_changed += (
            self._on_search_text_changed
        )

        # The help overlay (filled with a page of key bindings when opened)
        self.help_page = 0
        self.help_lexer = FragmentLexer()
        self.help_content = TextArea(
            text="",
            scrollbar=True,
            focusable=True,
            read_only=True,
            wrap_lines=False,
            lexer=self.help_lexer,
        )

        self.plot_content = TextArea(
            text=self.scatter_plotter.default_plot_text,
            scrollbar=True,
            focusable=True,
            read_only=True,
        )

        self.hist_content = TextArea(
            text=self.histogram_plotter.default_plot_text,
            scrollbar=True,
            focusable=True,
            read_only=True,
        )

        # The terminal plot view, drawn to fit whatever size it is given
        self.plot_view_content = Window(
            PlotControl(lambda w, h: self.plot_view_plotter.view(w, h))
        )

    def set_cursor_position(self, text, new_cursor_pos):
        """Set the cursor position in the tree.

        This is a horrid workaround but seems to be the only way to do it
        in prompt_toolkit. We reset the entire Document with the
        tree content text and a new cursor position.
        """
        # Create a new tree_content document with the updated cursor
        # position
        self.tree_buffer.set_document(
            Document(text=text, cursor_position=new_cursor_pos),
            bypass_readonly=True,
        )

    def cursor_moved_action(self, event):
        """Apply changes when the cursor has been moved.

        This will update the metadata and attribute outputs to display
        what is currently under the cursor.
        """
        # Get the current node
        try:
            node = self.tree.get_current_node(self.current_row)
            self.metadata_content.text = node.get_meta_text()
            self.attributes_content.text = node.get_attr_text()

        except IndexError:
            height = self.tree.height
            if height:
                # Past the last row: move to its start, which calls back here
                # to show that node
                lines = self.tree.tree_text_split[: height - 1]
                self.set_cursor_position(
                    self.tree.tree_text,
                    new_cursor_pos=sum(len(line) + 1 for line in lines),
                )
            else:
                # A search left the tree empty
                self.set_cursor_position(self.tree.tree_text, new_cursor_pos=0)
                self.metadata_content.text = ""
                self.attributes_content.text = ""

        get_app().invalidate()

    def _init_layout(self):
        """Initialise the layout."""

        # Widths are callables so they are re-evaluated on every render and
        # follow the terminal when it is resized
        def half_width():
            """Return half the terminal width (all of it when stacked)."""
            cols = get_window_size()[1]
            return cols if is_stacked() else cols // 2

        def right_width():
            """Return the right-hand panel width (all of it when stacked)."""
            cols = get_window_size()[1]
            if is_stacked():
                return cols
            return cols * self.right_panel_percent // 100

        def right_visible():
            """Return whether anything is shown in the right-hand panel."""
            return (
                self.flag_values_visible
                # The raw flags: a panel stays shown while one of its rows
                # is edited in the input line
                or self._flag_plotting_mode
                or len(self.scatter_plotter) > 0
                or self._flag_hist_mode
                or len(self.histogram_plotter) > 0
                or self.flag_expanded_attrs
            )

        def bottom_height():
            """Return the height of the metadata/attributes panes.

            Stacked, each pane gets half the row so the pair costs the same
            height as side by side.
            """
            height = self.bottom_panel_height or default_bottom_panel_height()
            return max(3, (height + 1) // 2) if is_stacked() else height

        def info_height():
            """Return the info panes' height, shrinking in a short terminal
            (a long message shown, or the row grown in a taller terminal)
            rather than overflowing it."""
            height = bottom_height()
            return Dimension(min=min(3, height), preferred=height, max=height)

        def tree_width():
            """Return the width of the tree."""
            # If values, hist, or plot are visible, the tree shares the width
            # with the right-hand panel (unless they are stacked)
            if right_visible() and not is_stacked():
                return get_window_size()[1] - right_width()
            return get_window_size()[1]

        # Create each individual element of the UI before packaging it
        # all into the layout
        self.tree_frame = Frame(
            self.tree_content,
            title="[1] HDF5 File Tree",
            width=tree_width,
        )

        # Set up the metadata and attributes frames with their shared height
        # function controlling their height (these are placed next to each
        # other in a VSplit below)
        self.metadata_frame = Frame(
            self.metadata_content,
            title="Metadata",
            height=info_height,
        )
        self.attrs_frame = ConditionalContainer(
            Frame(
                self.attributes_content,
                title="[2] Attributes",
                height=info_height,
                width=half_width,
            ),
            filter=Condition(lambda: not self.flag_expanded_attrs),
        )
        self.expanded_attrs_frame = ConditionalContainer(
            Frame(
                self.attributes_content,
                title="[2] Attributes",
                width=right_width,
            ),
            filter=Condition(lambda: self.flag_expanded_attrs),
        )

        # Set up the values frame (this is where we'll display the values of
        # a dataset)
        self.values_frame = Frame(
            self.values_content,
            title=lambda: f"[3] {self.value_title()}",
        )

        # Set up the mini buffer and input buffer (these are where we'll
        # display messages to the user and accept input)
        self.mini_buffer = ConditionalContainer(
            Frame(
                self.mini_buffer_content,
                # Grow for multi-line (and wrapped) messages, but never take
                # over the screen
                height=lambda: min(
                    self._message_box_max(), self._message_lines() + 2
                ),
            ),
            # Shown empty too while it has focus: a fresh prompt's input line
            filter=Condition(
                lambda: (
                    bool(self.mini_buffer_content.text)
                    or self.app.layout.has_focus(self.mini_buffer_content)
                )
            ),
        )
        self.input_buffer = ConditionalContainer(
            Frame(
                self.input_buffer_content,
                # A long prompt (many field names, the chunking question)
                # wraps rather than hiding its end
                height=lambda: min(
                    self._message_box_max(),
                    self._message_lines(self.input_buffer_content.text) + 2,
                ),
            ),
            filter=Condition(lambda: len(self.input_buffer_content.text) > 0),
        )

        # Search buffer
        self.search_buffer = ConditionalContainer(
            Frame(
                self.search_content,
                height=3,
            ),
            filter=Condition(lambda: self._flag_search_mode),
        )

        # Wrap those frames that need it in conditional containers
        self.values_frame = ConditionalContainer(
            content=self.values_frame,
            filter=Condition(lambda: self.flag_values_visible),
        )

        # Set up the hotkeys frame
        self.hotkeys_frame = Frame(HSplit([]), title=self.mode_title)

        # Set up the plot frame
        self.plot_frame = ConditionalContainer(
            Frame(
                self.plot_content,
                title="[4] Plotting",
            ),
            filter=Condition(
                lambda: (
                    self._flag_plotting_mode or len(self.scatter_plotter) > 0
                )
            ),
        )

        # Set up the plot frame
        self.hist_frame = ConditionalContainer(
            Frame(
                self.hist_content,
                title="[5] Histogram",
            ),
            filter=Condition(
                lambda: self._flag_hist_mode or len(self.histogram_plotter) > 0
            ),
        )

        # The help overlay floats over the panes, its title the page tabs
        self.help_frame = ConditionalContainer(
            Frame(
                self.help_content,
                title=lambda: tab_bar(self.help_page),
                width=lambda: Dimension(preferred=self._help_size()[1]),
                height=lambda: Dimension(preferred=self._help_size()[0]),
            ),
            filter=Condition(lambda: self.flag_help_visible),
        )
        # The plot view does the same
        self.plot_view_frame = ConditionalContainer(
            Frame(self.plot_view_content, title="Plot"),
            filter=Condition(lambda: self.flag_plot_view_visible),
        )
        not_plot_view = Condition(lambda: not self.flag_plot_view_visible)

        # Set up the progress bar and buffer conditional containers
        self.progress_frame = ConditionalContainer(
            Frame(self.progress_bar_content, height=3),
            filter=Condition(lambda: self.flag_progress_bar),
        )
        buffers = HSplit(
            [
                self.input_buffer,
                self.mini_buffer,
                self.search_buffer,
            ]
        )

        # Panes sit side by side, or stacked when the terminal is taller than
        # it is wide. Both arrangements hold the same frames; only one is in
        # the layout at a time
        right_panes = [
            self.expanded_attrs_frame,
            self.values_frame,
            self.plot_frame,
            self.hist_frame,
        ]
        wide_top = VSplit(
            [
                self.tree_frame,
                # Allowed to shrink below its panes' minimum: a short
                # terminal then squeezes this column, not the whole screen
                HSplit(
                    right_panes,
                    width=lambda: Dimension(min=0, max=right_width()),
                    height=Dimension(min=0),
                ),
            ]
        )
        # Stacked, the window mode width keys resize the panes' height share
        stacked_top = HSplit(
            [
                HSplit(
                    [self.tree_frame],
                    height=lambda: Dimension(
                        weight=100 - self.right_panel_percent
                    ),
                ),
                ConditionalContainer(
                    HSplit(
                        right_panes,
                        height=lambda: Dimension(
                            min=0, weight=self.right_panel_percent
                        ),
                    ),
                    filter=Condition(right_visible),
                ),
            ]
        )
        info_panes = [self.metadata_frame, self.attrs_frame]
        wide_info = VSplit(info_panes)
        stacked_info = HSplit(info_panes)

        # Layout using split views
        self.layout = Layout(
            HSplit(
                [
                    FloatContainer(
                        HSplit(
                            [
                                ConditionalContainer(
                                    DynamicContainer(
                                        lambda: (
                                            stacked_top
                                            if is_stacked()
                                            else wide_top
                                        )
                                    ),
                                    filter=not_plot_view,
                                ),
                                ConditionalContainer(
                                    DynamicContainer(
                                        lambda: (
                                            stacked_info
                                            if is_stacked()
                                            else wide_info
                                        )
                                    ),
                                    filter=not_plot_view
                                    & Condition(
                                        lambda: not self.flag_info_hidden
                                    ),
                                ),
                            ]
                        ),
                        floats=[Float(self.help_frame)],
                    ),
                    self.plot_view_frame,
                    self.hotkeys_frame,
                    self.progress_frame,
                    buffers,
                ]
            )
        )

    def help_width(self):
        """Return the columns a help page may use inside the overlay."""
        # The overlay leaves a margin each side; inside it the frame border,
        # scrollbar and a space
        return max(20, get_window_size()[1] - 10)

    def _help_size(self):
        """Return the (lines, columns) the help overlay wants."""

        def width(fragments):
            return sum(get_cwidth(text) for _, text in fragments)

        lines = self.help_lexer.lines
        rows, cols = get_window_size()
        # Wide enough for the page and the tabs, inside the frame border
        # and scrollbar
        wanted = max([width(tab_bar(0)) + 4] + [width(x) for x in lines]) + 3
        return (min(len(lines) + 2, max(3, rows - 8)), min(wanted, cols - 4))

    @staticmethod
    def _message_box_max():
        """Return the tallest the message (or input) box may grow.

        At most 12 lines, and a third of the terminal, so the panes keep
        enough room to be drawn.
        """
        return max(3, min(12, get_window_size()[0] // 3))

    def _message_lines(self, text=None):
        """Return how many screen lines the message box text (or ``text``)
        wraps to."""
        if text is None:
            text = self.mini_buffer_content.text
        width = max(1, get_window_size()[1] - 2)  # inside the frame border
        return sum(
            max(1, -(-get_cwidth(line) // width)) for line in text.split("\n")
        )

    def print(self, *args):
        """Print a single line to the mini buffer.

        The message stays visible until it is replaced by another message or
        dismissed by the user (see the ``dismiss_message`` keymap).

        Args:
            *args:
                Variable arguments to print.
        """
        self.call_in_ui(self._show_message, " ".join(str(a) for a in args))

    def _show_message(self, text):
        """Put text in the mini buffer (UI thread only).

        The mini buffer doubles as the input line, so while the user is
        typing a message is held back and shown once they finish rather
        than overwriting what they typed.
        """
        if self.app.layout.has_focus(self.mini_buffer_content):
            # Keep every held message, e.g. a result that finished while the
            # user typed and then the prompt's own reply
            if self._pending_message is not None:
                text = f"{self._pending_message}\n{text}"
            self._pending_message = text
            return
        self.mini_buffer_content.text = text
        self.app.invalidate()

    def _prompt_active(self):
        """Return whether a y/n question or text prompt is open."""
        return self._flag_in_prompt or bool(
            self.input_buffer_content.text
            and self.app.layout.has_focus(self.mini_buffer_content)
        )

    def _run_queued_prompt(self):
        """Open the next prompt that was waiting for the last one to end."""
        # A queued plot view is not a prompt: carry on past it
        while self._queued_prompts and not self._prompt_active():
            self._queued_prompts.pop(0)()

    def _prompt_ended(self):
        """Open the next queued prompt, then show held messages.

        In that order: a queued prompt that opens holds the messages again,
        rather than overwriting them with its own text.
        """
        self._run_queued_prompt()
        self._show_pending_message()

    def _show_pending_message(self):
        """Show a message held back while the user was typing."""
        if self._pending_message is not None:
            text, self._pending_message = self._pending_message, None
            self._show_message(text)

    def call_in_ui(self, func, *args):
        """Run ``func(*args)`` on the UI thread.

        prompt_toolkit state must only be touched from the thread running the
        event loop. Worker threads (statistics, plotting, search indexing)
        route their UI updates through here so they never race the renderer.
        Called from the UI thread (or before the app runs) it runs directly.
        From a worker once the app has quit it is dropped: there is no UI
        left to update.
        """
        loop = self.app.loop
        if threading.current_thread() is threading.main_thread():
            func(*args)
        elif loop is not None:
            try:
                loop.call_soon_threadsafe(func, *args)
            except RuntimeError:
                # The loop closed after we looked (quitting)
                pass

    def input(self, prompt, callback, mini_buffer_text=""):
        """Accept input from the user.

        Note, this is pretty hacky! It will store the input into
        self.user_input which will then be processed by the passed
        callback function. This call back function must take self as
        its only argument and it must safely process the input handling
        possible errors gracefully.

        Args:
            prompt (str):
                The string/s to print to the mini buffer.
            callback (function):
                The function using user input.
        """
        # Only one prompt at a time: one opened from the background (e.g. a
        # save that just finished) waits until the current prompt ends
        if self._prompt_active():
            self._queued_prompts.append(
                lambda: self.input(prompt, callback, mini_buffer_text)
            )
            return

        # Remember where focus was, to return it when the prompt ends.
        # Plot, histogram and search modes survive a cancelled prompt: their
        # panels (where focus returns) are only shown in those modes
        current_focus = self.app.layout.current_window
        modes = (
            self._flag_plotting_mode,
            self._flag_hist_mode,
            self._flag_search_mode,
        )
        if current_focus is self.mini_buffer_content.window:
            # Opened from another prompt's callback (the input line still
            # has focus): return where that prompt would have
            current_focus, modes = self._prompt_return
            current_focus = current_focus or self.tree_content
        self._prompt_return = (current_focus, modes)

        # Prepare to recieve an input
        self.user_input = None

        # Set the input read-only text
        self.input_buffer_content.text = prompt
        self.mini_buffer_content.document = Document(
            mini_buffer_text, cursor_position=len(mini_buffer_text)
        )
        self.app.invalidate()

        # Shift focus to the mini buffer to await input
        self.shift_focus(self.mini_buffer_content)

        def remove_bindings():
            """Drop this prompt's temporary Enter/Escape bindings."""
            for handler in (on_enter, on_esc):
                self.kb.remove(handler)

        def on_enter(event):
            """Take the users input and process it."""
            # Read the text from the mini_buffer_content TextArea
            self.user_input = self.mini_buffer_content.text

            # Clear the prompt and the typed text, which would otherwise
            # linger in the message box looking like a message
            self.input_buffer_content.text = ""
            self.mini_buffer_content.text = ""
            remove_bindings()

            # Run the callback, reporting any error rather than letting it
            # escape the key handler and crash the application
            try:
                error_handler(callback)()
            finally:
                # If the callback neither moved focus nor opened another
                # prompt, give focus back so the user is not stuck here
                if not self.input_buffer_content.text and (
                    self.app.layout.has_focus(self.mini_buffer_content)
                ):
                    self.shift_focus(current_focus)
                self._prompt_ended()

        def on_esc(event):
            """Return to normal mode."""
            # Clear the prompt and the abandoned text
            self.input_buffer_content.text = ""
            self.mini_buffer_content.text = ""
            remove_bindings()
            # Only modes still on: one may have ended behind the prompt
            # (e.g. a search accepted once its index was built)
            restored = tuple(
                was and now
                for was, now in zip(
                    modes,
                    (
                        self._flag_plotting_mode,
                        self._flag_hist_mode,
                        self._flag_search_mode,
                    ),
                )
            )
            self.return_to_normal_mode()
            if any(restored):
                self._flag_normal_mode = False
                (
                    self._flag_plotting_mode,
                    self._flag_hist_mode,
                    self._flag_search_mode,
                ) = restored
            self.shift_focus(current_focus)
            self._prompt_ended()

        # Add temporary keybindings for Enter/Escape for this input action
        has_focus = Condition(
            lambda: self.app.layout.has_focus(self.mini_buffer_content)
        )
        self.kb.add("enter", filter=has_focus)(on_enter)
        self.kb.add("escape", filter=has_focus)(on_esc)

        # Update the app
        get_app().invalidate()

    def prompt_yn(self, prompt, on_yes, on_no, on_cancel=None):
        """Prompt user for yes/no with single keypress (no Enter needed).

        Args:
            prompt (str):
                The prompt message to display.
            on_yes (callable):
                Callback to execute when user presses 'y'.
            on_no (callable):
                Callback to execute when user presses 'n'.
            on_cancel (callable, optional):
                Callback to execute when user presses Escape. Defaults to
                on_no.
        """
        # Set the prompt flag to True
        self._flag_in_prompt = True

        # Set the prompt message
        self.input_buffer_content.text = prompt
        self.mini_buffer_content.text = ""
        self.app.invalidate()

        # Opened from a text prompt's callback: the input line still has
        # focus and would take the keys meant for this question
        if self.app.layout.has_focus(self.mini_buffer_content):
            self.shift_focus(self._prompt_return[0] or self.tree_content)

        # Keep track of handlers to remove them later
        handlers_to_remove = []

        def cleanup():
            """Remove temporary keybindings and clear prompt."""
            # Clear the prompt flag first
            self._flag_in_prompt = False

            for handler in handlers_to_remove:
                self.kb.remove(handler)
            self.input_buffer_content.text = ""
            self.app.invalidate()

        def handle_yes(event):
            """Handle 'y' keypress."""
            cleanup()
            on_yes()
            self._prompt_ended()

        def handle_no(event):
            """Handle 'n' keypress."""
            cleanup()
            on_no()
            self._prompt_ended()

        def handle_escape(event):
            """Handle escape key (cancel, which defaults to 'no')."""
            cleanup()
            (on_cancel or on_no)()
            self._prompt_ended()

        # Add temporary keybindings for y/n/escape with filter
        # These bindings are ONLY active when _flag_in_prompt is True
        y_handler = self.kb.add(
            "y", filter=Condition(lambda: self._flag_in_prompt)
        )(handle_yes)
        n_handler = self.kb.add(
            "n", filter=Condition(lambda: self._flag_in_prompt)
        )(handle_no)
        esc_handler = self.kb.add(
            "escape", filter=Condition(lambda: self._flag_in_prompt)
        )(handle_escape)

        handlers_to_remove.extend([y_handler, n_handler, esc_handler])

        # Update the app
        get_app().invalidate()

    def open_plot_view(self, plotter):
        """Show plotter's plot in the terminal plot view, remembering where
        focus was."""
        # A plot finishing in the background waits for an open prompt
        # (which would be hidden under it) to end
        if self._prompt_active():
            self._queued_prompts.append(lambda: self.open_plot_view(plotter))
            return
        if self.flag_help_visible:
            # The view would be squeezed out under the help page
            self.flag_help_visible = False
            self.default_focus()
        if self.flag_plot_view_visible:
            # Replace the open view, keeping where focus was before it
            self.plot_view_plotter.end_view()
        else:
            self._focus_before_plot_view = self.app.layout.current_window
        self.plot_view_plotter = plotter
        self.flag_plot_view_visible = True
        self.shift_focus(self.plot_view_content)
        # This runs from a background plot's hand-off, not a key press, so
        # nothing else asks for the redraw that shows the view
        self.app.invalidate()

    def close_plot_view(self):
        """Close the plot view, dropping its data and restoring focus."""
        self.flag_plot_view_visible = False
        self.plot_view_plotter.end_view()
        self.shift_focus(self._focus_before_plot_view)

    def default_focus(self):
        """Shift the focus to the tree."""
        self.app.layout.focus(self.tree_content)

    def shift_focus(self, focused_area):
        """Shift the focus to a different area.

        Args:
            focused_area (TextArea):
                The text area to focus on.
        """
        # Focus remembered from a search that has since ended (accepted or
        # cancelled behind a prompt or the plot view) would be on the
        # hidden search box
        if not self._flag_search_mode and focused_area in (
            self.search_content,
            self.search_content.window,
        ):
            focused_area = self.tree_content
        self.app.layout.focus(focused_area)

    def update_hotkeys_panel(self):
        """Update the hotkeys panel to reflect current focus and state."""
        # This runs on every redraw: only swap the panel when the set of
        # hotkeys changed, so the cached layout is reused otherwise
        hotkeys = self.bindings.get_current_hotkeys()
        current = getattr(self.hotkeys_frame.body, "labels", None)
        if current is None or [id(x) for x in current] != [
            id(x) for x in hotkeys.labels
        ]:
            self.hotkeys_frame.body = hotkeys

    def update_mode_title(self):
        """Update the mode title based on the current mode."""
        self.mode_title.update_title(self.bindings.get_mode_title())

    def _create_mouse_handler(self, content_area):
        """Return a mouse handler that focuses ``content_area`` on click."""

        def mouse_handler(mouse_event):
            """Focus the content area when the mouse button is released."""
            if mouse_event.event_type == MouseEventType.MOUSE_UP:
                get_app().layout.focus(content_area)

        return mouse_handler

    def _on_search_text_changed(self, event):
        """Handle search text changes for real-time filtering with debouncing.

        This is called whenever the user types in the search buffer.
        It debounces the search to avoid excessive filtering while typing.
        """
        # Only filter if we're actually in search mode
        if not self._flag_search_mode:
            return

        # Editing after an early Enter cancels it: accepting later would
        # take a half-typed query and run the keys after it as commands
        self._search_accept_pending = False

        # Cancel any existing timer
        if self.search_timer is not None:
            self.search_timer.cancel()

        @error_handler
        def perform_search():
            """Filter on the UI thread so tree state is never shared."""
            from h5forest.bindings.search_funcs import (
                finish_pending_accept,
                report_index_error,
            )

            # The user may have accepted or cancelled while this timer was
            # pending; filtering now would overwrite their result
            if not self._flag_search_mode:
                return
            filtered_text = self.tree.filter_tree(self.search_content.text)
            self._update_search_display(filtered_text)
            report_index_error(self)
            finish_pending_accept(self)

        # An attribute ("@") index finishing later re-runs the search
        self.tree.on_attr_index_ready = lambda: self.call_in_ui(perform_search)

        # Schedule the search to run after 50ms
        self.search_timer = threading.Timer(
            0.05, lambda: self.call_in_ui(perform_search)
        )
        self.search_timer.daemon = True
        self.search_timer.start()

    def _update_search_display(self, filtered_text):
        """Update the tree display with filtered results."""
        self.tree_buffer.set_document(
            Document(text=filtered_text, cursor_position=0),
            bypass_readonly=True,
        )
        # The cursor may already have been at 0, when no cursor event
        # fires to refill the metadata and attributes
        self.cursor_moved_action(None)
        from h5forest.bindings.search_funcs import watch_attr_index

        watch_attr_index(self)
        get_app().invalidate()

    def refresh(self, app):
        """Refresh the application display.

        Called just before every redraw, so the hotkeys panel and mode
        title always match what is about to be drawn.

        Args:
            app (Application):
                The application instance.
        """
        self.update_hotkeys_panel()
        self.update_mode_title()


def file_problem(path):
    """Return why path cannot be opened as an HDF5 file, or None."""
    problem = _file_problem(path)
    # The terminal would act on control characters in the name
    return problem and escape_controls(problem)


def _file_problem(path):
    """Return why path cannot be opened as an HDF5 file, or None."""
    if not path:
        return "no file given"
    try:
        os.stat(path)
    except PermissionError:
        # e.g. a directory on the way without search permission
        return f"{path}: permission denied"
    except OSError as e:
        if e.errno == errno.ENOENT:
            return f"{path}: no such file"
        # e.g. a symlink loop, a name too long, a file used as a directory
        return f"{path}: {(e.strerror or str(e)).lower()}"
    if os.path.isdir(path):
        return f"{path}: is a directory"
    if not os.path.isfile(path):
        # e.g. a pipe from <(zcat f.h5.gz), which HDF5 cannot seek in
        return f"{path}: not a regular file"
    if not os.access(path, os.R_OK):
        return f"{path}: permission denied"
    try:
        hdf = h5py.File(path, "r")
    except OSError as e:
        if "unable to lock" in str(e):
            return (
                f"{path}: the file is locked, probably open for writing "
                "elsewhere. Close that program, or if this is a file "
                "system without locking (e.g. NFS), set "
                "HDF5_USE_FILE_LOCKING=FALSE"
            )
        if not h5py.is_hdf5(path):
            return f"{path}: not an HDF5 file"
        return f"{path}: cannot open: {e}"
    with hdf:
        try:
            # A damaged root group opens but cannot be listed
            list(hdf)
        except Exception as e:
            return f"{path}: cannot read the root group: {e}"
    return None


def main():
    """Initialise and run the application."""
    parser = argparse.ArgumentParser(
        prog="h5forest",
        description="A Text-based User Interface (TUI) for exploring "
        "HDF5 files.",
        epilog="Press 'q' to exit.",
    )
    parser.add_argument(
        "filepath",
        type=str,
        help="Path to the HDF5 file to explore",
    )
    parser.add_argument(
        "path",
        nargs="?",
        help="HDF5 group or dataset path to select on startup",
    )
    parser.add_argument(
        "--version",
        "-v",
        action="version",
        version=f"h5forest {__version__}",
    )
    parser.add_argument(
        "--use-default-config",
        action="store_true",
        help="Use the default configuration, ignoring any user config file.",
    )
    args = parser.parse_args()

    # Check the file opens before starting the full screen UI, so problems
    # get a one line message rather than a traceback
    problem = file_problem(args.filepath)
    if problem:
        parser.exit(1, f"h5forest: error: {problem}\n")
    # Closed (h5forest f.h5 <&-) they are None
    if not (
        sys.stdin and sys.stdin.isatty() and sys.stdout and sys.stdout.isatty()
    ):
        parser.exit(1, "h5forest: error: needs to run in a terminal\n")

    # Set up the app
    # Absolute: the snippet (C) must find it even if the working directory
    # is later deleted
    app = H5Forest(
        os.path.abspath(args.filepath),
        use_default_config=args.use_default_config,
    )

    # Lets get going! The UI keeps its own handle on the terminal; anything
    # else printing (h5py does for some unreadable types, plotext warns on
    # stderr) would garble it
    with (
        open(os.devnull, "w") as devnull,
        contextlib.redirect_stdout(devnull),
        contextlib.redirect_stderr(devnull),
    ):
        app.run(args.path)


if __name__ == "__main__":
    main()
