# Viewer data schema (`data.json`, `schema_version` 1)

`swingpositions viewer` writes `data.json` next to the static files; the pages read nothing else. It is
built from `analyze` results ([output schema](output-schema.md)): events, tempo, flags and the capture rate
are copied from there, with event frames re-counted from the start of each swing's clip.
`swingpositions.viewer.validate_data(doc)` checks a document and returns a list of problems.

## Top level

| field | type | meaning |
|---|---|---|
| `kind` | string | always `swingpositions-viewer` |
| `schema_version` | int | `1` |
| `generated` | string | build time, ISO 8601 UTC |
| `tool` | object | `{"name": "swingpositions", "version": "..."}` |
| `site` | object | see below |
| `positions` | list | `[{"p": "P1", "name": "Address"}, ...]`, P1 to P10 in order |
| `swings` | list | one entry per swing, see below; `n` gives the display order |
| `accuracy` | object, optional | the About page's accuracy table; omitted with `--accuracy none` |
| `coach` | object, optional | `{"report": "coach/report.json", "knowledge": "coach/kb.json", "headline": "..."}` with `--coach-report`; shows the Coach and Knowledge tabs. `coach/report.json` is the coach report with `viewer_frame` (frame on the clip) added to each evidence entry and `viewer_events` to each swing (docs/coach-brain.md) |

### `site`

| field | type | meaning |
|---|---|---|
| `title` | string | site title (`Swing positions` by default) |
| `intro` | string, optional | one line under the title |
| `back_link` | object, optional | `{"href": "../", "label": "My site"}`; `href` must be relative or `http(s)` (anything else is refused at build time and ignored by the page) |

## Swing

| field | type | meaning |
|---|---|---|
| `id` | string | `[A-Za-z0-9_-]{1,64}`, unique; used in URLs and corrections |
| `n` | int | 1-based display number |
| `source` | object | `video` (file name used for the build), `result_video` (the result's `video.name`), `swing_index` (1-based index in that result), `clip_start` (first original frame in the clip), `start_s` (clip start in the original file's playback seconds) |
| `mode` | string | `slow-motion` or `real-time` (from the result) |
| `capture_fps` | int | frames per real second the camera recorded |
| `capture_fps_source` | string | from the result: `override`, `container` or `downswing-length` |
| `stored_fps` | float | the original file's frame rate |
| `timeline_fps` | number | frames per second of the clip in `media/` (30 when re-encoded; the original rate when copied) |
| `frames` | int | number of frames in the clip; every frame index below is in `0 .. frames-1` |
| `width`, `height` | int | clip size in pixels |
| `video` | string | relative path of the clip, e.g. `media/swing_01.mp4` |
| `stills` | object | `{"P1": "stills/swing_01_P1.jpg", ...}`: one relative path per position (360x480 JPEG at the analyzer's frame) |
| `events` | list | exactly ten, P1 to P10 (see below) |
| `tempo` | object | copied from the result: `backswing_s`, `downswing_s`, `ratio`, `takeaway_s`, `transition_s`, `delivery_s`, `release_s` (real seconds) |
| `flags` | object | copied from the result: `address_before_clip`, `finish_after_clip` |
| `reference` | object, optional | a person's picks: `{"label": "Coach", "frames": {"P1": 45, "P4": 150}}`, clip frames, positions without a pick left out. Omitted when there are none |

### Event

| field | type | meaning |
|---|---|---|
| `p` | string | `P1` ... `P10` |
| `name` | string | e.g. `Shaft parallel · backswing` |
| `frame` | int | frame in the clip (`video_frame - source.clip_start`) |
| `video_frame` | int | frame in the original video (the result's `frame`) |
| `time_s` | float | real seconds from the start of the original video (the result's `time_s`) |
| `cue` | string | which measurement placed the event |
| `confidence` | float | 0-1, from the analyzer |

## `accuracy`

| field | type | meaning |
|---|---|---|
| `title` | string | section heading |
| `caption` | string, optional | table caption |
| `note` | string, optional | paragraph above the table (what was measured, on what) |
| `caveat` | string, optional | paragraph below the table |
| `reference_labels` | object, optional | display names for the `reference` keys, e.g. `{"golfer": "Golfer's own picks"}` |
| `rows` | list | `{"p", "reference", "capture_fps", "n", "mae", "within1", "within2", "within3"}`: position, who labelled, capture rate, number of swings, mean absolute error in frames at that rate, and the share (0-1) of swings within 1, 2 and 3 frames |

The bundled table (`--accuracy bundled`) is the leave-one-swing-out evaluation of the default parameters on
48 swings from one golfer and one camera setup, as in the README's accuracy section.

## Example (abridged, from the demo)

```json
{
  "kind": "swingpositions-viewer",
  "schema_version": 1,
  "generated": "2026-01-01T00:00:00+00:00",
  "tool": {"name": "swingpositions", "version": "0.1.0"},
  "site": {"title": "Swing positions demo",
           "intro": "Synthetic demo: stick-figure swings drawn from generated tracks, no real footage."},
  "positions": [{"p": "P1", "name": "Address"}, "..."],
  "swings": [
    {
      "id": "demo-slowmo-a", "n": 1,
      "source": {"result_video": "demo-slowmo-a.mp4", "video": "demo-slowmo-a.mp4", "swing_index": 1,
                 "clip_start": 36, "start_s": 1.2},
      "mode": "slow-motion", "capture_fps": 120, "capture_fps_source": "downswing-length",
      "stored_fps": 30.0, "timeline_fps": 30, "frames": 348, "width": 432, "height": 576,
      "video": "media/demo-slowmo-a.mp4",
      "stills": {"P1": "stills/demo-slowmo-a_P1.jpg", "...": "..."},
      "events": [
        {"p": "P1", "name": "Address", "frame": 60, "video_frame": 96, "time_s": 0.8,
         "cue": "hands at rest just before the takeaway", "confidence": 0.7},
        "..."
      ],
      "tempo": {"backswing_s": 0.8917, "downswing_s": 0.2583, "ratio": 3.45, "...": "..."},
      "flags": {"address_before_clip": false, "finish_after_clip": false},
      "reference": {"label": "Planted (synthetic truth)", "frames": {"P1": 84, "...": "..."}}
    }
  ],
  "accuracy": {"title": "How close it gets", "rows": [{"p": "P1", "reference": "golfer", "capture_fps": 120,
               "n": 2, "mae": 2.5, "within1": 0.0, "within2": 0.5, "within3": 1.0}, "..."]}
}
```
