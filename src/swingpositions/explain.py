"""Plain-language explanations of the output, for people and for agents (`swingpositions explain`, MCP).

Every statement here is traced to the analyzer: the cues and fallbacks match `analyzer.py` (and the README's
"How it works" table), the confidence values match the fixed per-cue numbers it writes, and the tempo spans match
`docs/output-schema.md`.
"""

from __future__ import annotations

from .features import LABELS, SHORT

POSITIONS = {
    "P1": {
        "looks_like": "set up and still, just before the club starts back",
        "cue": "walking back from P2, the first frame where the hands were at rest",
        "fallback": "first frame of the clip (flagged address_before_clip)",
        "precision": "a judgement position (when exactly is the golfer set?); few reference labels, about 2-3 frames "
        "off at 120 fps in testing",
    },
    "P2": {
        "looks_like": "club shaft parallel to the ground, pointing along the target line",
        "cue": "the clubhead passes the height of the hands on the way up",
        "fallback": "the hands rise through the fitted P2 hand height (club not trackable, confidence 0.6)",
        "precision": "club-based; within 1 frame on most tested 120 fps swings",
    },
    "P3": {
        "looks_like": "lead (left) arm parallel to the ground on the backswing",
        "cue": "the lead wrist rises to lead-shoulder height",
        "fallback": "30 frames (at 120 fps) before the top",
        "precision": "body-based; within 3 frames on most tested 120 fps swings",
    },
    "P4": {
        "looks_like": "the top: the club changes direction",
        "cue": "the middle of the pause of the hands at the top",
        "fallback": None,
        "precision": "the top is a pause, so a frame or two either way is normal (within 2 frames on most tested "
        "120 fps swings)",
    },
    "P5": {
        "looks_like": "lead arm parallel to the ground again on the way down",
        "cue": "the hands drop through the fitted lead-arm-parallel hand height",
        "fallback": "halfway from the top to impact",
        "precision": "the hands move fast here; within 1 frame on the tested 120 fps swings",
    },
    "P6": {
        "looks_like": "shaft parallel to the ground before impact",
        "cue": "the clubhead passes hand height on the way down",
        "fallback": "the hands drop through the fitted P6 hand height (club not trackable, confidence 0.6)",
        "precision": "club-based; within 1 frame on the tested 120 fps swings",
    },
    "P7": {
        "looks_like": "impact: club meets ball",
        "cue": "the lowest point of the hands after the top (sub-frame)",
        "fallback": None,
        "precision": "the highest-confidence cue (0.9); within 1 frame on the tested 120 fps swings",
    },
    "P8": {
        "looks_like": "shaft parallel to the ground after impact",
        "cue": "the clubhead passes hand height after impact",
        "fallback": "the hands rise through the fitted P8 hand height (club not trackable, confidence 0.6)",
        "precision": "club-based; within 1 frame on most tested 120 fps swings (few labels)",
    },
    "P9": {
        "looks_like": "trail (right) arm parallel to the ground in the follow-through",
        "cue": "the shaft points well up in the follow-through (clubhead about 1.15 torso lengths above the hands)",
        "fallback": "the trail wrist rises to trail-shoulder height (confidence 0.6)",
        "precision": "few reference labels; treat as approximate",
    },
    "P10": {
        "looks_like": "finish: body and club at rest",
        "cue": "the hands come to rest after the follow-through",
        "fallback": "last frame of the clip (flagged finish_after_clip, confidence 0.4)",
        "precision": "the weakest position: 'at rest' is a judgement call and can differ from a person's pick "
        "by 10+ frames at 120 fps",
    },
}

TOPICS = {
    "overview": (
        "swingpositions finds the ten P-positions (P1 address to P10 finish) and the tempo of every swing in a "
        "down-the-line video of a right-handed golfer. Pose estimation (MediaPipe) finds the body, a pixel-motion "
        "tracker finds the club, and one readable cue per position places it. Everything runs on your computer."
    ),
    "tempo": (
        "Tempo is timing in real seconds. Backswing = P1 to P4 (address to the top), downswing = P4 to P7 (top to "
        "impact), ratio = backswing / downswing. A ratio of 3:1 means the backswing takes three times as long as "
        "the downswing; tour pros measure about 2.5-3.5:1 (mean about 3) with a downswing of about 0.25-0.31 s. "
        "Amateurs also average about 3 but vary more. A ratio outside the band is not a fault by itself; the "
        "downswing time is where skill shows most. Also reported: takeaway (P1-P2), transition (P4-P5), delivery "
        "(P5-P7) and release (P7-P10)."
    ),
    "confidence": (
        "Each position carries the cue that placed it and a fixed confidence from 0 to 1 for that cue: 0.9 for "
        "impact (lowest hands), 0.85 for P5 and for club-based P2/P6/P8, 0.8 for the top, 0.75 for P3, club-based "
        "P9 and club tracks bridged over more than two frames, 0.7 for address and finish, 0.6 when the club could "
        "not be tracked and hand height was used, 0.4 when the clip ended before the finish settled. It tells you "
        "which rule was used; it is not a measured probability. Check low-confidence positions in the viewer and "
        "move them if they are wrong."
    ),
    "flags": (
        "address_before_clip: the hands were already moving at the start, so P1 is just the first frame. "
        "finish_after_clip: the hands never came to rest, so P10 is the last frame. Start recording before "
        "address and stop after a held finish."
    ),
    "capture-fps": (
        "Phone slow motion is usually stored on a 30 fps timeline. The analyzer needs the real capture rate to "
        "report real seconds, so it infers it from the downswing length in stored frames: under 15 frames at "
        "30 fps is real time, under 45 is 120 fps, longer is 240 fps. Files whose container says 100 fps or more "
        "are taken at their word. If tempo looks 2x off (e.g. a downswing of 0.5 s or 0.12 s), rerun with "
        "--capture-fps 120 or 240 (or 30/60 for real time)."
    ),
    "video-limits": (
        "From one down-the-line video the tool cannot measure clubface angle, club path in degrees, strike "
        "location, ball speed or flight, ground forces, X-factor or body sequencing; a launch monitor or a coach "
        "is needed for those. It measures 2D positions in the picture only, for right-handed golfers filmed down "
        "the line. Face-on video and left-handed golfers are not supported yet."
    ),
    "filming": (
        "1. Down the line: camera behind the golfer, looking along the target line through the hands. "
        "2. Camera at about hand height on a tripod or stand, not hand-held. "
        "3. Whole body and the whole club in frame for the entire swing, with room above the head. "
        "4. Slow motion (120 or 240 fps) if you can; real-time 30 fps works but is less precise. "
        "5. Start before address and stop after a held finish; good light and nobody swinging behind you."
    ),
    "coach": (
        "`swingpositions coach` gives at most one thing to work on (plus one supporting item), what is working, "
        "drills from named coaches and TPI with links, what video cannot tell you, and a next-session checklist. "
        "It compares with research ranges and, with `swingpositions baseline`, with your own swings. With a coach "
        "profile (--coach) it follows your coach's focus; without one it names no coach and says a qualified "
        "coach should decide. It organises evidence; it does not replace a coach. With fewer than five swings "
        "everything is marked provisional."
    ),
}


def position(p) -> dict:
    """Explanation of one P-position (accepts 'P4', 'p4' or 4)."""
    key = str(p).strip().upper()
    if not key.startswith("P"):
        key = "P" + key
    if key not in POSITIONS:
        raise ValueError(f"unknown position {p!r}; use P1 to P10")
    return {"p": key, "name": LABELS[key], **POSITIONS[key]}


def topic_names():
    return SHORT + list(TOPICS)


def explain(topic=None) -> dict:
    """{'topic', 'text'} or a position dict; without a topic, the overview plus every position in one line."""
    if topic is None or str(topic).strip().lower() in ("", "all", "positions"):
        return {
            "topic": "positions",
            "text": TOPICS["overview"],
            "positions": [{"p": p, "name": LABELS[p], "looks_like": POSITIONS[p]["looks_like"]} for p in SHORT],
            "topics": topic_names(),
        }
    t = str(topic).strip()
    if t.upper() in POSITIONS or (t.isdigit() and f"P{t}" in POSITIONS):
        return position(t)
    key = t.lower().replace("_", "-").replace(" ", "-")
    aliases = {"fps": "capture-fps", "slow-motion": "capture-fps", "limits": "video-limits", "ratio": "tempo"}
    key = aliases.get(key, key)
    if key not in TOPICS:
        raise ValueError(f"unknown topic {topic!r}; one of: {', '.join(topic_names())}")
    return {"topic": key, "text": TOPICS[key]}


def format_text(doc) -> str:
    if "positions" in doc:
        lines = [doc["text"], ""]
        lines += [f"{d['p']:>3}  {d['name']}: {d['looks_like']}" for d in doc["positions"]]
        lines += ["", "More: swingpositions explain " + " | ".join(doc["topics"])]
        return "\n".join(lines)
    if "p" in doc:
        out = [
            f"{doc['p']} {doc['name']}: {doc['looks_like']}.",
            f"How it is found: {doc['cue']}.",
        ]
        if doc["fallback"]:
            out.append(f"If that cue is missing: {doc['fallback']}.")
        out.append(f"Precision: {doc['precision']}.")
        return "\n".join(out)
    return doc["text"]
