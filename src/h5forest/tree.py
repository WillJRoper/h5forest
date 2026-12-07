"""Tree class for the HDF5 file viewer.

This module contains the Tree class which is used to represent the HDF5 file
as a tree structure. The Tree contains Nodes which are used to represent the
groups and datasets in the HDF5 file. Each Node is lazy loaded, meaning that
its children are only loaded when it is opened.

Example usage:
    tree = Tree("example.h5")
    print(tree.get_tree_text())
"""

import contextlib
import itertools
import math
import threading
from pathlib import Path

import h5py
from prompt_toolkit.layout.processors import Processor, Transformation

from h5forest.fuzzy import search_paths
from h5forest.node import Node

# Attribute values with more elements than this are indexed by name only
MAX_INDEXED_ATTR_SIZE = 16

# Indexed attribute value text is cut to this many characters
MAX_INDEXED_ATTR_TEXT = 64


def _decode(name):
    """Return an h5py name as text (names not valid UTF-8 come as bytes)."""
    if isinstance(name, bytes):
        return name.decode("utf-8", "replace")
    return name


def attr_value_text(attrs, key):
    """
    Get a short text form of a small attribute value for the search index.

    Args:
        attrs (h5py.AttributeManager):
            The attributes of an HDF5 object.
        key (str):
            The attribute name.

    Returns:
        str or None:
            The value as text (truncated), or None if the value is too large
            or cannot be read.
    """
    try:
        # Check the size before reading so large arrays are never loaded
        shape = attrs.get_id(key).shape or ()
        if math.prod(shape) > MAX_INDEXED_ATTR_SIZE:
            return None
        value = attrs[key]
        if isinstance(value, bytes):
            value = value.decode(errors="replace")
        return str(value)[:MAX_INDEXED_ATTR_TEXT]
    except Exception:
        return None


class TreeProcessor(Processor):
    """Style each tree line: groups bold, the cursor row highlighted."""

    def __init__(self, tree):
        """Keep the tree whose nodes give each line its style."""
        self.tree = tree

    def apply_transformation(self, ti):
        """Style a line as a group and/or the cursor row from its node."""
        lineno = ti.lineno
        fragments = ti.fragments

        # Access the node corresponding to the current line
        if lineno < len(self.tree.nodes_by_row):
            node = self.tree.nodes_by_row[lineno]
            style = ""

            if node.is_group:
                style += " class:group"
            if node.is_under_cursor:
                style += " class:under_cursor"

            # Apply the style to the entire line
            new_fragments = [(style, text) for _style, text in fragments]
            return Transformation(new_fragments)
        else:
            # Line number exceeds the number of nodes, return original
            # fragments
            return Transformation(fragments)


class Tree:
    """A class to represent the HDF5 file as a tree structure.

    This class is used to represent the HDF5 file as a tree structure. The
    tree is constructed from Node objects representing Groups and Datasets
    which are lazy loaded, meaning that the children of a node are only
    loaded when needed.

    Attributes:
        filepath (str):
            The path to the HDF5 file.
        roots (list):
            A list of the root level nodes in the tree.
        nodes_by_row (list):
            A list of all nodes in the tree by row in the tree output.
    """

    def __init__(self, filepath):
        """
        Initialise the tree.

        This will set up the attributes we'll need and parses the root level of
        the HDF5 file ready to be displayed.

        Args:
            filepath (str):
                The path to the HDF5 file.
        """
        # Store the file path we're working with
        self.filepath = filepath
        self.filename = Path(filepath).stem

        # Initialise a container to store nodes by row in the tree output
        self.nodes_by_row = []

        # Initialise containers to hold the tree text and split version
        # to avoid wasted computation
        self.tree_text = ""
        self.tree_text_split = []

        # Get the root of the level
        with h5py.File(self.filepath, "r") as hdf:
            self.root = Node(self.filename, hdf, self.filepath)
            self.root.is_under_cursor = True

        # Store the previous node under the cursor (we need some memory for
        # correct highlighting)
        self.prev_node = self.root

        # We'll collect a list of all the nodes in the background to
        # facilitate searches (lazy initialization - only when search is used)
        self.unpack_thread = None  # we'll do the unpacking on this thread
        self.all_node_paths = []
        # Attribute index: "name" and "name=value" text -> object paths,
        # built lazily by get_all_attrs on the first "@" query. The app sets
        # on_attr_index_ready to re-run the search once it is complete.
        self.attr_names = {}
        self.attr_values = {}
        self.attr_thread = None
        self.attrs_ready = False
        # The attribute index failed to open the file: rebuilt on the next
        # search (see get_all_paths)
        self.attrs_open_failed = False
        self.on_attr_index_ready = None
        # Set when the app quits so background indexing stops promptly
        self.stop_indexing = False
        # Why the search index is incomplete (a damaged file), if it is
        self.index_error = None
        self.index_error_reported = False
        self.all_node_paths_lock = (
            threading.Lock()
        )  # Protect concurrent access
        self.paths_initialized = (
            False  # Track if we've started collecting paths
        )
        self.index_building = (
            False  # Track if we're currently building the index
        )

        # Store the original tree state for search restoration
        self.original_tree_text = None
        # Groups opened by a search, closed again when the tree is restored
        self.search_opened_nodes = []
        self.original_tree_text_split = None
        self.original_nodes_by_row = None

        # Paths of the objects matching the shown search. Paths, not Nodes:
        # re-opening a group in the filtered view creates new child Nodes
        self.matched_paths = set()

    @property
    def filtered_node_rows(self):
        """Return the rows of the matched nodes currently displayed.

        Derived on demand so the rows stay right when groups are opened or
        closed in the filtered view.
        """
        return [
            i
            for i, node in enumerate(self.nodes_by_row)
            if node.path in self.matched_paths
        ]

    @property
    def length(self):
        """Return the length of the tree text."""
        return len(self.tree_text)

    @property
    def height(self):
        """Return the height of the tree text."""
        return len(self.nodes_by_row)

    def _visible_nodes(self):
        """Yield the open nodes in display order (depth first)."""
        # Iterative rather than recursive: deep files cannot hit the
        # recursion limit, and nothing is re-copied per level
        stack = [self.root]
        while stack:
            node = stack.pop()
            yield node
            stack.extend(reversed(node.children))

    def get_tree_text(self):
        """
        Return the text representation of the tree.

        Note that this is only called at initialisation and thus only parses
        the roots of the tree. Any future updates will be done via
        update_tree_text. This is to avoid recalculating the full tree for
        every change.

        Returns:
            str:
                The text representation of the tree.
        """
        # Build a list of lines and join once; growing one string with +=
        # was quadratic and took seconds for files with 100k+ root groups
        self.nodes_by_row = list(self._visible_nodes())
        self.tree_text_split = [
            node.to_tree_text() for node in self.nodes_by_row
        ]
        self.tree_text = "\n".join(self.tree_text_split) + "\n"
        self.tree_text_split.append("")

        return self.tree_text

    def append_children(self, parent, nodes):
        """Attach children of ``parent`` that were loaded in the background.

        They go after the rows of the parent's subtree that are already
        shown. While a search filter shows only some of the parent's
        children (or the parent is the root) they are only attached to it,
        appearing when the search ends (restore_tree rebuilds).

        Args:
            parent (Node):
                The open group the children belong to.
            nodes (list):
                The new child Nodes.

        Returns:
            int or None:
                The row the new rows were inserted at, or None if the
                displayed tree did not change.
        """
        shown = len(parent.children)
        parent.children.extend(nodes)
        filtered = self.original_tree_text is not None
        if filtered and parent is self.root:
            return None

        rows = self.nodes_by_row
        split = self.tree_text_split
        # The text ends with a newline, i.e. a trailing empty line
        last = len(split) - 1 if split and split[-1] == "" else len(split)

        if parent is self.root:
            # Root children always come last
            end = last
        else:
            try:
                end = rows.index(parent) + 1
            except ValueError:
                return None  # not displayed
            while end < len(rows) and rows[end].depth > parent.depth:
                shown -= rows[end].depth == parent.depth + 1
                end += 1
            # A search filter showing only some of its children keeps them
            if filtered and shown:
                return None

        rows[end:end] = nodes
        split[end:end] = [node.to_tree_text() for node in nodes]
        self.tree_text = "\n".join(split)
        return end

    def update_tree_text(self, parent, current_row):
        """
        Update the tree text for the parent node.

        Args:
            parent (Node):
                The parent node to update.
            current_row (int):
                The row in the tree text where the parent is.
        """
        # Open the parent (huge groups only load their first children now;
        # H5Forest.load_children_in_background fetches the rest)
        parent.open_lazily()

        # Update the parent node to reflect that it is now open
        self.tree_text_split[current_row] = parent.to_tree_text()

        # Create the text and node list for the children ready to insert
        child_test = [child.to_tree_text() for child in parent.children]
        child_nodes_by_row = [child for child in parent.children]

        # Insert the children into the tree text and nodes by row list
        self.tree_text_split[current_row + 1 : current_row + 1] = child_test
        self.nodes_by_row[current_row + 1 : current_row + 1] = (
            child_nodes_by_row
        )

        # Update the tree text area
        self.tree_text = "\n".join(self.tree_text_split)

        return self.tree_text

    def close_node(self, node, current_row):
        """
        Close the node.

        Args:
            node (Node):
                The node to close.
            current_row (int):
                The row in the tree text where the node is.
        """
        # Close the node itself. A group the search opened that the user
        # closes is theirs now: restore_tree must not close it again
        node.close_node()
        if node in self.search_opened_nodes:
            self.search_opened_nodes.remove(node)

        # Now we need to remove all the children from the tree, these have
        # already been closed recursively by the call to `close_node` above
        # so we just need to remove them from the tree text and the nodes by
        # row list

        # We can do this by removing everything between the node and the next
        # node at the same depth (in one slice, not row by row)
        end = current_row + 1
        while (
            end < len(self.nodes_by_row)
            and self.nodes_by_row[end].depth > node.depth
        ):
            end += 1
        del self.nodes_by_row[current_row + 1 : end]
        del self.tree_text_split[current_row + 1 : end]

        # Update the parent node to reflect that it is now closed
        self.tree_text_split[current_row] = node.to_tree_text()

        # Update the tree text area
        self.tree_text = "\n".join(self.tree_text_split)

        return self.tree_text

    def get_current_node(self, row):
        """
        Return the current node.

        This will also unhighlight the previous node, and highlight the new
        node.

        Args:
            row (int):
                The row in the tree.

        Returns:
            Node:
                The node at row.
        """
        # Unhighlight the previous node
        self.prev_node.is_under_cursor = False

        # Get the new node and highlight it
        new_node = self.nodes_by_row[row]
        new_node.is_under_cursor = True

        # New node will now be the previous node
        self.prev_node = new_node

        return new_node

    def get_all_paths(self):
        """Collect all the paths in the HDF5 file (lazy initialization)."""
        # A search after the attribute index could not open the file
        # tries that again too
        if self.attrs_open_failed:
            self.attrs_open_failed = False
            self.attr_thread = None
            self.attrs_ready = False
        if self.index_error and self.index_error.startswith("cannot open"):
            self.index_error = None  # retrying after the file failed to open

        # Only start the collection once
        if self.paths_initialized:
            return

        self.paths_initialized = True
        self.index_building = True

        def run_in_thread():
            """Walk the file in the background to build the search index."""
            try:
                hdf = h5py.File(self.filepath, "r")
            except Exception as e:
                # e.g. the file is now locked by a writer, or was deleted:
                # report it (each time) and try again on the next search
                self.index_error = f"cannot open the file: {e}"
                self.index_error_reported = False
                self.paths_initialized = False
                self.index_building = False
                return
            try:
                with hdf:
                    for name, _ in self._walk(hdf):
                        with self.all_node_paths_lock:
                            self.all_node_paths.append(name)
            finally:
                # Mark index building as complete
                self.index_building = False

        self.unpack_thread = threading.Thread(
            target=run_in_thread, daemon=True
        )
        self.unpack_thread.start()

        # We'll join this thread in the filter function (filter_tree)
        # to ensure we have all the paths before we start searching without
        # holding things up here

    def _walk(self, hdf):
        """Yield ``(path, object)`` for every object below the root.

        Like ``visititems`` (each object once, links not followed), but one
        group at a time: ``visititems`` is a single h5py call that holds
        h5py's lock for the whole walk, freezing any read the UI makes
        meanwhile. Errors (a damaged file) are recorded with
        ``_index_failed`` and the rest is still walked. Stops early once
        ``stop_indexing`` is set.
        """
        # The root too: a hard link back to it is not another object
        seen = set()
        with contextlib.suppress(Exception):
            seen.add(hash(h5py.h5o.open(hdf.id, b"/")))
        stack = [("", hdf)]
        while stack and not self.stop_indexing:
            path, group = stack.pop()
            try:
                keys = list(group.keys())
            except Exception as e:
                self._index_failed(e)
                continue
            children = []
            for key in keys:
                if self.stop_indexing:
                    return
                try:
                    if (
                        group.id.links.get_info(
                            key if isinstance(key, bytes) else key.encode()
                        ).type
                        != h5py.h5l.TYPE_HARD
                    ):
                        continue  # soft and external links are not walked
                    obj = group[key]
                except Exception as e:
                    self._index_failed(e)
                    continue
                # The id's hash identifies the object (file and address)
                # without keeping it open
                if hash(obj.id) in seen:
                    continue  # another hard link to an object already seen
                seen.add(hash(obj.id))
                name = f"{path}/{_decode(key)}" if path else _decode(key)
                yield name, obj
                if isinstance(obj, h5py.Group):
                    children.append((name, obj))
            # Depth first, in key order
            stack.extend(reversed(children))

    def _index_failed(self, error):
        """Remember the first error that left the search index incomplete."""
        if self.index_error is None:
            # str() of a KeyError would add quotes around the message
            if isinstance(error, KeyError) and error.args:
                error = error.args[0]
            self.index_error = str(error)

    def stop_index_threads(self):
        """Stop the background index passes and wait for them to finish.

        A daemon thread frozen inside an h5py call at interpreter shutdown
        deadlocks HDF5's clean up, so quitting mid-index would hang.
        """
        self.stop_indexing = True
        for thread in (self.unpack_thread, self.attr_thread):
            if thread is not None:
                thread.join(timeout=5)

    def get_all_attrs(self):
        """Index attribute names and small values (lazy, background).

        Kept separate from the path index: reading every object's
        attributes roughly doubles the indexing time, so it only happens
        once an attribute ("@") query is first made.
        """
        if self.attr_thread is not None:
            return

        def run_in_thread():
            """Walk the file in the background to build the search index."""
            names, values = {}, {}

            def index(name, obj):
                """Index one object's attributes."""
                for key in obj.attrs:
                    text = attr_value_text(obj.attrs, key)
                    key = _decode(key)
                    names.setdefault(key, []).append(name)
                    if text is not None:
                        values.setdefault(f"{key}={text}", []).append(name)

            try:
                with h5py.File(self.filepath, "r") as hdf:
                    # The root ("" here) has attributes too
                    for name, obj in itertools.chain(
                        [("", hdf)], self._walk(hdf)
                    ):
                        try:
                            index(name, obj)
                        except Exception as e:
                            # A damaged attribute list: index the rest
                            self._index_failed(e)
            except Exception as e:
                # The file could not be opened (e.g. locked by a writer):
                # report it (each time) and try again on the next search
                self.index_error = f"cannot open the file: {e}"
                self.index_error_reported = False
                self.attrs_open_failed = True
            finally:
                with self.all_node_paths_lock:
                    self.attr_names, self.attr_values = names, values
                    self.attrs_ready = True
                if self.on_attr_index_ready is not None:
                    self.on_attr_index_ready()

        self.attr_thread = threading.Thread(target=run_in_thread, daemon=True)
        self.attr_thread.start()

    @staticmethod
    def _normalise_query(query):
        """Drop leading "/" from a path query's terms (a pasted path)."""
        if query.startswith("@"):
            return query
        return " ".join(term.lstrip("/") for term in query.split())

    def search_ready(self, query):
        """Return whether the index ``query`` needs has been built."""
        query = self._normalise_query(query)
        if not query.strip("/ ") or query.rstrip() == "@":
            return True
        if query.startswith("@"):
            return self.attrs_ready
        return not (self.unpack_thread and self.unpack_thread.is_alive())

    def filter_tree(self, query):
        """
        Filter the tree based on a fuzzy search query.

        This method searches all paths in the HDF5 file and reconstructs
        the tree to show only matching nodes and their parents. The original
        tree state is preserved for restoration.

        Args:
            query (str):
                The search query string.

        Returns:
            str:
                The filtered tree text, or empty string if no query.
        """
        # Paths are shown with a leading "/" but indexed without one
        query = self._normalise_query(query)

        # If query is empty (or a bare "@"), restore original tree
        if not query or query.rstrip() == "@":
            if self.original_tree_text is not None:
                self.restore_tree()
            return self.tree_text

        # Initialize path collection if this is the first search
        self.get_all_paths()

        # Wait briefly for the background thread (non-blocking for UI)
        # Use a short timeout so tests can complete but UI stays responsive
        if self.unpack_thread is not None and self.unpack_thread.is_alive():
            # Wait up to 100ms for the thread to finish
            # This allows fast completion in tests while keeping UI responsive
            self.unpack_thread.join(timeout=0.1)

            # If still not done after timeout, return unfiltered tree
            if self.unpack_thread.is_alive():
                return self.tree_text

        # If we haven't saved the original tree yet, do it now
        if self.original_tree_text is None:
            self._save_tree_state()

        # Attribute queries need the attribute index; build it on first use
        # and show the unfiltered tree until it is ready
        if query.startswith("@") and not self.attrs_ready:
            self.get_all_attrs()
            self.attr_thread.join(timeout=0.1)
            if not self.attrs_ready:
                return self.tree_text

        # Search for matching paths (limit to top 100 to avoid UI freeze)
        # Use lock to safely read the index
        with self.all_node_paths_lock:
            if query.startswith("@"):
                matching_paths = self._search_attrs(query[1:])
            else:
                matching_paths = [
                    path
                    for path, score in search_paths(
                        query, self.all_node_paths, limit=100
                    )
                ]

        # If no matches, show empty tree
        if not matching_paths:
            self.tree_text = ""
            self.tree_text_split = []
            self.nodes_by_row = []
            self.matched_paths = set()
            return self.tree_text

        # Build filtered tree with matches and their parents
        self._build_filtered_tree(matching_paths)

        return self.tree_text

    def _search_attrs(self, query, limit=100):
        """
        Find the paths of objects with an attribute matching the query.

        A query without "=" fuzzy matches attribute names, a query with "="
        fuzzy matches "name=value" text (e.g. "Redshift=0.5").

        Args:
            query (str):
                The attribute query (without the leading "@").
            limit (int):
                Maximum number of paths to return.

        Returns:
            list:
                Matching object paths, best attribute matches first.
        """
        from h5forest.fuzzy import search_paths

        index = self.attr_values if "=" in query else self.attr_names
        paths = {}
        for entry, score in search_paths(query, list(index), limit=limit):
            for path in index[entry]:
                paths[path] = None
                if len(paths) >= limit:
                    return list(paths)
        return list(paths)

    def _save_tree_state(self):
        """Save the current tree state for later restoration."""
        self.original_tree_text = self.tree_text
        self.original_tree_text_split = self.tree_text_split.copy()
        self.original_nodes_by_row = self.nodes_by_row.copy()

    def _get_node_search_path(self, node):
        """
        Build the search path for a node as it appears in all_node_paths.

        The path format matches how paths are stored in all_node_paths:
        - Root node: ""
        - Direct children of root: "node_name"
        - Deeper nodes: "parent/child/node_name"

        Args:
            node: The node to build the search path for.

        Returns:
            str: The search path for the node.
        """
        if node.depth == 0:
            return ""
        elif node.parent and node.parent.depth == 0:
            return node.name
        else:
            # Build full path from root
            path_parts = []
            current = node
            while current.parent is not None:
                path_parts.insert(0, current.name)
                current = current.parent
            return "/".join(path_parts)

    def _build_filtered_tree(self, matching_paths):
        """
        Build a filtered tree showing only matching nodes and their parents.

        Args:
            matching_paths (list):
                List of paths that match the search query.
        """
        # Collect all paths to include (matches + parents)
        paths_to_include = set()

        for path in matching_paths:
            # Add the matching path
            paths_to_include.add(path)

            # Add all parent paths
            parts = path.split("/")
            for i in range(1, len(parts)):
                parent_path = "/".join(parts[:i])
                if parent_path:
                    paths_to_include.add(parent_path)

        # Start from the user's own expansion: a group the previous query
        # opened only holds the children that query needed
        for node in reversed(self.search_opened_nodes):
            node.close_node()
        self.search_opened_nodes = []

        # First pass: Open all parent nodes that need to be shown
        # This ensures we can traverse their children
        self._open_nodes_in_paths(paths_to_include)

        # Rebuild the tree by traversing from root
        # and only including nodes whose paths are in paths_to_include
        filtered_text = ""
        filtered_nodes = []
        matched_paths = set()

        def _traverse_and_filter(node):
            """Recursively traverse and filter nodes."""
            nonlocal filtered_text

            # Get the search path for this node
            node_search_path = self._get_node_search_path(node)

            # Root is always included if any children match
            if node.depth == 0 or node_search_path in paths_to_include:
                # Add this node to filtered tree
                filtered_text_line = node.to_tree_text() + "\n"
                filtered_text += filtered_text_line
                filtered_nodes.append(node)

                # Track if this was a matching node (not just a parent)
                if node_search_path in matching_paths:
                    matched_paths.add(node.path)

                # Recursively include children
                for child in node.children:
                    _traverse_and_filter(child)

        # Start traversal from root
        _traverse_and_filter(self.root)

        # Update tree state with filtered results
        self.tree_text = filtered_text.rstrip("\n")
        self.tree_text_split = (
            self.tree_text.split("\n") if self.tree_text else []
        )
        self.nodes_by_row = filtered_nodes
        self.matched_paths = matched_paths

    def _open_nodes_in_paths(self, paths_to_include):
        """
        Open all nodes that are in the paths_to_include set.

        This ensures that when we filter the tree, parent nodes are opened
        so their children are visible.

        Args:
            paths_to_include (set):
                Set of paths that should be included in the filtered tree.
        """

        def _recursive_open(node):
            """Recursively open nodes that need to be shown."""
            # Get the search path for this node
            node_search_path = self._get_node_search_path(node)

            # If this node is in paths to include and is a group, open it
            if node.depth == 0 or node_search_path in paths_to_include:
                if node.has_children and not node.is_expanded:
                    # Only the children on the way to a match: a huge group
                    # would otherwise build every child on the UI thread
                    prefix = f"{node_search_path}/" if node_search_path else ""
                    wanted = {
                        path[len(prefix) :].split("/")[0]
                        for path in paths_to_include
                        if path.startswith(prefix) and path != prefix
                    }
                    # A group matched itself (e.g. by an attribute) needs
                    # none of its children
                    if wanted:
                        node.open_node(only=wanted)
                        self.search_opened_nodes.append(node)

                # Recursively process children
                for child in node.children:
                    _recursive_open(child)

        _recursive_open(self.root)

    def restore_tree(self):
        """Restore the unfiltered tree after a search."""
        if self.original_tree_text is not None:
            # Close groups the search opened, then rebuild from what is
            # actually open. Groups the user opened or closed while the
            # filtered view was shown are respected, and root children
            # loaded in the background meanwhile are included.
            for node in reversed(self.search_opened_nodes):
                node.close_node()
            self.search_opened_nodes = []
            self.get_tree_text()

            # Clear saved state
            self.original_tree_text = None
            self.original_tree_text_split = None
            self.original_nodes_by_row = None
            self.matched_paths = set()
