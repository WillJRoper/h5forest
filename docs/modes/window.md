# Window Mode

Window Mode resizes and hides panels. Focus moves between panels with the numbered pane keys (**`1`**-**`5`**, **`Tab`**), which work in every mode.

## Purpose

Window Mode is designed for:

- Resizing the panels to suit the data you are viewing
- Hiding the metadata/attributes row to give the tree more room
- Optimizing screen real estate usage

## Keyboard Reference

### Numbered Panes (Any Mode)

Each focusable pane shows its number in its title: `[1] HDF5 File Tree`,
`[2] Attributes`, `[3] Values`, `[4] Plotting`, `[5] Histogram` (Metadata
cannot be focused). These keys work from any mode, without entering Window
Mode, whenever you are not typing into a prompt or the search box:

| Key               | Action         | Description                                                    |
| ----------------- | -------------- | -------------------------------------------------------------- |
| **`1`**-**`3`**   | Focus Pane N   | Focus the tree, attributes or values and return to Normal Mode |
| **`4`** / **`5`** | Plot/Histogram | Open and focus the plot/histogram pane, entering its mode      |
| **`Tab`**         | Next Pane      | Focus the next visible pane, wrapping round                    |
| **`Shift+Tab`**   | Previous Pane  | Focus the previous visible pane, wrapping round                |

**`3`** is refused with a message while no values are shown, and Tab only
cycles through the panes currently on screen. Remap these keys under `keymaps.pane_navigation` in the
[configuration file](../configuration.md).

### Panel Sizing

| Key     | Action         | Description                                                                         |
| ------- | -------------- | ----------------------------------------------------------------------------------- |
| **`>`** | Widen Panel    | Give the right-hand panel (values, plot, histogram, attributes) 10% more width      |
| **`<`** | Narrow Panel   | Give the right-hand panel 10% less width                                            |
| **`+`** | Taller Row     | Make the metadata/attributes row two lines taller                                   |
| **`-`** | Shorter Row    | Make the metadata/attributes row two lines shorter                                  |
| **`=`** | Reset Sizes    | Restore the default sizes (50/50 split, row follows the terminal height again)      |
| **`i`** | Hide/Show Info | Hide the metadata/attributes row to give the tree the full height, or show it again |

Window Mode stays active after a resize so you can press a key repeatedly.
The right-hand panel takes between 20% and 80% of the width, and the
metadata/attributes row between 3 lines and half the terminal height. Sizes
last for the session. By default the row takes a quarter of the terminal
height (4 to 10 lines). When the terminal is taller than it is wide the panes
stack and **`>`**/**`<`** change the right-hand panel's share of the height.
If no right-hand panel is open the tree keeps the full
width; the chosen split applies once a panel opens. While the row is hidden
**`2`** is refused unless the attributes are expanded into the right-hand panel.

### Mode Control

| Key          | Action           | Description                                     |
| ------------ | ---------------- | ----------------------------------------------- |
| **`q`**/**`Esc`** | Exit Window Mode | Return to Normal Mode with focus on the tree |

## Entering Window Mode

From Normal Mode, press **`w`** to enter Window Mode. The hotkey display will update to show Window Mode commands.

## Panel Focus Management

### Understanding Focus

In h5forest, "focus" determines which panel receives keyboard input. Once focused you will see the cursor in the selected panel.
