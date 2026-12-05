# swingpositions for AI agents

Instructions for an AI agent that installs swingpositions for a user and helps them understand their golf swing.
The installed package prints this guide with `swingpositions guide`. Everything below is checked against the code (`src/swingpositions/cli.py` and the modules it calls). Paths are
relative to the repository root.

## What this is

`swingpositions` is a Python command-line tool that finds the ten golf swing P-positions (P1 address to P10
finish) and the tempo of every swing in a down-the-line video of a right-handed golfer, writes an evidence-graded
coaching read (Coach Brain), and builds a static web viewer for stepping through each swing frame by frame. It
runs on the user's computer: MediaPipe pose estimation for the body, a pixel-motion tracker for the club, one
readable rule per position. It does not upload anything and never calls an LLM.

## Install

```sh
pip install swingpositions              # Python 3.10 or newer; MediaPipe and OpenCV come as dependencies
pip install "swingpositions[mcp]"       # only if you want the MCP server (swingpositions mcp)
```

ffmpeg is optional: with it on PATH the viewer cuts each swing into a short clip that steps exactly frame by
frame; without it the original videos are copied (HEVC `.mov` files may then not play in the browser). Prefer a
virtual environment (`python -m venv .venv`) if the system Python is managed.

## Onboarding script

Follow these steps in order. Keep the conversation short: the user wants their swing analysed, not a tour.

**(a) Check the machine.**

```sh
swingpositions doctor --json
```

Every check has `status` `ok`, `warn` or `fail` and a one-line `fix`. Exit code 0 = ready (warnings are fine),
4 = something failed: run that check's `fix`, then `doctor` again. A `warn` on `pose_model` only means it downloads
(about 30 MB, once) on first use; `swingpositions doctor --fix` downloads it now.

**(b) Ask at most three questions**, together in one message:

1. Where are your swing videos? (paths or a folder)
2. Were they filmed down the line (camera behind you, looking toward the target) and in slow motion (120 or 240
   fps)?
3. Do you have a coach whose current focus you want the read to follow?

**(c) No video yet:** show what they will get, then how to film.

```sh
swingpositions quickstart --example --json
```

This analyses the three example swings (real swings, CC BY 4.0) and builds the viewer. Then give the filming guide
in five bullets (also `swingpositions explain filming`):

- Down the line: camera behind the golfer, looking along the target line through the hands.
- Camera at about hand height on a tripod or stand, not hand-held.
- Whole body and the whole club in frame for the entire swing, with room above the head.
- Slow motion (120 or 240 fps) if the phone has it; real-time 30 fps works but is less precise.
- Start recording before address, stop after a held finish; good light, nobody swinging behind.

**(d) With videos:** run everything, then open the viewer.

```sh
swingpositions quickstart "/path/to/swing 1.mov" /path/to/swing2.mp4 --json
swingpositions viewer --out swingpositions-results/site --serve 8000     # long-running: start it in the background
```

Then give the user `http://127.0.0.1:8000/`. Add `--capture-fps 240` (or 120, 60, 30) when the user knows the
frame rate, `--coach coach.json` for their coach's focus (see "Coach profile"), `--out DIR` for another folder.
`quickstart --serve 8000` or `--open` also serves the viewer, but it blocks after printing the summary, so agents
should serve separately as above.

**(e) Explain the results** with the guide below, from the JSON you got (never invent numbers): the tempo of each
swing, the coach headline, anything in `warnings` or `low_confidence`, and where to look in the viewer. End with
one next step (film more swings, check a position in the viewer, show the clips to their coach).

## Explaining results in plain language

**The ten positions** (`swingpositions explain P1` ... `P10` gives each one's rule and precision):

| | name | what it looks like |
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

**Tempo** (`swingpositions explain tempo`). All times are real seconds, even for slow-motion files. Backswing = P1
to P4, downswing = P4 to P7, ratio = backswing / downswing. "3:1" means the backswing takes three times as long as
the downswing. Tour pros measure about 2.5-3.5:1 (mean about 3) with a downswing of about 0.25-0.31 s; amateurs
also average about 3 but vary more. A ratio outside that band is not a fault by itself; the downswing time is where
skill shows most.

**Confidence** (`swingpositions explain confidence`). Each position records the rule (`cue`) that placed it and a
fixed confidence for that rule, from 0.9 (impact, the lowest point of the hands) down to 0.6 (the club could not be
tracked, so hand height was used) and 0.4 (the clip ended before the finish settled). It is not a probability.
Positions listed in `low_confidence` (below 0.7) are the ones to check in the viewer, where the user can move any
position by hand. P1 and P10 are judgement positions and the least precise; P10 can differ from a person's pick by
10 or more frames at 120 fps.

**Flags.** `address_before_clip`: the hands were already moving when the clip starts, so P1 is just the first
frame. `finish_after_clip`: the hands never came to rest, so P10 is the last frame.

**What video cannot tell** (`swingpositions explain video-limits`): clubface angle, club path in degrees, strike
location, ball speed and flight, ground forces and body sequencing. Say so plainly when the user asks about slices,
hooks or distance: those need a launch monitor or a coach. Everything is measured in 2D in the picture.

**The coaching read** (`READOUT.md`, `coach.headline` in the JSON). At most one thing to work on plus at most one
supporting item, what is already working, drills from named coaches and TPI with source links, what not to worry
about, and a next-session checklist. With fewer than five swings it is marked provisional. Without `--baseline` it
compares with research ranges only. Coach Brain organises evidence; it does not replace a coach, and without a
coach profile it says a qualified coach should decide.

## Coach profile

```sh
swingpositions profile template coach > coach.json     # a made-up "Coach Example"; replace every value
swingpositions profile validate coach.json             # exit 0 = valid, 2 = invalid (every problem listed)
swingpositions quickstart VIDEO ... --coach coach.json --json
```

Fields: `name` (required), `focus[]` (`{id, text, short?, since?, links_to_faults: [fault id or {fault, weight
0..1, note}]}`), `fit_hints`, `preferred_drills[]`, `avoid[]`, `pronouns`, `relationship`, `authority_note`,
`notes`; keep `"schema": "coach-brain/coach.v1"`. Fault ids come from the packaged knowledge base
(`early_extension`, `loss_of_posture`, `over_the_top`, `casting`, `hiking`, ...); an unknown id is reported by
`validate`. A player profile (launch-monitor findings, miss pattern) works the same way:
`swingpositions profile template --kind player`, `--player player.json` on `coach`. Full guide:
`docs/coach-brain.md`.

## Privacy

Everything runs locally and nothing is uploaded: videos, results, profiles and the viewer stay on the machine, and
the viewer site makes no network calls. The only network use, besides installing the package:

- the MediaPipe pose model, downloaded once from Google (`storage.googleapis.com`), SHA-256 checked, cached in
  `~/.cache/swingpositions` (`SWINGPOSITIONS_CACHE` to move it, `SWINGPOSITIONS_MODEL` to use your own file);
- `quickstart --example`: the example clips (about 16 MB) from `raw.githubusercontent.com`, SHA-256 checked, once,
  unless an `examples/` folder from a clone is found or `SWINGPOSITIONS_EXAMPLES_DIR` points at one;
- `doctor`, only while the model is not cached: one HEAD request to the model URL (`--offline` skips it).

With local videos and a cached model, `quickstart` works fully offline.

## Troubleshooting

| symptom | what to do |
|---|---|
| exit 3, `no_swing_found`, "golfer detected in only N% of frames" | The golfer must be visible for most of the clip: whole body in frame, one golfer, filmed down the line. Refilm. |
| tempo looks 2x off (downswing far from 0.2-0.35 s), or a warning "treated as 120 fps slow motion (inferred ...)" | The capture rate was inferred from the downswing length. Rerun with `--capture-fps 240` (or 120, 60, 30). |
| face-on video | Not supported: the rules assume a down-the-line camera, so positions from face-on video are not meaningful. Film down the line. |
| `address_before_clip` or `finish_after_clip`; P10 confidence 0.4 | Address or finish is cut off. Start recording earlier and hold the finish. P1/P10 are then the first/last frame. |
| left-handed golfer | Not supported yet (the lead side is fixed as the left). Tell the user rather than presenting results. |
| exit 2, `unreadable_video` ("cannot open video") | Re-export the clip as H.264 MP4. |
| video does not play in the viewer | No ffmpeg, so the original was copied (HEVC `.mov` often fails in browsers). Install ffmpeg, rerun. |
| exit 5, `network` or `checksum` | The model or example download failed. Retry online, or set `SWINGPOSITIONS_MODEL` to a local copy of `pose_landmarker_heavy.task`. |
| exit 4 from `doctor` | Follow the `fix` of each `fail` check (e.g. MediaPipe not importable: reinstall in a fresh venv). |
| wrong club in the coach read | Pass `--club driver`, `fairway` or `iron` once per swing to `swingpositions coach`. |
| other golfers swinging behind | The club tracker picks up their motion. Film against a still background. |

Several swings in one video are found automatically when they are at least 3 seconds apart.

## Exit codes

| code | meaning |
|---|---|
| 0 | success (warnings allowed) |
| 1 | unexpected error (file I/O, a bug) |
| 2 | usage error or invalid input (bad arguments, invalid profile, unreadable video) |
| 3 | no swing found |
| 4 | setup not ready (`doctor` has a failing check, pose model missing) |
| 5 | network or download failure (pose model, example clips) |

With `--json`, a failing command prints `{"schema": "swingpositions/error.v1", "ok": false, "version": ...,
"error": {"kind", "message", "hint", "exit_code"}}` on stdout; without it, `error: ...` and `hint: ...` go to
stderr. Argument errors from the parser itself exit 2 with usage text, not JSON. Progress messages always go to
stderr, so stdout holds only the JSON. `SWINGPOSITIONS_DEBUG=1` shows full tracebacks.

## Command reference

| command | what it does |
|---|---|
| `swingpositions guide` | print this guide |
| `swingpositions doctor [--json] [--fix] [--offline]` | readiness checks |
| `swingpositions quickstart [VIDEO ...] [--example] [--coach coach.json] [--out DIR] [--capture-fps N] [--serve PORT] [--open] [--ffmpeg auto\|none\|PATH] [--retrack] [--json]` | analyse, coach, build the viewer, summarise |
| `swingpositions analyze VIDEO [--capture-fps N] [--out result.json] [--save-track t.npz] [--stills DIR] [--json]` | positions and tempo for one video |
| `swingpositions coach RESULT.json ... --out DIR [--coach coach.json] [--player player.json] [--baseline b.json] [--club ...] [--json]` | coaching read (needs each result's `.npz` track next to it, else it re-tracks the video) |
| `swingpositions viewer RESULT.json ... [--video V ...] --out DIR [--coach-report coach_report.json] [--serve PORT]` | build (and serve) the viewer |
| `swingpositions explain [P1..P10\|tempo\|confidence\|flags\|capture-fps\|video-limits\|filming\|coach] [--json]` | plain-language explanations |
| `swingpositions profile template [--kind coach\|player]`, `swingpositions profile validate FILE [--json]` | profile template and check |
| `swingpositions baseline RESULT.json ... --out baseline.json` | personal baseline from 20-50 normal swings |
| `swingpositions model download\|path` | the pose model |
| `swingpositions mcp [--out-dir DIR]` | MCP server on stdio (extra `[mcp]`) |

`quickstart` writes `DIR/results/<video>.json` and `.npz`, `DIR/coach/coach_report.json` and `READOUT.md`,
`DIR/site/` and `DIR/summary.json` (default `DIR` = `./swingpositions-results`). With `--example` it analyses the
examples' saved pose tracks (no pose model needed); `--retrack` runs pose estimation on the clips instead.

### JSON shapes

`quickstart --json` (`swingpositions/quickstart.v1`):

```json
{
  "schema": "swingpositions/quickstart.v1", "ok": true, "version": "0.3.0",
  "source": "example | videos", "examples": {"origin": "local | cache | github:<ref>", "license": "..."},
  "pose_model": "path or null", "out_dir": "/abs/path", "n_swings": 3,
  "swings": [{
    "video": "swing-1.mp4", "result": "/abs/.../results/swing-1.json",
    "capture_fps": 120, "capture_fps_source": "override | container | downswing-length",
    "index": 1, "mode": "slow-motion | real-time",
    "tempo": {"backswing_s": 0.8417, "downswing_s": 0.25, "ratio": 3.37},
    "tempo_text": "0.84 s back, 0.25 s down, 3.4:1",
    "positions": [{"p": "P1", "name": "Address", "frame": 119, "time_s": 0.9917, "video_time_s": 3.9667, "confidence": 0.7}],
    "flags": {"address_before_clip": false, "finish_after_clip": false},
    "low_confidence": []
  }],
  "skipped": [{"video": "...", "error": {"kind": "...", "message": "...", "hint": "...", "exit_code": 3}}],
  "coach": {"headline": "...", "priority": "early_extension | null", "priority_reason": "...", "supporting": null,
            "provisional": true, "swings_used": 3, "baseline_used": false, "coach_named": "name | null",
            "report": "/abs/.../coach/coach_report.json", "readout": "/abs/.../coach/READOUT.md"},
  "viewer": {"dir": "/abs/.../site", "index": "/abs/.../site/index.html", "url": "http://127.0.0.1:8000/ | null",
             "serve_command": "swingpositions viewer --out \"...\" --serve 8000"},
  "warnings": ["..."], "next_steps": ["..."]
}
```

`examples` is null unless `--example`; `coach` is null (with a warning) if the read could not be made; `viewer` is
null when the inputs were `.npz` tracks only. `positions` always has ten entries, P1 to P10.

- `analyze --json` (`swingpositions/analyze.v1`): `ok`, `version`, `input`, `result` (path or null),
  `capture_fps`, `capture_fps_source`, `stored_fps`, `n_swings`, `swings` (each as above without `video`, `result`,
  `capture_fps` and `capture_fps_source`), `warnings`, and `document` (the full result) when no `--out` was given.
  The full result format: `docs/output-schema.md`.
- `coach --json` (`swingpositions/coach.v1`): `ok`, `version` plus the `coach` object above.
- `doctor --json` (`swingpositions/doctor.v1`): `ok`, `exit_code`, `version`, `platform`, `checks: [{id, status,
  summary, fix, details}]` with ids `python`, `package`, `dependencies`, `mediapipe`, `cache_dir`, `pose_model`,
  `ffmpeg`, `browser`, `examples`.
- `explain --json`: `{p, name, looks_like, cue, fallback, precision}` for a position, `{topic, text}` for a topic,
  `{topic: "positions", text, positions, topics}` without an argument.
- `profile validate --json` (`swingpositions/profile-check.v1`): `ok`, `kind`, `file`.

## MCP server

```sh
pip install "swingpositions[mcp]"
swingpositions mcp --out-dir swingpositions-results
```

Stdio server (official `mcp` Python SDK, 1.x or 2.x) with tools `doctor`, `analyze_video(path, capture_fps?)`,
`coach(results, coach_profile?, name?)`, `build_viewer(results, videos?, coach_report?, name?)`,
`explain_position(p)` and `quickstart(videos?, example?, coach_profile?)`. Inputs are only read; every file the
tools write goes under `--out-dir` (output names must be plain folder names). `doctor` makes no network call here.
`.mcp.json` at the repository root has a ready client entry.

## More

- `README.md`: how it works, accuracy, limits, filming guide.
- `docs/coach-brain.md`, `docs/viewer.md`, `docs/output-schema.md`, `docs/labels.md` (fit to your own swings).
- Skills: `skills/swing-positions/SKILL.md`, `skills/swing-coach/SKILL.md`.
