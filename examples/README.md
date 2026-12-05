# Example swings

Three real swings, filmed down the line on an iPhone in slow motion (120 fps capture, stored on a 30 fps
timeline), at a driving range:

| file | club | what to look at |
|---|---|---|
| `swing-1.mp4` | iron | evening light, full held finish |
| `swing-2.mp4` | iron | same session; the README's swing-page screenshot |
| `swing-3.mp4` | driver | daytime, different session |

`swing-N.json` is the output of `swingpositions analyze swing-N.mp4` from version 0.1.0, unedited.
`swing-N.npz` is the pose and club track of the same clip (`swingpositions track swing-N.mp4`), so
`swingpositions coach` runs on these results without downloading the pose model.

[`coach/`](coach/) is the output of
`swingpositions coach swing-1.json swing-2.json swing-3.json --label "the example clips" --out coach`: no coach
profile, no player profile and no baseline, so it compares with research ranges only.

The clips are cropped to the golfer and re-encoded with all metadata removed (no location, device or dates).

## Licence

The video files in this folder are the author's own swings and are licensed under
[Creative Commons Attribution 4.0 (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/):
© 2026 John Montgomery. You may use them for tests, demos and teaching with attribution. The code in this
repository stays under Apache-2.0.
