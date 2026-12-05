# Changelog

## 0.1.0rc1 (unreleased)

First release candidate.

- `swingpositions analyze`: P1-P10, tempo and flags for every swing in a down-the-line video (right-handed),
  optional stills, JSON output (schema_version 1).
- Slow-motion handling: capture rate inferred from the downswing length (30 / 120 / 240 fps) or set with
  `--capture-fps`; all times in real seconds.
- `track`, `fit`, `evaluate`: save tracks, fit parameters to your own labelled swings, leave-one-swing-out
  accuracy.
- `model download|path`: MediaPipe Pose Landmarker (heavy) fetched from Google on first use, SHA-256 pinned.
- Synthetic swing generator and a test suite that needs no video and no network.
