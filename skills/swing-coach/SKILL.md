---
name: swing-coach
description: Set up a coach profile for swingpositions' Coach Brain and explain its coaching read (one priority, what is working, drills with sources, what video cannot tell). Use when a golfer wants their swing videos read against their coach's current focus, asks what to work on next, or wants READOUT.md explained.
license: Apache-2.0
compatibility: Python 3.10+ with swingpositions installed (see the swing-positions skill). Fully offline; never calls an LLM.
metadata:
  project: https://github.com/m0ntydad0n/swingpositions
  guide: docs/coach-brain.md
---

# Coach Brain: coach profile and readout

Coach Brain organises evidence from video; it does not replace a coach. Say so when you present it.

## 1. Coach profile (optional)

Without a profile no coach is named and the read says a qualified coach should decide. With one, the read follows
the coach's focus.

```sh
swingpositions profile template coach > coach.json      # a made-up "Coach Example" to edit
swingpositions profile validate coach.json              # exit 0 = valid; exit 2 lists every problem
```

Ask the golfer for: the coach's name, what they are working on right now (one line each), and anything the coach
said to avoid. Put each focus item in `focus[]` with `text` and `links_to_faults` (knowledge-base fault ids such as
`early_extension`, `loss_of_posture`, `over_the_top`, `casting`; an unknown id is a validation error that names
it). Replace every example value; keep `"schema": "coach-brain/coach.v1"`. Player profile (launch-monitor
findings): `swingpositions profile template --kind player`.

## 2. Run the read

```sh
swingpositions quickstart VIDEO1 VIDEO2 --coach coach.json --json
# or on results you already have (their .npz tracks next to them):
swingpositions coach swingpositions-results/results/*.json --coach coach.json --out coach-read --json
```

The JSON has `headline`, `priority` (a fault id or null), `priority_reason`, `provisional` and the paths of
`coach_report.json` and `READOUT.md`.

## 3. Explain the readout

Walk the golfer through `READOUT.md` in its order:

- **Headline** and the **one thing** (at most one priority, plus at most one supporting item). It is picked by
  size x consistency x confidence (x coach focus with a profile).
- **What's working** first, then the priority with the frames to look at in the viewer.
- **Drills** come from named coaches and TPI, each with a source link. The coach profile's `preferred_drills` are
  shown first for the faults they fix, and its `avoid` items are shown on those faults.
- **What not to worry about** and what video cannot tell: clubface, path in degrees, strike and ball flight need a
  launch monitor or a coach.
- With fewer than five swings everything is **provisional**: a lead to check, not a pattern.
- Without `--baseline` only research ranges are used; 20-50 normal swings build one: `swingpositions baseline`.

## Tested commands

<!-- skill-test: CI runs this block against the example swings -->
```sh
swingpositions profile template coach > coach.json
swingpositions profile validate coach.json
swingpositions quickstart --example --coach coach.json --json --out coach-results
swingpositions coach coach-results/results/swing-1.json coach-results/results/swing-3.json --coach coach.json --out coach-read --json
```
