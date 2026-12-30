# Quick Start

Get started with `h5forest` in minutes. This guide covers everything you need to begin exploring HDF5 files interactively.

## Installation

Install `h5forest` using pip:

```bash
pip install h5forest
```

For detailed installation instructions including troubleshooting, see the [Installation Guide](installation.md).

## Launch `h5forest`

Open any HDF5 file:

```bash
h5forest /path/to/your/file.hdf5
```

To open a file at a particular group or dataset, pass its HDF5 path as
a second argument:

```bash
h5forest /path/to/your/file.hdf5 /PartType0/Coordinates
```

The tree opens to the selected item (and expands it if it is a group).
Paths are relative to the HDF5 root, not the filesystem. Quote a path
containing spaces. If the path cannot be opened, an explanatory message
is displayed and the tree starts at the root as usual.

You'll see the interactive interface with several panels:

- **Tree Panel** (left): Hierarchical view of your HDF5 file structure
- **Metadata Panel** (bottom left): Information about the selected item
- **Attributes Panel** (bottom right): HDF5 attributes for the selected item
- **Hotkeys Panel** (bottom): Context-sensitive keyboard shortcuts

## Configuration

`h5forest` creates a configuration file on first run that lets you customize key bindings and behavior.

### Config File Location

The configuration file is automatically created at:

```
~/.h5forest/config.yaml
```

You can edit this file with any text editor to customize `h5forest` to your preferences.

### Enabling Vim Motions

If you're familiar with Vim, you can enable Vim-style navigation keys (`h`, `j`, `k`, `l`) for tree navigation:

1. Open `~/.h5forest/config.yaml` in your text editor
2. Set `vim_mode: true` in the `configuration` section:

    ```yaml
    configuration:
      vim_mode: true # Enable hjkl navigation
    ```

3. Save and restart `h5forest`

When Vim mode is enabled:

- **`h`** - Move left (collapse group)
- **`j`** - Move down
- **`k`** - Move up
- **`l`** - Move right (expand group)
- Arrow keys continue to work alongside Vim keys

!!! note "Reserved Keys in Vim Mode"
    When Vim mode is enabled, the keys `h`, `j`, `k`, `l`, `g` and `G` are reserved for navigation and cannot be remapped to other functions.

### Customizing Key Bindings

You can customize any key binding in the config file. For example, to change the quit key from `q` to `Q`:

```yaml
keymaps:
  normal_mode:
    quit: Q # Change from default 'q' to 'Q'
```

See the config file comments for a complete list of customizable key bindings. For more details on configuration options, see the [Configuration Guide](configuration.md).

## Basic Navigation

### Moving Around

- Use **arrow keys** to navigate the tree (or **hjkl** if you've enabled [Vim mode](#enabling-vim-motions)): **←**/**→** close/open groups and move between parent and child
- **`PgUp`** and **`PgDn`** to move a screen at a time
- **Enter** to expand or collapse groups

### Viewing Data

When you select a dataset (not a group), you'll see its metadata including:

- Shape and data type
- Compression information
- Memory usage
- Chunk layout and fill value

## Your First Exploration

Let's walk through a typical workflow:

### 1. Navigate the Tree Structure

```
▼ my_simulation
  ▼ PartType0
      Coordinates
      Masses
      Velocities
  ▼ PartType1
      Coordinates
      Masses
```

Use arrow keys to move between items. Groups (folders) have triangular arrows, datasets (files) don't.

### 2. Expand Groups

Press **Enter** on a group to expand it and see its contents.

### 3. Examine a Dataset

Navigate to a dataset like `Coordinates`. The metadata panel will show:

```
Dataset:            /my_simulation/PartType0/Coordinates
Shape:              (1000000, 3)
Datatype:           float32
Memory:             12.0 MB
Compression:        gzip
```

### 4. Enter Dataset Mode

Press **`d`** to enter Dataset Mode. Now you have additional options:

- **`v`** - View dataset values (truncated for large arrays)
- **`S`** - Summary statistics (counts, min/max, mean, std, percentiles)

### 5. View Values

Press **`v`** to see actual data values:

```
[[1.23 4.56 7.89]
 [2.34 5.67 8.90]
 [3.45 6.78 9.01]
 ...

Showing 1000/3000000 elements.
```

### 6. Generate Statistics

Press **`S`** for a summary of the dataset. For large datasets, you'll see a progress bar as h5forest efficiently processes the data in chunks.

## Understanding Modes

h5forest uses a modal interface (similar to Vim) where different keyboard shortcuts become active depending on your current task:

| Key         | Mode           | Purpose                             |
| ----------- | -------------- | ----------------------------------- |
| **Default** | Normal Mode    | Navigate the file tree              |
| **`s`**     | Search Mode    | Find datasets and groups            |
| **`d`**     | Dataset Mode   | Analyze data and compute statistics |
| **`g`**     | Goto Mode      | Jump to specific locations          |
| **`w`**     | Window Mode    | Manage panel layout                 |
| **`p`**     | Plotting Mode  | Create scatter plots                |
| **`H`**     | Histogram Mode | Generate histograms                 |

Press **`Esc`** (or **`q`**, except while typing a search or prompt) to exit any mode and return to Normal Mode, and **`?`** for every key. The hotkeys panel at the bottom always shows what's available in your current mode.

## Quick Reference

### Essential Keys

- **`q`** - Leave the current mode (quits from Normal Mode)
- **Escape** - Leave the current mode, close help or a plot, or dismiss a message
- **`?`** - Help: every key binding (works in any mode)
- **`A`** - Toggle expanded attributes panel

### Mode Switching

- **`s`** - Search mode (fuzzy find datasets/groups)
- **`d`** - Dataset analysis mode
- **`g`** - Goto navigation mode
- **`w`** - Window management mode
- **`p`** - Plotting mode
- **`H`** - Histogram mode

### Dataset Mode

- **`v`** - View values
- **`V`** - View values in range (prompts for indices)
- **`S`** - Summary statistics

## Tips for Success

!!! tip "Vim Users"
    If you're familiar with Vim, you'll feel right at home with the modal interface. Enable [Vim mode](#enabling-vim-motions) to use `hjkl` navigation keys!

!!! warning "Terminal Compatibility"
    For the best experience, use a modern terminal emulator with Unicode and 256-color support.
