# Configuration file

The h5forest configuration system allows users to customize various aspects of the application, including key bindings and vim-style navigation.

## Configuration File Location

The configuration file is automatically created the first time you run `h5forest` and is located at:

```
~/.h5forest/config.yaml
```

When you update `h5forest` to a new version with additional configuration options, your config file will be automatically migrated to include the new options while preserving your custom settings.

## Configuration File Structure

The configuration file is organized into sections:

### 0. Version (Automatic)

```yaml
# Configuration version - DO NOT EDIT
# This is used to automatically update your config when h5forest is upgraded
version: "1.0.0"
```

**Important:** The version field is managed automatically by h5forest. When you upgrade to a newer version of h5forest with new configuration options, your config file will be automatically migrated. New options will be added while preserving all your custom settings.

While editing this will not break anything, it is recommended to leave it unchanged, if it is edited then the code will just assume it is an older version and attempt to migrate it again.

### 1. General Configuration

```yaml
configuration:
  # Enable or disable vim-style key bindings (h, j, k, l for navigation)
  # When enabled, vim navigation keys are reserved and cannot be remapped
  vim_mode: false

  # Should we always chunk large datasets when possible? Default is false which
  # prompts the user each time a large dataset is accessed to ask for
  # confirmation of loading/processing chunk by chunk.
  always_chunk: false

  # How the row under the cursor is highlighted. Any prompt_toolkit style
  # string works, e.g. "reverse" (solid bar, works in every terminal),
  # "blink" (flashing text, ignored by some terminals), "underline",
  # "reverse blink" or "bg:ansiblue".
  cursor_style: reverse
```

**Note:** Vim mode is **optional** and disabled by default. To enable vim-style navigation, edit `~/.h5forest/config.yaml` and set `vim_mode: true`.

**Cursor highlight:** the default `reverse` swaps your terminal theme's
foreground and background on the cursor row, so it is visible in every
terminal and theme. Set `cursor_style: blink` for the older flashing cursor
(some terminals ignore blink, leaving the cursor row unhighlighted). An
invalid value falls back to `reverse` with a warning.

### 2. Plotting

The `plotting` section controls the default appearance of scatter plots,
histograms and density maps, as well as saved figure output:

```yaml
plotting:
  backend: terminal       # terminal or matplotlib

  figure:
    width: 3.5
    height: 3.5
    grid: true
    grid_axis: both       # both, x, or y
    grid_alpha: null      # null uses the matplotlib default
    face_color: null
    axes_face_color: null

  scatter:
    marker: "."
    color: r
    marker_size: null
    alpha: null
    edge_color: null
    marker_line_width: null
    line_style: none      # for example: "-", "--", ":", or none
    line_color: null
    line_width: null

  histogram:
    bins: 50
    type: bar             # bar, step, or stepfilled
    color: null
    edge_color: null
    line_width: null
    alpha: null

  density:
    bins: 100             # bins per axis
    log_color: true       # false uses a linear colour scale
    colormap: null        # null uses the matplotlib default

  save:
    dpi: 100
    bbox_inches: tight
```

`backend` chooses where scatter plots and density maps (`p` and `D` in
Plotting Mode) and histograms (`h` in Histogram Mode) are shown: `terminal`
(the default) draws them inside h5forest in your terminal's own colours,
while `matplotlib` opens a `matplotlib` window. Saved plots are always
drawn with `matplotlib`, straight to the file without opening a window. The
`figure`, `scatter` and `histogram` appearance options and
`density.colormap` apply to `matplotlib` plots only (the terminal backend
uses the bin counts and `density.log_color`).

Colors and line/marker styles accept values understood by `matplotlib`. A
`null` value leaves that setting at the `matplotlib` default. Setting
`scatter.line_style` to a line style connects the scatter points; `none`
keeps the default markers-only rendering. The `density` options style the
2D density maps drawn with **`D`** in
[Plotting Mode](modes/plotting.md#density-maps); `colormap` accepts any
`matplotlib` colormap name, such as `viridis` or `magma`.

h5forest validates plotting option types and ranges when it starts. Invalid
values produce a warning and fall back to the packaged default; matplotlib
performs final validation of color, marker, and linestyle names.

If the config file cannot be parsed at all, h5forest moves it to
`~/.h5forest/config.yaml.bak`, writes a fresh default config and shows a
warning in the message box, so you can fix your edits and copy them back.

The scatter marker, histogram bin count and density bin count initialize their
respective TUI configuration panels and can still be changed for an individual plot. The
remaining appearance settings are persistent defaults read when h5forest
starts. Restart h5forest after changing the configuration file.

### 3. Keymaps

The `keymaps` section contains key bindings for different modes:

```yaml
keymaps:
  # Normal mode - default mode for general operations
  normal_mode:
    quit: q
    copy_path: c
    expand_attributes: A
    restore_tree: r
    next_match: n # only while search results are shown
    prev_match: N
    dismiss_message: escape
    set_mark: m # then a letter a-z to mark the item under the cursor
    jump_mark: "'" # then a letter a-z to jump back to that mark

    help: "?"

  # Tree navigation - moving through the HDF5 structure
  # (Enabling vim_mode automatically adds h,j,k,l bindings)
  tree_navigation:
    move_up: up
    move_down: down
    move_left: left
    move_right: right
    jump_up_10: "{"
    jump_down_10: "}"
    expand: enter
    expand/collapse: enter # alias maintained for backwards compatibility

  # Jump mode - quick navigation commands (press 'g' to enter)
  jump_mode:
    leader: g
    top: g # gg to go to top
    top_alt: t # Alternative: just 't' in jump mode
    bottom: G
    bottom_alt: b
    parent: p
    next_sibling: n
    jump_to_key: K
    back: "[" # Back to where the last jump came from
    forward: "]" # Redo a jump undone with back

  # Dataset mode - operations on datasets (press 'd' to enter)
  dataset_mode:
    leader: d
    view_values: v
    view_values_range: V
    close_values: c
    min_max: m
    mean: M
    std_dev: s
    summary: S
    export: E
    copy_snippet: C

  # Window mode - focus and pane sizes (press 'w' to enter)
  window_mode:
    leader: w
    focus_tree: t
    focus_attributes: a
    focus_values: v
    focus_plot: p
    focus_hist: h
    grow_width: ">"     # widen the right-hand panel
    shrink_width: "<"   # narrow the right-hand panel
    grow_height: "+"    # taller metadata/attributes row
    shrink_height: "-"  # shorter metadata/attributes row
    reset_sizes: "="    # restore the default pane sizes
    toggle_info: i      # hide/show the metadata/attributes row

  # Pane navigation - works in any mode while not typing. Panes are numbered
  # in their titles; tab/s-tab cycle through the visible panes
  pane_navigation:
    focus_tree: "1"
    focus_attributes: "2"
    focus_values: "3"
    focus_plot: "4"
    focus_hist: "5"
    next_pane: tab
    prev_pane: s-tab

  # Plot mode - scatter plot creation (press 'p' to enter)
  plot_mode:
    leader: p
    edit_config: e
    edit_entry: enter
    select_x: x
    select_y: y
    toggle_x_scale: X
    toggle_y_scale: Y
    reset: r
    show_plot: p
    save_plot: P
    show_density: D

  # Histogram mode - histogram creation (press 'H' to enter)
  hist_mode:
    leader: H
    edit_config: e
    edit_entry: enter
    select_data: enter
    select_weights: w
    edit_bins: b
    toggle_x_scale: x
    toggle_y_scale: y
    reset: r
    show_hist: h
    save_hist: H

  # Search mode - fuzzy search (press 's' to enter)
  search_mode:
    leader: s
    accept_search: enter
    cancel_search: c-c
    exit_search: escape
```

## Vim Mode (Optional Feature)

**Vim mode is optional and disabled by default.** By default, all keys are available for custom bindings.

### Enabling Vim Mode

To enable vim-style navigation, edit `~/.h5forest/config.yaml` and set:

```yaml
configuration:
  vim_mode: true
```

### Vim Mode Key Reservation

When `vim_mode: true` is enabled, the following keys are **reserved** and cannot be remapped to other functions:

- `h`, `j`, `k`, `l` - Basic navigation
- `g`, `G` - Goto commands

These keys provide vim-style navigation throughout the application. If you try to remap these keys to other functions while vim mode is enabled, h5forest will display a warning and ignore those remappings.

## Extending Keybindings (For Developers)

To integrate configuration-based keybindings in h5forest's code you can simply add them to the config, define the functions to bind to them and then add them to H5KeyBindings with a binding and a label:
