#!/usr/bin/env bash
# Chromis re-roll (hm 2026-11-25): the first prompt drew silvery snappers. Name it as a damselfish,
# describe the deep oval body and the green-blue sheen, and rule out the silver look.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T2I=~/Projects/Tests/image-generation/2026-11-24/h3-flux3/t2i.py
PY=~/AI/ComfyUI/.venv-cu126/bin/python
P="Studio photograph of a single blue-green chromis damselfish (Chromis viridis), a small reef damselfish with a short deep oval body, small mouth, large dark eye, and a deeply forked tail; the whole body glows iridescent apple-green shading into pale turquoise blue, with faintly translucent fins. Not silver, not a snapper. In perfect side profile facing left, the whole fish visible from snout to the tips of the tail with empty margin all around it, sharp focus, realistic scales, soft even lighting, isolated on a plain pure white background, no shadow, no water, no other objects, no text."
for s in 11 12 13 14; do $PY -I $T2I h3 1344 768 $s chromis2_s$s "$P" --out $here/h3; done
echo DONE
