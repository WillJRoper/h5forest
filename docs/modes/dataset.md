# Dataset Mode

Dataset Mode provides tools for examining and analyzing HDF5 dataset contents. Use this mode to inspect actual data values, compute statistics, and validate data quality.

## Purpose

Dataset Mode is designed for:

- Viewing actual dataset values and content
- Summarising the values (counts, min/max, mean, standard deviation, percentiles)
- Understanding data distributions and ranges

## Entering Dataset Mode

From Normal Mode, navigate to any dataset and press **`d`** to enter Dataset Mode.

## Keyboard Reference

### Value Inspection

| Key     | Action       | Description                                             |
| ------- | ------------ | ------------------------------------------------------- |
| **`v`** | View Values  | Show dataset values (truncated for large arrays)        |
| **`V`** | View Range   | Show values for an index expression (prompts for input) |
| **`c`** | Close Values | Hide the values panel                                   |

### Selecting Values

**`V`** prompts for a numpy-style index expression (brackets optional):

| Input          | Selects                                    |
| -------------- | ------------------------------------------ |
| `[100:200]`    | Elements 100 to 199                        |
| `[100:200, 0]` | Rows 100 to 199 of column 0                |
| `[::1000]`     | Every 1000th element                       |
| `[5]`          | Element (or row) 5                         |
| `[:, 2]`       | Column 2                                   |
| `[-10:]`       | The last 10 elements                       |
| `100-200`      | The original range form, same as `100:200` |

Omitted trailing axes are taken whole, as in numpy. Steps must be
positive. Large selections are truncated to roughly 1000 values; the
footer shows how many elements are displayed and which part was read.

String datasets (fixed or variable length) are shown as decoded text.

### Preview a heatmap

Select a numeric dataset and press **`d`** then **`m`** for a linear
colour scale or **`d`** then **`M`** for a logarithmic scale.
Two-dimensional datasets open directly. For a cube, enter a slice such as
`[:, :, 10]` to see layer 10. Leave exactly two axes as slices.

The terminal uses character shading. Matplotlib and kitty display an image
with a colour bar. Close the terminal view with **`q`** or **`Esc`**.

Large selections are sampled at regular intervals to fit the preview.
The displayed range describes sampled values, not the entire dataset:
small features and extrema can fall between samples. Samples are displayed
as floating point, so very large adjacent integers may look identical.
Non-finite values are
masked, as are non-positive values on a log scale. HDF5 may still decompress
whole chunks containing the sampled cells.

### Statistical Analysis

| Key     | Action             | Description                          |
| ------- | ------------------ | ------------------------------------ |
| **`S`** | Summary            | Counts, range, moments, percentiles  |

The summary reads the data once and reports the element count, NaN,
+/-inf and zero counts, then the min, max, mean, standard deviation,
median and 5th/95th percentiles of the finite values. Percentiles are
exact when the dataset is read whole; when read chunk by chunk they are
estimated from a random sample of 100,000 values and marked with `~`.

For a 2D dataset the summary first prompts for a column (e.g. `1`) and
covers that column only; the result is labelled with it, e.g.
`/path/to/dataset[:, 1]: 1000 values` followed by the statistics lines.
Other dimensionalities use every value.

For a compound (table) dataset it prompts for a field name instead (the
metadata panel lists the fields and their types) and only that field is
read, e.g. `/path/to/table["mass"]: 1000 values`. Unknown or non-numeric
fields are refused, as are string datasets.

### Exporting and Reusing Data

| Key     | Action       | Description                                          |
| ------- | ------------ | ---------------------------------------------------- |
| **`E`** | Export       | Write a selection to a `.npy`, `.csv` or `.txt` file |
| **`C`** | Copy Snippet | Copy an h5py snippet that reads this dataset         |

**`E`** first asks for an index (same syntax as **`V`**, leave it empty
for the whole dataset), then for the output path, which defaults to
`<current directory>/<dataset name>.npy` (`~` is expanded). The extension
picks the format:

- `.npy` writes the selection with `numpy.save`. Compound (table)
  datasets are written as structured arrays.
- `.csv` (comma separated) and `.txt` (space separated) use
  `numpy.savetxt` and only accept 1D or 2D numeric selections.

The selection is held in memory to be written, so selections over 1 GB
are refused; export a slice instead. On success the message reads
`Exported N values to <path>`.

**`C`** copies a ready-to-paste snippet to the clipboard, e.g.

```python
import h5py

with h5py.File("/abs/path/file.h5", "r") as f:
    data = f["/group/dataset"][...]
```

### Mode Control

| Key     | Action            | Description           |
| ------- | ----------------- | --------------------- |
| **`q`**/**`Esc`** | Exit Dataset Mode | Return to Normal Mode |

## Notes

- Each action returns you to Normal Mode once it is done; press **`d`** again for another
- Only available when a dataset is selected (not a group)
- Large datasets display progress bars during computations
- Statistical operations require numeric data (or a numeric field)
- Values panel appears on the right side of the screen
