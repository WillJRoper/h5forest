# Frequently Asked Questions

Common questions and solutions for `h5forest` users.

## Installation and Setup

### Q: `h5forest` won't start - "command not found"

**A:** Ensure `h5forest` is properly installed:

```bash
# Check if installed
which h5forest

# If not found, install or reinstall
pip install h5forest

# Or if installed with --user flag
pip install --user h5forest
export PATH=$PATH:~/.local/bin
```

### Q: Import errors when starting `h5forest`

**A:** Check that all dependencies are installed:

```bash
# Check for missing dependencies
python -c "import h5py, numpy, prompt_toolkit, matplotlib, plotext, rapidfuzz, ruamel.yaml"

# If any fail, reinstall h5forest
pip install --upgrade h5forest
```

### Q: `h5forest` displays incorrectly in my terminal

**A:** `h5forest` requires a modern terminal with Unicode support:

- **Recommended terminals:** iTerm2 (macOS), Windows Terminal, modern Linux terminals
- **Check Unicode support:** Ensure your terminal displays Unicode characters correctly
- **Font issues:** Use a monospace font with good Unicode coverage
- **Color support:** Enable 256-color support in your terminal

### Q: How do I activate vim motions?

**A:** Enable vim mode in the configuration file:

1. Ensure you have run `h5forest` at least once to generate the config file at `~/.h5forest/config.yaml`.
2. Open `~/.h5forest/config.yaml` in a text editor.
3. Set `vim_mode: true` under the `configuration` section.

## File Compatibility

### Q: "permission denied" or "no such file" errors

**A:** Common file access issues:

```bash
# Check file exists and is readable
ls -la /path/to/your/file.h5

# Check file permissions
chmod 644 /path/to/your/file.h5

# Ensure HDF5 file is valid
h5dump -H /path/to/your/file.h5
```

### Q: `h5forest` won't open my HDF5 file

**A:** Verify file format and integrity:

1. **Check if it's a valid HDF5 file:**

    ```bash
    file /path/to/your/file.h5
    # Should show: "Hierarchical Data Format (version 5) data"
    ```

2. **Test with standard tools:**

    ```bash
    h5ls /path/to/your/file.h5
    # Should list top-level groups/datasets
    ```

3. **Check for corruption:**

    ```bash
    h5check /path/to/your/file.h5
    ```

### Q: Large files are slow to open

**A:** Groups with huge numbers of members open straight away: `h5forest` reads the first 1000 children of a group immediately (the root when the file opens, or any group you expand) and loads the rest in the background, adding them below as they arrive. For 100,000 groups this takes a few seconds, during which the interface may feel a little sluggish.

## Navigation and Interface

### Q: I'm lost in a deep hierarchy - how do I get back to the root?

**A:** `q` (or `Esc`) exits the current mode and returns you to Normal Mode (careful: `q` in Normal Mode quits). From Normal Mode, `g` then `g` jumps to the top of the tree, and `r` restores the TUI to the state it would be in if you had just opened the file.

### Q: The interface looks cramped, help!

**A:** The layout follows your terminal as it is resized: the metadata/attributes row and hotkeys panel shrink on short terminals, and panes stack when the terminal is taller than it is wide. Window Mode (`w`) can resize panels or hide the metadata/attributes row (`i`). Font size is set by your terminal (usually `Cmd`/`Ctrl` with `+`/`-`).

### Q: Keyboard shortcuts aren't working

**A:** If the key is displayed in the hotkey panel but doesn't work, please raise an issue with details of the issue (including your OS, terminal, and `h5forest` version). If the key isn't displayed, you may be in the wrong mode - check the mode indicator at the bottom of the screen and use `q` or `Esc` to exit to Normal Mode.

### Q: Copying a key (`c`) doesn't reach my clipboard

**A:** `h5forest` uses `pbcopy` on macOS and `clip` on Windows. On Linux it tries `wl-copy` (Wayland), then `xclip`, then `xsel`, so install one of those for your desktop. If none of them work (for example over SSH), it asks the terminal itself to set the clipboard using the OSC 52 escape sequence. Most modern terminals support this, though some ask for permission first and `tmux` needs `set -g set-clipboard on`.

## Data Analysis

### Q: Statistical calculations are very slow

**A:** Is your dataset very large but not chunked? Statistics on large unchunked datasets can be slow due to the need to read all data at once. When chunked data is found, `h5forest` can read in manageable pieces. I'm afraid there's not much that can be done for unchunked datasets other than being patient or pre-processing the data into a chunked format. Note that exploring the file will still be fast even if statistics are slow.

### Q: The summary (`S`) refuses my dataset

**A:** The message says why:

- **"is not a Dataset":** The cursor is on a group; move it to a dataset
- **"is not numeric (...)":** Statistics only work on numeric datasets (for
  a compound dataset, pick a numeric field)
- **"is empty (it has no dataspace)":** The dataset holds no data at all
- **"Cannot read dataset: it needs an HDF5 compression filter":** Install
  the `hdf5plugin` extra (see [Installation](installation.md))
- **Memory limitations:** Very large datasets might exceed available
  memory; for chunked datasets, choose to process them chunk by chunk.
  Large unchunked datasets are read whole, so `h5forest` asks first

## Visualization

### Q: Plots are empty or show strange patterns

**A:** Troubleshoot plot issues:

1. **Check data compatibility:**

    ```
    Verify both datasets have compatible shapes
    Use Dataset Mode to check value ranges
    ```

2. **Scale issues:**

    ```
    Try logarithmic scaling for wide value ranges
    Check for negative values with log scales
    ```

3. **Data range:**

    ```
    Use min/max statistics to verify reasonable ranges
    Check for NaN or infinite values
    ```

### Q: Plots appear in the terminal, how do I get a `matplotlib` window?

**A:** Plots and histograms are drawn inside h5forest by default, in your
terminal's own colours. Set `backend: matplotlib` under `plotting` in
`~/.h5forest/config.yaml` to open `matplotlib` windows instead. Saving
(**`P`**/**`H`**) always writes a `matplotlib` figure to the file, whichever
backend you use. Terminal plots look best with a font that has braille
characters (most modern terminal fonts do). For millions of points a density
map (**`D`** in Plotting Mode) is usually clearer than a scatter plot.

### Q: Can I see real `matplotlib` plots inside the terminal?

**A:** Yes, in terminals with the kitty graphics protocol and Unicode
placeholders, such as kitty and Ghostty. Set `backend: kitty` under
`plotting` in `~/.h5forest/config.yaml` and plots and histograms are shown as
images in the plot view. This also works over SSH with no X forwarding. See
[Image plots](configuration.md#image-plots-kitty) for the supported
terminals and the options.

### Q: The plot view is empty (or full of odd characters) with `backend: kitty`

**A:** The terminal did not draw the image:

1. **Terminal support:** your terminal needs the kitty graphics protocol with
   Unicode placeholders (kitty, Ghostty). In any other terminal set
   `backend: terminal` again.
2. **tmux:** add `set -g allow-passthrough on` to `~/.tmux.conf` and restart
   tmux (or run `tmux set -g allow-passthrough on` in a running session).
3. **mosh or GNU screen:** these drop the image data; use plain SSH or the
   `terminal` backend.

### Q: Can't save plots or histograms

**A:** Check save functionality:

1. **Use correct key:** **`P`** (capital) for plots, **`H`** (capital) for histograms
2. **File permissions:** Ensure write permissions in current directory
3. **Filename:** Provide valid filename when prompted

## Performance

### Q: Operations freeze or become unresponsive

**A:** Do you have lots of groups at a single level? This can cause delays as `h5forest` builds the tree structure. In most cases, `h5forest` should remain responsive and display progress indicators.

Recovery options:

1. **Wait for completion:** Check for progress bars indicating ongoing operations
2. **Terminal reset:** If display is corrupted, exit and `clear` terminal, then restart h5forest.

Should you encounter a freeze with no progress and unresponsive UI/exit keys, please report a bug with details of your system and file. In normal circumstances `h5forest` should remain responsive and abort any long-running operations.

### Q: Can h5forest handle compressed datasets?

**A:** Yes, `h5forest` handles HDF5 compression transparently:

- **Automatic decompression:** All compression types supported by `h5py`
- **Performance:** Compressed data **may** be slower to access
- **Memory usage:** Decompression happens in chunks to manage memory

## Troubleshooting

### Q: `h5forest` crashed - how do I report bugs?

**A:** Gather useful information:

1. **Error message:** Copy the full error message if available
2. **File characteristics:** File size, HDF5 version, compression
3. **System info:** Operating system, Python version, terminal type
4. **Reproduction steps:** Exact sequence of actions that caused the issue
5. **Report:** Create issue at [GitHub repository](https://github.com/WillJRoper/h5forest/issues)

### Q: Display is corrupted or garbled

**A:** Terminal display recovery (there's nothing fancy here):

```bash
# Reset terminal display
clear

# Restart h5forest
h5forest /path/to/file.h5
```

## Getting Help

### Q: Where can I get additional help?

**A:** Help resources:

- **Built-in help:** Press `?` for a page listing every mode's key bindings, your key changes and your setup (config, terminal and versions, handy for bug reports); the hotkey display shows the current mode's commands
- **Documentation:** Complete mode references and examples
- **GitHub Issues:** Report bugs and request features
- **Community:** Check existing issues for similar problems

### Q: How do I request new features?

**A:** Feature request process:

1. **Check existing issues:** See if feature is already requested
2. **Describe use case:** Explain what you're trying to accomplish
3. **Provide context:** Scientific domain, data types, workflow needs
4. **Create GitHub issue:** Use feature request template

### Q: Can I contribute to `h5forest` development?

**A:** Contributions welcome:

- **Bug reports:** Always helpful
- **Documentation:** Improvements and examples
- **Code contributions:** Follow project contribution guidelines
- **Testing:** Try `h5forest` with different file types and report issues
