# Coach Brain

Coach Brain turns analysed swings into a short, evidence-graded coaching read: at most **one thing to work on**
(plus one supporting item), what is already working, drills from named coaches and TPI with links, what not to
conclude from video, and a checklist for the next session. It is deterministic (same inputs, same report), runs
offline, and never calls an LLM.

**It does not replace a coach.** It measures 2D geometry from one camera and compares it with research and with
your own swings. A qualified coach who has seen you swing should decide what to change. If you have a coach, add
their profile (below) so the read follows their plan instead of competing with it.

## Quick start

```sh
pip install git+https://github.com/m0ntydad0n/swingpositions
swingpositions analyze swing.mp4 --out swing.json --save-track swing.npz
swingpositions coach swing.json --out coach/            # coach/coach_report.json + coach/READOUT.md
```

On the repo's example swings (their tracks are committed next to them, so no pose model is needed):

```sh
swingpositions coach examples/swing-1.json examples/swing-2.json examples/swing-3.json \
  --label "the example clips" --out examples/coach
```

The committed output is in [`examples/coach/`](../examples/coach/): no coach profile, no player profile and no
baseline, so it compares with research ranges only and says so.

### Command line

```
swingpositions coach RESULT.json [RESULT.json ...]
    [--track NPZ ...]          one per result (default: <result>.npz next to it, else the video is tracked again)
    [--club driver|fairway|iron ...]   one per swing (default: estimated from the address shaft angle and club length)
    [--coach coach.json]       your coach's profile
    [--player player.json]     your player profile
    [--baseline baseline.json] your baseline (swingpositions baseline)
    [--label TEXT]             what to call these swings in the headline
    [--viewer-url URL]         link swings in READOUT.md to a viewer built with --coach-report
    --out DIR

swingpositions baseline RESULT.json [...] [--track ...] [--club ...] [--label TEXT] --out baseline.json
swingpositions viewer RESULT.json [...] --coach-report DIR/coach_report.json --out site/
```

Exit code 2 and a list of every problem if a profile does not validate. `coach` also fails if a number in the
readout cannot be found in the report (the readout is generated from the report only, and checked).

Python:

```python
from swingpositions.coach import coach, baseline
report, readout_md = coach(["swing.json"], coach_path="coach.json", baseline_path="baseline.json")
```

## What it measures

From the pose keypoints and the club line at P1-P10 (down the line, right-handed): forward tilt from address to
the top and to impact (ear-hip line, as in Yamamoto 2023), the TPI tailbone line (early extension), the TPI dot on
the trail hip (hiking), the TPI flat-shoulder line test, hand path on the way down versus the way back, the TPI
slot lines, width at the top, trail elbow, hip drop after impact, trail heel lift, and tempo (backswing, downswing,
ratio, swing-to-swing spread). Lengths are in address torso lengths (T); 0.05 T is roughly one inch.

Every measurement carries a verdict from a visual check in development testing (`valid`, `descriptor` = only for
comparing you with yourself, `unreliable` = never used). The full list, with each characteristic's definition,
sources, drills and where coaches disagree, is in the packaged knowledge base
(`swingpositions/coach/kb.json`) and in the viewer's Knowledge page.

### How it picks the one thing

Each flagged characteristic is scored by size (against your baseline and the research line) x consistency (share
of swings, shrunk when there are few) x confidence (view, visual-check verdict, threshold source, frame rate),
then x ball-flight link (only with a player profile that names a miss pattern) x fit with your coach's focus (only
with a coach profile). Opposing fixes are never paired. With fewer than five swings everything is marked
provisional.

## Your baseline

Most swing characteristics are only meaningful against **your own normal**. Build a baseline from 20-50 of your
ordinary swings, filmed the same way:

```sh
swingpositions baseline range-*.json --out baseline.json
swingpositions coach today.json --baseline baseline.json --out today/
```

With a baseline, checks marked `personal-baseline` in the knowledge base turn on (for example "hands closer to the
head at the top than 9 in 10 of your baseline swings"), values are compared with your same-club band, and the
report lists real changes (outside your middle half on every swing). Without one, those checks are skipped and
listed as such. No baseline ships with the package.

## Add your own coach

Copy [`coach-profile.example.json`](coach-profile.example.json) (a made-up "Coach Example") and replace it with
your coach's current focus:

| field | meaning |
|---|---|
| `name` | how the readout names your coach (required) |
| `relationship`, `notes` | free text for you |
| `authority_note` | how your coach's word ranks against Coach Brain (shown in the report) |
| `pronouns` | `{subject, object, possessive}`, default they / them / their |
| `focus[]` | what you are working on: `{id, text, short?, since?, links_to_faults: [...]}`. `short` is how the readout quotes it (default: `text`). Each link is a fault id or `{fault, weight 0..1, note}`; the note explains the link in the readout. |
| `fit_hints` | `{fault id: 0..1}` for characteristics near the focus that should not be named in the text |
| `preferred_drills[]` | `{name, how?, url?, fixes: [fault ids]}`: shown first for those faults |
| `avoid[]` | `{text, faults?: [fault ids]}`: shown on those faults ("your coach asked to avoid") |

Fault ids are the `id`s in the knowledge base (`early_extension`, `loss_of_posture`, `hiking`, `over_the_top`,
`stuck_inside`, `casting`, ... ; the viewer's Knowledge page lists them all). Weights change the ranking: a linked
characteristic is multiplied by 0.5 + 0.5 x weight, so an unrelated one counts half. Without a coach profile every
characteristic gets 1.0, no coach is named, and the report and readout say that a qualified coach should decide.

## Player profile

Optional; copy [`player-profile.example.json`](player-profile.example.json). It keeps your goal and launch-monitor
findings (`launch_monitor`: `device`, `source`, `findings`, `limits`, and optionally `miss_pattern` with
`miss_label`, `miss_summary`, `miss_card`, `path_note`). The only miss pattern in the knowledge base today is
`push` (the ball starts right of the target for a right-handed golfer). With a miss pattern, characteristics the
research links to that miss rank higher and ones that point the other way are never made the priority. History
fields (`video_history`, `earlier_prescriptions`, `open_questions`) are kept for you and not used in scoring.

Profiles stay on your machine. Keep personal profiles out of public repositories.

## Report

`coach_report.json` (`schema: coach-brain/report.v2`): `session` (swings, clubs, tempo, comparison basis),
`headline`, `priority`, `supporting`, `priority_reason`, `findings[]` (status, values, vs baseline and research,
confidence, evidence frames, sources, drills, disagreements, what not to conclude, `coach_link`, `scores`),
`not_checked[]` with reasons, `progress[]`, `next_session`, `swings[]` with every metric, `bands` (with a
baseline), `limits`, `how_it_works`, and `wording` (the coach and ball-flight lines the viewer shows).

## Limits

- One camera, 2D, down the line, right-handed. Absolute angles depend on camera height; changes within a swing and
  comparisons with swings filmed the same way are the reliable part.
- Video cannot show clubface, path in degrees, strike, forces, X-factor or the kinematic sequence. Those are never
  claimed; ball-flight links are leads to check on a launch monitor.
- Face-on characteristics (sway, slide, reverse spine, forward lunge) need face-on video, which the analyzer does
  not support yet; they are listed as not checked.
- Thresholds labelled `reasoned` are ours and get less weight; several research lines (casting, flying elbow) flag
  nearly every swing from a standard down-the-line camera and are not used on their own.
- Club estimates are rough; pass `--club` when you know it.
- Early extension uses hip keypoints, not the body outline. S- and C-posture need the outline and are not measured.
