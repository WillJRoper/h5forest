"""This submodule defines the functions for goto mode in H5Forest.

The goto mode is a mode that allows the user to quickly navigate the tree using
a set of keybindings. This is useful for large trees where the user knows the
name of the node they want to go to.
This module defines the functions for binding goto mode events to functions.
This should not be used directly, but instead provides the functions for the
application.
"""

from h5forest.errors import error_handler

# Maximum number of locations kept in each direction of the jump history
HISTORY_LIMIT = 100


def _node_at_cursor(app):
    """Return the node under the cursor, or None if the tree is empty."""
    rows = app.tree.nodes_by_row
    row = app.current_row
    return rows[row] if row < len(rows) else None


def _push(stack, node):
    """Push a node onto a history stack, dropping the oldest past the cap."""
    stack.append(node)
    del stack[:-HISTORY_LIMIT]


def _record_jump(app, from_node):
    """Record from_node in the back history if the cursor left it.

    History holds Node objects, not rows, because rows shift whenever
    groups open/close, a search filters the tree or children load.
    A new jump truncates the forward history (vim jumplist semantics).
    """
    if from_node is not None and _node_at_cursor(app) is not from_node:
        _push(app.jump_back, from_node)
        app.jump_forward.clear()


def _move_to(app, node):
    """Put the cursor on a displayed node."""
    row = app.tree.nodes_by_row.index(node)
    pos = sum(len(line) + 1 for line in app.tree.tree_text_split[:row])
    app.set_cursor_position(app.tree.tree_text, pos)


def _travel(app, src, dst, direction):
    """Move to the most recent displayed node in src, pushing to dst.

    Nodes that are no longer displayed (an ancestor was collapsed or a
    search filtered them out) are skipped and dropped rather than
    re-expanding their ancestors.
    """
    rows = app.tree.nodes_by_row
    current = _node_at_cursor(app)
    while src:
        node = src.pop()
        if node is current or node not in rows:
            continue
        _move_to(app, node)
        if current is not None:
            _push(dst, current)
        return
    app.print(f"No {direction} history")


@error_handler
def goto_top(event):
    """Go to the top of the tree (vim gg)."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    # Move to the top
    from_node = _node_at_cursor(app)
    app.set_cursor_position(app.tree.tree_text, new_cursor_pos=0)
    _record_jump(app, from_node)

    # Exit goto mode
    app.return_to_normal_mode()


@error_handler
def goto_bottom(event):
    """Go to the bottom of the tree."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    # Move to the end
    from_node = _node_at_cursor(app)
    app.set_cursor_position(app.tree.tree_text, new_cursor_pos=app.tree.length)
    _record_jump(app, from_node)

    # Exit goto mode
    app.return_to_normal_mode()


@error_handler
def goto_parent(event):
    """Go to the parent of the current node."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    # Get the current node
    node = app.tree.get_current_node(app.current_row)

    # Get the node's parent
    parent = node.parent

    # if we're at the top, do nothing
    if parent is None:
        app.print(f"{node.path} is a root Group!")
        app.return_to_normal_mode()
        return

    # Get position of the first character in this row
    pos = app.current_position - app.current_column

    # Loop backwards until we hit the parent
    for row in range(app.current_row - 1, -1, -1):
        # Compute the position at this row
        pos -= len(app.tree.tree_text_split[row]) + 1

        # If we are at the parent stop
        if app.tree.get_current_node(row) is parent:
            break

    # Safety check, avoid doing something stupid
    if pos < 0:
        pos = 0

    # Move the cursor
    app.set_cursor_position(app.tree.tree_text, pos)
    _record_jump(app, node)

    app.return_to_normal_mode()


@error_handler
def goto_next(event):
    """Go to the next sibling node at the same depth level."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    # Get the current node
    current_node = app.tree.get_current_node(app.current_row)
    current_depth = current_node.depth

    # Get the position of the first character in this row
    pos = app.current_position - app.current_column

    # Loop forward to find next sibling (node at same or lower depth)
    for row in range(app.current_row + 1, app.tree.height):
        # Compute the position at this row
        pos += len(app.tree.tree_text_split[row - 1]) + 1

        # Get the node at this row
        node = app.tree.get_current_node(row)

        # If we found a node at lower or equal depth, we found a sibling
        if node.depth <= current_depth:
            app.set_cursor_position(app.tree.tree_text, pos)
            _record_jump(app, current_node)
            app.return_to_normal_mode()
            return

    # If we got here, we're at the end of the tree or couldn't find a sibling
    if app.current_row == app.tree.height - 1:
        # At end of tree, just exit
        app.return_to_normal_mode()
    else:
        # Couldn't find a sibling (all remaining are children)
        app.print("Next Group can't be found")
        app.return_to_normal_mode()


@error_handler
def jump_to_key(event):
    """Jump to next key containing user input."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    # Access the application instance
    app = H5Forest()

    def jump_to_key_callback():
        """Jump to next key containing user input."""
        # Unpack user input
        key = app.user_input.strip()

        # Get the position of the first character in this row
        pos = app.current_position - app.current_column

        # Loop over keys until we find a key containing the
        # user input
        for row in range(app.current_row, app.tree.height):
            # Compute the position at this row
            pos += len(app.tree.tree_text_split[row]) + 1

            # Ensure we don't over shoot
            if row + 1 > app.tree.height - 1:
                app.print("Couldn't find matching key!")
                app.default_focus()
                app.return_to_normal_mode()
                return

            # If we are at the next node stop
            if key in app.tree.get_current_node(row + 1).name:
                break

        # Return to normal
        app.default_focus()
        app.return_to_normal_mode()

        # Move the cursor
        from_node = _node_at_cursor(app)
        app.set_cursor_position(app.tree.tree_text, pos)
        _record_jump(app, from_node)

    # Get the search string from the user
    app.input(
        "Jump to next key containing:",
        jump_to_key_callback,
    )


@error_handler
def goto_back(event):
    """Go back to the location before the last jump (vim ctrl-o)."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    app = H5Forest()
    _travel(app, app.jump_back, app.jump_forward, "back")
    app.return_to_normal_mode()


@error_handler
def goto_forward(event):
    """Redo a jump undone with goto_back (vim ctrl-i)."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    app = H5Forest()
    _travel(app, app.jump_forward, app.jump_back, "forward")
    app.return_to_normal_mode()


def _reveal(app, path):
    """Return the displayed node at path, opening closed ancestors.

    Marks store paths, not Nodes, because collapsing a group discards its
    child Nodes. Under a search filter nothing is opened (it would corrupt
    the filtered view), so None is returned if the node is not shown. None
    is also returned if the node no longer exists or is still loading.
    """
    tree = app.tree
    rows = tree.nodes_by_row
    for node in rows:
        if node.path == path:
            return node
    if tree.original_tree_text is not None:
        return None
    node = tree.root
    for name in filter(None, path.split("/")):
        if not node.is_expanded:
            tree.update_tree_text(node, rows.index(node))
            app.load_children_in_background(node)
        node = next((c for c in node.children if c.name == name), None)
        if node is None:
            return None
    return node


@error_handler
def set_mark(event):
    """Store the node under the cursor as the mark for the next letter."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    app = H5Forest()

    def store(letter):
        """Record the node under the cursor as mark ``letter``."""
        path = app.tree.get_current_node(app.current_row).path
        app.marks[letter] = path
        app.print(f"Mark {letter} set on {path}")

    app.prompt_letter("Set mark (a-z):", store)


@error_handler
def jump_to_mark(event):
    """Jump to the mark named by the next letter (vim ')."""
    # Avoid circular imports
    from h5forest.h5_forest import H5Forest

    app = H5Forest()

    def jump(letter):
        """Move the cursor to mark ``letter``, revealing it if needed."""
        if letter not in app.marks:
            app.print(f"No mark '{letter}'")
            return
        from_node = _node_at_cursor(app)
        node = _reveal(app, app.marks[letter])
        if node is None:
            app.print(f"Mark '{letter}' is not visible")
            # Groups opened on the way shift the rows, so redraw and stay
            _move_to(app, from_node)
            return
        _move_to(app, node)
        _record_jump(app, from_node)

    app.prompt_letter("Jump to mark (a-z):", jump)
