# Basic Usage

This page covers the fundamental concepts and usage patterns of `h5forest`.

## Interface Overview

h5forest's interface consists of several key panels:

```
┌─────────────────┬─────────────────┐
│                 │                 │
│   Tree Panel    │  Values/Plot    │
│                 │   (optional)    │
│                 │                 │
├─────────────────┼─────────────────┤
│  Metadata       │   Attributes    │
├─────────────────┴─────────────────┤
│          Hotkeys Display          │
├───────────────────────────────────┤
│         Mini Buffer               │
└───────────────────────────────────┘
```

### Panel Descriptions

**Tree Panel**: Shows the hierarchical structure of your HDF5 file. Groups are shown with triangular arrows (▶/▼) based on whether they are open or closed, and datasets are shown without arrows.

**Metadata Panel**: Displays information about the currently selected item (group or dataset).

**Attributes Panel**: Shows HDF5 attributes associated with the selected item. Can be expanded with **`A`** to show larger lists of attributes in a broader view.

**Values/Plot Panel**: Conditionally appear when viewing dataset values or creating plots in the Dataset or Plotting modes.

**Hotkeys Display**: Shows available keyboard shortcuts for the current mode.

**Mini Buffer**: Used for messages, prompts, and user input.

### Terminal Size

The layout follows your terminal as it is resized. The metadata/attributes
row takes a quarter of the terminal height (4 to 10 lines) so small terminals
keep room for the tree. When the terminal is taller than it is wide (for
example a vertical tmux split), the panes stack: the tree sits above the
values/plot panel and the metadata above the attributes, all at full width.
Window mode's resize keys still apply; stacked, `>`/`<` change the right-hand
panel's share of the height. On short terminals the hotkeys panel shows
at most an eighth of the terminal height in rows, replacing the rest with
a count (help and quit stay visible; press `?` for every key). Font size is
set by your terminal, not h5forest.

## File Structure Navigation

### Understanding HDF5 Structure

HDF5 files are organized hierarchically:

- **Groups**: Like folders, can contain other groups or datasets
- **Datasets**: Actual data arrays with associated metadata
- **Attributes**: Key-value metadata attached to groups or datasets

### Tree Navigation

**Basic Movement**:

```
↑/k    Move up one line
↓/j    Move down one line
←/h    Close an open group, otherwise go to the parent
→/l    Open a closed group, or step into an open one
```

**Fast Movement**:

```
PgUp   Page up
PgDn   Page down
```

**Expansion**:

```
Enter  Expand/collapse the selected group
```

## Working with Different Data Types

### Groups

When you select a group, you'll see a variety of metadata telling you about its contents:

```
Group:              /snapshot/simulation/particles
N_children:         5
N_attrs:            2
Depth:              2
```

Groups primarily serve as organizational containers.

### Datasets

Dataset metadata includes comprehensive information about the data stored at that location:

```
Dataset:            /snapshot/simulation/particles/positions
Shape:              (1000000, 3)
Datatype:           float64
Memory:             24.0 MB
Compression:        gzip
Compression_opts:   9
Chunks:             (32768, 3)
```

Key information:

- **Shape**: Dimensions of the array
- **Datatype**: Data type (float64, int32, etc.)
- **Memory**: The uncompressed in-memory size of the data (h5py's `nbytes`), not the size on disk
- **Compression**: Compression algorithm used
- **Chunks**: How data is stored internally

## Attributes Inspection

HDF5 attributes are metadata key-value pairs. They appear in the attributes panel:

```
units: kpc
description: Particle positions in comoving coordinates
created_by: simulation_code_v2.1
```

### Expanding Attributes

Press **`A`** to toggle between normal and expanded attribute view:

- **Normal**: Attributes panel shares space with metadata
- **Expanded**: Attributes panel takes half the screen width

## Data Value Inspection

### Viewing Dataset Values

In Dataset Mode (**`d`**):

- **`v`**: View truncated dataset values
- **`V`**: View a selection (prompts for a numpy-style index)

For small datasets, all values are shown. For large datasets, h5forest shows a sensible subset:

```
[[1.234 5.678 9.012]
 [2.345 6.789 0.123]
 [3.456 7.890 1.234]
 ...

Showing 1000/3000000 elements.
```

### Range Viewing

Use **`V`** to view specific slices. You'll be prompted:

```
Enter an index, e.g. [100:200, 0] or [::10]: [100:200]
```

This shows elements 100 through 199. Any numpy-style index works (brackets
optional), such as `[100:200, 0]`, `[::1000]` or `[-10:]`; see
[Dataset Mode](modes/dataset.md#selecting-values) for the full syntax.

## Statistical Analysis

h5forest can compute statistics efficiently even for very large datasets:

### Available Statistics

- **`S`**: Summary: value, NaN, +/-inf and zero counts, min/max, mean,
  standard deviation and the 5%, median and 95% percentiles

### Chunked Processing

For large datasets, statistics can be computed in chunks with a progress bar:

```
████████████████████████████████ | 100.00% (40/40) [Summary]
```

For a chunked dataset of at least `configuration.large_dataset_gb` (1 GB by default), `h5forest` asks whether to process it chunk by chunk or load it all at once. An unchunked dataset that large can only be read whole, so `h5forest` asks before loading it ("Proceed with load?"). Smaller datasets fit comfortably in memory, so they are loaded in one go without asking. Set `large_dataset_gb` to change the threshold, or `configuration.always_chunk: true` to always process chunked data chunk by chunk without asking.

This approach:

- Prevents memory overflow
- Provides progress feedback
- Maintains accuracy

## Performance Considerations

### Lazy Loading

h5forest only loads data when needed:

- File structure loads immediately
- Dataset values load on request
- Statistics compute on demand

### Memory Management

- Tree structure uses minimal memory
- Dataset values are not cached
- Statistics use chunk-based algorithms where possible

### Responsive Interface

- All heavy operations run in background threads
- Interface remains responsive during calculations
- Progress bars show operation status
