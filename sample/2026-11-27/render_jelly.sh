#!/usr/bin/env bash
# Moon jelly for Reef Tank v2.4.0 (v3 step 4, 2026-11-27): on pure black, so the black keys out
# into a see-through bell. Needs ComfyUI up on :8188 (serve.sh fp32). 4 seeds of one prompt.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T2I=~/Projects/Tests/image-generation/2026-11-24/h3-flux3/t2i.py
PY=~/AI/ComfyUI/.venv-cu126/bin/python
P="Underwater photograph of a single moon jellyfish (Aurelia aurita) seen from the side, bell on top and upright, a smooth translucent glassy dome, pale milky white with a faint blue tint, four pale pink horseshoe-shaped rings visible inside the bell, a fine fringe of very short thin hair-like tentacles all around the rim, four short frilly translucent oral arms hanging below the middle of the bell, the whole jellyfish visible with empty margin all around it, softly lit from above, sharp focus, isolated on a plain pure black background, no water particles, no other animals, no text."
for s in 1 2 3 4; do $PY -I $T2I h3 768 1344 $s jelly_s$s "$P" --out $here/h3; done
echo DONE
