#!/bin/bash
# Makes copies of the sample recording like other computers and recorders would: bash tools/recordings.sh <folder>
mkdir -p "$1"
go() { ffmpeg -v error -nostdin -y -i media/sample-recording.mp4 -vf "$2" $3 -c:v libx264 -preset veryfast -pix_fmt yuv420p "$1" || exit 1; echo "$1"; }
go "$1/gamebar-1080p.mp4" "scale=-2:1080:flags=bicubic,pad=1920:1080:(ow-iw)/2:0" "-r 60 -b:v 8M" &
go "$1/small-window.mp4" "scale=1186:-2:flags=bicubic" "-crf 20" &
go "$1/thirty-fps.mp4" "null" "-r 30 -crf 20" &
wait
go "$1/big-4k.mp4" "scale=2966:-2:flags=bicubic" "-crf 22" &
go "$1/blurry.mp4" "null" "-crf 34" &
go "$1/washed-out.mp4" "eq=contrast=0.8:brightness=0.08:saturation=0.85" "-crf 20" &
wait
go "$1/moved-window.mp4" "pad=2560:1440:431:157:color=0x3a6ea5" "-crf 20" &
go "$1/obs.mkv" "null" "-r 60 -b:v 6M" &
wait
