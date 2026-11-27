#!/usr/bin/env bash
# Double-wide reef panoramas for the panning clip (hm 2026-11-25: "double wide", "reef taller in places").
# 2560x720 is 32:9, two screens side by side; make_sample.py scales it up 1.5x to 3840x1080.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T2I=~/Projects/Tests/image-generation/2026-11-24/h3-flux3/t2i.py
PY=~/AI/ComfyUI/.venv-cu126/bin/python
REEF="Ultra-wide panoramic underwater photograph of one continuous tropical coral reef inside a very large aquarium, seen at eye level, full-bleed, the same reef continues across the whole width with no repeats, no split, no frame. The reef skyline varies: two or three tall coral pinnacles and rock towers covered in branching corals and sea fans rise to the middle of the frame, with lower reef, coral heads and pale sand channels between them. Purple sea fans, a pink anemone, plate corals. Above the reef, open clear blue water with soft sunbeams slanting down from the surface and gentle blue haze in the distance. Calm, natural colors, photographic, no fish, no animals, no divers, no glass, no text."
for s in 1 2 3 4; do $PY -I $T2I h3 2560 720 $s wide_s$s "$REEF" --out $here/h3; done
echo DONE
