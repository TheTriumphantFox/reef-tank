# Reef Tank

A photo-real coral reef aquarium screensaver for Roku, with tank lights that dim at night.

**[Download the source (ZIP)](https://github.com/TheTriumphantFox/reef-tank/archive/refs/heads/main.zip)**
&nbsp;|&nbsp; [Install steps](#install-it-on-your-roku)
&nbsp;|&nbsp; [How it works](docs/HOW-IT-WORKS.md)

The view pans slowly across a reef twice the width of the screen. Tangs, grammas, butterflyfish and
chromis swim through it, two clownfish live in a swaying anemone, a moray looks out of a coral
tower, and a sea turtle and a swarm of moon jellies pass by every few minutes. The lights fade out
from 9 to 10 PM and back in from 7 to 8 AM, on the Roku's own clock.

## Install it on your Roku

It installs through the Roku's developer mode, from a computer with `bash`, `curl` and `zip`.

1. Turn on developer mode on the Roku (Home 3x, Up 2x, Right, Left, Right, Left, Right) and set a
   developer password.
2. Make `~/.config/roku/<name>.env` (chmod 600) with two lines: `ROKU_IP=<the Roku's address>` and
   `ROKU_PASS=<the developer password>`.
3. Unzip the download and run `tools/deploy.sh <name>` in it. Then pick Reef Tank under
   Settings > Theme > Screensavers.

It was built and tested on a Roku Ultra 4800X ("Francis" in the notes and comments). Restart the
Roku before installing a new version over an old one.

## Credits and license

The reef, the animals and the corals were painted with MiniMax H3-Image (in ComfyUI), then cut out
and animated in code; LaMa filled the reef behind the swaying corals. Code and art are under the
[MIT License](LICENSE).
