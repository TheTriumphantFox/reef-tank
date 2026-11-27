#!/usr/bin/env bash
# Zip the Reef Tank and install it on a Roku that is in developer mode, then save a screenshot.
#
#   tools/deploy.sh            # Francis (the Roku Ultra); the screenshot only works while the
#                              # screensaver is running (it is not an app since v2.1.1)
#   tools/deploy.sh frank      # any Roku with a ~/.config/roku/<name>.env file
#
# ~/.config/roku/<name>.env holds two lines (chmod 600):
#   ROKU_IP=192.168.1.50
#   ROKU_PASS=<the developer password set on the Roku>
set -euo pipefail

name=${1:-francis}
env_file="$HOME/.config/roku/$name.env"
[[ -r $env_file ]] || { echo "missing $env_file (see the top of this script)"; exit 1; }
# shellcheck disable=SC1090
source "$env_file"

root=$(cd "$(dirname "$0")/.." && pwd)
build="$root/build"
zipfile="$build/reef-tank.zip"
mkdir -p "$build"
rm -f "$zipfile"
(cd "$root/channel" && zip -qr -9 "$zipfile" manifest source components images data)
echo "built $(du -h "$zipfile" | cut -f1) $zipfile"

auth=(--digest -u "rokudev:$ROKU_PASS")
reply=$(curl -sS "${auth[@]}" -F "mysubmit=Install" -F "archive=@$zipfile" "http://$ROKU_IP/plugin_install")
echo "$reply" | grep -oE 'Install Success|Identical to previous version|Install Failure[^<]*|Failed[^<]*' | head -3 || true

sleep 6   # let the tank start and the fish spread out before the picture
page=$(curl -sS "${auth[@]}" -F "mysubmit=Screenshot" -F "archive=" "http://$ROKU_IP/plugin_inspect")
img=$(echo "$page" | grep -oE 'pkgs/dev\.(jpg|png)[^"]*' | head -1)  || true   # none while a screensaver isn't running
if [[ -n $img ]]; then
    out="$build/roku-screen-$(date +%Y%m%d-%H%M%S).${img#pkgs/dev.}"
    out=${out%%\?*}
    curl -sS "${auth[@]}" "http://$ROKU_IP/$img" -o "$out"
    echo "screenshot $out"
else
    echo "no screenshot link found on the Roku's page"
fi
