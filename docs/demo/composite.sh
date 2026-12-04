#!/usr/bin/env bash
# Put a vhs recording on a wallpaper, as if in a translucent terminal window.
#
#   docs/demo/composite.sh raw.gif wallpaper.jpg docs/assets/demo.gif
#
# The terminal background (Catppuccin Mocha's #1d1d2d as vhs renders it)
# becomes 80% background colour over the wallpaper, and a margin of plain
# wallpaper surrounds the window. Needs ffmpeg and gifsicle.
set -euo pipefail

raw=$1 wallpaper=$2 out=$3
margin=48
IFS=x read -r w h < <(ffprobe -v error -show_entries stream=width,height \
    -of csv=s=x:p=0 "$raw")
W=$((w + 2 * margin)) H=$((h + 2 * margin))

ffmpeg -loglevel error -y -i "$raw" -loop 1 -i "$wallpaper" -filter_complex "
  [1]scale=$W:$H:force_original_aspect_ratio=increase,crop=$W:$H,
     setsar=1,format=rgb24,split[wall][wall2];
  [wall2]crop=$w:$h:$margin:$margin[under];
  color=c=0x1d1d2d:s=${w}x$h,format=rgb24[tint];
  [under][tint]blend=all_expr='A*0.2+B*0.8',format=rgb24[glass];
  [0]format=rgba,colorkey=0x1d1d2d:0.01:0[text];
  [glass][text]overlay=shortest=1[term];
  [wall][term]overlay=$margin:$margin:shortest=1,split[a][b];
  [a]palettegen=max_colors=128:stats_mode=diff[pal];
  [b][pal]paletteuse=dither=none:diff_mode=rectangle
" "$out"
gifsicle -O3 --lossy=20 -b "$out"
