# Plotting Mode

Plotting Mode enables creation of scatter plots and density maps to visualize relationships between datasets. This mode provides tools for selecting data sources, configuring plot parameters, and drawing plots in the terminal or with `matplotlib`.

## Purpose

Plotting Mode is designed for:

- Creating scatter plots from numeric datasets
- Drawing 2D density maps (**`D`**, see [Density Maps](#density-maps)) when
  there are too many points to scatter
- Exploring relationships between different variables

## Entering Plotting Mode

From Normal Mode, press **`p`** to enter Plotting Mode.

## Keyboard Reference

### Axis Selection

| Key     | Action        | Description                             |
| ------- | ------------- | --------------------------------------- |
| **`x`** | Select X-axis | Use dataset under cursor as x-axis data |
| **`y`** | Select Y-axis | Use dataset under cursor as y-axis data |

A 1D dataset is used whole. For a 2D dataset you are asked for a column
(labelled `/path[:, 0]`) and for a 1D compound (table) dataset for a field
name (labelled `/path["mass"]`). Non-numeric data is refused.

### Plot Configuration

| Key         | Action              | Description                                                |
| ----------- | ------------------- | ---------------------------------------------------------- |
| **`e`**     | Edit Configuration  | Move focus to the plot configuration (press again to return) |
| **`Enter`** | Edit Parameter      | Edit the parameter under cursor (when in config mode)      |
| **`r`**     | Reset Configuration | Reset plot configuration to defaults                       |

### Plot Generation

| Key     | Action        | Description                                                  |
| ------- | ------------- | ------------------------------------------------------------ |
| **`p`** | Plot          | Generate and display the scatter plot                        |
| **`P`** | Plot and Save | Save the scatter plot (or density map after **`D`**) to file |
| **`D`** | Show Density  | Generate and display a 2D density map of x, y                |

### Mode Control

| Key     | Action             | Description                                 |
| ------- | ------------------ | ------------------------------------------- |
| **`q`**/**`Esc`** | Exit Plotting Mode | Return to Normal Mode (from the tree or the configuration) |

## Basic Workflow

1. Navigate to first dataset in Normal Mode
2. Press `p` to enter Plotting Mode
3. Press `x` to select x-axis dataset
4. Navigate to second dataset
5. Press `y` to select y-axis dataset
6. Press `p` to generate scatter plot

## Terminal Plots

By default (`plotting.backend: terminal`, see the
[configuration](../configuration.md#2-plotting)) **`p`** draws the scatter
plot inside h5forest, filling the screen. Points are drawn with braille
characters in your terminal's own colours, using the axis labels and scales
from the plot configuration, with the dataset paths as the title. The plot is
redrawn to fit whenever the terminal is resized.

While the plot is open other keys are ignored; press **`q`** or **`Esc`** to
close it and return to where you were. Set `plotting.backend: matplotlib` to
open a `matplotlib` window instead, or `plotting.backend: kitty` to show the
`matplotlib` figure as an image in the same view (in terminals that support
it, see [Image plots](../configuration.md#image-plots-kitty)). Saving (**`P`**) always draws the plot
with `matplotlib`, straight to the file without opening a window.

### Example

The stellar mass against halo mass of galaxies from a [FLARES](https://flaresimulations.github.io) catalogue at redshift 5 (`00/010_z005p000/Galaxy`, masses in units of 10<sup>10</sup> M<sub>☉</sub>): `M200` selected
with **`x`**, `Mstar` with **`y`**, then both scales set to `log` and the
labels edited in the plot pane (**`e`**, then **`Enter`** on each row)
before pressing **`p`**:

```text
        /00/010_z005p000/Galaxy/Mstar vs /00/010_z005p000/Galaxy/M200
      ┌────────────────────────────────────────────────────────────────────┐
19.204┤                                                               ⢀   ⠄│
      │                                                                    │
      │                                                   ⠠⢀⢀  ⢀ ⠄⠃   ⠨    │
      │                                            ⠠⢀ ⢀  ⢠⢲⠔ ⠌⠂  ⠄⠂   ⢰    │
 1.631┤                                          ⡠ ⠊⡂⡠⣂⠂⢑⣑ ⠠⠂⡂    ⠄       ⡂│
      │                                      ⢀⢀⢠⢀⢀⠦⢥⡕⡟⠦⢥⠄⠑⠂⠁ ⡕ ⢐  ⡇   ⠐   ⠃│
      │                                      ⠐⢶⢉⣘⣧⡎⢐⡁⣈⢠ ⠁  ⢈      ⡀   ⠰   ⡀│
 0.139┤                                   ⡦⣰⣤⡘⣺⠗⣹⣏⡊⣰⠱⢡⠂⡕⣀ ⢈⠁ ⠂    ⡇   ⢰   ⠂│
      │                               ⠠⣄⣤⣾⣞⣿⡿⣿⡿⢿⢢⡕⠃⠩⡃⠔⠕⠄⠠⣊⢨⠸⡀⠄⠅   ⠁   ⢀    │
      │                           ⠄⣔⣾⣯⣿⣿⣿⣿⣿⣿⣽⣾⢋⢎⠹⣅⣆⢘⠧⠠⠐⠙⡶⠩⣥⢼⡢⡐⡀⠠  ⠂   ⢀   ⡆│
 0.012┤                     ⠠ ⣀⣤⣾⣶⣿⣿⣿⣿⣿⣿⣿⣻⣹⣿⣻⢶⡾⡼⣸⣯⣰⣱⣇⣽⣾⣶⠰⡴⡶⡪⡚⡓⠇⠰ ⡄⠇   ⢘   ⠁│
      │                  ⣴⣤⣴⣶⣿⣿⣿⣿⣿⣿⣿⣿⡿⣿⢿⡿⣾⣫⣿⣽⣟⣾⣺⣩⢶⡷⢵⣧⠼⢖⡧⡒⣧⢿⣠⠨⣰⠄  ⠆⡇   ⢸   ⠂│
      │       ⡀⢀ ⢄⣀⣢⣔⣵⣷⣾⣾⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣯⣿⣿⣿⣷⢿⣷⢼⣿⡟⣛⢧⢿⣾⣝⣆⢻⣯⣺⢷⣫⡆  ⠂⡇   ⢸   ⡁│
      │    ⢀⢤⣴⣶⣶⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⡿⣿⣿⣯⣽⣝⡛⣃⣧⣹⡟⣵⣢⠫⣤⢥⠕⡊⡁  ⠃⡇   ⠘   ⡁│
 0.001┤⠐ ⠒⠓⠚⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠛⠚⠛⠓⠉⠊⠚⠒ ⠑⠋⠘⠙  ⠁  ⠂⠂       ⠁│
      └┬──────────┬──────────┬───────────┬──────────┬──────────┬──────────┬┘
       0.11      0.49       2.14        9.37      41.06      179.99  788.90
Mstar / 1e10 Msun              M200 / 1e10 Msun
```

## Configuration

**Plot Configuration:**

- `e` - Edit plot configuration (press `e` again to return to the tree)
- `r` - Reset configuration to defaults
- `Enter` - Edit selected parameter (when in config mode)
- `P` - Generate the plot (or density map after `D`) and save to file

**Available Parameters:**

- X/Y axis labels
- X/Y axis scaling (linear or logarithmic)
- Marker style
- Density bins (bins per axis of the density map, default
  `plotting.density.bins`)

Persistent defaults for colors, marker size, transparency, marker edges,
optional connecting lines, figure dimensions, grids, and saved image DPI can
be set in the [`plotting` configuration section](../configuration.md#2-plotting).

## Density Maps

**Show Density** (**`D`**)

- With x and y selected, bins the points into a 2D histogram and shows it
  instead of a scatter plot. This stays readable (and fast to draw) for any
  number of points
- In the terminal (the default) each character is shaded by the count of
  the bin under it, from `.` (fewest) to `@` (most); press **`q`** or
  **`Esc`** to close it. With `plotting.backend: matplotlib` or `kitty` it
  is a colour map with a "Count" colourbar
- The bins span the x and y data ranges, `density bins:` per axis, and are
  log-spaced on a log-scaled axis
- Shading is on a log scale by default (empty bins are left blank); set
  `plotting.density.log_color: false` for a linear scale and
  `plotting.density.colormap` to change the colormap (see
  [Configuration](../configuration.md#2-plotting))
- Chunked datasets can be read chunk by chunk, adding up each chunk's counts,
  so memory use stays bounded
- Data with no finite range (e.g. empty datasets) cannot be binned and is
  refused with a message
- **`P`** saves whichever you drew last: the density map after **`D`**, the
  scatter plot after **`p`** (and after a reset)

The same data as a density map (**`D`**), where the dense band of low-mass
galaxies stands out:

```text
   /00/010_z005p000/Galaxy/Mstar vs /00/010_z005p000/Galaxy/M200 (density)
      ┌────────────────────────────────────────────────────────────────────┐
19.204┤                                                                    │
      │                                                                    │
      │                                                   .      .         │
      │                                                                    │
 1.631┤                                              ..                    │
      │                                             ..                     │
      │                                       . :                          │
 0.139┤                                   .. . ..  .         .        .    │
      │                                  ...-= ..    .   ..                │
      │                              :=+=+.-::           .:.               │
 0.012┤                        . -=-==++:. =-::::  . .::...   .  .         │
      │                  .: :=*++***+==:-. -::==.. . : .  ..     .    :    │
      │             . ==++**#*****+++=:==-: ::::-:  :=.  . :..   :    .    │
      │       --:+++##%#%%##*+++=:. -+:...- -.- .. . : -   ..    .    :    │
 0.001┤.  =:+=*#%%@@@@%%#*++==-==-:::-==..::-:...:.  ..  ...     .         │
      └┬──────────┬──────────┬───────────┬──────────┬──────────┬──────────┬┘
       0.11      0.49       2.14        9.37      41.06      179.99  788.90
Mstar / 1e10 Msun              M200 / 1e10 Msun
```

## Axis Scales

The x and y scales are rows in the plot pane: press **`e`** to move into the
pane and **`Enter`** on a scale row to switch it between `linear` and `log`.
Log scales need strictly positive data; this is checked when the plot is
drawn, with an error giving the offending minimum value.

## Error Handling

**Data Range Validation**

- Drawing the plot needs the data ranges, which are worked out in the background once you select datasets with **`x`** and **`y`**; plotting waits for them to finish
- Density maps need finite data, and `density bins` must be a whole number from 1 to 2,000

**Logarithmic Scale Errors**

- **Negative values with log scale**: Error message indicates data contains negative values incompatible with logarithmic scale, showing exact minimum value
- **Zero values with log scale**: Error message indicates data contains zero values incompatible with logarithmic scale, showing exact minimum value
- **Checked when drawing**: Scale compatibility is checked when the plot is shown or saved

## Tips

!!! tip "Weighted Histograms"
    To histogram one dataset weighted by another, use **`w`** in
    [Histogram Mode](histogram.md#weighted-histograms).

!!! tip "Start Simple"
    Begin with basic scatter plots using default settings. Adjust configurations as needed for better visualization.

!!! warning "Log Scale Constraints"
    Logarithmic scales require strictly positive values. The system will prevent you from using log scales with negative or zero data and display a clear error message.
