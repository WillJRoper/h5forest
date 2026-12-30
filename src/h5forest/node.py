"""This module contains the Node class for the HDF5 file viewer.

The Node class is used to represent a Group/Dataset in the HDF5 file. Nodes
can be linked via parent/child relationships to form a tree structure
representing the HDF5 file. A Node is lazy loaded, i.e. it only opens the
HDF5 file when it is expanded. This allows for fast loading of the tree
structure and only opening the HDF5 file when necessary.

Example usage:
    node = Node("group", group, "file.h5")
    print(node)
    print(node.open_node())
    print(node.get_attr_text())
    print(node.get_value_text())
    print(node.is_expanded)

"""

import os
import re

import h5py
import numpy as np

from h5forest.errors import handle_plugins
from h5forest.progress import ProgressBar

# Children read synchronously when a group is opened (the root at start-up,
# or a group the user expands): comfortably more than fit on screen. Any
# more are loaded in the background (see H5Forest.load_children_in_background)
CHILD_PRELOAD = 1000

# Finite values kept to estimate percentiles when a summary reads chunks
SUMMARY_SAMPLE_SIZE = 100_000


def _share_count(shape, max_count):
    """
    Share max_count elements between the axes of shape.

    Short axes only get what they have so e.g. (1, 10**6) shows 1000
    values rather than 32.

    Returns:
        list: How many leading elements to take along each axis.
    """
    takes = [0] * len(shape)
    remaining = max_count
    # Shortest axes first, so what they cannot use goes to the longer ones
    order = sorted(range(len(shape)), key=lambda axis: shape[axis])
    for i, axis in enumerate(order):
        axes_left = len(shape) - i
        take = min(shape[axis], max(1, round(remaining ** (1 / axes_left))))
        takes[axis] = take
        remaining = max(1, remaining // max(1, take))
    return takes


def chunk_slices(shape, chunks, select=None):
    """Yield a tuple of slices selecting each chunk of a dataset in turn.

    Args:
        shape (tuple): The shape of the dataset.
        chunks (tuple): The chunk shape of the dataset.
        select (int or str): Only select this column (int) of a 2D
            dataset, chunk by chunk of rows, or this field (str) of a
            compound dataset, so the rest of the data is never loaded.
    """
    if isinstance(select, int):
        for (rows,) in chunk_slices(shape[:1], chunks[:1]):
            yield rows, select
        return
    counts = [-(-s // c) for s, c in zip(shape, chunks)]
    for index in np.ndindex(*counts):
        slices = tuple(
            slice(i * c, min((i + 1) * c, s))
            for i, c, s in zip(index, chunks, shape)
        )
        yield slices if select is None else slices + (select,)


def selection_label(path, select=None):
    """Name a selection: the path plus the column or field, if any.

    Control characters are escaped so the label stays on one line.
    """
    path = escape_controls(path)
    if select is None:
        return path
    if isinstance(select, int):
        return f"{path}[:, {select}]"
    return f'{path}["{escape_controls(select)}"]'


try:
    import hdf5plugin as _  # noqa: F401 hdf5plugin is not used directly. Importing it is enough.
except ImportError:
    # hdf5plugin is optional. Do nothing if it does not exist.
    pass


def escape_controls(text):
    """Return ``text`` with control characters shown as escapes (``\\n``)."""
    return re.sub(r"[\x00-\x1f\x7f]", lambda m: repr(m.group())[1:-1], text)


def _join_h5path(parent, name):
    """Join an HDF5 path, as bytes if either part is (not valid UTF-8)."""
    if isinstance(parent, bytes) or isinstance(name, bytes):
        if isinstance(parent, str):
            parent = parent.encode()
        if isinstance(name, str):
            name = name.encode()
        return parent.rstrip(b"/") + b"/" + name
    return f"{parent.rstrip('/')}/{name}"


def _is_tagged_opaque(dataset):
    """Return whether ``dataset``'s type is or holds a tagged opaque.

    h5py shows these as void, like untagged opaque data, but cannot read
    them (nor vlen, array or compound types built from them, nor a vlen
    of compounds holding vlen data).
    """
    return _has_tagged_opaque(dataset.id.get_type())


def _has_tagged_opaque(tid):
    """Return whether the HDF5 type ``tid`` is or holds a tagged opaque."""
    cls = tid.get_class()
    if cls == h5py.h5t.OPAQUE:
        return bool(tid.get_tag())
    if cls == h5py.h5t.VLEN:
        sup = tid.get_super()
        # h5py cannot convert a vlen of compounds holding vlen data
        if sup.get_class() == h5py.h5t.COMPOUND and _holds_vlen(sup):
            return True
        return _has_tagged_opaque(sup)
    if cls == h5py.h5t.ARRAY:
        return _has_tagged_opaque(tid.get_super())
    if cls == h5py.h5t.COMPOUND:
        return any(
            _has_tagged_opaque(tid.get_member_type(i))
            for i in range(tid.get_nmembers())
        )
    return False


def _holds_vlen(tid):
    """Return whether the HDF5 type ``tid`` holds variable-length data."""
    cls = tid.get_class()
    if cls == h5py.h5t.VLEN:
        return True
    if cls == h5py.h5t.STRING:
        return tid.is_variable_str()
    if cls == h5py.h5t.ARRAY:
        return _holds_vlen(tid.get_super())
    if cls == h5py.h5t.COMPOUND:
        return any(
            _holds_vlen(tid.get_member_type(i))
            for i in range(tid.get_nmembers())
        )
    return False


def _clip_strings(data, limit=1000):
    """Cut long variable-length strings so showing them stays cheap.

    NumPy formats every element in full: 500 strings of 200k characters
    took seconds and gigabytes.
    """
    if isinstance(data, (str, bytes)):
        # A single element (e.g. V on a scalar string)
        return _clip_strings(np.array([data], dtype=object), limit)[0]
    dtype = getattr(data, "dtype", None)
    if dtype is not None and dtype.names:
        # Clip each field (compound fields may hold long strings too),
        # into object fields where needed: the fixed-width ones would pad
        # the clipped values out again
        # np.asarray: a single row's (np.void) fields are plain values
        fields = {
            name: np.asarray(_clip_strings(data[name], limit))
            for name in dtype.names
        }
        out = np.empty(
            np.shape(data),
            dtype=[
                (name, f.dtype, f.shape[np.ndim(data) :])
                for name, f in fields.items()
            ],
        )
        for name, field in fields.items():
            out[name] = field
        return out
    if dtype is not None and dtype.kind in "SV" and dtype.itemsize > limit:
        # Long fixed-width bytes or opaque values: show their first bytes
        values = np.empty(np.shape(data), dtype=object)
        values[...] = np.vectorize(bytes, otypes=[object])(data)
        data = values
    elif dtype != np.dtype(object):
        return data
    clipped = [
        x[:limit] + ("…" if isinstance(x, str) else b"...")
        if isinstance(x, (str, bytes)) and len(x) > limit
        else x
        for x in np.ravel(data).tolist()
    ]
    out = np.empty(len(clipped), dtype=object)
    out[:] = clipped
    return out.reshape(np.shape(data))


def _leads_to_special_file(group, key, hops=0):
    """Return whether opening ``key`` of ``group`` would open e.g. a FIFO.

    HDF5 blocks forever opening one, so every external link on the way
    is checked: one at ``key``, or reached through a soft link or inside
    another file.
    """
    if hops > 16:
        # A link loop: HDF5 refuses it itself ("too many links")
        return False
    raw = key if isinstance(key, bytes) else key.encode()
    try:
        links = group.id.links
        if not links.exists(raw):
            return False
        kind = links.get_info(raw).type
        if kind == h5py.h5l.TYPE_SOFT:
            target = links.get_val(raw)
            start = group.file if target.startswith(b"/") else group
            return _path_leads_to_special_file(start, target, hops)
        if kind != h5py.h5l.TYPE_EXTERNAL:
            return False
        name, target = links.get_val(raw)
        for path in _search_paths(
            os.fsdecode(name), group.file.filename, "HDF5_EXT_PREFIX"
        ):
            if not os.path.exists(path):
                continue
            if not os.path.isfile(path):
                # HDF5 would stop here, blocked opening it
                return True
            try:
                other = h5py.File(path, "r")
            except Exception:
                continue  # HDF5 moves on to the next place too
            with other:
                return _path_leads_to_special_file(other, target, hops)
    except Exception:
        # Anything else unusual: opening it reports what is wrong
        return False
    return False


def _search_paths(name, holder, env):
    """Return where HDF5 looks for the file ``name`` named in ``holder``.

    In HDF5's order: an absolute name as it is, then (its bare file name,
    if absolute) under each directory in the ``env`` variable, next to
    ``holder`` and in the current directory.
    """
    paths = []
    if os.path.isabs(name):
        paths.append(name)
        name = os.path.basename(name)
    prefixes = os.environ.get(env, "")
    paths += [os.path.join(p, name) for p in prefixes.split(os.pathsep) if p]
    paths += [os.path.join(os.path.dirname(holder), name), name]
    return paths


def _storage_in_special_file(dataset):
    """Return whether ``dataset``'s data is in e.g. a FIFO.

    External raw storage or a virtual dataset's source files: HDF5 would
    block forever reading it.
    """
    try:
        dcpl = dataset.id.get_create_plist()
        holder = dataset.file.filename
        names = [
            (dcpl.get_external(i)[0], "HDF5_EXTFILE_PREFIX")
            for i in range(dcpl.get_external_count())
        ]
        if dcpl.get_layout() == h5py.h5d.VIRTUAL:
            names += [
                (dcpl.get_virtual_filename(i), "HDF5_VDS_PREFIX")
                for i in range(dcpl.get_virtual_count())
            ]
        return any(
            os.path.exists(path) and not os.path.isfile(path)
            for name, env in names
            if name not in (".", b".")
            for path in _search_paths(os.fsdecode(name), holder, env)
        )
    except Exception:
        return False


def _path_leads_to_special_file(group, path, hops):
    """Return whether following ``path`` (bytes) from ``group`` would open
    e.g. a FIFO (see ``_leads_to_special_file``)."""
    for part in [p for p in path.split(b"/") if p]:
        if _leads_to_special_file(group, part, hops + 1):
            return True
        group = group.get(part)
        if not isinstance(group, h5py.Group):
            return False
    return False


def _error_text(error):
    """Return an error's message (str() of a KeyError adds quotes)."""
    if isinstance(error, KeyError) and error.args:
        return str(error.args[0])
    return str(error)


def _link(group, key):
    """Return the link object for ``key``, or None if even that fails.

    h5py cannot look up some links by a non-UTF-8 name; None still shows
    the row as a broken link.
    """
    try:
        return group.get(key, getlink=True)
    except Exception:
        return None


class Node:
    """
    A class to represent a node in the HDF5 file.

    This class is used to represent a Group/Dataset in the HDF5 file. Nodes
    can be linked via parent/child relationships to form a tree structure
    representing the HDF5 file. A Node is lazy loaded, i.e. it only opens the
    HDF5 file when it is expanded. This allows for fast loading of the tree
    structure and only opening the HDF5 file when necessary.

    Attributes:
        name (str):
            The name of the node.
        filepath (str):
            The filepath of the HDF5 file.
        path (str):
            The full path of the node.
        children (list):
            A list of the child nodes.
        parent (Node):
            The parent node.
        depth (int):
            The depth of the node in the tree.
        obj_type (type):
            The type of the object.
        is_group (bool):
            Whether the node is a group.
        is_dataset (bool):
            Whether the node is a dataset.
        nr_child (int):
            The number of children the node has.
        has_children (bool):
            Whether the node has children.
        nr_attrs (int):
            The number of attributes the node has.
        has_attrs (bool):
            Whether the node has attributes.
        attrs (dict):
            A dictionary of the attributes.
        shape (tuple):
            The shape of a dataset, None for a Group.
        datatype (str):
            The datatype of a dataset, None for a Group.
        compression (str):
            The compression type of a dataset, None for a Group.
        compression_opts (int):
            The compression options of a dataset, None for a Group.
        chunks (tuple):
            The chunk shape of a dataset, None for a Group.
        is_chunked (bool):
            Whether a dataset is chunked, None for a Group.
        fillvalue (int):
            The fillvalue of a dataset, None for a Group.
        nbytes (int):
            The number of bytes the dataset uses, None for a Group.
        _attr_text (str):
            The attribute text for the node.
        _meta_text (str):
            The metadata text for the node.
    """

    def __init__(self, name, obj, filepath, parent=None):
        """
        Initialise the Node.

        Args:
            name (str):
                The name (key) of the node.
            obj (h5py.Group/h5py.Dataset):
                The object the node represents.
            filepath (str):
                The filepath of the HDF5 file.
            parent (Node, optional):
                The parent node. Defaults to None.
        """
        # Store the name of the node. h5py gives names that are not valid
        # UTF-8 as bytes; show them readably, but keep the raw bytes in
        # ``h5path`` (the path to open the object with)
        raw = name
        if isinstance(name, bytes):
            name = name.decode("utf-8", "replace")
        self.name = name

        # Store the filepath
        self.filepath = filepath

        # Store the full path of the node
        if parent is not None:
            # The root is "/", so its children must not get a double slash
            self.path = f"{parent.path.rstrip('/')}/{self.name}"
            self.h5path = _join_h5path(parent.h5path, raw)

        else:
            self.path = "/"
            self.h5path = "/"

        # For the print path we don't want to treat the root as a /
        if parent is not None:
            self.print_path = f"{parent.print_path}/{self.name}"
        else:
            self.print_path = f"/{self.name}"

        # Set up a container to hold the child nodes
        self.children = []

        # Store the parent node
        self.parent = parent

        # Compute the depth of the tree here
        self.depth = len(self.print_path.split("/")) - 2

        # Store the type of the obj
        self.obj_type = type(obj)

        # Store whether the node is a dataset. Anything else (groups, but also
        # named datatypes and broken links) is treated like a group, so the
        # "not a Dataset" guards on dataset operations still apply to it
        self.is_dataset = isinstance(obj, h5py.Dataset)
        self.is_group = not self.is_dataset
        if isinstance(obj, (h5py.Group, h5py.Dataset)):
            self.kind = "Group" if self.is_group else "Dataset"
        elif isinstance(obj, h5py.Datatype):
            self.kind = "Datatype"
        else:
            self.kind = "Broken link"

        # Does this node have children?
        if isinstance(obj, h5py.Group):
            self.nr_child = len(obj.keys())
            self.has_children = bool(self.nr_child > 0)
        else:
            self.nr_child = 0
            self.has_children = False

        # Does this node have attributes? (link objects have none). Only
        # count them here, the values are read on first use (see ``attrs``)
        # so expanding a group with many children stays fast
        try:
            self.nr_attrs = len(getattr(obj, "attrs", ()))
        except Exception:
            # A damaged attribute table: ``attrs`` reports why when read
            self.nr_attrs = 1
        self.has_attrs = bool(self.nr_attrs > 0)
        self._attrs = None

        # For a dataset we can get a bunch of metadata to display
        if self.is_dataset:
            self.shape = obj.shape
            self.size = obj.size
            self.compression = obj.compression
            self.compression_opts = obj.compression_opts
            self.chunks = obj.chunks if obj.chunks is not None else obj.shape
            self.is_chunked = obj.chunks is not None
            self.ndim = obj.ndim
            try:
                if _is_tagged_opaque(obj):
                    # h5py shows these as void but cannot read them
                    raise TypeError("tagged opaque")
                self.dtype = obj.dtype
                self.datatype = str(obj.dtype)
                self.fillvalue = obj.fillvalue
                self.nbytes = obj.nbytes
            except (TypeError, ValueError, UnicodeDecodeError):
                # A type NumPy has no equivalent for (e.g. an HDF5 time, or
                # an x86 long double on another platform: ValueError), or
                # a compound with a field name that is not UTF-8:
                # show the dataset, but as raw bytes nothing can use
                itemsize = obj.id.get_type().get_size()
                self.dtype = np.dtype(f"V{itemsize}")
                self.datatype = "unsupported HDF5 type"
                self.fillvalue = None
                self.nbytes = itemsize * (self.size or 0)
            # Data in e.g. a FIFO (external storage): reading it would hang
            self.in_special_file = _storage_in_special_file(obj)
        else:
            self.in_special_file = False
            self.shape = None
            self.size = None
            self.dtype = None
            self.datatype = None
            self.compression = None
            self.compression_opts = None
            self.chunks = None
            self.is_chunked = None
            self.fillvalue = None
            self.nbytes = None
            self.ndim = None

        # Construct tree_text, attribute and metadata text to avoid computation
        self._attr_text = None
        self._meta_text = None

        # Define a flags for syntax highlighting
        self.is_under_cursor = False

        # Start with the root node open
        # Children not read yet (see open_node), and a counter bumped each
        # time this node is closed so a background load of its children can
        # tell its results are stale
        self.unloaded_keys = []
        self.generation = 0

        # Start with the root open; only the first CHILD_PRELOAD children are
        # read now so files with huge numbers of root groups open quickly
        if self.depth == 0:
            self.open_lazily()

    @property
    def attrs(self):
        """Return the node's attributes, reading them on first access.

        Returns:
            dict:
                The attribute names and values.
        """
        if self._attrs is None:
            if not self.has_attrs:
                self._attrs = {}
            else:
                try:
                    self._attrs = self._read_attrs()
                except Exception as e:
                    # The object or its attribute list cannot be opened
                    # (damaged file, file gone): not cached, so a later
                    # look tries again
                    return {"<unreadable>": _error_text(e)}
        return self._attrs

    def _read_attrs(self):
        """Read every attribute, one at a time."""
        out = {}
        with h5py.File(self.filepath, "r") as hdf:
            attrs = hdf[self.h5path].attrs
            # Read one at a time so a type h5py cannot convert (e.g. an
            # HDF5 time) does not hide the rest
            for raw in attrs:
                # Read by the raw name; only show it decoded
                key = (
                    raw.decode("utf-8", "replace")
                    if isinstance(raw, bytes)
                    else raw
                )
                # Names differing only in their invalid bytes decode alike
                if key in out:
                    key = repr(raw)
                try:
                    out[key] = attrs[raw]
                except Exception as e:
                    out[key] = f"<unreadable: {_error_text(e)}>"
        return out

    @property
    def is_expanded(self):
        """
        Return whether the node expanded.

        This is a property that returns whether the node is expanded. A node
        is expanded if it has children and all of its children are expanded.

        Returns:
            bool:
                True if the children have been loaded (i.e. noded is
                expanded).
        """
        return len(self.children) > 0

    def __repr__(self):
        """
        Return a string representation of the node.

        Returns:
            str:
                A string representation of the node.
        """
        return f"Node({self.path})"

    def to_tree_text(self):
        """
        Return a string representing the node for inclusion in the tree.

        This will return a one line string with the correct indentation and
        arrow representing the node in the tree.

        Returns:
            str:
                A string representing the node for inclusion in the tree text.
        """
        # Escape control characters: a newline in a name would otherwise
        # add a tree line and shift every row below it off its node
        name = escape_controls(self.name)

        # Create the tree text
        if self.has_children:
            out = (
                f"{'    ' * self.depth}"
                f"{'▼' if self.is_expanded else '▶'} {name}"
            )
        else:
            out = f"{'    ' * self.depth}  {name}"

        return out

    def _make_child(self, group, key):
        """Return the child Node for ``key`` of the open h5py ``group``."""
        # A dangling soft link or missing external file cannot be opened;
        # show the link itself rather than aborting the expansion half way
        try:
            if _leads_to_special_file(group, key):
                raise OSError("not a regular file")
            child = group[key]
        except Exception:
            # e.g. RuntimeError: a soft link loop ("too many links"), or
            # UnicodeDecodeError: an external link to a non-UTF-8 path
            child = _link(group, key)
        try:
            return Node(key, child, self.filepath, parent=self)
        except Exception:
            # The object opened but cannot be listed (e.g. an external link
            # to a damaged file): show the link rather than hide siblings
            return Node(key, _link(group, key), self.filepath, parent=self)

    def open_node(self, limit=None, only=None):
        """Open the node of the HDF5 file.

        Args:
            limit (int, optional):
                Load at most this many children now. The keys of the rest
                are kept in ``unloaded_keys`` for ``load_remaining_children``.
            only (set, optional):
                Load just the children with these (displayed) names, e.g.
                the ones a search matched in a huge group.
        """
        if self.is_dataset:
            raise ValueError("Cannot open a dataset as a group.")

        self.unloaded_keys = []
        if self.nr_child == 0:
            return
        with h5py.File(self.filepath, "r") as hdf:
            group = hdf[self.h5path]
            try:
                keys = list(group.keys())
            except Exception as e:
                # e.g. a damaged link table (start-up reports the root's)
                raise ValueError(
                    f"cannot list the children of "
                    f"{escape_controls(self.path)}: {e}"
                ) from e
            if only is not None:
                keys = [
                    k
                    for k in keys
                    if (
                        k.decode("utf-8", "replace")
                        if isinstance(k, bytes)
                        else k
                    )
                    in only
                ]
            if limit is not None:
                keys, self.unloaded_keys = keys[:limit], keys[limit:]
            self.children.extend(self._make_child(group, key) for key in keys)

    def open_lazily(self):
        """Open the group reading only its first ``CHILD_PRELOAD`` children.

        The rest are left in ``unloaded_keys`` for a background load.
        """
        self.open_node(limit=CHILD_PRELOAD)

    def load_named_child(self, name):
        """Find a child of an open group, loading it if still deferred.

        Call before starting the background loader for this group. Only the
        requested child is removed from the pending keys; its siblings remain
        available for the usual lazy loading.
        """
        key_bytes = name.encode("utf-8", "surrogateescape")
        for child in self.children:
            path = child.h5path
            if isinstance(path, str):
                path = path.encode("utf-8")
            if path.rsplit(b"/", 1)[-1] == key_bytes:
                return child

        for index, key in enumerate(self.unloaded_keys):
            if key == name or key == key_bytes:
                with h5py.File(self.filepath, "r") as hdf:
                    child = self._make_child(hdf[self.h5path], key)
                self.children.append(child)
                self.unloaded_keys.pop(index)
                return child
        raise KeyError(name)

    def load_remaining_children(self, batch_size):
        """Build the children ``open_node(limit=...)`` left unloaded.

        Yields lists of at most ``batch_size`` new Nodes. They are *not*
        attached to this node; the caller does that (on the UI thread), so
        this generator can safely run in a worker thread.

        Args:
            batch_size (int):
                The number of children per batch.
        """
        keys, self.unloaded_keys = self.unloaded_keys, []
        with h5py.File(self.filepath, "r") as hdf:
            group = hdf[self.h5path]
            for start in range(0, len(keys), batch_size):
                yield [
                    self._make_child(group, key)
                    for key in keys[start : start + batch_size]
                ]

    def close_node(self):
        """Close the node of the HDF5 file."""
        # Close all children
        for child in self.children:
            child.close_node()
        self.children = []
        self.unloaded_keys = []
        self.generation += 1

    def _get_meta_text(self):
        """
        Return the metadata text for the node.

        Returns:
            str:
                The metadata text for the node.
        """
        text = f"{self.kind + ':':<20}{escape_controls(self.print_path)}\n"

        # For a group there isn't much to display
        if self.is_group:
            text += f"N_children:         {self.nr_child}\n"
            text += f"N_attrs:            {self.nr_attrs}\n"
            text += f"Depth:              {self.depth}\n"
        else:
            # For a dataset we can get a bunch of metadata to display
            text += f"Shape:              {self.shape}\n"
            if self.dtype.names:
                text += "Datatype:           compound\n"
                text += "Fields:\n"
                for name in self.dtype.names:
                    field = escape_controls(name) + ":"
                    text += f"  {field:<18}{self.dtype[name]}\n"
            else:
                text += f"Datatype:           {self.datatype}\n"
            if self.nbytes < 1000:
                text += f"Memory:             {self.nbytes} B\n"
            elif self.nbytes < 10**6:
                text += f"Memory:             {self.nbytes / 1000} KB\n"
            elif self.nbytes < 10**9:
                text += f"Memory:             {self.nbytes / 10**6} MB\n"
            else:
                text += f"Memory:             {self.nbytes / 10**9} GB\n"
            text += f"Compression:        {self.compression}\n"
            text += f"Compression_opts:   {self.compression_opts}\n"
            if self.is_chunked:
                text += f"Chunks:             {self.chunks}\n"
            if self.fillvalue is not None:
                text += f"Fillvalue:          {self.fillvalue}\n"
        return text

    def selected_size(self, select=None):
        """Return how many values a selection (see ``chunk_slices``) has."""
        return self.shape[0] if isinstance(select, int) else self.size

    def get_meta_text(self):
        """
        Return the text containing the metadata.

        The first time this is called the private variable will be populated.

        Returns:
            str:
                The metadata text for the node (stored in a private attribute).
        """
        # Construct the metadata text if it hasn't been done already
        if self._meta_text is None:
            self._meta_text = self._get_meta_text()
        return self._meta_text

    def _get_attr_text(self):
        """
        Return the attribute text for the node.

        Returns:
            str:
                The attribute text for the node.
        """
        text = ""
        for key, value in self.attrs.items():
            # A newline in a string would look like another attribute
            if isinstance(value, str):
                value = escape_controls(value)
            text += f"{escape_controls(key)}: {value}\n"
        return text

    def get_attr_text(self):
        """
        Return the text containing the attributes.

        The first time this is called the private variable will be populated.

        Returns:
            str:
                The attribute text for the node (stored in a private
                attribute).
        """
        # Construct the attribute text if it hasn't already been done
        if self._attr_text is None:
            text = self._get_attr_text()
            if self._attrs is None:
                # Unreadable for now: try again next time
                return text
            self._attr_text = text
        return self._attr_text

    @handle_plugins
    def get_value_text(self, start_index=None, end_index=None, index=None):
        """
        Return the value text for the node (optionally for a selection).

        If this node is a Group then an empty string is returned and showing
        the value frame won't be triggered. Note that this should be handled
        outside but is included for safety.

        When no selection is given this method will try to limit to a
        sensible output size if necessary. If the Dataset is small enough
        we can just read everything and display it. If the dataset is too
        large we will only show a truncated view (~1000 elements).

        A selection (index, or the legacy start_index/end_index range) is
        read as given, but large selections are truncated the same way so
        only ~1000 values are ever read.

        Args:
            start_index (int): Start of a range along the first axis.
            end_index (int): End of a range along the first axis.
            index (tuple): Ints/slices as returned by utils.parse_index.

        Returns:
            str:
                The value text for the node.
        """
        if start_index is not None:
            index = (slice(start_index, end_index),)
        if self.is_group:
            return ""
        else:
            with h5py.File(self.filepath, "r") as hdf:
                raw = dataset = hdf[self.h5path]

                # Read strings as text rather than bytes (b'...'). The
                # wrapper only has size, shape and ndim from h5py 3.13
                if h5py.check_string_dtype(raw.dtype):
                    dataset = raw.asstr(encoding="utf-8", errors="replace")

                # How many values roughly can we show maximally?
                max_count = 1000

                # If a selection has been given follow that
                if index is not None:
                    # Resolve each index to an in-bounds int or range so we
                    # know the selection's size before reading anything
                    index = tuple(index) + (slice(None),) * (
                        raw.ndim - len(index)
                    )
                    sel = [range(dim)[i] for dim, i in zip(raw.shape, index)]
                    lengths = [len(r) for r in sel if isinstance(r, range)]
                    selected = int(np.prod(lengths))
                    if selected > max_count:
                        takes = iter(_share_count(lengths, max_count))
                        sel = [
                            r[: next(takes)] if isinstance(r, range) else r
                            for r in sel
                        ]
                    shown = int(
                        np.prod([len(r) for r in sel if isinstance(r, range)])
                    )
                    data_subset = dataset[
                        tuple(
                            slice(r.start, r.stop, r.step)
                            if isinstance(r, range)
                            else r
                            for r in sel
                        )
                    ]
                    label = ", ".join(
                        f"{r.start}:{r.stop}"
                        + (f":{r.step}" if r.step != 1 else "")
                        if isinstance(r, range)
                        else str(r)
                        for r in sel
                    )
                    truncated = (
                        f"\n\nShowing {shown}/{raw.size} elements ([{label}])"
                    )
                    if shown < selected:
                        truncated += (
                            f", truncated from a selection of {selected}"
                        )
                    truncated += "."

                # If the dataset is small enough we can just read everything
                elif raw.size <= max_count:
                    data_subset = dataset[...]
                    truncated = ""

                else:
                    slices = tuple(
                        slice(0, take)
                        for take in _share_count(raw.shape, max_count)
                    )
                    data_subset = dataset[slices]

                    # Flag in the header we are only showing a truncated view
                    truncated = (
                        f"\n\nShowing {data_subset.size}/{raw.size} elements."
                    )

                # An empty string value would show as nothing at all
                return (str(_clip_strings(data_subset)) or "''") + truncated

    @handle_plugins
    def get_min_max(self, use_chunks=True, select=None):
        """
        Return the minimum and maximum values of the dataset.

        This will return the global minimum and maximum values of the dataset.

        If the dataset is chunked we will use them to limit the memory load
        and read in the data in manageable chunks and compute the
        minimum and maximum values on the fly.

        Args:
            use_chunks (bool):
                Read chunk by chunk when the dataset is chunked. If False the
                whole dataset is read at once.
            select (int or str):
                Only use this column of a 2D dataset (int) or this field
                of a compound dataset (str).

        Returns:
            tuple:
                The minimum and maximum values of the dataset.
        """
        if self.is_group:
            return None, None
        elif self.size == 0:
            return np.nan, np.nan
        else:
            with h5py.File(self.filepath, "r") as hdf:
                dataset = hdf[self.h5path]

                # Not chunking: read everything (``[()]`` also works for
                # scalar datasets, unlike ``[:]``)
                if not (use_chunks and self.is_chunked):
                    arr = dataset[() if select is None else (..., select)]
                    return np.nanmin(arr), np.nanmax(arr)

                # OK, we have chunks, lets use them to avoid loading too
                # much. behaviours
                # based on dimensions

                # For 1D arrays we can just loop getting the min and max.
                # Start from the first chunk rather than +/-inf so integer
                # data keeps its exact dtype
                min_val = None
                max_val = None

                # Loop over all possible chunks
                total = self.selected_size(select)
                with ProgressBar(total=total, description="Min/Max") as pb:
                    for slices in chunk_slices(
                        self.shape, self.chunks, select
                    ):
                        # Read the chunk data
                        chunk_data = dataset[slices]

                        # Get the minimum and maximum, ignoring NaNs (fmin
                        # and fmax prefer the non-NaN argument)
                        if chunk_data.size:
                            cmin = np.nanmin(chunk_data)
                            cmax = np.nanmax(chunk_data)
                            if min_val is None:
                                min_val, max_val = cmin, cmax
                            else:
                                min_val = np.fmin(min_val, cmin)
                                max_val = np.fmax(max_val, cmax)

                        pb.advance(step=chunk_data.size)

                return min_val, max_val

    @handle_plugins
    def get_summary(self, use_chunks=True, select=None):
        """
        Return summary statistics of the dataset from a single read pass.

        Counts cover every element; min, max, mean, std and the percentiles
        cover finite values only. Percentiles are exact when the data is
        read whole, otherwise they come from a uniform random sample of at
        most SUMMARY_SAMPLE_SIZE finite values (exact if no more exist).

        Args:
            use_chunks (bool):
                Read chunk by chunk when the dataset is chunked. If False the
                whole dataset is read at once.
            select (int or str):
                Only use this column of a 2D dataset (int) or this field
                of a compound dataset (str).

        Returns:
            dict:
                count, nan, +inf, -inf, zero, min, max, mean, std, p5,
                median, p95 and approximate (True if the percentiles are
                estimates).
        """
        if self.is_group:
            return None

        s = {"count": 0, "nan": 0, "+inf": 0, "-inf": 0, "zero": 0}
        s.update(min=np.nan, max=np.nan, mean=np.nan, std=np.nan)
        chunked = use_chunks and self.is_chunked and self.size > 0
        finite_count = 0
        # m2 is kept in units of scale**2 (scale: the largest magnitude
        # seen) so data near the float64 maximum does not overflow
        mean = m2 = 0.0
        scale = 0.0
        # Chunked: bottom-k sampling keeps the values with the smallest
        # random keys, a uniform sample without replacement in bounded memory.
        # Seeded so the same dataset always gives the same summary. Not
        # default_rng(0): data made with it (common in demos) would equal
        # its keys, so the sample kept would be the smallest values
        rng = np.random.Generator(np.random.Philox(0))
        keys = np.empty(0)
        sample = np.empty(0)

        def add(data):
            """Fold a block of values into the running summary statistics."""
            nonlocal finite_count, mean, m2, scale, keys, sample
            data = np.asarray(data).ravel()
            s["count"] += data.size
            s["nan"] += int(np.count_nonzero(np.isnan(data)))
            s["+inf"] += int(np.count_nonzero(np.isposinf(data)))
            s["-inf"] += int(np.count_nonzero(np.isneginf(data)))
            s["zero"] += int(np.count_nonzero(data == 0))
            finite = data[np.isfinite(data)]
            if not finite.size:
                return
            cmin, cmax = finite.min(), finite.max()
            if finite_count == 0:
                s["min"], s["max"] = cmin, cmax
            else:
                s["min"], s["max"] = min(s["min"], cmin), max(s["max"], cmax)

            # Chan et al. parallel merge of mean and variance, in float64
            values = finite.astype(np.float64)
            n = values.size
            new_scale = max(scale, float(np.abs(values).max())) or 1.0
            m2 *= (scale / new_scale) ** 2
            scale = new_scale
            with np.errstate(over="ignore"):
                chunk_mean = values.mean()
            if not np.isfinite(chunk_mean):
                # The sum overflowed (values near the float64 maximum)
                chunk_mean = (values / n).sum()
            delta = chunk_mean / scale - mean / scale
            total = finite_count + n
            if finite_count == 0:
                mean = chunk_mean
            else:
                # Moved towards the chunk's mean, in scaled units so it
                # cannot overflow near the float maximum
                mean = scale * (mean / scale + delta * (n / total))
            m2 += ((values / scale - chunk_mean / scale) ** 2).sum()
            m2 += delta**2 * finite_count * n / total
            finite_count = total

            if not chunked:
                sample = values
                return
            keys = np.concatenate([keys, rng.random(n)])
            sample = np.concatenate([sample, values])
            if keys.size > SUMMARY_SAMPLE_SIZE:
                keep = np.argpartition(keys, SUMMARY_SAMPLE_SIZE)
                keep = keep[:SUMMARY_SAMPLE_SIZE]
                keys, sample = keys[keep], sample[keep]

        with h5py.File(self.filepath, "r") as hdf:
            dataset = hdf[self.h5path]
            if not chunked:
                # ``[()]`` also works for scalar datasets, unlike ``[:]``
                add(dataset[() if select is None else (..., select)])
            else:
                total = self.selected_size(select)
                with ProgressBar(total=total, description="Summary") as pb:
                    for slices in chunk_slices(
                        self.shape, self.chunks, select
                    ):
                        chunk_data = dataset[slices]
                        add(chunk_data)
                        pb.advance(step=chunk_data.size)

        if finite_count:
            s["mean"] = mean
            s["std"] = scale * np.sqrt(m2 / finite_count)
            with np.errstate(over="ignore", invalid="ignore"):
                percentiles = np.percentile(sample, [5, 50, 95])
            if not np.isfinite(percentiles).all():
                # Interpolating between huge values overflowed
                percentiles = np.percentile(sample / scale, [5, 50, 95])
                percentiles *= scale
            s["p5"], s["median"], s["p95"] = percentiles
        else:
            s["p5"] = s["median"] = s["p95"] = np.nan
        s["approximate"] = finite_count > sample.size
        return s
