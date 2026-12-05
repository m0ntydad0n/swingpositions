# Fitting the analyzer to your own swings

The bundled parameters were fitted on one golfer and one camera setup. If your results are consistently a
few frames early or late on some position, label a handful of your own swings and refit.

## 1. Track each swing once

```sh
swingpositions track swing_01.mp4 --out tracks/swing_01.npz
swingpositions track swing_02.mp4 --out tracks/swing_02.npz
```

Track files are named `<swing id>.npz`; the id links them to the labels. One swing per video works best for
labelling (trim long range sessions first).

## 2. Write a labels file

Open each video in any player that shows frame numbers (counting from 0) and note the frame of each
position you are sure about. Use `null` for positions you skip.

```json
{
  "swings": {
    "swing_01": {"frames": [112, 170, 188, 221, 236, 242, 248, 255, 266, 330]},
    "swing_02": {"frames": [null, 160, 181, 214, 230, 236, 241, 249, null, null],
                 "tiers": ["me", "me", "me", "me", "me", "me", "me", "me", "me", "me"],
                 "capture_fps": 120}
  }
}
```

* `frames`: ten stored-frame indices, P1 to P10, `null` = not labelled.
* `tiers` (optional): who placed each label. Only used to split the accuracy report (for example your own
  picks vs picks you copied from somewhere else).
* `capture_fps` (optional): set it if the slow-motion detection guesses wrong for that video.

## 3. Fit and check

```sh
swingpositions fit labels.json tracks/ --out my_params.json
swingpositions evaluate labels.json tracks/            # leave-one-swing-out accuracy
swingpositions analyze new_swing.mp4 --params my_params.json
```

What `fit` does:

1. **Thresholds.** For P2, P3, P5, P6, P8 and P9 the threshold is the median hand height (in torso
   lengths above the hip centre) at your labelled frames. Only slow-motion swings are used, because
   real-time footage is too coarse to give clean values. If you have no slow-motion swings the bundled
   thresholds stay.
2. **Biases.** For every cue, the median difference between your label and the cue's frame, measured in
   120 fps frames so slow-motion and real-time swings can be mixed. Two rounds, so later cues (P1 depends
   on P2) see the corrected earlier ones.

`evaluate` refits without each swing in turn and predicts that swing, so its table tells you how the
parameters do on a swing they have not seen. With fewer than about ten swings per position the numbers
are noisy. `evaluate --params my_params.json` scores one fixed parameter set instead (in-sample if it was
fitted on the same swings).
