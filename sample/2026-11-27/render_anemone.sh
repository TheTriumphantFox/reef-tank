#!/usr/bin/env bash
# The new clownfish anemone for Reef Tank v2.3.0 (v3 step 3, 2026-11-27): fuller than the one in the
# reef panorama, so the clowns can nestle in it. Same white-background recipe as the 2026-11-25 cast.
# Needs ComfyUI up on :8188 (serve.sh fp32). 4 seeds of one prompt.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T2I=~/Projects/Tests/image-generation/2026-11-24/h3-flux3/t2i.py
PY=~/AI/ComfyUI/.venv-cu126/bin/python
P="Studio photograph of a single large magnificent sea anemone (Heteractis magnifica), the kind clownfish live in, seen from the side and slightly above: a short thick pale pink column on a flat foot, topped by a full, wide, dense crown of hundreds of long finger-like tentacles in vivid magenta-pink with paler tips, tentacles spilling outward and drooping over the sides, crown about twice as wide as it is tall, the whole anemone visible with empty margin all around it, sharp focus, realistic texture, soft even lighting, isolated on a plain pure white background, no shadow, no water, no rock, no fish, no other objects, no text."
for s in 1 2 3 4; do $PY -I $T2I h3 1344 768 $s anemone_s$s "$P" --out $here/h3; done
echo DONE
