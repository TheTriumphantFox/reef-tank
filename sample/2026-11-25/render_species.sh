#!/usr/bin/env bash
# The rest of the Reef Tank cast, photo-real, for cut-out and swim frames (hm 2026-11-25: "make the rest of the fish").
# Same recipe as the blue tang: perfect side profile facing left, whole animal, pure white, no shadow.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T2I=~/Projects/Tests/image-generation/2026-11-24/h3-flux3/t2i.py
PY=~/AI/ComfyUI/.venv-cu126/bin/python
tail=", in perfect side profile facing left, the whole animal visible from snout to the tips of the tail with empty margin all around it, fins spread, sharp focus, realistic skin texture and colors, soft even lighting, isolated on a plain pure white background, no shadow, no water, no other objects, no text."
declare -A P=(
  [clown]="Studio photograph of a single ocellaris clownfish (Amphiprion ocellaris), bright orange with three white bands edged in thin black"
  [yellowtang]="Studio photograph of a single yellow tang (Zebrasoma flavescens), tall oval bright lemon-yellow body with a white spine near the tail"
  [gramma]="Studio photograph of a single royal gramma (Gramma loreto), small slender fish, vivid purple front half fading into bright yellow rear half"
  [butterfly]="Studio photograph of a single copperband butterflyfish (Chelmon rostratus), tall flat disc-shaped body with copper-orange vertical bands edged in black on white, long thin snout, black eyespot on the rear dorsal fin"
  [chromis]="Studio photograph of a single blue-green chromis (Chromis viridis), small fish with an iridescent pale blue-green body and a forked tail"
  [turtle]="Studio photograph of a single green sea turtle (Chelonia mydas) swimming, front flippers spread wide like wings, shell and head clearly visible, natural olive and brown patterned shell and scales"
  [eel]="Studio photograph of a single spotted moray eel (Gymnothorax moringa), long snake-like body stretched out horizontally in a gentle wave, white with dense dark spots, mouth slightly open"
)
for sp in clown yellowtang gramma butterfly chromis turtle eel; do
  for s in 1 2 3; do $PY -I $T2I h3 1344 768 $s ${sp}_s$s "${P[$sp]}$tail" --out $here/h3; done
done
echo DONE
