# Changelog

## 0.3.0 (unreleased)

Agent-first onboarding: an AI agent can install swingpositions, check the machine, run everything and explain
the result.

- `swingpositions doctor [--json] [--fix] [--offline]`: Python, dependencies, MediaPipe, pose model (cached, or
  its URL reachable: one HEAD request, skipped with `--offline`; `--fix` downloads it), cache folder, ffmpeg
  (optional), browser (not required), example swings. Each check is ok / warn / fail with a one-line fix.
- `swingpositions quickstart [VIDEO ...] [--example] [--coach coach.json] [--out DIR] [--serve PORT] [--open]
  [--json]`: analyse every video, write the Coach Brain read, build the viewer, then print a short summary with next
  steps (or a JSON summary). Videos that fail are skipped and listed. `--example` uses the three example swings from
  a clone, or downloads them once from GitHub (about 16 MB, SHA-256 pinned, cached; `SWINGPOSITIONS_EXAMPLES_DIR`
  for a local copy) and analyses their saved tracks (no pose model needed; `--retrack` runs pose estimation).
  Works offline with local videos and a cached model.
- `swingpositions guide` prints the agent guide (shipped in the wheel, so it works offline).
- `swingpositions explain [P1..P10|tempo|confidence|flags|capture-fps|video-limits|filming|coach]` and
  `swingpositions profile template|validate` (coach and player profile templates ship in the package).
- `--json` on `analyze`, `coach`, `doctor`, `quickstart`, `explain` and `profile validate`; failures print
  `{"ok": false, "error": {"kind", "message", "hint", "exit_code"}}`. Every error now has a one-line hint.
- Exit codes: 0 ok, 1 error, 2 invalid input, 3 no swing found, 4 setup not ready, 5 network/download failure.
  Changed: `analyze` on a clip where the golfer is barely visible now exits 3 (was 1); an unreadable video or a
  bad option value exits 2 (was 1).
- Optional MCP server: `pip install "swingpositions[mcp]"`, `swingpositions mcp [--out-dir DIR]` (stdio; tools
  doctor, analyze_video, coach, build_viewer, explain_position, quickstart; writes only under the out dir).
- Agent files: `docs/agent-guide.md` (onboarding script, plain-language explanations, troubleshooting, command
  reference with JSON shapes), `llms.txt`, Agent Skills `skills/swing-positions` and `skills/swing-coach`
  (`npx skills add m0ntydad0n/swingpositions`), Claude Code plugin + marketplace, Cursor plugin, Gemini CLI
  extension and `.mcp.json`. README: "Use it with your AI agent".
- CI runs each skill's tested command block against the examples, the MCP server over stdio, a quickstart smoke
  test from the wheel, and the Agent Skills / Claude Code / Gemini CLI validators.

## 0.2.0 (2026-12-05)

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

## 0.1.0 (2026-12-04)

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
