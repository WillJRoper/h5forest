# Records the README demo. From the repository root, using a tagged release
# so the welcome line shows a clean version:
#   python -m venv /tmp/rel && /tmp/rel/bin/pip install h5forest==X.Y.Z
#   PATH="/tmp/rel/bin:$PATH" vhs docs/demo/demo.tape
#   docs/demo/composite.sh /tmp/h5forest-demo.gif wallpaper.jpg \
#       docs/assets/demo.gif
# Needs vhs (https://github.com/charmbracelet/vhs), ffmpeg, gifsicle, the
# Hack Nerd Font Mono font and the FLARES catalogue test.hdf5 in the
# repository root. The current GIF uses the Hubble Ultra Deep Field
# (NASA, ESA, S. Beckwith (STScI) and the HUDF Team) as the wallpaper.

Output "/tmp/h5forest-demo.gif"

Set Shell bash
Set FontFamily "Hack Nerd Font Mono"
Set FontSize 12
Set Width 1600
Set Height 960
Set Padding 16
Set Framerate 20
Set TypingSpeed 60ms
Set Theme "Catppuccin Mocha"

# Fresh default config (no vim mode) with filled histogram bars, reusing
# matplotlib's font cache
Hide
Type 'export PYENV_ROOT="${PYENV_ROOT:-$HOME/.pyenv}" MPLCONFIGDIR="$(python -c "import matplotlib; print(matplotlib.get_cachedir())")" HOME="$(mktemp -d)"'
Enter
Sleep 2s
Type "mkdir -p $HOME/.h5forest && echo 'plotting: {histogram: {terminal_outline: false}}' > $HOME/.h5forest/config.yaml"
Enter
Type "clear"
Enter
Sleep 2s
Show

Type "h5forest test.hdf5"
Sleep 300ms
Enter
Wait+Screen /Normal Mode/
Sleep 700ms

# Browse the tree down to the z=5 halo masses
Down
Sleep 250ms
Enter
Sleep 350ms
Down@120ms 11
Sleep 250ms
Enter
Sleep 300ms
Down
Sleep 250ms
Enter
Sleep 350ms
Down@120ms 10
Sleep 700ms

# Dataset mode: view values, then a summary
Type "d"
Sleep 400ms
Type "v"
Sleep 1.2s
Type "d"
Sleep 400ms
Type "S"
Wait+Screen /Median/
Sleep 2s

# Plot stellar mass against halo mass on log axes
Type "p"
Sleep 400ms
Type "x"
Sleep 400ms
Down@120ms 9
Sleep 300ms
Type "y"
Sleep 500ms
Type "e"
Sleep 400ms
Down@120ms 4
Sleep 250ms
Enter
Sleep 400ms
Down
Sleep 250ms
Enter
Sleep 500ms
Type "p"
Wait+Screen /Close Plot/
Sleep 2.5s
Escape
Sleep 300ms
Escape
Sleep 400ms

# Find the halo radii with search, then histogram them
Type "s"
Sleep 300ms
Type "z005p000/Galaxy/R200"
Wait+Screen@15s /200Myr/
Sleep 600ms
Enter
Sleep 400ms
Type "n"
Sleep 700ms
Type "H"
Sleep 400ms
Enter
Sleep 400ms
Type "e"
Sleep 400ms
Down@120ms 3
Sleep 250ms
Enter
Sleep 500ms
Type "h"
Wait+Screen /Close Plot/
Sleep 2.5s
Escape
Sleep 800ms
