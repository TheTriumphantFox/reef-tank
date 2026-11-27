#!/usr/bin/env bash
# Close-up foreground coral pieces for the front layer (hm 2026-11-25: "background in layers so fish can swim in between").
# Rendered on pure white so make_sample.py can cut them out the same way as the fish.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T2I=~/Projects/Tests/image-generation/2026-11-24/h3-flux3/t2i.py
PY=~/AI/ComfyUI/.venv-cu126/bin/python
A="Studio photograph of a single tall living coral outcrop from a tropical reef: a rock base covered in branching staghorn and table corals with one purple sea fan rising from it, natural colors, sharp detail, the whole outcrop visible from its flat bottom to the tips of its highest branches with empty margin above and to the sides, isolated on a plain pure white background, no shadow, no water, no fish, no text."
B="Studio photograph of a low wide cluster of living reef corals on a rock: brain coral, plate coral, finger corals and a small pink anemone, natural colors, sharp detail, the whole cluster visible with a flat bottom edge and empty margin above and to the sides, isolated on a plain pure white background, no shadow, no water, no fish, no text."
for s in 1 2 3; do $PY -I $T2I h3 1024 1024 $s front_tall_s$s "$A" --out $here/h3; done
for s in 1 2 3; do $PY -I $T2I h3 1344 768 $s front_low_s$s "$B" --out $here/h3; done
echo DONE
