# Histogram Mode

Histogram Mode provides tools for generating histograms and analyzing data distributions.

## Purpose

Histogram Mode is designed for:

- Creating histograms to understand data distributions, optionally weighted
  by another dataset (**`w`**, see [Weighted Histograms](#weighted-histograms))
- Comparing the distributions of several datasets in one plot (**`a`**, see
  [Overlaying Histograms](#overlaying-histograms))
- Quality assessment and outlier detection

## Keyboard Reference

### Data Selection and Histogram Generation

| Key         | Action         | Description                                                       |
| ----------- | -------------- | ----------------------------------------------------------------- |
| **`Enter`** | Select Dataset | Select the dataset under cursor for histogram (on a group it opens/closes the group) |
| **`w`**     | Select Weights | Weight each value by the dataset under cursor, or stop if it already is the weights (when in tree view) |
| **`h`**     | Show Histogram | Compute and display histogram of selected dataset                 |
| **`H`**     | Save Histogram | Compute histogram and save to file                                |
| **`a`**     | Add to Overlay | Draw the selected data together with whatever is selected next    |
| **`c`**     | Clear Overlay  | Go back to drawing only the selected data                         |

### Direct Configuration

| Key     | Action              | Description                                        |
| ------- | ------------------- | -------------------------------------------------- |
| **`e`** | Edit Config         | Jump to configuration window for advanced editing  |
| **`r`** | Reset Configuration | Reset histogram configuration to defaults          |

### Direct Configuration Editing (When in Config Window)

| Key         | Action         | Description                     |
| ----------- | -------------- | ------------------------------- |
| **`Enter`** | Edit Parameter | Edit the parameter under cursor |
| **`e`**     | Back to Tree   | Return focus to the tree        |

### Mode Control

| Key     | Action              | Description                               |
| ------- | ------------------- | ----------------------------------------- |
| **`q`**/**`Esc`** | Exit Histogram Mode | Return to Normal Mode |

## Entering Histogram Mode

From Normal Mode, press **`H`** to enter Histogram Mode.

## Creating Histograms

### Basic Histogram Workflow

1. **Navigate to dataset** of interest
2. **Enter Histogram Mode** (**`H`**)
3. **Select dataset** (**`Enter`**) - selects the data under cursor for histogram
4. **Generate histogram** (**`h`**) - computes and "shows" the histogram
5. **Save histogram** (**`H`**, optional) - computes and saves the histogram to file
6. **Examine distribution** in histogram panel

### Dataset Selection

**Select Dataset** (**`Enter`**)

- When focused on a dataset in the tree view, press **`Enter`** to select it
- A 2D dataset asks for a column and a 1D compound (table) dataset for a
  field name; non-numeric data is refused
- Sets the data and x-label rows to the selected key (the bin count and scales keep their current values)
- Displays configuration in the histogram panel

### Weighted Histograms

**Select Weights** (**`w`**)

- After selecting the data, move to another dataset and press **`w`** to
  weight each data value by the matching value of that dataset
- As with the data, a 2D dataset asks which column to use and a compound
  dataset which field
- The weights must be numeric and have as many values as the data,
  otherwise they are refused with a message saying why
- The `weights:` row of the configuration panel shows the selection
  (`<none>` when unweighted), and the y-axis is labelled "Weighted count"
- NaN weights count as zero, so those values add nothing to their bin
- Press **`w`** on the selected weights again to go back to plain counts.
  Selecting other data keeps the weights, as long as they still fit
- Reset (**`r`**) clears the weights along with everything else

### Overlaying Histograms

**Add to Overlay** (**`a`**) and **Clear Overlay** (**`c`**)

To compare distributions, e.g. the same quantity in two snapshot groups:

1. Select the first dataset (**`Enter`**) and press **`a`** to add it to the
   overlay
2. Select the next dataset (**`Enter`**), pressing **`a`** again for each
   one you want to keep before moving on
3. Show (**`h`**) or save (**`H`**) the histogram: everything in the overlay
   is drawn together with the current selection

- All of the histograms share one set of bins, spanning the combined range
  of the data and following `nbins` and `x-scale`, so every dataset is read
  each time the histogram is shown
- Weights are kept with the data they were selected for, so the same dataset
  can be compared with and without weights. They also stay selected when
  you select other data: press **`w`** on them again to take them off
- Each histogram is drawn as an outline. With `matplotlib` they take
  successive colours, and `plotting.histogram.type`, `color` and
  `edge_color` are not used; in the terminal each has its own marker
- The legend labels each dataset by the part of its path the others don't
  share (`snap_000` and `snap_001` for `/snap_000/gas/Temperature` and
  `/snap_001/gas/Temperature`), and says what weights it. In the terminal
  it sits under the plot
- Data selected while there is an overlay gets the end of the paths they all
  share as its `x-label` (`gas/Temperature` above)
- With counts, the y-axis is labelled "Weighted count" when every histogram
  is weighted and "Count" when only some are
- The overlay cannot be changed while a histogram is being generated
- Set the `y-values` row to `density` to compare datasets of different
  sizes: each histogram is then normalised to integrate to one
- **`c`** empties the overlay but keeps the current selection, and reset
  (**`r`**) clears it along with everything else

```text
      ┌──────────────────────────────────────────────────────────────────────┐
9.9e-5┤                ▗▄▄                                                   │
      │                ▐ ▝▀▀▌                                                │
      │                ▐    ▙▄▄                                              │
      │              ▄▄▟      ▐                                              │
7.4e-5┤              ▌        ▐                                              │
      │              ▌        ▐▄▄                                            │
      │              ▌          ▐                                            │
      │            ▛▀▘          ▐                                            │
5.0e-5┤            ▌            ▐                                            │
      │            ▌            ▝▀▀▌                                         │
      │         ▗▄▄▌               ▌                                         │
      │         ▐           ••• ••••••                                       │
2.5e-5┤         ▐        •••• •••  ▀▀•••                                     │
      │       ▛▀▀    •••••           ▌ ••••                                  │
      │       ▌    •••               ▀▀▜  •••••                              │
      │  ▗▄▄••••••••                   ▐▄▄▖   ••••••                         │
 0.0e0┤••••••                             ▀▀▀▀▀▀▀▀▀••••••••••••••••••••••••••│
      └──┬──────────────────────┬──────────────────────┬─────────────────────┘
       1e+03                  1e+04                  1e+05
Density                         gas/Temperature
▚ snap_000   • snap_001
```

### Histogram Generation

**Show Histogram** (**`h`**)

- Computes histogram using current configuration
- Draws the histogram inside h5forest, filling the screen, in your
  terminal's own colours, with each bar drawn as an outline (set
  `plotting.histogram.terminal_outline: false` for solid bars). Log scales
  are labelled in the data's own units.
  Press **`q`** or **`Esc`** to close it (other keys are ignored meanwhile)
- With `plotting.backend: matplotlib` it opens a `matplotlib` window instead,
  and with `plotting.backend: kitty` the `matplotlib` figure is shown as an
  image in the same view (see the
  [configuration](../configuration.md#2-plotting))

For example, the stellar mass function of galaxies from a [FLARES](https://flaresimulations.github.io) catalogue at redshift 5 (`00/010_z005p000/Galaxy`, masses in units of 10<sup>10</sup> M<sub>☉</sub>): `Mstar` selected with
**`Enter`**, then `nbins` set to 20 and both scales to `log` in the histogram
pane before pressing **`h`**:

```text
                        /00/010_z005p000/Galaxy/Mstar
     ┌─────────────────────────────────────────────────────────────────────┐
1e+03┤█                                                                    │
     │██████████                                                           │
     │█    █   ██████                                                      │
     │█    █   █    ██████                                                 │
     │█    █   █    █    █████                                             │
  100┤█    █   █    █    █   ██████                                        │
     │█    █   █    █    █   █    █████    ██████                          │
     │█    █   █    █    █   █    █   ██████    █████                      │
     │█    █   █    █    █   █    █   █    █    █   ███████████            │
   10┤█    █   █    █    █   █    █   █    █    █   █    █    █            │
     │█    █   █    █    █   █    █   █    █    █   █    █    █████        │
     │█    █   █    █    █   █    █   █    █    █   █    █    █   ██████   │
     │█    █   █    █    █   █    █   █    █    █   █    █    █   █    █   │
     │█    █   █    █    █   █    █   █    █    █   █    █    █   █    █   │
     │██████████████████████████████████████████████████████████████████   │
     └───┬─────────────────────┬────────────────────┬─────────────────────┬┘
        0.01                  0.1                   1                    10
N                             Mstar / 1e10 Msun
```

**Save Histogram** (**`H`**)

- Computes histogram as above
- Prompts for a file path, starting from the current directory; if no file name is given it asks again
- A name with no extension is saved as PNG (`.png` is added)
- Saves histogram to file (using whatever format specified by filename extension, e.g., PNG, PDF)
- Drawn with `matplotlib` straight to the file, without opening a window

## Histogram Configuration

The initial bin count and persistent rendering style can be set in the
[`plotting` configuration section](../configuration.md#2-plotting). Histogram
rendering supports `bar`, `step`, and `stepfilled` types, with configurable
colors, edges, line width, and transparency.

### Editing the Configuration

Bins and both axis scales are rows in the histogram pane. Press **`e`** to
move into the pane and **`Enter`** on a row to edit it: scale rows switch
between `linear` and `log` in place and `y-values` between `counts` and
`density` (each histogram normalised to integrate to one), other rows prompt
for a new value.

### Advanced Configuration Window

**Edit Config** (**`e`**)

- Moves focus into the histogram pane
- Rows: `data`, `nbins`, `x-label`, `x-scale`, `y-scale`, `weights` and
  `y-values`
- Navigate rows with arrow keys or Vim motion keys
- Press **`Enter`** to edit the row under the cursor
- Press **`e`** again to return to the tree (**`q`** or **`Esc`** leaves
  Histogram Mode altogether)

### Configuration Reset

**Reset Configuration** (**`r`**)

- Restores all parameters to defaults
- Clears dataset selection
- Closes any open histogram (in the terminal or a `matplotlib` window)
- Returns to clean state for new analysis
- Leaves Histogram Mode and returns to Normal Mode

## Error Handling

### Common Issues

**Non-Numeric Data**

- Clear error messages for string or compound datasets
- Suggestions for appropriate data types
- Guidance on data selection

**Empty Datasets**

- Graceful handling of zero-length arrays
- Appropriate error messages
- Suggestions for data validation

**Data Range Validation**

- **Data range not finite**: Data containing infinities cannot be binned. An empty or all-NaN dataset has no range either.
- **Invalid nbins**: `nbins` must be a whole number from 1 to 10,000.

**Logarithmic Scale Errors**

- **Negative values with log x-scale**: Error message indicates data contains negative values incompatible with logarithmic x-axis. Shows exact minimum value for diagnosis.
- **Zero values with log x-scale**: Error message indicates data contains zero values incompatible with logarithmic x-axis. Shows exact minimum value for diagnosis.
- **Empty bins with log y-scale**: Empty bins are simply left out of a logarithmic y-axis. Only a histogram with no positive counts at all is refused, with the message "Cannot use log scale on y-axis: histogram contains no positive counts".
- **Checked when drawing**: Scale compatibility is checked when the histogram is shown or saved.

## Tips

!!! tip "Two Variables"
    To see how two datasets are distributed against each other, draw a 2D
    density map with **`D`** in [Plotting Mode](plotting.md#density-maps).

!!! tip "Start Simple"
    Begin with default histogram settings, then refine the configuration in the histogram pane (**`e`**, then **`Enter`** on a row).

!!! tip "Bin Count Guidelines"
    For most datasets, the default of 50 bins works well. Edit the `nbins` row to adjust:
    increase bins for more detail or decrease them for smoother curves. The
    persistent default can be changed with `plotting.histogram.bins`.

!!! warning "Log Scale Constraints"
    Logarithmic scales require strictly positive values. The system will prevent you from using log scales with negative or zero data and display a clear error message.
