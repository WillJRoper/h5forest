# Normal Mode

Normal Mode is the default mode in h5forest and serves as the foundation for all file exploration. You'll return to this mode after completing tasks in specialized modes, making it the central hub for navigation and mode switching.

## Purpose

Normal Mode is designed for:

- Navigating the HDF5 file tree structure
- Expanding and collapsing groups
- Viewing metadata and attributes
- Switching to other modes for specialized tasks

## Keyboard Reference

### Tree Navigation

| Key               | Action          | Description                        |
| ----------------- | --------------- | ---------------------------------- |
| **`↑`** / **`k`** | Move up         | Move cursor up one line            |
| **`↓`** / **`j`** | Move down       | Move cursor down one line          |
| **`←`** / **`h`** | Close / parent  | Close an open group, otherwise go to the parent |
| **`→`** / **`l`** | Open / child    | Open a closed group, or step into an open one   |
| **`PgUp`/`PgDn`** | Page up/down    | Move the cursor a screen at a time |
| **`Enter`**       | Expand/Collapse | Toggle expansion of selected group |

### Pane Navigation

These work in any mode while you are not typing (see
[Window Mode](window.md#numbered-panes-any-mode)).

| Key             | Action        | Description                                                  |
| --------------- | ------------- | ------------------------------------------------------------ |
| **`1`**         | Tree          | Focus the `[1] HDF5 File Tree` pane                          |
| **`2`**         | Attributes    | Focus the `[2] Attributes` pane                              |
| **`3`**         | Values        | Focus the `[3] Values` pane (when values are shown)          |
| **`4`**         | Plotting      | Open and focus the `[4] Plotting` pane (enters Plotting Mode) |
| **`5`**         | Histogram     | Open and focus the `[5] Histogram` pane (enters Histogram Mode) |
| **`Tab`**       | Next Pane     | Focus the next visible pane, wrapping round                  |
| **`Shift+Tab`** | Previous Pane | Focus the previous visible pane, wrapping round              |

### Mode Switching

| Key     | Mode           | Description                  |
| ------- | -------------- | ---------------------------- |
| **`g`** | Goto Mode      | Quick navigation commands    |
| **`d`** | Dataset Mode   | Data analysis and statistics |
| **`w`** | Window Mode    | Panel sizes and hiding       |
| **`p`** | Plotting Mode  | Create scatter plots         |
| **`H`** | Histogram Mode | Generate histograms          |
| **`s`** | Search Mode    | Fuzzy search through tree    |

### Interface Control

| Key          | Action            | Description                                                        |
| ------------ | ----------------- | ------------------------------------------------------------------ |
| **`c`**      | Copy Key          | Copy the HDF5 key of the item under the cursor to the clipboard   |
| **`A`**      | Toggle Attributes | Expand/shrink attributes panel                                     |
| **`r`**      | Restore Tree      | Reset tree to initial state (collapses all, clears search results) |
| **`n`/`N`**  | Next/Prev Match   | Jump between search matches (only while search results are shown)  |
| **`Esc`**    | Dismiss Message   | Close the message box (messages stay until dismissed or replaced)  |
| **`?`**      | Help              | Show every mode's key bindings over the panes, from any mode (`Tab` pages through, `?`, `q` or `Esc` closes it) |
| **`q`**      | Quit              | Exit application                                                   |

## The Help Page

`?` opens the help over the tree and panes. It lists every key binding, as
currently configured, in columns over four pages:

- **General**: Normal mode, tree navigation, panes and search
- **Modes**: Goto, Dataset and Window modes
- **Plotting**: Plot and Histogram modes
- **Setup**: each key your config file sets away from its default, then the
  config file in use, the plot backend, whether vim keys are on, the
  terminal (`TERM`, size and colour support) and the h5forest, h5py, HDF5
  and Python versions. Include this when reporting a problem

`Tab` and `Shift+Tab` (the pane keys) move between pages. Opened from a mode
(for example Plot Mode), help starts on that mode's page. `?`, `q` or `Esc`
closes it.

## Basic Usage

- **Movement**: Use arrow keys or `j`/`k` to navigate
- **Fast movement**: Use `PgUp`/`PgDn` to move a screen at a time, or Goto Mode (`g`) for top, bottom, parent and next sibling
- **Expand/collapse**: Press `Enter` on groups
- **View attributes**: Press `A` to toggle expanded attributes panel

## Visual Indicators

- **`▶`**: Collapsed group
- **`▼`**: Expanded group
- **No symbol**: Dataset or empty group

## Panel Information

- **Metadata panel**: Shows item details (shape, type, children count)
- **Attributes panel**: Displays HDF5 attributes as key-value pairs
- Both panels update automatically as you navigate
