"""Unit tests for h5forest.tree module - corrected version."""

import os
from unittest.mock import Mock

import pytest

from h5forest.node import Node
from h5forest.tree import Tree, TreeProcessor


class TestTreeInitialization:
    """Test Tree initialization."""

    def test_tree_init_with_file(self, simple_h5_file):
        """Test successful Tree initialization."""
        tree = Tree(simple_h5_file)

        assert tree.filepath == simple_h5_file
        assert hasattr(tree, "root")
        assert hasattr(tree, "nodes_by_row")
        assert isinstance(tree.nodes_by_row, list)
        assert tree.root is not None

    def test_tree_init_sets_filename(self, simple_h5_file):
        """Test that Tree sets filename correctly."""
        tree = Tree(simple_h5_file)

        expected_name = (
            os.path.basename(simple_h5_file)
            .replace(".h5", "")
            .replace(".hdf5", "")
        )
        assert tree.filename == expected_name

    def test_tree_init_creates_root_node(self, simple_h5_file):
        """Test that Tree creates root node."""
        tree = Tree(simple_h5_file)

        assert tree.root is not None
        assert isinstance(tree.root, Node)
        assert tree.root.name == tree.filename
        assert tree.root.depth == 0

    def test_tree_properties(self, simple_h5_file):
        """Test Tree properties."""
        tree = Tree(simple_h5_file)

        # Generate tree text to populate nodes_by_row
        tree.get_tree_text()

        assert hasattr(tree, "height")
        assert hasattr(tree, "length")
        assert tree.height == len(tree.nodes_by_row)


class TestTreeTextGeneration:
    """Test Tree text generation."""

    def test_get_tree_text(self, simple_h5_file):
        """Test basic tree text generation."""
        tree = Tree(simple_h5_file)

        tree_text = tree.get_tree_text()

        assert isinstance(tree_text, str)
        assert len(tree_text) > 0
        assert tree.filename in tree_text

    def test_tree_text_contains_nodes(self, simple_h5_file):
        """Test that tree text contains expected nodes."""
        tree = Tree(simple_h5_file)

        tree_text = tree.get_tree_text()

        # Should contain root node name
        assert tree.filename in tree_text

        # Should contain some structure indicators or node names
        assert len(tree_text.split("\n")) >= 1

    def test_nodes_by_row_populated(self, simple_h5_file):
        """Test that nodes_by_row is populated correctly."""
        tree = Tree(simple_h5_file)

        tree.get_tree_text()

        assert len(tree.nodes_by_row) >= 1
        assert all(isinstance(node, Node) for node in tree.nodes_by_row)

    def test_tree_text_split_updated(self, simple_h5_file):
        """Test that tree_text_split is updated."""
        tree = Tree(simple_h5_file)

        tree.get_tree_text()

        assert hasattr(tree, "tree_text_split")
        assert isinstance(tree.tree_text_split, list)
        assert len(tree.tree_text_split) > 0


class TestTreeNavigation:
    """Test Tree navigation functionality."""

    def test_recursive_tree_building(self, complex_h5_file):
        """Test recursive tree text building."""
        tree = Tree(complex_h5_file)

        # Get initial tree text
        tree_text = tree.get_tree_text()

        # Should have multiple lines for a complex file
        lines = tree_text.strip().split("\n")
        assert len(lines) >= 1

        # Each line should correspond to a node
        assert len(tree.nodes_by_row) == len(
            [line for line in lines if line.strip()]
        )


class TestTreeProcessor:
    """Test TreeProcessor for styling."""

    def test_tree_processor_init(self, simple_h5_file):
        """Test TreeProcessor initialization."""
        tree = Tree(simple_h5_file)
        processor = TreeProcessor(tree)

        assert processor.tree == tree

    def test_tree_processor_apply_transformation_valid_line(
        self, simple_h5_file
    ):
        """Test TreeProcessor transformation for valid line."""
        tree = Tree(simple_h5_file)
        tree.get_tree_text()  # Populate nodes_by_row
        processor = TreeProcessor(tree)

        if tree.nodes_by_row:
            # Mock transformation input
            mock_ti = Mock()
            mock_ti.lineno = 0
            mock_ti.fragments = [("", "test text")]

            transformation = processor.apply_transformation(mock_ti)

            assert transformation is not None
            assert hasattr(transformation, "fragments")

    def test_tree_processor_apply_transformation_out_of_bounds(
        self, simple_h5_file
    ):
        """Test TreeProcessor transformation for out of bounds line."""
        tree = Tree(simple_h5_file)
        tree.get_tree_text()
        processor = TreeProcessor(tree)

        # Mock transformation input with line beyond nodes
        mock_ti = Mock()
        mock_ti.lineno = 999  # Way beyond any nodes
        mock_ti.fragments = [("", "test text")]

        transformation = processor.apply_transformation(mock_ti)

        assert transformation is not None
        assert transformation.fragments == mock_ti.fragments

    def test_tree_processor_styling(self, simple_h5_file):
        """Test TreeProcessor applies styling based on node properties."""
        tree = Tree(simple_h5_file)
        tree.get_tree_text()
        processor = TreeProcessor(tree)

        if tree.nodes_by_row:
            node = tree.nodes_by_row[0]
            node.is_under_cursor = True

            mock_ti = Mock()
            mock_ti.lineno = 0
            mock_ti.fragments = [("", "test text")]

            transformation = processor.apply_transformation(mock_ti)

            # Should have applied styling
            if transformation.fragments:
                style = transformation.fragments[0][0]
                assert "under_cursor" in style


class TestTreeFileOperations:
    """Test Tree file operations."""

    def test_tree_with_nonexistent_file(self):
        """Test Tree with nonexistent file raises error."""
        with pytest.raises((FileNotFoundError, OSError)):
            Tree("nonexistent_file.h5")

    def test_tree_with_different_file_types(
        self, simple_h5_file, complex_h5_file
    ):
        """Test Tree with different HDF5 file structures."""
        simple_tree = Tree(simple_h5_file)
        complex_tree = Tree(complex_h5_file)

        simple_text = simple_tree.get_tree_text()
        complex_text = complex_tree.get_tree_text()

        # Both should work
        assert isinstance(simple_text, str)
        assert isinstance(complex_text, str)

        # Complex should typically have more content
        assert len(simple_tree.nodes_by_row) >= 1
        assert len(complex_tree.nodes_by_row) >= 1


class TestTreeProperties:
    """Test Tree property methods."""

    def test_height_property(self, simple_h5_file):
        """Test height property."""
        tree = Tree(simple_h5_file)
        tree.get_tree_text()

        height = tree.height
        assert isinstance(height, int)
        assert height == len(tree.nodes_by_row)

    def test_length_property(self, simple_h5_file):
        """Test length property."""
        tree = Tree(simple_h5_file)
        tree.get_tree_text()

        length = tree.length
        assert isinstance(length, int)
        assert length == len(tree.tree_text)


class TestTreeIntegration:
    """Test Tree integration with Node objects."""

    def test_tree_contains_root_node(self, simple_h5_file):
        """Test that tree contains root node."""
        tree = Tree(simple_h5_file)

        assert tree.root is not None
        assert tree.root.name == tree.filename

    def test_tree_root_node_properties(self, simple_h5_file):
        """Test root node properties."""
        tree = Tree(simple_h5_file)

        root = tree.root
        assert root.filepath == simple_h5_file
        assert root.path == "/"
        assert root.depth == 0
        assert root.parent is None

    def test_tree_expands_root_automatically(self, complex_h5_file):
        """Test that tree expands root node automatically."""
        tree = Tree(complex_h5_file)

        # Root should auto-expand if it has children
        if tree.root.has_children:
            # Check if root opened automatically (based on Node.__init__ logic)
            # Root nodes at depth 0 call open_node() automatically
            assert tree.root.is_expanded


class TestTreeUpdates:
    """Test Tree update functionality."""

    def test_tree_text_updates(self, complex_h5_file):
        """Test tree text updates when structure changes."""
        tree = Tree(complex_h5_file)

        # Get initial text and count
        tree.get_tree_text()
        initial_nodes = len(tree.nodes_by_row)

        # Find a group that can be expanded
        for node in tree.nodes_by_row:
            if node.is_group and node.has_children and not node.is_expanded:
                node.open_node()
                break

        # Get updated text
        updated_text = tree.get_tree_text()
        updated_nodes = len(tree.nodes_by_row)

        # Tree should have potentially changed
        assert isinstance(updated_text, str)
        assert updated_nodes >= initial_nodes  # Could have more nodes now

    def test_nodes_by_row_consistency(self, simple_h5_file):
        """Test that nodes_by_row remains consistent with tree_text."""
        tree = Tree(simple_h5_file)
        tree.get_tree_text()

        # Number of non-empty lines should match nodes_by_row length
        non_empty_lines = [
            line for line in tree.tree_text.split("\n") if line.strip()
        ]
        assert len(non_empty_lines) == len(tree.nodes_by_row)


class TestTreeNodeOperations:
    """Test Tree node open/close operations."""

    def test_update_tree_text_method(self, complex_h5_file):
        """Test update_tree_text method adds children to tree."""
        tree = Tree(complex_h5_file)
        tree.get_tree_text()

        # Find a closed group node
        for i, node in enumerate(tree.nodes_by_row):
            if node.is_group and node.has_children and not node.is_expanded:
                initial_length = len(tree.nodes_by_row)
                initial_text = tree.tree_text

                # Open the node using update_tree_text
                tree.update_tree_text(node, i)

                # Should have more nodes now
                assert len(tree.nodes_by_row) > initial_length
                # Tree text should have changed
                assert tree.tree_text != initial_text
                # Node should be expanded
                assert node.is_expanded
                break

    def test_close_node_method(self, complex_h5_file):
        """Test close_node method removes children from tree."""
        tree = Tree(complex_h5_file)
        tree.get_tree_text()

        # Find the root node - it should have children and siblings
        # The root is expanded by default
        if tree.root.is_expanded and tree.root.has_children:
            # Find the root in nodes_by_row
            for i, node in enumerate(tree.nodes_by_row):
                if node == tree.root:
                    initial_length = len(tree.nodes_by_row)

                    # Close the root node
                    tree.close_node(node, i)

                    # Should have fewer nodes now
                    assert len(tree.nodes_by_row) < initial_length
                    # Node should be closed
                    assert not node.is_expanded
                    break

    def test_close_node_with_siblings(self):
        """Test close_node when a node has both children and siblings.

        This test ensures the break statement in close_node is executed
        when it encounters a sibling node at the same depth after the children.
        Creates a specific HDF5 structure: root > [group1 > data1, group2]
        Closing group1 should trigger the break when it encounters group2.
        """
        import os
        import tempfile

        with tempfile.NamedTemporaryFile(
            mode="w", delete=False, suffix=".h5"
        ) as f:
            temp_path = f.name

        try:
            import h5py

            with h5py.File(temp_path, "w") as f:
                g1 = f.create_group("group1")
                g1.create_dataset("data1", data=[1, 2, 3])
                f.create_group("group2")  # Sibling of group1

            tree = Tree(temp_path)

            # Manually expand group1 to show its children
            for node in tree.root.children:
                if node.name == "group1":
                    node.open_node()
                    break

            # Regenerate tree to include expanded nodes
            tree.get_tree_text()

            # Verify structure: root, group1 (expanded), data1, group2
            assert len(tree.nodes_by_row) >= 4
            # Find group1
            group1_idx = None
            for i, node in enumerate(tree.nodes_by_row):
                if node.name == "group1":
                    group1_idx = i
                    assert node.is_expanded
                    break

            assert group1_idx is not None

            # Close group1 - should delete data1 and break at group2
            initial_length = len(tree.nodes_by_row)
            tree.close_node(tree.nodes_by_row[group1_idx], group1_idx)

            # Verify: group1 closed, fewer nodes
            assert len(tree.nodes_by_row) < initial_length
            assert not tree.nodes_by_row[group1_idx].is_expanded

        finally:
            os.unlink(temp_path)

    def test_get_current_node_method(self, simple_h5_file):
        """Test get_current_node updates cursor highlighting."""
        tree = Tree(simple_h5_file)
        tree.get_tree_text()

        if len(tree.nodes_by_row) > 1:
            # Initial state - prev_node should be root
            initial_prev = tree.prev_node

            # Get a different node
            new_node = tree.get_current_node(1)

            # Should return the node at row 1
            assert new_node == tree.nodes_by_row[1]
            # Should be under cursor
            assert new_node.is_under_cursor
            # Previous node should not be under cursor
            assert not initial_prev.is_under_cursor
            # prev_node should be updated
            assert tree.prev_node == new_node


class TestTreeBackgroundThreadHandling:
    """Test Tree background thread handling."""

    def test_filter_tree_with_active_thread(self, temp_h5_file):
        """Test filter_tree waits for background thread to complete."""
        import threading
        import time

        tree = Tree(temp_h5_file)
        tree.get_tree_text()

        # Create a mock background thread
        def slow_operation():
            time.sleep(0.1)  # Simulate slow background work

        mock_thread = threading.Thread(target=slow_operation)
        mock_thread.start()
        tree.unpack_thread = mock_thread

        # filter_tree should wait for the thread
        filtered = tree.filter_tree("test")

        # Thread should no longer be alive
        assert not tree.unpack_thread.is_alive()
        # Filter should have completed
        assert isinstance(filtered, str)


class TestTreeAttributeSearch:
    """Test "@" queries that search attribute names and values."""

    @pytest.fixture
    def attr_tree(self, tmp_path):
        """A tree whose objects carry assorted attributes."""
        import h5py
        import numpy as np

        path = tmp_path / "attrs.h5"
        with h5py.File(path, "w") as f:
            snap = f.create_group("Snap1")
            snap.attrs["Redshift"] = 0.5
            f.create_group("Snap2").attrs["Redshift"] = 2.0
            dset = f.create_dataset("Data/Mass", data=np.arange(3))
            dset.attrs["Units"] = b"Msun"
            dset.attrs["Big"] = np.arange(1000)
            f.create_dataset("Data/Plain", data=np.arange(3))
            f.attrs["BoxSize"] = 100.0
        tree = Tree(str(path))
        tree.get_tree_text()
        tree.get_all_paths()
        tree.unpack_thread.join(timeout=2.0)
        tree.get_all_attrs()
        tree.attr_thread.join(timeout=2.0)
        return tree

    def _matched_names(self, tree):
        return {tree.nodes_by_row[row].name for row in tree.filtered_node_rows}

    def test_attribute_name_match(self, attr_tree):
        """@name matches every object carrying that attribute."""
        attr_tree.filter_tree("@redshft")
        assert self._matched_names(attr_tree) == {"Snap1", "Snap2"}

    def test_root_attributes_are_searched(self, attr_tree):
        """@name finds attributes on the file's root group too."""
        attr_tree.filter_tree("@BoxSize")
        assert attr_tree.filtered_node_rows == [0]

    def test_attribute_value_match(self, attr_tree):
        """@name=value also matches on the value's text."""
        attr_tree.filter_tree("@Redshift=0.5")
        assert self._matched_names(attr_tree) == {"Snap1"}

        attr_tree.filter_tree("@Units=Msun")
        assert self._matched_names(attr_tree) == {"Mass"}

    def test_attribute_index_is_lazy_and_separate(self, tmp_path):
        """Path search never reads attributes; the first "@" query builds
        the attribute index in the background and re-runs the search."""
        import h5py

        path = tmp_path / "lazy.h5"
        with h5py.File(path, "w") as f:
            f.create_group("Snap").attrs["Redshift"] = 0.5
        tree = Tree(str(path))
        tree.get_tree_text()
        tree.get_all_paths()
        tree.unpack_thread.join(timeout=2.0)

        tree.filter_tree("snap")
        assert tree.attr_thread is None and tree.attr_names == {}

        ready = []
        tree.on_attr_index_ready = lambda: ready.append(True)
        tree.filter_tree("@Redshift")
        tree.attr_thread.join(timeout=2.0)
        assert ready == [True]
        tree.filter_tree("@Redshift")
        assert self._matched_names(tree) == {"Snap"}

    def test_query_without_at_searches_paths(self, attr_tree):
        """Without "@" only paths are searched, not attributes."""
        attr_tree.filter_tree("Redshift")
        assert attr_tree.filtered_node_rows == []

        attr_tree.filter_tree("Plain")
        assert self._matched_names(attr_tree) == {"Plain"}

    def test_large_attribute_indexed_by_name_only(self, attr_tree):
        """Large array attributes keep their name but not their value."""
        assert "Data/Mass" in attr_tree.attr_names["Big"]
        assert not any(k.startswith("Big=") for k in attr_tree.attr_values)

        attr_tree.filter_tree("@Big")
        assert self._matched_names(attr_tree) == {"Mass"}

    def test_long_attribute_value_truncated(self, tmp_path):
        """Long string values are cut to a bounded length."""
        import h5py

        from h5forest.tree import MAX_INDEXED_ATTR_TEXT, attr_value_text

        with h5py.File(tmp_path / "long.h5", "w") as f:
            f.attrs["Long"] = "x" * 1000
            text = attr_value_text(f.attrs, "Long")
        assert text == "x" * MAX_INDEXED_ATTR_TEXT

    def test_empty_attribute_query(self, attr_tree):
        """A bare "@" leaves the tree unfiltered."""
        original = attr_tree.tree_text
        attr_tree.filter_tree("@Redshift")
        assert attr_tree.tree_text != original

        assert attr_tree.filter_tree("@") == original


def test_index_threads_stop_promptly(tmp_path):
    """Quitting mid-index stops the visit early (no shutdown deadlock)."""
    import h5py

    path = tmp_path / "many.h5"
    with h5py.File(path, "w") as f:
        for i in range(2000):
            f.create_group(f"g{i}").attrs["n"] = i
    tree = Tree(str(path))
    tree.stop_indexing = True  # as if the app is already quitting
    tree.get_all_paths()
    tree.get_all_attrs()
    tree.stop_index_threads()
    assert not tree.unpack_thread.is_alive()
    assert not tree.attr_thread.is_alive()
    assert len(tree.all_node_paths) == 0
    assert tree.attr_names == {}


class TestAttributeIndexEdges:
    """Edge paths of the lazy attribute index."""

    def test_attr_value_text_decodes_bytes_and_survives_errors(self):
        from unittest.mock import MagicMock

        from h5forest.tree import attr_value_text

        attrs = MagicMock()
        attrs.get_id.return_value.shape = ()
        attrs.__getitem__.return_value = b"Msun"
        assert attr_value_text(attrs, "Units") == "Msun"

        attrs.get_id.side_effect = OSError("unreadable")
        assert attr_value_text(attrs, "Units") is None

    def test_second_request_reuses_running_index(self, tmp_path):
        import h5py

        path = tmp_path / "a.h5"
        with h5py.File(path, "w") as f:
            f.create_group("g").attrs["a"] = 1
        tree = Tree(str(path))
        tree.get_all_attrs()
        first = tree.attr_thread
        tree.get_all_attrs()
        assert tree.attr_thread is first
        first.join(timeout=2.0)

    def test_attr_query_shows_tree_until_index_ready(self, tmp_path):
        import threading

        import h5py

        path = tmp_path / "a.h5"
        with h5py.File(path, "w") as f:
            f.create_group("g").attrs["a"] = 1
        tree = Tree(str(path))
        text = tree.get_tree_text()
        tree.get_all_paths()
        tree.unpack_thread.join(timeout=2.0)

        release = threading.Event()
        tree.attr_thread = threading.Thread(target=release.wait)
        tree.attr_thread.start()
        assert tree.filter_tree("@a") == text
        release.set()

    def test_attr_search_limit(self, tmp_path):
        import h5py

        path = tmp_path / "a.h5"
        with h5py.File(path, "w") as f:
            for i in range(5):
                f.create_group(f"g{i}").attrs["Mass"] = i
        tree = Tree(str(path))
        tree.get_all_attrs()
        tree.attr_thread.join(timeout=2.0)
        assert len(tree._search_attrs("Mass", limit=3)) == 3
