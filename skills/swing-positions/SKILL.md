---
name: swing-positions
description: Analyze golf swing videos locally with the swingpositions CLI - find the ten P-positions (P1 address to P10 finish) and tempo, build the frame-by-frame review viewer, and explain the results in plain language. Use when someone wants their golf swing analyzed, has down-the-line swing videos, or asks about P-positions, P1-P10, swing tempo or a 3:1 ratio.
license: Apache-2.0
compatibility: Python 3.10+ with pip. Runs on the user's computer; network only for the one-time pose model download (about 30 MB from Google) and the optional example clips (about 16 MB from GitHub).
metadata:
  project: https://github.com/m0ntydad0n/swingpositions
  guide: docs/agent-guide.md
---

# Swing positions: onboard, analyze, explain

Drive the real `swingpositions` CLI. Read the JSON it prints; never invent numbers. The full agent guide
(troubleshooting, JSON shapes, exit codes) is `swingpositions guide`.

## 1. Install and check

```sh
pip install swingpositions          # Python 3.10+; ffmpeg optional (better viewer clips)
swingpositions doctor --json        # every check ok/warn/fail with a one-line "fix"
```

`doctor` exits 0 when nothing fails, 4 when something does: run each failing check's `fix`, then run `doctor` again.
`swingpositions doctor --fix` downloads the pose model now instead of on first use.

## 2. Ask at most three questions

1. Where are your swing videos? (file paths or a folder)
2. Were they filmed down the line (camera behind you, looking at the target) and in slow motion (120 or 240 fps)?
3. Do you have a coach whose current focus should shape the read? (if yes, use the `swing-coach` skill)

## 3a. No videos yet: show what they will get

```sh
swingpositions quickstart --example --json
```

Uses the three example swings (from the clone, else downloaded once from GitHub). Then give the filming guide
(`swingpositions explain filming`): down the line; camera at hand height on a tripod; whole body and club in frame
from address to the held finish; slow motion if possible; good light, nobody swinging behind.

## 3b. With videos

```sh
swingpositions quickstart VIDEO1 VIDEO2 --json                    # add --capture-fps 240 if filmed at 240 fps
swingpositions viewer --out swingpositions-results/site --serve 8000   # run in the background; open http://127.0.0.1:8000/
```

Exit 3 = no swing found in any video (`error.hint` says why). Videos that fail are listed in `skipped`, the rest
still run. Real-time 30 fps works but is less precise.

## 4. Explain the result

From the quickstart JSON (`swings[].tempo`, `swings[].positions`, `coach.headline`, `warnings`):

- **Positions**: P1 address, P2 shaft parallel back, P3 lead arm parallel back, P4 top, P5 lead arm parallel down,
  P6 shaft parallel down, P7 impact, P8 shaft parallel through, P9 trail arm parallel through, P10 finish.
  `swingpositions explain P4` gives what it looks like, how it is found and how precise it is.
- **Tempo**: backswing (P1-P4) / downswing (P4-P7) in real seconds; 3:1 means the backswing takes three times as
  long as the downswing. Tour pros measure about 2.5-3.5:1 with a 0.25-0.31 s downswing. Outside the band is not a
  fault by itself (`swingpositions explain tempo`).
- **Confidence**: a fixed number per cue (0.4-0.9), not a probability. Positions in `low_confidence` should be
  checked in the viewer; the user can move any position there.
- **Limits**: no clubface, path in degrees, strike or ball flight from video; right-handed, down-the-line only.
- If `warnings` mention an inferred frame rate and the tempo looks 2x off, rerun with `--capture-fps`.

## Tested commands

<!-- skill-test: CI runs this block against the example swings -->
```sh
swingpositions guide > agent-guide.md
swingpositions doctor --json --offline
swingpositions quickstart --example --json --out swing-results
swingpositions explain P7
swingpositions explain tempo --json
```
