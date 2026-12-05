# Changelog

## 0.2.0rc1 (unreleased)

Coach Brain.

- `swingpositions coach RESULT.json ... --out DIR`: an evidence-graded coaching read (`coach_report.json` +
  `READOUT.md`) with at most one priority and one supporting item, strengths, drills from named coaches and TPI
  with source links, what not to conclude from video, and a next-session checklist. Deterministic and offline;
  every number in the readout is checked against the report.
- Packaged knowledge base (`swingpositions/coach/kb.json`): 25 swing characteristics (all 17 TPI ones), research
  ranges, 150 drill links, coach disagreements and a must-not-claim list, summarised in our own words with links.
- `swingpositions baseline`: build your own baseline from your swings; `--baseline` turns on the checks that compare
  you with yourself. Without one, Coach Brain compares with research ranges only and says so.
- Optional coach profile (`--coach`, schema `coach-brain/coach.v1`) so the read follows your coach's focus, and
  player profile (`--player`, `coach-brain/player.v1`) for launch-monitor findings; clear validation errors.
  Examples in docs/; guide in docs/coach-brain.md. Without a coach profile no coach is named and the readout says a
  qualified coach should decide.
- `swingpositions viewer --coach-report`: Coach tab and Knowledge library (`data.coach` in data.json).
- `examples/coach/`: Coach Brain output for the three example swings (no profiles, no baseline); the example
  swings' tracks are committed next to them.

## 0.1.0 (unreleased)

First release.

- `swingpositions analyze`: P1-P10, tempo and flags for every swing in a down-the-line video (right-handed),
  optional stills, JSON output (schema_version 1).
- Slow-motion handling: capture rate inferred from the downswing length (30 / 120 / 240 fps) or set with
  `--capture-fps`; all times in real seconds.
- `track`, `fit`, `evaluate`: save tracks, fit parameters to your own labelled swings, leave-one-swing-out
  accuracy.
- `model download|path`: MediaPipe Pose Landmarker (heavy) fetched from Google on first use, SHA-256 pinned.
- `swingpositions viewer`: static review site built from results and videos (frame-accurate player,
  position gallery, tempo charts, compare, About with the accuracy table), corrections saved in the browser
  with JSON export/import, optional reference picks, `--serve` preview with HTTP Range support, and
  `--demo` built from synthetic swings. `data.json` schema in docs/viewer-data.md.
- Synthetic swing generator (now with per-phase timing, `scaled_times`) and a test suite that needs no
  video and no network; node tests for the viewer logic.
- Release workflow: tag `vX.Y.Z` publishes to PyPI with trusted publishing (docs/RELEASING.md).
