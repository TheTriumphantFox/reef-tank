#!/usr/bin/env bash
# screenshots from Francis every $2 seconds, $1 times, into $3 (only while the screensaver runs)
# usage: bash tools/shots.sh 18 8 build/some-dir
set -uo pipefail
source "$HOME/.config/roku/francis.env"
auth=(--digest -u "rokudev:$ROKU_PASS")
for i in $(seq 1 "$1"); do
    page=$(curl -sS -m 15 "${auth[@]}" -F "mysubmit=Screenshot" -F "archive=" "http://$ROKU_IP/plugin_inspect")
    img=$(echo "$page" | grep -oE 'pkgs/dev\.(jpg|png)[^"]*' | head -1)
    [[ -n $img ]] && curl -sS -m 15 "${auth[@]}" "http://$ROKU_IP/$img" -o "$3/$(TZ=America/New_York date +%H%M%S).jpg"
    sleep "$2"
done
