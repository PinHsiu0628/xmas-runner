#!/bin/zsh
# HUD numbers of every App recording -> hud/<name>.jsonl (crop: middle 60% x, 10-23% y; 3x larger)
cd "$(dirname "$0")"; mkdir -p hud tmp
[ -x hud_ocr ] || swiftc -O hud_ocr.swift -o hud_ocr
one() { ffmpeg -v error -y -i "$1" -vf "fps=$3,crop=iw*0.6:ih*0.12:iw*0.2:ih*0.10,scale=780:-2:flags=lanczos" -c:v h264_videotoolbox -b:v 6M tmp/$2.mp4 && ./hud_ocr tmp/$2.mp4 0.01 > hud/$2.jsonl; }
for d in ../recordings/*/; do n=$(basename $d); one $d/video.mp4 $n 10 & done
one ../../source/ScreenRecording_12-23-2026*.MP4 phone-20261223 5 &
wait
