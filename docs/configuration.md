# Configuration file

The h5forest configuration system allows users to customize various aspects of the application, including key bindings and vim-style navigation.

## Configuration File Location

The configuration file is automatically created the first time you run `h5forest` and is located at:

```
~/.h5forest/config.yaml
```

To ignore your config file for one run (for example to check whether a problem comes from your settings), start `h5forest` with `--use-default-config`:

```bash
h5forest --use-default-config /path/to/file.h5
```

When you update `h5forest` to a new version with additional configuration options, your config file will be automatically migrated to include the new options while preserving your custom settings.

## Configuration File Structure

The configuration file is organized into sections:

### 0. Version (Automatic)

```yaml
# Configuration version - DO NOT EDIT
# This is used to automatically update your config when h5forest is upgraded
version: "1.2.3" # your installed h5forest version
```

**Important:** The version field is managed automatically by h5forest: it is set to the version of h5forest you have installed. When you upgrade to a newer version of h5forest with new configuration options, your config file will be automatically migrated. New options will be added while preserving all your custom settings.

While editing this will not break anything, it is recommended to leave it unchanged, if it is edited then the code will just assume it is an older version and attempt to migrate it again.

### 1. General Configuration

```yaml
configuration:
  # Enable or disable vim-style key bindings (h, j, k, l for navigation)
  # When enabled, vim navigation keys are reserved and cannot be remapped
  vim_mode: false

  # Datasets at least this big (in GB, uncompressed) are "large": h5forest
  # asks whether to process a large chunked dataset chunk by chunk, and asks
  # before loading a large unchunked one into memory. Smaller datasets are
  # simply loaded in one go.
  large_dataset_gb: 1.0

  # Always process chunked datasets chunk by chunk, without asking? Default is
  # false, which asks for large chunked datasets (see large_dataset_gb).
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
  backend: terminal       # terminal, kitty, or matplotlib

  figure:
    width: 3.5
    height: 3.5
    grid: true
    grid_axis: both       # both, x, or y
    grid_alpha: null      # null uses the matplotlib default
    face_color: null
    axes_face_color: null
    style: null           # a matplotlib style sheet, e.g. dark_background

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
    terminal_outline: true  # in-terminal: outline bars (true) or solid (false)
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

  kitty:
    text_scale: 2         # 1 makes plot text as tall as terminal text
    tight_layout: true    # false keeps the matplotlib default margins
```

`backend` chooses where scatter plots and density maps (`p` and `D` in
Plotting Mode) and histograms (`h` in Histogram Mode) are shown:

- `terminal` (the default) draws them inside h5forest as text, in your
  terminal's own colours.
- `kitty` draws them inside h5forest as real `matplotlib` images, in
  terminals that support it (see [Image plots](#image-plots-kitty) below).
- `matplotlib` opens a `matplotlib` window.

Saved plots are always drawn with `matplotlib`, straight to the file without
opening a window. The `figure`, `scatter` and `histogram` appearance options
and `density.colormap` apply to `kitty` and `matplotlib` plots only (the
terminal backend uses the bin counts and `density.log_color`).

`figure.style` names a `matplotlib`
[style sheet](https://matplotlib.org/stable/gallery/style_sheets/style_sheets_reference.html)
applied to every figure. `dark_background` gives light text and axes on a
black figure, which suits a dark terminal; you may then want a lower
`grid_alpha` (the style draws the grid in solid white) and a `density.colormap`
such as `plasma`, whose lowest counts stay visible on black. A name
`matplotlib` does not know is ignored with a warning.

Colors and line/marker styles accept values understood by `matplotlib`. A
`null` value leaves that setting at the `matplotlib` default. Setting
`scatter.line_style` to a line style connects the scatter points; `none`
keeps the default markers-only rendering. The `density` options style the
2D density maps drawn with **`D`** in
[Plotting Mode](modes/plotting.md#density-maps); `colormap` accepts any
`matplotlib` colormap name, such as `viridis` or `magma`.

h5forest checks every plotting option when it starts, including that colors,
markers, line styles, colormaps and style names are ones `matplotlib`
accepts. Invalid values produce a warning and fall back to the packaged
default. Numbers must be finite, and some have limits: `histogram.bins` is 1
to 10,000, `density.bins` is 1 to 2,000, `save.dpi` is at most 1200,
`kitty.text_scale` is at most 10 and `save.bbox_inches` is `tight` or `null`.

#### Image plots (kitty)

With `backend: kitty` the plot view shows the same `matplotlib` figure you
would save, sent to the terminal with the
[kitty graphics protocol](https://sw.kovidgoyal.net/kitty/graphics-protocol/).
The image fills the plot view and is redrawn to fit when the terminal is
resized, so `figure.width` and `figure.height` are not used. `kitty.text_scale`
sets the size of the plot's text against your terminal's text (markers and
lines are not scaled), and `kitty.tight_layout: false` keeps the default
`matplotlib` margins instead of filling the view.

This backend is opt-in because h5forest does not detect whether your terminal
supports it:

- **Terminals:** it needs the kitty graphics protocol *with Unicode
  placeholders*, as in [kitty](https://sw.kovidgoyal.net/kitty/) and
  [Ghostty](https://ghostty.org). Terminals without placeholder support show
  nothing useful and may misbehave (WezTerm does), so leave the backend at
  `terminal` there.
- **SSH:** the image travels in the same stream as the text, so it works over
  SSH with no X forwarding. Only the terminal you are sitting at needs to
  support it; nothing is needed on the remote machine beyond h5forest.
- **tmux:** add `set -g allow-passthrough on` to `~/.tmux.conf` (tmux 3.3 or
  later). Without it the plot view stays empty.
- **mosh and GNU screen** drop the image data and are not supported.

The plot can span at most 297 columns or rows of the terminal (a limit of the
protocol); a larger plot view is filled up to that size. While this backend is
on, h5forest uses 24-bit colour for the whole interface.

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

    help: "?"

  # Tree navigation - moving through the HDF5 structure
  # (Enabling vim_mode automatically adds h,j,k,l bindings)
  tree_navigation:
    move_up: up
    move_down: down
    move_left: left
    move_right: right
    expand: enter
    expand/collapse: enter # alias maintained for backwards compatibility

  # Jump mode - quick navigation commands (press 'g' to enter)
  jump_mode:
    leader: g
    top: g # gg to go to top
    bottom: G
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
    summary: S
    export: E
    copy_snippet: C

  # Window mode - pane sizes (press 'w' to enter; focus panes with 1-5)
  window_mode:
    leader: w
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
    reset: r
    show_hist: h
    save_hist: H
    add_overlay: a    # draw the selected data together with the next
    clear_overlay: c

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

To integrate configuration-based keybindings in h5forest's code you can simply add them to the config, define the functions to bind to them and then add them to H5KeyBindings with a binding and a label. See
[Adding New Key Bindings](contributing.md#adding-new-key-bindings) for a
step-by-step guide.
