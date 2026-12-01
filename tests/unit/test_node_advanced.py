"""Advanced tests for h5forest.node module covering missing functionality."""

from unittest.mock import patch

import h5py
import numpy as np
import pytest

from h5forest.node import Node


class TestNodeValueOperations:
    """Test Node value and statistical operations."""

    def test_get_value_text_simple(self, temp_h5_file):
        """Test getting value text from a dataset."""
        with h5py.File(temp_h5_file, "r") as f:
            root = Node("test_file", f, temp_h5_file)
            dataset = f["test_data"]

            node = Node("test_data", dataset, temp_h5_file, parent=root)

            value_text = node.get_value_text()

            assert isinstance(value_text, str)
            assert len(value_text) > 0

    def test_get_value_text_with_range(self, temp_h5_file):
        """Test getting value text with start and end indices."""
        with h5py.File(temp_h5_file, "r") as f:
            root = Node("test_file", f, temp_h5_file)
            dataset = f["test_data"]

            node = Node("test_data", dataset, temp_h5_file, parent=root)

            value_text = node.get_value_text(start_index=0, end_index=5)

            assert isinstance(value_text, str)
            assert len(value_text) > 0

    @patch("h5forest.node.ProgressBar")
    def test_get_min_max(self, mock_progress_bar, temp_h5_file):
        """Test getting min/max values from numeric dataset."""
        with h5py.File(temp_h5_file, "r") as f:
            root = Node("test_file", f, temp_h5_file)
            dataset = f["test_data"]

            node = Node("test_data", dataset, temp_h5_file, parent=root)

            result = node.get_min_max()

            # For datasets, should return (min, max)
            if node.is_dataset:
                vmin, vmax = result
                assert isinstance(vmin, (int, float, np.number))
                assert isinstance(vmax, (int, float, np.number))
                assert vmin <= vmax
            else:
                # For groups, returns (None, None)
                assert result == (None, None)

    @patch("h5forest.node.ProgressBar")
    def test_get_mean(self, mock_progress_bar, temp_h5_file):
        """Test getting mean value from numeric dataset."""
        with h5py.File(temp_h5_file, "r") as f:
            root = Node("test_file", f, temp_h5_file)
            dataset = f["test_data"]

            node = Node("test_data", dataset, temp_h5_file, parent=root)

            result = node.get_mean()

            # For datasets, should return mean value
            if node.is_dataset:
                assert isinstance(result, (int, float, np.number))
            else:
                # For groups, returns (None, None)
                assert result == (None, None)

    @patch("h5forest.node.ProgressBar")
    def test_get_std(self, mock_progress_bar, temp_h5_file):
        """Test getting standard deviation from numeric dataset."""
        with h5py.File(temp_h5_file, "r") as f:
            root = Node("test_file", f, temp_h5_file)
            dataset = f["test_data"]

            node = Node("test_data", dataset, temp_h5_file, parent=root)

            result = node.get_std()

            # For datasets, should return std value
            if node.is_dataset:
                assert isinstance(result, (int, float, np.number))
                assert result >= 0  # Standard deviation is always non-negative
            else:
                # For groups, returns (None, None)
                assert result == (None, None)


class TestNodeTextOperations:
    """Test Node text generation operations."""

    def test_get_attr_text_with_attributes(self, attributes_h5_file):
        """Test getting attribute text from node with attributes."""
        with h5py.File(attributes_h5_file, "r") as f:
            node = Node("attrs_test", f, attributes_h5_file)

            attr_text = node.get_attr_text()

            assert isinstance(attr_text, str)
            if node.has_attrs:
                assert len(attr_text) > 0

    def test_get_attr_text_no_attributes(self, temp_h5_file):
        """Test getting attribute text from node without attributes."""
        with h5py.File(temp_h5_file, "r") as f:
            root = Node("test_file", f, temp_h5_file)
            dataset = f["test_data"]

            node = Node("test_data", dataset, temp_h5_file, parent=root)

            attr_text = node.get_attr_text()

            assert isinstance(attr_text, str)
            # May be empty if no attributes

    def test_get_meta_text_public(self, temp_h5_file):
        """Test the public get_meta_text method."""
        with h5py.File(temp_h5_file, "r") as f:
            root = Node("test_file", f, temp_h5_file)

            meta_text = root.get_meta_text()

            assert isinstance(meta_text, str)
            assert len(meta_text) > 0
            assert "Group:" in meta_text


class TestNodeErrorHandling:
    """Test Node error handling and edge cases."""

    def test_node_with_empty_group(self, empty_h5_file):
        """Test Node with empty HDF5 file."""
        with h5py.File(empty_h5_file, "r") as f:
            node = Node("empty_file", f, empty_h5_file)

            assert node.is_group
            assert node.nr_child == 0
            assert not node.has_children

    def test_node_path_construction_deep(self, temp_h5_file):
        """Test path construction for deeply nested nodes."""
        with h5py.File(temp_h5_file, "r") as f:
            root = Node("test_file", f, temp_h5_file)
            group = f["test_group"]

            level1 = Node("test_group", group, temp_h5_file, parent=root)
            level1.open_node()

            # Find nested child
            for child in level1.children:
                if child.name == "nested_data":
                    assert child.depth == 2
                    assert "nested_data" in child.path
                    break


class TestNodeProperties:
    """Test various Node properties and attributes."""

    def test_node_size_properties(self, temp_h5_file):
        """Test Node size-related properties."""
        with h5py.File(temp_h5_file, "r") as f:
            root = Node("test_file", f, temp_h5_file)
            dataset = f["test_data"]

            node = Node("test_data", dataset, temp_h5_file, parent=root)

            assert hasattr(node, "size")
            assert hasattr(node, "nbytes")
            assert hasattr(node, "ndim")
            assert node.size > 0
            assert node.nbytes > 0
            assert node.ndim >= 0

    def test_node_compression_info(self, temp_h5_file):
        """Test Node compression information."""
        with h5py.File(temp_h5_file, "r") as f:
            root = Node("test_file", f, temp_h5_file)
            dataset = f["test_data"]

            node = Node("test_data", dataset, temp_h5_file, parent=root)

            # Check that compression properties can be accessed
            meta_text = node.get_meta_text()
            assert "Compressed Memory:" in meta_text


class TestNodeStateMutations:
    """Test Node state changes and mutations."""

    def test_node_expansion_cycle(self, temp_h5_file):
        """Test multiple open/close cycles."""
        with h5py.File(temp_h5_file, "r") as f:
            root = Node("test_file", f, temp_h5_file)
            group = f["test_group"]

            node = Node("test_group", group, temp_h5_file, parent=root)

            # Multiple cycles
            for _ in range(3):
                assert not node.is_expanded
                node.open_node()
                assert node.is_expanded
                assert len(node.children) > 0

                node.close_node()
                assert not node.is_expanded
                assert len(node.children) == 0


class TestNodeMemorySizeFormatting:
    """Test memory size formatting in get_meta_text."""

    def test_meta_text_bytes_format(self, tmp_path):
        """Test memory size in bytes (< 1000 B)."""
        filepath = tmp_path / "test_bytes.h5"
        with h5py.File(filepath, "w") as f:
            # Create tiny dataset (< 1000 bytes)
            f.create_dataset("tiny", data=np.arange(10, dtype=np.uint8))

        with h5py.File(filepath, "r") as f:
            root = Node("test", f, str(filepath))
            dataset = f["tiny"]
            node = Node("tiny", dataset, str(filepath), parent=root)

            meta_text = node.get_meta_text()
            assert " B\n" in meta_text

    def test_meta_text_kilobytes_format(self, tmp_path):
        """Test memory size in KB (1000 <= size < 10^6)."""
        filepath = tmp_path / "test_kb.h5"
        with h5py.File(filepath, "w") as f:
            # Create dataset around 5 KB
            f.create_dataset("medium", data=np.arange(1500, dtype=np.float32))

        with h5py.File(filepath, "r") as f:
            root = Node("test", f, str(filepath))
            dataset = f["medium"]
            node = Node("medium", dataset, str(filepath), parent=root)

            meta_text = node.get_meta_text()
            assert " KB\n" in meta_text

    def test_meta_text_megabytes_format(self, tmp_path):
        """Test memory size in MB (10^6 <= size < 10^9)."""
        filepath = tmp_path / "test_mb.h5"
        with h5py.File(filepath, "w") as f:
            # Create dataset around 2 MB
            f.create_dataset("large", data=np.arange(500000, dtype=np.float32))

        with h5py.File(filepath, "r") as f:
            root = Node("test", f, str(filepath))
            dataset = f["large"]
            node = Node("large", dataset, str(filepath), parent=root)

            meta_text = node.get_meta_text()
            assert " MB\n" in meta_text

    def test_meta_text_gigabytes_format(self, tmp_path):
        """Test memory size in GB (>= 10^9)."""
        filepath = tmp_path / "test_gb.h5"
        with h5py.File(filepath, "w") as f:
            # Create dataset > 1 GB
            f.create_dataset(
                "huge",
                shape=(300000000,),
                dtype=np.float32,
                compression="gzip",
            )

        with h5py.File(filepath, "r") as f:
            root = Node("test", f, str(filepath))
            dataset = f["huge"]
            node = Node("huge", dataset, str(filepath), parent=root)

            meta_text = node.get_meta_text()
            assert " GB\n" in meta_text


class TestNodeChunksAndFillvalue:
    """Test chunks and fillvalue display in metadata."""

    def test_meta_text_chunks_displayed(self, tmp_path):
        """Test that chunks are shown when chunks != shape."""
        filepath = tmp_path / "test_chunks.h5"
        with h5py.File(filepath, "w") as f:
            # Create chunked dataset where chunks != shape
            f.create_dataset(
                "chunked",
                shape=(1000,),
                chunks=(100,),
                dtype=np.float32,
            )

        with h5py.File(filepath, "r") as f:
            root = Node("test", f, str(filepath))
            dataset = f["chunked"]
            node = Node("chunked", dataset, str(filepath), parent=root)

            meta_text = node.get_meta_text()
            assert "Chunks:" in meta_text

    def test_meta_text_fillvalue_displayed(self, tmp_path):
        """Test that fillvalue is shown when present."""
        filepath = tmp_path / "test_fillvalue.h5"
        with h5py.File(filepath, "w") as f:
            # Create dataset with fillvalue
            f.create_dataset(
                "with_fill",
                shape=(100,),
                dtype=np.float32,
                fillvalue=-999.0,
            )

        with h5py.File(filepath, "r") as f:
            root = Node("test", f, str(filepath))
            dataset = f["with_fill"]
            node = Node("with_fill", dataset, str(filepath), parent=root)

            meta_text = node.get_meta_text()
            assert "Fillvalue:" in meta_text


class TestNodeGroupOperations:
    """Test operations on group nodes."""

    def test_get_value_text_on_group(self, temp_h5_file):
        """Test that get_value_text returns empty string for groups."""
        with h5py.File(temp_h5_file, "r") as f:
            root = Node("test_file", f, temp_h5_file)
            group = f["test_group"]

            node = Node("test_group", group, temp_h5_file, parent=root)

            value_text = node.get_value_text()
            assert value_text == ""

    def test_get_min_max_on_group(self, temp_h5_file):
        """Test that get_min_max returns (None, None) for groups."""
        with h5py.File(temp_h5_file, "r") as f:
            root = Node("test_file", f, temp_h5_file)
            group = f["test_group"]

            node = Node("test_group", group, temp_h5_file, parent=root)

            result = node.get_min_max()
            assert result == (None, None)

    def test_get_mean_on_group(self, temp_h5_file):
        """Test that get_mean returns (None, None) for groups."""
        with h5py.File(temp_h5_file, "r") as f:
            root = Node("test_file", f, temp_h5_file)
            group = f["test_group"]

            node = Node("test_group", group, temp_h5_file, parent=root)

            result = node.get_mean()
            assert result == (None, None)

    def test_get_std_on_group(self, temp_h5_file):
        """Test that get_std returns (None, None) for groups."""
        with h5py.File(temp_h5_file, "r") as f:
            root = Node("test_file", f, temp_h5_file)
            group = f["test_group"]

            node = Node("test_group", group, temp_h5_file, parent=root)

            result = node.get_std()
            assert result == (None, None)


class TestNodeNonChunkedStatistics:
    """Test statistics on non-chunked datasets."""

    @patch("h5forest.node.ProgressBar")
    def test_min_max_non_chunked(self, mock_progress_bar, tmp_path):
        """Test get_min_max on non-chunked dataset."""
        filepath = tmp_path / "test_nonchunked.h5"
        with h5py.File(filepath, "w") as f:
            # Create non-chunked dataset (chunks == shape)
            data = np.array([1, 5, 3, 9, 2, 7])
            f.create_dataset("nonchunked", data=data, chunks=(6,))

        with h5py.File(filepath, "r") as f:
            root = Node("test", f, str(filepath))
            dataset = f["nonchunked"]
            node = Node("nonchunked", dataset, str(filepath), parent=root)

            vmin, vmax = node.get_min_max()
            assert vmin == 1
            assert vmax == 9

    @patch("h5forest.node.ProgressBar")
    def test_mean_non_chunked(self, mock_progress_bar, tmp_path):
        """Test get_mean on non-chunked dataset."""
        filepath = tmp_path / "test_nonchunked.h5"
        with h5py.File(filepath, "w") as f:
            # Create non-chunked dataset (chunks == shape)
            data = np.array([2.0, 4.0, 6.0, 8.0])
            f.create_dataset("nonchunked", data=data, chunks=(4,))

        with h5py.File(filepath, "r") as f:
            root = Node("test", f, str(filepath))
            dataset = f["nonchunked"]
            node = Node("nonchunked", dataset, str(filepath), parent=root)

            mean = node.get_mean()
            assert mean == 5.0

    @patch("h5forest.node.ProgressBar")
    def test_std_non_chunked(self, mock_progress_bar, tmp_path):
        """Test get_std on non-chunked dataset."""
        filepath = tmp_path / "test_nonchunked.h5"
        with h5py.File(filepath, "w") as f:
            # Create non-chunked dataset (chunks == shape)
            data = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
            f.create_dataset("nonchunked", data=data, chunks=(5,))

        with h5py.File(filepath, "r") as f:
            root = Node("test", f, str(filepath))
            dataset = f["nonchunked"]
            node = Node("nonchunked", dataset, str(filepath), parent=root)

            std = node.get_std()
            assert std > 0  # Should have some standard deviation
            # Verify it's close to numpy's std
            expected_std = np.array([1.0, 2.0, 3.0, 4.0, 5.0]).std()
            assert abs(std - expected_std) < 0.01


class TestNodeLargeDatasetTruncation:
    """Test value display truncation for large datasets."""

    def test_large_dataset_truncated_display(self, tmp_path):
        """Test that large datasets are truncated in value display."""
        filepath = tmp_path / "test_large.h5"
        with h5py.File(filepath, "w") as f:
            # Create dataset larger than 1000 elements
            f.create_dataset(
                "large_data", data=np.arange(5000, dtype=np.float32)
            )

        with h5py.File(filepath, "r") as f:
            root = Node("test", f, str(filepath))
            dataset = f["large_data"]
            node = Node("large_data", dataset, str(filepath), parent=root)

            value_text = node.get_value_text()

            # Should contain truncation message
            assert "Showing" in value_text
            assert "/5000 elements" in value_text

    def test_large_multidim_dataset_truncated(self, tmp_path):
        """Test truncation for multi-dimensional large datasets."""
        filepath = tmp_path / "test_large_multidim.h5"
        with h5py.File(filepath, "w") as f:
            # Create large multi-dimensional dataset
            f.create_dataset(
                "large_multidim",
                data=np.arange(10000).reshape(100, 100),
                dtype=np.float32,
            )

        with h5py.File(filepath, "r") as f:
            root = Node("test", f, str(filepath))
            dataset = f["large_multidim"]
            node = Node("large_multidim", dataset, str(filepath), parent=root)

            value_text = node.get_value_text()

            # Should contain truncation message
            assert "Showing" in value_text
            assert "elements" in value_text


class TestChunkedReads:
    """Regression tests for chunked dataset reads."""

    def test_chunk_slices_cover_dataset(self):
        """Every element is covered exactly once, including ragged edges."""
        from h5forest.node import chunk_slices

        covered = np.zeros((7, 5), dtype=int)
        for slices in chunk_slices((7, 5), (3, 2)):
            covered[slices] += 1
        assert (covered == 1).all()

    def test_chunked_stats_match_numpy(self, tmp_path):
        """Chunked stats agree with numpy, can repeat, and handle int16."""
        import h5py

        from h5forest.node import Node

        data = np.arange(1000, dtype=np.int16)
        path = tmp_path / "chunked.h5"
        with h5py.File(path, "w") as hdf:
            hdf.create_dataset("d", data=data, chunks=(64,))
            hdf.create_dataset("c", data=data)
            with patch("h5forest.node.ProgressBar"):
                root = Node("root", hdf, str(path))
                node = Node("d", hdf["d"], str(path), parent=root)
                contiguous = Node("c", hdf["c"], str(path), parent=root)

                assert node.is_chunked
                assert not contiguous.is_chunked
                # Repeated calls must not exhaust any chunk iterator
                assert node.get_min_max() == (0, 999)
                assert node.get_min_max() == (0, 999)
                assert np.isclose(node.get_mean(), data.mean())
                assert np.isclose(node.get_std(), data.std())


class TestUnusualChildren:
    """Groups containing links and named datatypes."""

    def test_expand_group_with_broken_link_and_datatype(self, tmp_path):
        """Expansion lists every child, including ones it cannot open."""
        import h5py

        from h5forest.node import Node

        path = tmp_path / "links.h5"
        with h5py.File(path, "w") as hdf:
            hdf["data"] = np.arange(3)
            hdf["dangling"] = h5py.SoftLink("/nowhere")
            hdf["external"] = h5py.ExternalLink("missing.h5", "/x")
            hdf["dtype"] = np.dtype("f8")
            root = Node("root", hdf, str(path))

        kinds = {child.name: child.kind for child in root.children}
        assert kinds == {
            "data": "Dataset",
            "dangling": "Broken link",
            "external": "Broken link",
            "dtype": "Datatype",
        }
        for child in root.children:
            child.get_meta_text()
            if child.kind != "Dataset":
                # Dataset operations must refuse these, not crash
                assert child.is_group and not child.has_children

    def test_value_view_caps_total_elements(self, tmp_path):
        """A large 3D dataset shows about 1000 values, not millions."""
        import h5py

        from h5forest.node import Node

        path = tmp_path / "cube.h5"
        with h5py.File(path, "w") as hdf:
            hdf["cube"] = np.zeros((200, 200, 200), dtype=np.int8)
            root = Node("root", hdf, str(path))
            node = Node("cube", hdf["cube"], str(path), parent=root)

        text = node.get_value_text()
        assert "Showing 1000/8000000 elements." in text
        # numpy only elides ("...") arrays over 1000 elements
        assert "..." not in text


class TestLargeGroups:
    """Expanding and collapsing groups should stay cheap."""

    def test_attributes_read_lazily(self, tmp_path):
        """Attribute values are only read when first needed."""
        import h5py

        from h5forest.node import Node

        path = tmp_path / "attrs.h5"
        with h5py.File(path, "w") as hdf:
            hdf["d"] = np.arange(3)
            hdf["d"].attrs["units"] = "cm"
            hdf["d"].attrs["scale"] = 2.0
            root = Node("root", hdf, str(path))
            node = root.children[0]

            assert node.nr_attrs == 2
            assert node._attrs is None

        # Read after the constructing file handle is closed
        assert node.attrs == {"units": "cm", "scale": 2.0}
        assert "units: cm" in node.get_attr_text()

    def test_close_node_keeps_following_rows(self, tmp_path):
        """Collapsing a nested open group removes exactly its descendants."""
        import h5py

        from h5forest.tree import Tree

        path = tmp_path / "nested.h5"
        with h5py.File(path, "w") as hdf:
            hdf["a/b/c"] = np.arange(3)
            hdf["a/x"] = np.arange(3)
            hdf["z"] = np.arange(3)

        tree = Tree(str(path))
        tree.get_tree_text()
        before = list(tree.tree_text_split)

        a_row = [n.name for n in tree.nodes_by_row].index("a")
        tree.update_tree_text(tree.nodes_by_row[a_row], a_row)
        b_row = [n.name for n in tree.nodes_by_row].index("b")
        tree.update_tree_text(tree.nodes_by_row[b_row], b_row)
        assert [n.name for n in tree.nodes_by_row][a_row:] == [
            "a",
            "b",
            "c",
            "x",
            "z",
        ]

        tree.close_node(tree.nodes_by_row[a_row], a_row)

        assert tree.tree_text_split == before
        assert [n.name for n in tree.nodes_by_row][a_row:] == ["a", "z"]


class TestStatisticEdgeCases:
    """Second review: scalar, empty, small-dtype and big-integer data."""

    @staticmethod
    def _node(tmp_path, data, chunks=None):
        import h5py

        from h5forest.node import Node

        path = tmp_path / "edge.h5"
        with h5py.File(path, "w") as hdf:
            hdf.create_dataset("d", data=data, chunks=chunks)
            root = Node("root", hdf, str(path))
            return Node("d", hdf["d"], str(path), parent=root)

    def test_scalar_dataset(self, tmp_path):
        node = self._node(tmp_path, 4.0)
        with patch("h5forest.node.ProgressBar"):
            assert node.get_min_max() == (4.0, 4.0)
            assert node.get_mean() == 4.0
            assert node.get_std() == 0.0

    @pytest.mark.parametrize("chunks", [None, (10,)])
    def test_empty_dataset(self, tmp_path, chunks):
        import h5py

        from h5forest.node import Node

        path = tmp_path / "empty.h5"
        with h5py.File(path, "w") as hdf:
            hdf.create_dataset(
                "d", shape=(0,), dtype="f8", maxshape=(None,), chunks=(10,)
            )
            root = Node("root", hdf, str(path))
            node = Node("d", hdf["d"], str(path), parent=root)
        with patch("h5forest.node.ProgressBar"):
            assert np.isnan(node.get_min_max(use_chunks=bool(chunks))).all()
            assert np.isnan(node.get_mean(use_chunks=bool(chunks)))
            assert np.isnan(node.get_std(use_chunks=bool(chunks)))

    def test_chunked_float16_mean_does_not_overflow(self, tmp_path):
        node = self._node(tmp_path, np.ones(200_000, np.float16), (1000,))
        with patch("h5forest.node.ProgressBar"):
            assert node.get_mean() == 1.0

    def test_chunked_int64_min_max_exact(self, tmp_path):
        big = 2**62 + 1
        node = self._node(tmp_path, np.array([1, big] * 10), (4,))
        with patch("h5forest.node.ProgressBar"):
            vmin, vmax = node.get_min_max()
        # numpy's float == int comparison would hide the rounding, so check
        # the type and compare as Python ints
        assert isinstance(vmax, np.integer)
        assert (int(vmin), int(vmax)) == (1, big)


def test_value_view_fills_skinny_arrays(tmp_path):
    """A (1, N) dataset shows ~1000 values, not round(sqrt(1000))."""
    import h5py

    from h5forest.node import Node

    path = tmp_path / "skinny.h5"
    with h5py.File(path, "w") as hdf:
        hdf["d"] = np.zeros((1, 100_000), dtype=np.int8)
        root = Node("root", hdf, str(path))
        node = Node("d", hdf["d"], str(path), parent=root)

    assert "Showing 1000/100000 elements." in node.get_value_text()


def test_append_children_ignored_when_not_shown(tmp_path):
    """Batches for a filtered view or an undisplayed group change nothing."""
    import h5py

    from h5forest.tree import Tree

    path = tmp_path / "append.h5"
    with h5py.File(path, "w") as hdf:
        hdf["A/a"] = np.arange(3)
        hdf["B"] = np.arange(3)

    tree = Tree(str(path))
    tree.get_tree_text()
    before = tree.tree_text
    a = tree.nodes_by_row[[n.name for n in tree.nodes_by_row].index("A")]
    extra = tree.root.children[-1]

    # A's children are loaded but A's rows were never added to the tree,
    # so its child is not displayed
    a.open_node()
    assert tree.append_children(a.children[0], [extra]) is None
    assert tree.tree_text == before

    # While a search filter is shown, rows only attach to the parent
    tree.original_tree_text = before
    assert tree.append_children(tree.root, [extra]) is None
    assert tree.tree_text == before


def _value_node(tmp_path, data):
    """Write data to a file and return a Node for it."""
    path = tmp_path / "values.h5"
    with h5py.File(path, "w") as hdf:
        hdf["d"] = data
        root = Node("root", hdf, str(path))
        return Node("d", hdf["d"], str(path), parent=root)


def test_value_view_slices_1d(tmp_path):
    """A 1-D selection reads only the selected values."""
    node = _value_node(tmp_path, np.arange(100))
    text = node.get_value_text(index=(slice(10, 20, 3),))
    assert text.startswith(str(np.arange(100)[10:20:3]))
    assert text.endswith("Showing 4/100 elements ([10:20:3]).")


def test_value_view_slices_2d(tmp_path):
    """A 2-D selection with an int index drops that axis."""
    data = np.arange(300 * 4).reshape(300, 4)
    node = _value_node(tmp_path, data)
    text = node.get_value_text(index=(slice(100, 105), 0))
    assert text.startswith(str(data[100:105, 0]))
    assert text.endswith("Showing 5/1200 elements ([100:105, 0]).")

    # Negative ints/slices and missing trailing axes behave like numpy
    text = node.get_value_text(index=(-1,))
    assert text.startswith(str(data[-1]))
    assert text.endswith("Showing 4/1200 elements ([299, 0:4]).")


def test_value_view_legacy_range(tmp_path):
    """The old start/end arguments still select along the first axis."""
    node = _value_node(tmp_path, np.arange(100))
    text = node.get_value_text(start_index=5, end_index=8)
    assert text == str(np.arange(5, 8)) + "\n\nShowing 3/100 elements ([5:8])."


def test_value_view_truncates_large_selection(tmp_path):
    """A large selection is capped at ~1000 values, not read in full."""
    data = np.arange(100_000)
    node = _value_node(tmp_path, data)
    text = node.get_value_text(index=(slice(None, None, 10),))
    assert text.startswith(str(data[:10_000:10]))
    assert text.endswith(
        "Showing 1000/100000 elements ([0:10000:10]), "
        "truncated from a selection of 10000."
    )

    # 2-D selections share the cap between the selected axes
    node = _value_node(tmp_path, np.zeros((2000, 2000), dtype=np.int8))
    text = node.get_value_text(index=(slice(None), slice(None)))
    assert "Showing 992/4000000 elements ([0:32, 0:31])" in text
