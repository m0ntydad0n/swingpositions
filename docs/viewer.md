# The viewer

`swingpositions viewer` turns one or more `analyze` results and their videos into a static web site for
reviewing every swing: a frame-accurate player with the ten positions marked, a gallery of each position
across all swings, tempo charts, a side-by-side compare view and an About page. You can move any position
the analyzer got wrong; corrections stay in your browser (localStorage) and can be exported and imported
as JSON.

![Swing page, desktop](images/swing-desktop-1440.png)

## Build a site

```sh
swingpositions analyze swing_01.mp4 --out swing_01.json
swingpositions analyze swing_02.mov --out swing_02.json
swingpositions viewer swing_01.json swing_02.json --video swing_01.mp4 --video swing_02.mov --out site/
swingpositions viewer --out site/ --serve 8000        # preview at http://127.0.0.1:8000/
```

Give one `--video` per result, in the same order. Without `--video`, each result's `video.name` is looked
up next to the result file. Building and serving can be combined (`... --out site/ --serve 8000`).

| option | default | meaning |
|---|---|---|
| `--out DIR` | required | output directory; `media/` and `stills/` inside it are replaced on every build |
| `--serve PORT` | off | serve DIR on `127.0.0.1:PORT` after building (HTTP Range support, no caching) |
| `--demo` | off | build the synthetic demo instead (see below) |
| `--title TEXT` | `Swing positions` | site title |
| `--intro TEXT` | none | one line shown under the title |
| `--back-link URL=LABEL` | none | link back to a parent site in the header and footer; relative or `http(s)` URLs only |
| `--accuracy bundled\|none\|ROWS.json` | `bundled` | the About page's accuracy table: the bundled parameters' leave-one-swing-out figures, nothing, or the rows written by `swingpositions evaluate --out ROWS.json` (use this when you analysed with your own `--params`) |
| `--reference LABELS.json` | none | a person's picks, shown next to the analyzer's on each swing page ([labels format](labels.md); keys are the viewer's swing ids, frames count from the start of the original video) |
| `--reference-label TEXT` | `Reference pick` | what to call those picks |
| `--ffmpeg PATH\|auto\|none` | `auto` | ffmpeg binary; `auto` uses `$SWINGPOSITIONS_FFMPEG` or `ffmpeg` on PATH; `none` copies videos unchanged |
| `--width N` | `432` | clip width in pixels when re-encoding |

Swing ids are the video's file name without extension (letters, digits, `-` and `_`; anything else becomes
`-`), plus `-<swing index>` when one video holds several swings, plus `-2`, `-3` ... if two videos share a
name. They appear in URLs (`#/swing/<id>/P4`) and in corrections files.

### Media: with and without ffmpeg

With ffmpeg on PATH (recommended), every swing is cut to its own clip: from half a real second before P1
(or the earliest reference pick) to half a second after P10, within the swing's analysed range. The clip is
cropped to a 3:4 box around the golfer (the result's `crop`), scaled to `--width`, and encoded as H.264
(`yuv420p`, CRF 23, a keyframe every 6 frames, no B-frames, `+faststart`), so stepping frame by frame and
seeking are exact. Every stored frame is kept and placed on a 30 fps timeline: a 120 fps slow-motion clip
plays 4x slower than real time, exactly like a phone's slow-motion export. Event frames in `data.json` are
then counted from the clip's first frame; `video_frame` keeps the original index.

Without ffmpeg the original file is copied unchanged (one copy per video) and a warning is printed. It plays
only if the browser can decode it (H.264 MP4 is safest; HEVC `.mov` files often do not play in Chrome or
Firefox), frame stepping is only as exact as the file's keyframe spacing allows, and the timeline is the
file's own frame rate.

Stills (one 360x480 JPEG per position per swing) are always taken from the original video with OpenCV.

## The site

Plain HTML, CSS and ES modules; no framework, no CDN, no network calls beyond its own files. A strict
Content-Security-Policy (`default-src 'self'`) is set in `index.html`, the page asks search engines not to
index it, and the DOM is built with `textContent` only. Any static host works; open it over HTTP (browsers
block `fetch` and ES modules from `file://`). Seeking in video needs a server that answers HTTP Range
requests with 206, which every common static host and `--serve` do.

| route | view |
|---|---|
| `#/` | all swings: ratio, backswing, downswing; filter by slow motion / real time; sort |
| `#/swing/<id>/P4` | one swing: player with position ticks, P1-P10 chips, cue and confidence per position, reference pick if any, tempo, set/reset correction |
| `#/gallery/P7` | one position across every swing (stills at the analyzer's frame) |
| `#/tempo` | plain-language tempo reading, ratio strip and backswing-vs-downswing scatter, table |
| `#/compare/<a>/<b>/P4` | two swings side by side, synced by position; play runs both at the same real-world speed |
| `#/about` | what P1-P10 mean, how the analyzer finds them, the accuracy table from `data.json`, limits |

Keys on a swing page: `1`-`9` and `0` jump to P1-P10, arrows step one frame (Shift: ten), Space plays or
pauses, `S` sets the selected position to the current frame.

### Frame and time rules

- Media frame `f` is on screen during `[f/fps, (f+1)/fps)` of the clip's timeline (`timeline_fps`). To show
  frame `f` the player seeks to `(f + 0.5) / fps`; the current frame is `floor(t * fps + 1e-6)`.
- `requestVideoFrameCallback` is used when the browser has it. Its `mediaTime` is the frame's start rounded
  to whole microseconds, which can land just under `f/fps`, so it is converted with `round`, not `floor`.
- Real seconds between frames `a` and `b` are `(b - a) / capture_fps`.
- Compare plays both clips at the same real-world speed: the clip that is slowed down more plays at the
  chosen speed and the other one is slowed to match (a real-time clip next to a 120 fps one on the same
  timeline plays at a quarter of the rate).

### Corrections

Moving a position saves it under the localStorage key `swing-positions:corrections:<swing id>`; tempo and
every view update from the corrected frames. Export writes

```json
{ "kind": "swing-positions-corrections", "version": 1, "exported": "2026-01-01T12:00:00.000Z",
  "corrections": { "<swing id>": { "P4": 150 } } }
```

Import accepts that file or a bare `{ "<swing id>": { "P4": 150 } }` map. A file with an unknown swing id,
a key that is not `P1`-`P10`, or a frame that is not a whole number inside the clip is rejected as a whole,
with a message saying what is wrong. Frames are clip frames (the numbers the player shows).

## The demo

```sh
swingpositions viewer --demo --out demo-site/ --serve 8000
```

builds the site from synthetic swings only; it contains no real footage. For each demo video,
`swingpositions.synthetic` generates a pose and club track with planted positions, the real analyzer runs
on that track (not on pixels), and the same track is drawn with OpenCV as a stick figure with a club. Six
videos, seven swings: three at 120 fps and one at 240 fps (stored on a 30 fps timeline, like a phone's
flattened slow-motion export), one at 30 fps, and one 30 fps video holding two swings. The planted positions
are attached as the `reference` ("Planted (synthetic truth)"). P1 and P10 sit a few frames off the planted
frames because the bundled parameters carry fitted offsets for those judgement positions.

## Customising

- Colours: the tokens at the top of `app.css` (`--ink-strong`, `--accent`, `--bg`, ...).
- Font: Barlow (SIL Open Font License 1.1, licence text in `fonts/OFL.txt`); remove the `@font-face`
  rules to fall back to the system font.
- Everything the pages show comes from `data.json` ([schema](viewer-data.md)), so you can also generate
  it yourself and drop it next to the static files.
