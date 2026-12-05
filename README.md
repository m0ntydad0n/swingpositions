# swingpositions

![A golfer at the top of the backswing, seen down the line at golden hour, with a faint trail of the downswing](https://raw.githubusercontent.com/m0ntydad0n/swingpositions/main/docs/images/hero.jpg)

[![ci](https://github.com/m0ntydad0n/swingpositions/actions/workflows/ci.yml/badge.svg)](https://github.com/m0ntydad0n/swingpositions/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/swingpositions)](https://pypi.org/project/swingpositions/)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)

Find the ten golf swing **P-positions** (P1 address to P10 finish) and your **tempo** in a down-the-line
swing video. Runs locally on your own computer: pose estimation with Google's MediaPipe, a club tracker
built from moving pixels, and readable cues for each position that you can refit to your own swings.

```sh
pip install swingpositions
swingpositions analyze my_swing.mov --out result.json --stills stills/
```

```
swing 1 (120 fps, downswing-length): P1=97 P2=165 P3=191 P4=224 P5=237 P6=243 P7=252 P8=257 P9=271 P10=332 | backswing 1.06s downswing 0.23s ratio 4.5:1
```

(Output for the bundled synthetic example swing; see [docs/output-schema.md](docs/output-schema.md).)

Then review every swing frame by frame in a static web viewer and fix any position by hand:

```sh
swingpositions viewer result.json --video my_swing.mov --out site/ --serve 8000
```

> Status: 0.3.0. Right-handed golfers, down-the-line camera only.

## Use it with your AI agent

Paste this into Claude Code, Cursor, Gemini CLI, Codex or any agent that can run commands on your computer:

```text
Install swingpositions and help me analyze my golf swing videos.
```

The agent runs `swingpositions doctor`, asks you at most three questions (where your videos are, how they were
filmed, whether you have a coach), runs `swingpositions quickstart` and explains the result. Without videos it shows
you the three example swings first. Everything still runs locally. The agent instructions are in
[docs/agent-guide.md](docs/agent-guide.md) (also `swingpositions guide` and [llms.txt](llms.txt)); to give your agent
the skills up front:

```sh
npx skills add m0ntydad0n/swingpositions                         # Agent Skills, for most coding agents
claude plugin marketplace add m0ntydad0n/swingpositions && claude plugin install swingpositions@swingpositions
gemini extensions install https://github.com/m0ntydad0n/swingpositions
git clone https://github.com/m0ntydad0n/swingpositions ~/.cursor/plugins/local/swingpositions   # Cursor
```

The plugins add the two skills (`swing-positions`, `swing-coach`) and a local MCP server, which needs
`pip install "swingpositions[mcp]"` (`swingpositions mcp`; tools: doctor, analyze_video, coach, build_viewer,
explain_position, quickstart). Inside Claude Code: `/plugin install swingpositions --marketplace m0ntydad0n/swingpositions`.

## What P1-P10 are

The P-system splits the swing into ten checkpoints that coaches use to compare positions frame by frame:

![The ten P-positions drawn on one golfer, down-the-line view: P1 address through P10 finish](https://raw.githubusercontent.com/m0ntydad0n/swingpositions/main/docs/images/p-positions.jpg)

<sub>Illustrations were made with an image model, using real swing frames as pose guides, and checked position by position. They are not analyzer output; the viewer screenshots further down are.</sub>

| | position | what it looks like |
|---|---|---|
| P1 | Address | set up and still, just before the club starts back |
| P2 | Shaft parallel, backswing | club shaft parallel to the ground, pointing along the target line |
| P3 | Lead arm parallel, backswing | lead (left) arm parallel to the ground |
| P4 | Top | the club changes direction |
| P5 | Lead arm parallel, downswing | lead arm parallel to the ground again on the way down |
| P6 | Shaft parallel, downswing | shaft parallel to the ground before impact |
| P7 | Impact | club meets ball |
| P8 | Shaft parallel, follow-through | shaft parallel to the ground after impact |
| P9 | Trail arm parallel, follow-through | trail (right) arm parallel to the ground |
| P10 | Finish | body and club at rest |

## How it works

1. **Tracking** (`tracking.py`). A golfer crop box is found from a few sample frames, then every frame of
   the crop goes through the MediaPipe Pose Landmarker (heavy model) in video mode, giving 33 body landmarks
   and a person mask. The club shaft is too thin and fast for a pose model, so it is read from pixels that
   changed against both neighbouring frames, outside the person mask, in a ring around the hands: the
   strongest ray from the grip is the shaft, and its far end is the clubhead.
2. **Features** (`features.py`). Hand height and position are measured in *torso lengths* (shoulder centre
   to hip centre at address), so the numbers do not depend on how far away the camera is.
3. **Cues** (`analyzer.py`), one per position:

   | | cue | fallback |
   |---|---|---|
   | P1 | walking back from P2, the first frame where the hands were at rest | first frame (flagged `address_before_clip`) |
   | P2 | the clubhead passes the height of the hands on the way up (a short gap while the shaft points straight at the camera is bridged) | hands rise through the fitted P2 hand height |
   | P3 | the lead wrist rises to lead-shoulder height | 30 frames (at 120 fps) before the top |
   | P4 | the middle of the pause of the hands at the top | - |
   | P5 | the hands drop through the fitted lead-arm-parallel hand height | halfway from top to impact |
   | P6 | the clubhead passes hand height on the way down | hands drop through the fitted P6 hand height |
   | P7 | the lowest point of the hands after the top (sub-frame) | - |
   | P8 | the clubhead passes hand height after impact | hands rise through the fitted P8 hand height |
   | P9 | the shaft points well up in the follow-through (clubhead about 1.15 torso lengths above the hands) | trail wrist rises to trail-shoulder height |
   | P10 | the hands come to rest after the follow-through | last frame (flagged `finish_after_clip`) |

   Each cue has a fitted frame offset (bias) and the hand-height thresholds are fitted too
   (`src/swingpositions/data/default_params.json`); see [Fit your own parameters](#fit-your-own-parameters).
   Every event in the output says which cue placed it, with a confidence.
4. **Slow motion** (`video.py`). Phone slow motion is usually exported "flattened": every frame is kept but
   the file plays at 30 fps. The analyzer needs the real capture rate, so it measures the downswing (top of
   the hands to their lowest point) in stored frames: under 15 frames at 30 fps is real time, under 45 is
   120 fps slow motion, longer is 240 fps. Files whose container says 100 fps or more are taken at their
   word. **Pass `--capture-fps 120` (or 240, 60, 30) whenever you know the answer**, especially for 240 fps,
   where unusually fast or slow swings overlap with 120 fps ones. All times in the output are real seconds.
5. **Several swings in one video.** Every high-hands-then-fast-drop pattern is a candidate; the hands coming
   down slowly after a finish do not count, and two swings must be at least 3 real seconds apart. Each
   swing is analysed on its own window (impact plus or minus 3 seconds).

## Filming guide

- **Down the line**: camera behind the golfer, looking along the target line (through the hands toward
  the target).
- **Camera at about hand height**, on a tripod or a stand, not hand-held.
- **Whole body and the whole club in frame for the entire swing**, including the club at the top and at the
  finish. Leave room above the head.
- **Slow motion recommended** (120 or 240 fps). Real-time 30 fps works, but every frame is 33 ms, so
  positions are only as precise as that.
- Start recording before you address the ball and stop after you have held your finish, so P1 and P10 are
  inside the clip.
- Good light and a background that does not move (other golfers swinging behind you confuse the club
  tracker).

## Install

Python 3.10 or newer. MediaPipe and OpenCV are installed as dependencies.

```sh
pip install swingpositions
swingpositions model download     # optional: otherwise the model downloads on first use
```

Or the latest code from GitHub: `pip install git+https://github.com/m0ntydad0n/swingpositions`.

The MediaPipe pose model (about 30 MB) is not part of this package. It is fetched from Google's official
model storage on first use, checked against a pinned SHA-256 and kept in `~/.cache/swingpositions`
(`SWINGPOSITIONS_CACHE` to change the directory, `SWINGPOSITIONS_MODEL` to use a file you already have).

## Usage

```sh
swingpositions guide                             # instructions for AI agents (onboarding, explanations, JSON)
swingpositions doctor [--json] [--fix]           # is this machine ready? (ok / warn / fail, one-line fixes)
swingpositions quickstart VIDEO [VIDEO ...] [--coach coach.json] [--out DIR] [--serve PORT] [--json]
swingpositions quickstart --example              # the three example swings, end to end
swingpositions explain [P1..P10|tempo|confidence|video-limits|filming]
swingpositions analyze VIDEO [--capture-fps N] [--out result.json] [--stills DIR] [--json]
                             [--params my_params.json] [--save-track swing.npz]
swingpositions track VIDEO --out swing.npz        # pose + club only, for refitting
swingpositions fit LABELS.json TRACKS_DIR [--out my_params.json]
swingpositions evaluate LABELS.json TRACKS_DIR [--params my_params.json] [--out rows.json]
swingpositions model download|path
swingpositions viewer RESULT.json [RESULT2.json ...] --video VIDEO [--video VIDEO2 ...] --out DIR [--serve PORT]
swingpositions viewer --demo --out DIR [--serve PORT]
```

- `quickstart` runs `analyze`, `coach` and `viewer` on all your videos in one go and writes everything to one
  folder (default `./swingpositions-results`): `results/`, `coach/`, `site/` and `summary.json`. With `--json` it
  prints a summary for scripts and agents; exit codes are 0 ok, 1 error, 2 invalid input, 3 no swing found,
  4 setup not ready, 5 download failed ([docs/agent-guide.md](docs/agent-guide.md)).
- `analyze` also accepts a saved `.npz` track instead of a video, which skips pose estimation.
- `--stills DIR` writes one JPEG per position per swing (`swing1_P1.jpg` ...), cropped around the golfer.
- The result JSON is documented in [docs/output-schema.md](docs/output-schema.md): for each swing, ten events
  with `frame`, `time_s` (real seconds), `video_time_s` (playback position), `cue` and `confidence`;
  `tempo` (backswing, downswing, ratio, takeaway, transition, delivery, release in real seconds); and
  `flags` for an address or finish that falls outside the clip.

From Python:

```python
from swingpositions.tracking import track_video
from swingpositions.analyzer import analyze_video_track

track = track_video("my_swing.mov")
capture_fps, source, swings = analyze_video_track(track)
for swing in swings:
    print([(e["p"], e["frame"], e["time_s"]) for e in swing["events"]], swing["tempo"]["ratio"])
```

## Accuracy

**Evaluated on 48 swings from one golfer, one camera setup** (a phone filming down the line at a driving
range; 33 swings in 120 fps slow motion and 15 in real-time 30 fps). Each swing was predicted with
parameters fitted on the other 47 only (leave-one-swing-out), so these are out-of-sample numbers. The
bundled default parameters are the fit on all 48.

Reference labels are positions the golfer marked or corrected by hand. Numbers are the error in frames;
at 120 fps a frame is 8.3 ms.

**Slow motion, 120 fps, golfer-marked labels**

| | n | mean abs error (frames) | within 1 | within 2 | within 3 |
|---|---:|---:|---:|---:|---:|
| P1 | 2 | 2.50 | 0% | 50% | 100% |
| P2 | 19 | 0.84 | 89% | 100% | 100% |
| P3 | 16 | 1.81 | 56% | 69% | 88% |
| P4 | 14 | 1.43 | 50% | 93% | 100% |
| P5 | 12 | 0.50 | 100% | 100% | 100% |
| P6 | 10 | 0.20 | 100% | 100% | 100% |
| P7 | 9 | 0.33 | 100% | 100% | 100% |
| P8 | 6 | 1.17 | 83% | 83% | 83% |
| P9 | 3 | 2.67 | 67% | 67% | 67% |
| P10 | 3 | 16.67 | 33% | 33% | 33% |

**Real time, 30 fps, golfer-marked labels** (a frame is 33 ms; very few labels): P1-P3, P6, P8 and P9 were
exact on every labelled swing (n = 2 to 4 each); mean error was 0.50 frames for P4, 1.00 for P5 and P7, and
6.5 frames for P10 (n = 2).

A second, weaker reference set (positions from an earlier assisted labelling pass that the golfer did not
correct) gives, at 120 fps: P2 3.71 frames mean error (n = 14), P3 2.41 (17), P4 2.68 (19), P5 1.14 (21),
P6 0.75 (4), P7 0.75 (24), P10 11.1 (18).

Read these honestly:

- One golfer, one camera, one session. Your swing, camera height and lighting will differ. Refit on a few
  of your own swings if the results look consistently early or late.
- Several positions have very few labels (P1, P9, P10 in particular), so their numbers are rough.
- **P10 is the weakest position**: "the finish" is a judgement call (when exactly is the golfer at rest?),
  and the "hands at rest" rule disagrees with a human by 11-17 frames at 120 fps on average. P1 is the
  same kind of judgement but was closer here.

## Limits

- **Right-handed golfers only.** Lead/trail sides are hard-coded (left = lead).
- **Down-the-line view only.** Face-on video is not supported.
- **2D.** Everything is measured in the image plane; "parallel to the ground" is approximated by heights
  in the picture, which depends on the camera being roughly at hand height and behind the hands.
- **P1 and P10 are judgement positions** and the least precise (see above).
- The club tracker needs a fairly still background and the club visible against it.
- Slow-motion detection can mistake 240 fps for 120 fps on unusual swings; pass `--capture-fps`.

## Fit your own parameters

Label a handful of your own swings (frame numbers of the positions you are sure about), then:

```sh
swingpositions track swing_01.mp4 --out tracks/swing_01.npz     # once per swing
swingpositions fit labels.json tracks/ --out my_params.json
swingpositions evaluate labels.json tracks/                     # leave-one-swing-out accuracy
swingpositions analyze new_swing.mp4 --params my_params.json
```

The labels format and what fitting does are described in [docs/labels.md](docs/labels.md).

## Viewer

`swingpositions viewer` builds a self-contained static site from your results and videos: a frame-accurate
player with the ten positions marked, a gallery of one position across all swings, tempo charts, a
side-by-side compare view, and an About page with the accuracy table. Move any position the analyzer got
wrong; corrections stay in your browser and can be exported and imported as JSON.

```sh
swingpositions viewer swing_01.json swing_02.json --video swing_01.mp4 --video swing_02.mov --out site/
swingpositions viewer --out site/ --serve 8000          # preview on http://127.0.0.1:8000/
swingpositions viewer --demo --out demo-site/ --serve 8000   # synthetic demo, no video needed
```

### Try it on real swings

[`examples/`](examples/) has three real down-the-line swings (two irons and a driver, iPhone slow motion,
120 fps) with the analyzer's results next to them. Build the viewer from them in one go:

```sh
git clone https://github.com/m0ntydad0n/swingpositions && cd swingpositions
swingpositions viewer examples/swing-1.json examples/swing-2.json examples/swing-3.json \
  --video examples/swing-1.mp4 --video examples/swing-2.mp4 --video examples/swing-3.mp4 \
  --out example-site/ --serve 8000
```

![Swing page at 1440 px: the player with position ticks, P1-P10 chips, the selected position's cue, confidence and reference pick, and the swing's tempo](https://raw.githubusercontent.com/m0ntydad0n/swingpositions/main/docs/images/swing-desktop-1440.png)

<img alt="Gallery of P7 (impact) across the three example swings on a 390 px phone screen" src="https://raw.githubusercontent.com/m0ntydad0n/swingpositions/main/docs/images/gallery-phone-390.png" width="300">

(Screenshots of the viewer built from the three example swings in [`examples/`](examples/), exactly as
`swingpositions analyze` and `swingpositions viewer` produce them.)

With ffmpeg on PATH each swing is cut to its own short H.264 clip (keyframe every 6 frames, every stored
frame kept on a 30 fps timeline) so stepping frame by frame is exact; without ffmpeg the videos are copied
as they are, with a warning. The site is plain HTML, CSS and ES modules with a strict Content-Security-Policy
and no network calls, so any static host works. Options, routes, keys and the corrections file:
[docs/viewer.md](docs/viewer.md); the `data.json` it reads: [docs/viewer-data.md](docs/viewer-data.md).

## Coach Brain

`swingpositions coach` turns analysed swings into a short coaching read: at most one thing to work on, what is
already working, drills from named coaches and TPI with links, and what video cannot tell you. It compares your
numbers with research ranges and, if you build one with `swingpositions baseline`, with your own normal swing.
Add your coach's profile (`--coach`) and the read follows their focus; without one it names no coach and says a
qualified coach should decide. It organises evidence; it does not replace a coach.

```sh
swingpositions coach examples/swing-1.json examples/swing-2.json examples/swing-3.json --out coach/
swingpositions viewer examples/swing-*.json --coach-report coach/coach_report.json --out example-site/ --serve 8000
```

Output for the three example swings: [examples/coach/READOUT.md](examples/coach/READOUT.md). Profiles, baseline,
what it measures and its limits: [docs/coach-brain.md](docs/coach-brain.md).

## Development

```sh
pip install -e ".[dev]"
pytest          # synthetic data only, no video, no network
ruff check .
node --test tests/viewer/*.test.mjs     # viewer logic (Node 22+, no dependencies)
python tests/viewer/make_fixture.py     # refresh the node tests' data.json after analyzer changes
node scripts/screenshots.mjs --base http://127.0.0.1:8000/ --out docs/images   # needs Chrome and a served demo
```

Releases: [docs/RELEASING.md](docs/RELEASING.md).

Tests never touch a real video or the network: `swingpositions.synthetic` builds parametric swings
(hands rise, pause at the top, drop fast, rise to a held finish, with landmark noise, pose glitches and
short club dropouts) with planted P-positions, and the tests check that the analyzer finds them.

## Credits and licence

- Licensed under the [Apache License 2.0](LICENSE).
- Pose estimation by [MediaPipe](https://github.com/google-ai-edge/mediapipe) (Apache-2.0), using the
  Pose Landmarker heavy model. The model file is downloaded from Google and is subject to Google's terms
  and model card: <https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker>.
- Video decoding and image processing by [OpenCV](https://opencv.org) (Apache-2.0).
- The viewer uses the [Barlow](https://github.com/jpt/barlow) typeface (SIL Open Font License 1.1, licence
  shipped next to the font files).
