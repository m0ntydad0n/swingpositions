# Output schema (`schema_version` 1)

`swingpositions analyze VIDEO --out result.json` writes one JSON document per video.

## Top level

| field | type | meaning |
|---|---|---|
| `schema_version` | int | `1` for this layout |
| `tool` | object | `{"name": "swingpositions", "version": "..."}` |
| `video` | object | `name` (file name only, never a path), `stored_fps`, `frames`, `width`, `height` (a saved `.npz` track input gives `name` and `stored_fps` only) |
| `capture_fps` | int | frames per **real** second the camera recorded (120 or 240 for slow motion, 30/60 for real time) |
| `capture_fps_source` | string | `override` (you passed `--capture-fps`), `container` (the file itself is 100 fps or more) or `downswing-length` (inferred, see below) |
| `stored_fps` | float | frame rate the file plays back at (30 for a typical flattened phone slow-mo export) |
| `slowmo_factor` | float | `capture_fps / stored_fps` (4.0 for 120 fps slow motion stored at 30 fps; 1.0 for real time) |
| `handedness` | string | always `right` in this version |
| `view` | string | always `down-the-line` in this version |
| `swings` | list | one entry per detected swing, in time order |
| `crop` | list | golfer crop box `[x0, y0, x1, y1]` in full-frame pixels used for tracking |

## Swing

| field | type | meaning |
|---|---|---|
| `index` | int | 1-based, in time order |
| `frame_range` | `[first, last]` | stored-frame range that was analysed for this swing (whole video when there is one swing) |
| `mode` | string | `slow-motion` or `real-time` |
| `events` | list | exactly ten, P1 to P10, in order; frames are strictly increasing |
| `tempo` | object | see below |
| `flags` | object | `address_before_clip`: the hands were already moving at the start of the analysed range, so P1 is the first frame and not a real address. `finish_after_clip`: the hands never came to rest before the end, so P10 is the last frame |
| `torso_px` | float | address torso length in pixels (shoulder centre to hip centre); every threshold is in these units |

## Event

| field | type | meaning |
|---|---|---|
| `p` | string | `P1` ... `P10` |
| `name` | string | e.g. `Shaft parallel · backswing` |
| `frame` | int | stored-frame index in the video (0-based; the same index your video editor shows when it counts frames from 0) |
| `time_s` | float | **real** seconds since the first frame: `frame / capture_fps` |
| `video_time_s` | float | playback position in the file: `frame / stored_fps` (use this to seek a player) |
| `cue` | string | which measurement placed the event (see the README's "How it works") |
| `confidence` | float | 0-1, fixed per cue: lower when a fallback cue was used (e.g. `hand height (club not trackable)` = 0.6, `clip ends before the finish settles` = 0.4) |

## Tempo (real seconds)

| field | span |
|---|---|
| `backswing_s` | P1 -> P4 |
| `downswing_s` | P4 -> P7 |
| `ratio` | backswing frames / downswing frames (the classic "3:1") |
| `takeaway_s` | P1 -> P2 |
| `transition_s` | P4 -> P5 |
| `delivery_s` | P5 -> P7 |
| `release_s` | P7 -> P10 |

## Example

From a synthetic track (`swingpositions.synthetic.synthetic_track(capture_fps=120, seed=1)` saved with
`save_track` and analysed with the bundled parameters; the first three events shown):

```json
{
  "schema_version": 1,
  "tool": {"name": "swingpositions", "version": "0.1.0rc1"},
  "video": {"name": "example_swing.npz", "stored_fps": 30.0},
  "capture_fps": 120,
  "capture_fps_source": "downswing-length",
  "stored_fps": 30.0,
  "slowmo_factor": 4.0,
  "handedness": "right",
  "view": "down-the-line",
  "swings": [
    {
      "index": 1,
      "frame_range": [0, 485],
      "mode": "slow-motion",
      "events": [
        {"p": "P1", "name": "Address", "frame": 97, "time_s": 0.8083, "video_time_s": 3.2333,
         "cue": "hands at rest just before the takeaway", "confidence": 0.7},
        {"p": "P2", "name": "Shaft parallel · backswing", "frame": 165, "time_s": 1.375, "video_time_s": 5.5,
         "cue": "clubhead passes hand height (shaft end-on, bridged)", "confidence": 0.75},
        {"p": "P3", "name": "Lead arm parallel · backswing", "frame": 191, "time_s": 1.5917,
         "video_time_s": 6.3667, "cue": "lead wrist rises to lead-shoulder height", "confidence": 0.75}
      ],
      "tempo": {"backswing_s": 1.0583, "downswing_s": 0.2333, "ratio": 4.54, "takeaway_s": 0.5667,
                "transition_s": 0.1083, "delivery_s": 0.125, "release_s": 0.6667},
      "flags": {"address_before_clip": false, "finish_after_clip": false},
      "torso_px": 150.0
    }
  ],
  "crop": [0, 0, 1080, 1920]
}
```

## Track files (`.npz`)

`swingpositions track VIDEO --out swing.npz` (or `analyze --save-track`) stores the expensive part, so you
can re-analyse with other parameters or fit your own without re-running pose estimation:

| key | shape | meaning |
|---|---|---|
| `lm` | (T, 33, 4) | MediaPipe Pose landmarks: x, y normalised to the full frame, z, visibility; NaN where no golfer was found |
| `club` | (T, 5) | shaft ray angle (deg, y up), ray strength (pixels), tip distance, tip dx, tip dy (torso lengths from the grip, dy up positive); NaN where the shaft was not visible |
| `crop` | (4,) | golfer crop box |
| `size` | (2,) | frame width, height |
| `fps` | () | stored frame rate |
| `version` | () | swingpositions version that wrote the file |
