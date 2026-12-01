# Window Mode

Window Mode provides control over panel focus and interface management. It allows you to navigate between different UI panels and resize them.

## Purpose

Window Mode is designed for:

- Switching focus between different interface panels
- Managing interface layout and focus
- Optimizing screen real estate usage

## Keyboard Reference

### Panel Navigation

| Key     | Action           | Description                                                      |
| ------- | ---------------- | ---------------------------------------------------------------- |
| **`t`** | Focus Tree       | Move input focus to the tree panel                               |
| **`a`** | Focus Attributes | Move input focus to the attributes panel                         |
| **`v`** | Focus Values     | Move input focus to the values panel (when visible)              |
| **`p`** | Focus Plot       | Move input focus to plot panel (also enters Plotting Mode)       |
| **`h`** | Focus Histogram  | Move input focus to histogram panel (also enters Histogram Mode) |

### Panel Sizing

| Key     | Action         | Description                                                                         |
| ------- | -------------- | ----------------------------------------------------------------------------------- |
| **`>`** | Widen Panel    | Give the right-hand panel (values, plot, histogram, attributes) 10% more width      |
| **`<`** | Narrow Panel   | Give the right-hand panel 10% less width                                            |
| **`+`** | Taller Row     | Make the metadata/attributes row two lines taller                                   |
| **`-`** | Shorter Row    | Make the metadata/attributes row two lines shorter                                  |
| **`=`** | Reset Sizes    | Restore the default sizes (50/50 split, 10-line metadata/attributes row)            |

Window Mode stays active after a resize so you can press a key repeatedly.
The right-hand panel takes between 20% and 80% of the width, and the
metadata/attributes row between 3 lines and half the terminal height. Sizes
last for the session. If no right-hand panel is open the tree keeps the full
width; the chosen split applies once a panel opens.

### Mode Control

| Key          | Action           | Description                                     |
| ------------ | ---------------- | ----------------------------------------------- |
| **`q`**      | Exit Window Mode | Return to Normal Mode                           |
| **`Escape`** | Default Focus    | Return focus to tree panel and exit Window Mode |

## Entering Window Mode

From Normal Mode, press **`w`** to enter Window Mode. The hotkey display will update to show Window Mode commands.

## Panel Focus Management

### Understanding Focus

In h5forest, "focus" determines which panel receives keyboard input. Once focused you will see the cursor in the selected panel.
