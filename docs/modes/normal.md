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
| **`{`**           | Jump up         | Move cursor up 10 lines            |
| **`}`**           | Jump down       | Move cursor down 10 lines          |
| **`Enter`**       | Expand/Collapse | Toggle expansion of selected group |
| **`m`** + `a-z`   | Set mark        | Mark the item under the cursor     |
| **`'`** + `a-z`   | Jump to mark    | Jump to a marked item              |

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
| **`w`** | Window Mode    | Panel and focus management   |
| **`p`** | Plotting Mode  | Create scatter plots         |
| **`H`** | Histogram Mode | Generate histograms          |
| **`s`** | Search Mode    | Fuzzy search through tree    |

### Interface Control

| Key          | Action            | Description                                                        |
| ------------ | ----------------- | ------------------------------------------------------------------ |
| **`A`**      | Toggle Attributes | Expand/shrink attributes panel                                     |
| **`r`**      | Restore Tree      | Reset tree to initial state (collapses all, clears search results) |
| **`n`/`N`**  | Next/Prev Match   | Jump between search matches (only while search results are shown)  |
| **`Esc`**    | Dismiss Message   | Close the message box (messages stay until dismissed or replaced)  |
| **`?`**      | Help              | Show every mode's key bindings (`?`, `q` or `Esc` closes it)       |
| **`q`**      | Quit              | Exit application                                                   |
| **`Ctrl+Q`** | Force Quit        | Force exit application                                             |

## Basic Usage

- **Movement**: Use arrow keys or `j`/`k` to navigate
- **Fast movement**: Use `{`/`}` to jump 10 lines
- **Expand/collapse**: Press `Enter` on groups
- **View attributes**: Press `A` to toggle expanded attributes panel

## Marks

Press **`m`** then a letter (`a`-`z`) to mark the item under the cursor,
and **`'`** then the same letter to jump back to it from anywhere in the
tree. **`Esc`** cancels while h5forest waits for the letter.

- If the marked item is inside collapsed groups, they are expanded to show it
- While a search filter is shown, only marked items it displays can be
  reached; otherwise the message says the mark is not visible
- Jumping to a mark is recorded in the jump history, so **`g[`** returns
  to where you were (see [Goto Mode](jump.md))
- Marks last until h5forest exits

## Visual Indicators

- **`▶`**: Collapsed group
- **`▼`**: Expanded group
- **No symbol**: Dataset or empty group

## Panel Information

- **Metadata panel**: Shows item details (shape, type, children count)
- **Attributes panel**: Displays HDF5 attributes as key-value pairs
- Both panels update automatically as you navigate
