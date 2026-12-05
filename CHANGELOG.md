# Changelog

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
