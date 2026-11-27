#!/usr/bin/env bash
# Photo-real sample for the Reef Tank: H3-Image renders through the ComfyUI on :8188 (serve.sh fp32).
# Seeds are batched per prompt because H3 reloads for each new prompt.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T2I=~/Projects/Tests/image-generation/2026-11-24/h3-flux3/t2i.py
PY=~/AI/ComfyUI/.venv-cu126/bin/python
out=$here/h3
FISH="Studio photograph of a single Pacific blue tang (Paracanthurus hepatus) in perfect side profile facing left, the whole fish visible from snout to the tips of the tail fin with empty margin all around it, dorsal and anal fins spread, sharp focus, realistic skin texture and colors, soft even lighting, isolated on a plain pure white background, no shadow, no water, no other objects, no text."
REEF="Underwater photograph of a tropical coral reef inside a very large aquarium, wide shot at eye level, full-bleed, fills the frame edge to edge. The bottom third is the reef: rounded coral heads, branching corals, purple sea fans, a pink anemone and live rock on pale sand. The top two thirds are open clear blue water with soft sunbeams slanting down from the surface and gentle blue haze in the distance. Calm, natural colors, photographic, no fish, no animals, no divers, no glass, no text."
for s in 1 2 3; do $PY -I $T2I h3 1344 768 $s bluetang_s$s "$FISH" --out $out; done
for s in 1 2 3; do $PY -I $T2I h3 1664 928 $s reef_s$s "$REEF" --out $out; done
echo DONE
