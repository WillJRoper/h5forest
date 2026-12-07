"""This submodule defining the functions for search mode in H5Forest.

The search mode is a mode that allows the user to search through the HDF5 tree
using fuzzy matching. As the user types, the tree is filtered in real-time to
show only matching nodes and their parents.

This module defines the functions to be bound to search mode events.
This should not be used directly, but instead provides the functions for the
application.
"""

import threading
from types import SimpleNamespace

from prompt_toolkit.document import Document

from h5forest.errors import error_handler
from h5forest.utils import WaitIndicator


@error_handler
def search_leader_mode(event):
    """Enter search mode."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    app._flag_normal_mode = False
    app._flag_search_mode = True
    app.search_content.text = ""
    app.search_content.buffer.cursor_position = 0
    app.shift_focus(app.search_content)

    # Start building the search index in the background
    app.tree.get_all_paths()

    # Show wait indicator while index is building
    def monitor_index_building():
        """Monitor index building and trigger auto-update when done."""
        # Create and start the wait indicator
        indicator = WaitIndicator(
            app,
            "Constructing search database...",
            active=lambda: app._flag_search_mode,
        )

        # Only show indicator if index is actually building
        if app.tree.index_building:
            indicator.start()

        # Wait for index building to complete
        if app.tree.unpack_thread:
            app.tree.unpack_thread.join()

        # Stop the indicator
        indicator.stop()

        # If user has already typed a query, trigger search update
        @error_handler
        def update_search():
            # The user may have accepted or cancelled while indexing
            """Re-run the typed query once the search index is ready."""
            if not app._flag_search_mode:
                return

            # Say why the index is incomplete (the spinner clears itself).
            # Focus is left alone: a prompt or the plot view may have it
            report_index_error(app)

            query = app.search_content.text
            if query:  # Only update if there's a query
                filtered_text = app.tree.filter_tree(query)
                watch_attr_index(app)
                app.tree_buffer.set_document(
                    Document(
                        filtered_text,
                        cursor_position=0,
                    ),
                    bypass_readonly=True,
                )
                app.app.invalidate()
            finish_pending_accept(app)

        app.call_in_ui(update_search)

    # Start monitoring in background thread
    if app.tree.index_building:
        thread = threading.Thread(target=monitor_index_building, daemon=True)
        thread.start()

    event.app.invalidate()


@error_handler
def exit_search_mode(event):
    """
    Cancel search and restore the original tree.

    Returns to normal mode with the original tree displayed.
    """
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    app._search_accept_pending = False

    # Restore the original tree
    app.tree.restore_tree()
    tree_text = app.tree.tree_text

    # Return to normal mode BEFORE clearing buffer
    app.return_to_normal_mode()

    # Clear the search buffer (safe now that we're not in search mode)
    app.search_content.text = ""

    # Update the tree display with rebuilt tree text
    app.tree_buffer.set_document(
        Document(text=tree_text, cursor_position=0),
        bypass_readonly=True,
    )
    # The cursor may already have been at 0 (an empty result), when no
    # cursor event fires to refill the metadata and attributes
    app.cursor_moved_action(None)

    # Shift focus back to the tree, unless the search ended behind a
    # prompt (an accept finishing once the index is built)
    if app.app.layout.has_focus(app.search_content):
        app.shift_focus(app.tree_content)

    # Invalidate to refresh display
    event.app.invalidate()


@error_handler
def accept_search_results(event):
    """
    Accept search results and return to normal mode.

    Keeps the filtered tree visible and returns to normal mode,
    allowing all other modes (d, g, w, p, H) to work on the
    filtered results.
    """
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    # Filter on what is typed now: fast typing or a paste can press Enter
    # before the debounced search has caught up
    if app.search_timer is not None:
        app.search_timer.cancel()
    query = app.search_content.text
    app._update_search_display(app.tree.filter_tree(query))

    # The index is still being built (filter_tree showed the whole tree):
    # accept once it is ready rather than drop the query
    if not app.tree.search_ready(query):
        app._search_accept_pending = True
        return
    app._search_accept_pending = False

    # Accepting an empty result would leave a tree with no rows to act on,
    # so treat it as a cancel instead
    if not app.tree.nodes_by_row:
        exit_search_mode(event)
        if app.tree.index_error is not None:
            # Nothing found may just mean the index could not be built
            app.print(
                f"Search cancelled: search index incomplete: "
                f"{app.tree.index_error}"
            )
        else:
            app.print("No matches found, search cancelled")
        return

    # Return to normal mode BEFORE clearing buffer
    # This prevents the text change handler from restoring the tree
    app.return_to_normal_mode()

    # Clear the search buffer (safe now that we're not in search mode)
    app.search_content.text = ""

    # Shift focus to the tree content (keeping filtered view), unless a
    # prompt or the plot view took it (an accept that was pending)
    if app.app.layout.has_focus(app.search_content):
        app.shift_focus(app.tree_content)

    # Update tree buffer to reflect current position
    app.tree_buffer.set_document(
        app.tree_buffer.document,
        bypass_readonly=True,
    )

    # Invalidate to refresh display
    event.app.invalidate()


def report_index_error(app):
    """Say once if the search index is incomplete (a damaged file)."""
    tree = app.tree
    if tree.index_error is not None and not tree.index_error_reported:
        tree.index_error_reported = True
        app.print(f"Search index incomplete: {tree.index_error}")


def watch_attr_index(app):
    """Show a wait indicator while an "@" query waits for the attribute
    index (built only after the path index, so it has its own)."""
    thread = app.tree.attr_thread
    if (
        thread is None
        or not thread.is_alive()
        or getattr(app, "_attr_index_watched", None) is thread
    ):
        return
    app._attr_index_watched = thread
    indicator = WaitIndicator(
        app,
        "Indexing attributes...",
        active=lambda: app._flag_search_mode,
    )

    def wait():
        """Spin until the attribute index is built."""
        indicator.start()
        thread.join()
        indicator.stop()

    threading.Thread(target=wait, daemon=True).start()


def finish_pending_accept(app):
    """Accept the search if Enter was pressed before the index was ready."""
    if (
        app._flag_search_mode
        and app._search_accept_pending
        and app.tree.search_ready(app.search_content.text)
    ):
        # As if Enter were pressed now
        accept_search_results(SimpleNamespace(app=app.app))


def _step_match(step):
    """Move the cursor to the next (step=1) or previous (-1) match."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    rows = app.tree.filtered_node_rows
    if not rows:
        app.print("No matches shown")
        return

    # The first match past the cursor in the step direction, wrapping round
    row = app.current_row
    order = range(len(rows)) if step > 0 else range(len(rows) - 1, -1, -1)
    index = next(
        (i for i in order if (rows[i] - row) * step > 0),
        order[0],
    )

    # Each row is followed by a newline
    split = app.tree.tree_text_split
    pos = sum(len(line) + 1 for line in split[: rows[index]])
    app.set_cursor_position(app.tree.tree_text, pos)
    app.print(f"Match {index + 1}/{len(rows)}")


@error_handler
def next_match(event):
    """Move the cursor to the next search match (wrapping around)."""
    _step_match(1)


@error_handler
def prev_match(event):
    """Move the cursor to the previous search match (wrapping around)."""
    _step_match(-1)
