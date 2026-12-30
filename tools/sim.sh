#!/usr/bin/env bash
# Throwaway simulator run of the Reef Tank: copies channel/, adds a Main() (the simulator only
# starts Main), optionally shifts the whole tank left by SHIFT px (via the drift) so the far end of
# the reef is on screen, and takes Ctrl+S snapshots at the given seconds.
#   tools/sim.sh OUTDIR SHIFT t1 t2 ...   (needs brs-cli in ~/.local/share/brs-sim)
#   env JELLY_SOON=1: the jelly swarm in at once; TURN_SLOW=1: every mid fish turns back early, slowly
set -uo pipefail
out=$1; shift; sh=$1; shift
R=$(cd "$(dirname "$0")/.." && pwd)
w=$R/build/sim_work; rm -rf "$w"; mkdir -p "$w" "$out"; cp -r "$R/channel" "$w/"
printf 'sub Main()\n    RunScreenSaver()\nend sub\n' > "$w/channel/source/sim_main.brs"
python3 - "$w/channel/data/tank.json" "$sh" <<'PY'
import json,sys
p=sys.argv[1]; t=json.load(open(p)); s=int(sys.argv[2])
if s: t["drift"]["points"]=[[-s,0]]*5
import os
if os.environ.get("TURN_SLOW"):           # test only: every mid fish turns back early in its pass, slowly
    for f in t["fish"]:
        if "turn" in f:
            f["turn"].update(chance=1.0, time=6.0, at=[0.08, 0.12])
if os.environ.get("JELLY_SOON"):          # test only: the swarm in at once, from just off the screen edges
    t["cameo_soon"]=True
    for f in t["fish"]:
        if f["mode"]=="swarm":
            f["span"]=[-40,1960]; f["cloud"]=0; f["stagger"]=1
json.dump(t,open(p,"w"))
PY
(cd "$w/channel" && zip -qr ../tank.zip .)
cli=$HOME/.local/share/brs-sim/node_modules/.bin/brs-cli
{
  prev=0
  for t in "$@"; do
    sleep $(python3 -c "print($t-$prev)"); prev=$t
    printf '\x13'; sleep 0.8
    [ -f "$w/snap.png" ] && mv "$w/snap.png" "$out/t$t.png"
  done
  sleep 0.5; printf '\x03'
} | (cd "$w" && timeout 120 script -qfc "$cli -d -s snap.png -l sim.log tank.zip" /dev/null) > "$out/console.txt" 2>&1
cp "$w/sim.log" "$out/" 2>/dev/null
ls "$out"
