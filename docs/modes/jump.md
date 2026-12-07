# Goto Mode

Goto Mode enables rapid navigation through complex HDF5 file hierarchies with keyboard-driven jump commands.

## Purpose

Goto Mode is designed for:

- Quick navigation to specific locations in the tree
- Rapid movement between related datasets
- Efficient exploration of large, complex file structures
- Finding datasets by name or path patterns

## Keyboard Reference

| Key               | Action               | Description                                  |
| ----------------- | -------------------- | -------------------------------------------- |
| **`g`**           | Jump to Top          | Move cursor to the root of the tree          |
| **`G`**           | Jump to Bottom       | Move cursor to the last item in the tree     |
| **`p`**           | Jump to Parent       | Move cursor to parent of current item        |
| **`n`**           | Jump to Next Sibling | Move to next item at same hierarchical level |
| **`K`**           | Jump to Key          | Jump to next item containing specified text  |
| **`[`**           | Back                 | Return to where the last jump came from      |
| **`]`**           | Forward              | Redo a jump undone with Back                 |
| **`q`**/**`Esc`**           | Exit Goto Mode       | Return to Normal Mode                        |

## Entering Goto Mode

From Normal Mode, press **`g`** to enter Goto Mode. The hotkey display will update to show Goto Mode commands.

Goto Mode stays open after each jump, so you can make several in a row (for example **`g`**, then **`G`**, **`p`**, **`n`**). Press **`q`** or **`Esc`** to return to Normal Mode.

## Navigation Commands

### Tree Boundaries

**Jump to Top** (**`g`**)

- Moves cursor to the root item of the HDF5 file
- Useful for returning to the beginning after deep exploration
- Equivalent to pressing Home in many applications

**Jump to Bottom** (**`G`**)

- Moves cursor to the last visible item in the tree
- Accounts for currently expanded/collapsed state
- Useful for reaching the end of large expanded sections

### Hierarchical Navigation

**Jump to Parent** (**`p`**)

- Moves cursor to the parent group of the current item
- On the root itself, stays at current position (top-level items move to the root)
- Maintains tree expansion state
- Useful for moving up the hierarchy quickly

Example:

```
▼ simulation/
  ▼ particles/
    ▶ coordinates     ← Current position
    ▶ velocities
```

Pressing **`p`** moves to `particles/`, pressing **`p`** again moves to `simulation/`.

**Jump to Next Sibling** (**`n`**)

- Moves to the next item at the same hierarchical level
- Skips over children of intervening groups
- Does not wrap around: on the last sibling it moves on to the next item
  at a higher level (leaving the parent group). If there is none it stays
  put, saying "Next Group can't be found" (except on the tree's last row)

Example:

```
▼ simulation/
  ▶ particles/        ← Current position
  ▶ metadata/         ← Next sibling
  ▶ analysis/
```

Pressing **`n`** moves from `particles/` to `metadata/`.

### Search Navigation

**Jump to Key** (**`K`**)

- Prompts for text input
- Moves to the next item whose name contains the specified text
- Case-sensitive search
- Continues from current position

Usage:

1. Press **`K`**
2. Enter search text (e.g., "coord")
3. Press Enter
4. Cursor moves to next item containing "coord" in its name

!!! note "Search Scope"
    Search only covers currently loaded tree items. If groups are collapsed, their children won't be searched. If you want to search within collapsed groups, use the Search Mode (**`s`**) instead (see [Search Mode](search.md)).

### Jump History

**Back** (**`[`**) / **Forward** (**`]`**)

Every goto jump that moves the cursor (top, bottom, parent, next sibling,
jump to key) remembers the item you jumped from, like Vim's jumplist.
Ordinary cursor movement (arrow keys etc.) is not recorded.

- **`[`** returns to where the last jump came from; repeat to go further back
- **`]`** redoes a jump you went back from
- Making a new jump after going back discards the forward history
- Up to 100 locations are kept

History remembers items, not rows, so it stays correct when groups are
expanded or collapsed. Items that are no longer displayed (a parent was
collapsed, or a search is hiding them) are skipped and dropped from the
history; their groups are not re-expanded.
