# Reef Tank

A photo-real coral reef aquarium screensaver for Roku, with tank lights that dim at night.

The reef is twice the screen's width and the view pans slowly across it and back every 3 minutes.
The reef, close-up corals and every animal were painted with H3-Image on cachy (ComfyUI), then cut
out and animated in code: fish swim curved paths with a 16-frame tail beat, growing and shrinking a
little as they come nearer and go farther, tilting with their path and now and then turning back
mid-reef (v2.2, 2026-11-27); fish far away slip behind the coral towers, near fish pass behind the front corals, and sunbeams light the fish as they swim through.

- `art/make_photo.py` builds every image in `channel/images/` and writes `channel/data/tank.json`
  (layout, fish, speeds, dimming) from the renders in `art/photo_src/`. `art/photokit.py` holds the
  image tools (cut-outs, swim cycles, reef cut-out, light textures, the turtle's stroke math).
  Run with cachy's `python3`.
- The turtle is a puppet (v2.1, 2026-11-27): `art/turtle_parts.py` holds hand masks for its two
  front flippers and their shoulder pivots; `art/turtle_inpaint.py` fills the shell under the near
  flipper with LaMa (run with ComfyUI's python on GPU 0). On the Roku the flippers turn about their
  shoulders, the body lifts and surges on each downstroke, all by one Animation per pass.
- `channel/` is the Roku screensaver: `manifest`, `source/main.brs`, `components/AquariumScene.*`.
  Since v2.1.1 it is a pure screensaver, as Roku's screensaver doc requires: no `title=` in the
  manifest and no `Main()`, so it is listed under Settings > Theme > Screensavers and can no longer
  be opened as an app. Its debug console is port 8087.
- Six pieces of the reef sway in the current (v2.3, 2026-11-27): a small pink anemone, four sea fans
  and the clownfish's anemone. `art/coral_parts.py` holds their outlines, feet, bends and what stands
  in front of them, in reef-plate pixels; `art/reef_inpaint.py` fills the reef photo behind them with
  LaMa (ComfyUI's python, GPU 0), so where a piece moves off its spot the reef shows, not a copy of
  it. `make_photo.py` cuts each piece from the original photo (a colour matte against the filled
  plate keeps the fans' lace see-through), splits the tall fans at a bend so the top trails the base,
  and redraws the rock in front. The clownfish's anemone is a new H3 render
  (`art/photo_src/anemone.png`, coloured to match the old one) drawn twice: whole behind the
  clownfish, and its lower front tentacles again in front of them, so they nestle in. The numbers
  are `SWAY` and `SWAY_PIECES` in `make_photo.py`; `photokit.sway_pose` and the scene's `addSway`
  are the same math. `tools/photo_still.py` draws `build/sway_check.jpg` (each piece as photographed,
  then leaning furthest each way).
- Moon jellies drift through in a swarm every few minutes (v2.4, 2026-11-27): one H3 render on
  black (`art/photo_src/jelly.png`), keyed by brightness so the bell is see-through, cut at the rim
  into bell and arms. On the Roku each jelly's bell narrows and lengthens as it contracts, the arms
  stretch a moment later, and it glides along its heading after each pulse, sinking a little
  between; one current carries the whole swarm. Six small hazy ones swim behind the reef, three
  larger ones in mid-water. Numbers: `JELLY` in `make_photo.py`; `photokit.jelly_pose` and the
  scene's `planJelly` are the same pulse; `tools/photo_still.py` draws `build/jelly_pulse.jpg`.
- Fish that tilt as they swim (the crossing fish and the school) have left- and right-facing
  pictures, and at a turn-back they narrow to edge-on and swap sets (v2.4.1, 2026-11-27): Francis
  drew a fish that was both mirrored by a negative scale and tilted as the left-facing picture
  turned upside down. The clownfish and the eel never tilt, so they keep mirroring by scale.
  The path, depth, pitch and turn numbers are `SWIM` and `TURN` in `make_photo.py`.
- `tools/photo_still.py` stacks the layers on the computer at three points of the pan, for checking
  placement before a deploy, and draws `build/turtle_stroke.jpg` (the turtle through one stroke).
- Motion can be checked first in the Roku simulator in `~/.local/share/brs-sim` (`brs-cli`; under
  `script`, Ctrl+S saves a screenshot). Its SceneGraph is a beta: animations that end do not start
  again there, though they do on the Roku.
- `tools/deploy.sh [name]` zips `channel/`, installs it on a Roku in developer mode and saves a screenshot
  (only while the screensaver is running).
- `sample/` holds the render and look-test scripts that led here (2026-11-25: the reef, the cast,
  the video tests; 2026-11-27: the new anemone and the moon jelly). Their renders and videos, and
  `archive/` (each earlier version, and the first, drawn tank), are kept locally, not in this
  repository.

## Installing on your Roku
1. Turn on developer mode on the Roku (Home 3x, Up 2x, Right, Left, Right, Left, Right) and set a
   developer password.
2. Make `~/.config/roku/<name>.env` (chmod 600) with two lines: `ROKU_IP=<the Roku's address>` and
   `ROKU_PASS=<the developer password>`.
3. `tools/deploy.sh <name>` zips `channel/` and installs it. Then pick Reef Tank under
   Settings > Theme > Screensavers.

It was built and tested on a Roku Ultra 4800X ("Francis" in the notes and comments).

## The cast
Blue tangs, yellow tangs, royal grammas and copperband butterflyfish cross the reef, distant chromis
high up and a school of ten chromis that moves and turns together; two clownfish live in the swaying pink anemone; a moray hides in a coral tower and slides its head out
(more often at night); a green sea turtle strokes past every few minutes, and a swarm of moon jellies drifts through now and then.
`"cameo_soon": true` in `tank.json` brings the turtle, eel and jellies in within 3 seconds, for testing.

## Dimming
Lights fade out 9 to 10 PM and back in 7 to 8 AM, on the Roku's own clock and time zone.
Change `dimming` in `make_photo.py`; `"force": 1` pins full night, for testing on the TV.

## Limits on a Roku Ultra (measured 2026-11-25 to 2026-11-27)
The package is about 20 MB; v2.4.1 uses about 81 of the Ultra's 240 MB of image memory (v2.0 took
about 7% CPU). Each developer install keeps the previous install's pictures in memory until the
Roku restarts, so restart before installing. Large uploads back to back (66-69 MB) once made the
Roku reboot itself; one upload, then wait. A node that is both mirrored (negative scale) and
rotated draws upside down on it; the simulator does not show this.

## Credits and license
The reef, the animals and the corals were painted with MiniMax H3-Image (in ComfyUI), then cut out
and animated in code; LaMa filled the reef behind the swaying corals. Code and art are under the MIT
License (`LICENSE`).
