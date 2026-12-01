# Plotting Mode

Plotting Mode enables creation of scatter plots to visualize relationships between datasets. This mode provides tools for selecting data sources, configuring plot parameters, and drawing plots in the terminal or with `matplotlib`.

## Purpose

Plotting Mode is designed for:

- Creating scatter plots from numeric datasets
- Exploring relationships between different variables

## Entering Plotting Mode

From Normal Mode, press **`p`** to enter Plotting Mode.

## Keyboard Reference

### Axis Selection

| Key     | Action        | Description                             |
| ------- | ------------- | --------------------------------------- |
| **`x`** | Select X-axis | Use dataset under cursor as x-axis data |
| **`y`** | Select Y-axis | Use dataset under cursor as y-axis data |

### Plot Configuration

| Key         | Action              | Description                                                |
| ----------- | ------------------- | ---------------------------------------------------------- |
| **`e`**     | Edit Configuration  | Edit plot configuration editor (when parameters available) |
| **`Enter`** | Edit Parameter      | Edit the parameter under cursor (when in config mode)      |
| **`r`**     | Reset Configuration | Reset plot configuration to defaults                       |

### Plot Generation

| Key     | Action        | Description                           |
| ------- | ------------- | ------------------------------------- |
| **`p`** | Plot          | Generate and display the scatter plot |
| **`P`** | Plot and Save | Generate plot and save to file        |

### Mode Control

| Key     | Action             | Description                                 |
| ------- | ------------------ | ------------------------------------------- |
| **`q`** | Exit Plotting Mode | Return to Normal Mode or exit configuration |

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
open a `matplotlib` window instead. Saving (**`P`**) always uses `matplotlib`.

## Configuration

**Plot Configuration:**

- `e` - Edit plot configuration (when both axes selected)
- `r` - Reset configuration to defaults
- `Enter` - Edit selected parameter (when in config mode)
- `P` - Generate plot and save to file

**Available Parameters:**

- X/Y axis labels
- X/Y axis scaling (linear or logarithmic)
- Marker style

Persistent defaults for colors, marker size, transparency, marker edges,
optional connecting lines, figure dimensions, grids, and saved image DPI can
be set in the [`plotting` configuration section](../configuration.md#2-plotting).

## Scale Toggling

Plotting Mode provides direct key bindings for toggling axis scales:

**Toggle X-Scale** (**`X`**) / **Toggle Y-Scale** (**`Y`**)

- Toggle x/y-axis between linear and logarithmic scale
- Validates x/y-axis data range is computed before toggling
- Checks data compatibility when switching to log scale (must be strictly positive)
- Shows clear error if log scale is incompatible with data (negative/zero values)
- Provides immediate feedback with exact minimum value for diagnosis

## Error Handling

**Data Range Validation**

- Operations like toggling scales require the data range to be computed first
- If you see "data range not yet computed", ensure you've selected datasets with **`x`** and **`y`**
- The system automatically waits for data range computation to finish, preventing race conditions

**Logarithmic Scale Errors**

- **Negative values with log scale**: Error message indicates data contains negative values incompatible with logarithmic scale, showing exact minimum value
- **Zero values with log scale**: Error message indicates data contains zero values incompatible with logarithmic scale, showing exact minimum value
- **Immediate validation**: Scale compatibility is checked immediately when toggling to log scale

## Tips

!!! tip "Start Simple"
Begin with basic scatter plots using default settings. Adjust configurations as needed for better visualization.

!!! warning "Log Scale Constraints"
Logarithmic scales require strictly positive values. The system will prevent you from using log scales with negative or zero data and display a clear error message.
