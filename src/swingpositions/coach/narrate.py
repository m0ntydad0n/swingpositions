"""Coach Brain readout: coach_report.json -> READOUT.md, plus a checker that every number in the prose is in the report.

The prose is built only from the report (no LLM). check_readout() fails when a number written in the READOUT does not
appear in the report at the precision it is written (numbers inside links, swing ids and P-labels are ignored; '3.7:1'
reads as the number 3.7).
"""

from __future__ import annotations

import re

PLAIN = {
    "early_extension": ("your hips moving toward the ball on the way down",
                        "Early extension means the pelvis moves toward the ball in the downswing, so the body takes up "
                        "the room the arms need."),
    "loss_of_posture": ("standing up out of your forward bend",
                        "Losing posture means the forward bend you set at address (hips back, chest over the ball) gets "
                        "more upright during the swing."),
    "stuck_inside": ("the hands coming down low and deep behind you",
                     "Stuck means the hands and club come down too far under and behind the body, so the arms have to "
                     "save it with the hands."),
    "flat_shoulder_plane": ("a flatter shoulder turn going back",
                            "A flat shoulder turn means the lead shoulder turns level instead of working down toward the ball."),
    "head_rise": ("your head rising going back", "The head moving up in the backswing, usually because the body is standing up."),
}  # fmt: skip
WHY = {
    "early_extension": ("TPI links this move to a block right and a hook left: when the hips move in toward the ball the "
                        "arms lose their room, and the easy way out is to hold the face open and push it."),
    "loss_of_posture": ("TPI links losing posture to a block right and a hook left, and two studies found that holding "
                        "forward tilt steady goes with better ball striking."),
    "stuck_inside": "Coaches see a stuck delivery followed by a flip or a block.",
}  # fmt: skip
LOOK = {
    "early_extension": "watch the gap between your backside and where it started",
    "loss_of_posture": "compare how bent over you are at the top with address",
    "stuck_inside": "look at where your hands are against your trail hip",
}


def you(t):
    t = re.sub(r"\bhis\b", "your", t or "")
    return re.sub(r"\bhim\b", "you", t)


def first(t, n=2, max_words=None):
    parts = re.split(r"(?<=[.!?])\s+", t.strip())
    out = " ".join(parts[:n])
    if max_words and len(out.split()) > max_words and n > 1:
        return first(t, n - 1, max_words)
    return out


def f2(x):
    return f"{x:.2f}"


def club_word(c):
    return {"driver": "driver", "fairway": "fairway wood", "iron": "iron", None: "club unknown"}.get(c, c)


def swing_ref(e, viewer_url=None):
    text = f"swing {e['swing_n']} ({club_word(e['club'])}) at {e['p']}"
    if viewer_url:
        return f"[{text}]({viewer_url.rstrip('/')}/#/swing/{e['swing_id']}/{e['p']})"
    return f"{text} (frame {e['frame']} of {e['swing_id']})"


def fmt_unit(v, unit):
    if unit == "T":
        return f"{f2(v)} torso lengths"
    if unit == "deg":
        return f"{v} deg"
    if unit == "s":
        return f"{f2(v)} s"
    return f"{v}"


def section(f, r, full, viewer_url):
    out = []
    W = r.get("wording") or {}
    gloss = PLAIN.get(f["id"], (f["name"].lower(), ""))[1]
    if gloss:
        out += [gloss, ""]
    v = f["value_median"]
    rl = f["research_line"]
    shows = ""
    if f["id"] == "early_extension" and v is not None:
        shows = (f"By impact the back of your pelvis has moved {f2(v)} torso lengths (about {f['approx_inches']:g} in) "
                 "toward the ball from where it was at address. ")  # fmt: skip
        if rl:
            shows += (f"TPI's line for this is {f2(rl['value'])} torso lengths, and you were past it on "
                      f"{f['research_flagged']} of {f['of']} swings. ")  # fmt: skip
    elif v is not None:
        shows = (
            f"{f['metric_label']}: {fmt_unit(v, f['unit'])} (median of {f['of']} swing{'s' if f['of'] != 1 else ''}). "
        )
        if rl:
            shows += (
                f"The {rl['source']} line is {rl['value']}; you were past it on {f['research_flagged']} of {f['of']}. "
            )
    w = f.get("vs_baseline_word")
    if w == "about your normal":
        shows += "That is about your normal, so it is your pattern, not something new."
    elif w:
        shows += f"Compared with your baseline that is {w}."
    out += ["**What the video shows.** " + shows.strip(), ""]
    frames = ", ".join(swing_ref(e, viewer_url) for e in f["evidence"][:3])
    out += [f"Open {frames} and step back to P1: {LOOK.get(f['id'], 'compare it with address')}.", ""]
    if full:
        lead = (W.get("ball_flight_sentence") + " ") if W.get("ball_flight_sentence") else ""
        out += ["**Why it matters for your ball flight.** " + lead + WHY.get(f["id"], you(f["ball_flight"]["note"]))
                + " Video can't see your face or path, so treat this as a likely link to check on a launch monitor, "
                "not a proven cause.", ""]  # fmt: skip
        if f.get("coach_link"):
            name = W["coach_name"]
            note = (W.get("coach_link_notes") or {}).get(f["id"])
            out += [f"**How it fits {name}'s plan.** It sits next to {f['coach_link']}" + (f": {note}. " if note else ". ")
                    + f"{name} decides; take {W['coach_object']} the clips before changing anything.", ""]  # fmt: skip
            if f.get("coach_avoid"):
                out += [f"{name} asked you to avoid: " + "; ".join(f["coach_avoid"]) + ".", ""]
        up = f.get("upstream") or []
        if f["id"] == "early_extension":
            if not up:
                out += [
                    "The checks before it (top to halfway down) look clean, so working on it directly makes sense.",
                    "",
                ]
            else:
                u = up[0]
                out += [f"**One thing upstream.** {PLAIN.get(u['id'], (u['name'].lower(), ''))[0].capitalize()} also "
                        f"showed up ({u['flagged']} of {u['of']} swings). Coaches say to trace a hip move back to the "
                        f"delivery first, so look at P6 with {W.get('coach_who', 'a coach')} before drilling the hips "
                        "on their own.", ""]  # fmt: skip
    if r["session"].get("provisional"):
        out += [f"With {r['session']['swings_used']} swing{'s' if r['session']['swings_used'] != 1 else ''} this is a "
                "lead to check, not a pattern.", ""]  # fmt: skip
    return out


def readout(r, viewer_url=None, title=None):
    s = r["session"]
    F = {f["id"]: f for f in r["findings"]}
    pri = F.get(r["priority"]) if r["priority"] else None
    sup = F.get(r["supporting"]) if r["supporting"] else None
    strengths = [f for f in r["findings"] if f["status"] == "strength"]
    W = r.get("wording") or {}
    head = title or s["label"]
    L = [f"# {head[0].upper() + head[1:]}: coach readout" if head else "# Coach readout", ""]
    t = s["tempo"]
    clubs = ", ".join(f"{n} {club_word(c)}{'s' if n != 1 and c != 'unknown' else ''}" for c, n in s["clubs"].items())
    L += [f"**{r['headline']}**", ""]
    L.append(f"I looked at {s['swings_used']} swing{'s' if s['swings_used'] != 1 else ''} ({clubs}) filmed down the line. "
             f"Median tempo {f2(t['backswing_s']['median'])} s back and {f2(t['downswing_s']['median'])} s down, about "
             f"{t['ratio']['median']}:1. {s['comparison']}")  # fmt: skip
    if s.get("provisional_note"):
        L += ["", s["provisional_note"]]
    L.append("")
    L += ["## What's working", ""]
    shown = 0
    for f in strengths[:3]:
        ev = f["evidence"][0] if f["evidence"] else None
        if f["id"] == "tempo_rhythm":
            where = (t.get("vs_research") or {}).get("downswing_s", {}) or {}
            rel = {"inside": "which sits in", "below": "quicker than", "above": "slower than"}.get(
                where.get("where"), "compared with"
            )
            line = (f"**Your rhythm.** Downswing {f2(t['downswing_s']['median'])} s from the top to impact, {rel} the "
                    f"{where.get('low')} to {where.get('high')} s measured for tour pros, with an unhurried "
                    f"{f2(t['backswing_s']['median'])} s backswing. The research says the downswing is where skill shows "
                    "up in tempo.")  # fmt: skip
        elif f["id"] == "stable_tilt":
            line = (f"**You hold your forward bend from the top into impact** on {f['flagged']} of {f['of']} swings. "
                    "That is the posture number the research ties to good ball striking.")  # fmt: skip
        elif f["id"] == "trail_heel_release":
            line = (f"**Your trail side gets off the ground through the ball** on {f['flagged']} of {f['of']} swings: "
                    "the trail heel is well up by the time the shaft is level after impact.")  # fmt: skip
        else:
            line = f"**{f['name']}** on {f['flagged']} of {f['of']} swings."
        if ev:
            line += f" See {swing_ref(ev, viewer_url)}."
        L.append(f"- {line}")
        shown += 1
    if not shown:
        L.append(
            "- Nothing stood out as a clear strength in this set, which says more about the number of swings than about you."
        )
    L.append("")
    if pri:
        L += [f"## The one thing: {pri['name'].lower()}", ""]
        L.extend(section(pri, r, True, viewer_url))
    if sup:
        L += [f"## Also worth knowing: {sup['name'].lower()}", ""]
        L.extend(section(sup, r, False, viewer_url))
    if r["next_session"]["drill_block"]:
        L += ["## Drill block", ""]
        for blk in r["next_session"]["drill_block"]:
            L += [f"For **{blk['item'].lower()}** ({blk['dose']}):", ""]
            for d in blk["drills"]:
                src = d["source"].split(" - ")[0].split(" (")[0]
                L.append(
                    f"- **{d['name']}** ({src}). {first(d['how'], 2, 40)}"
                    + (f" [Source]({d['url']})" if d.get("url") else "")
                )
            L.append("")
        if pri:
            for d in pri["disagreements"][:1]:
                L += [
                    f"Coaches disagree here ({d['topic'].lower()}). The rule I'm following: {first(d['how_to_handle'], 2)}",
                    "",
                ]
    L += ["## What not to worry about", ""]
    clear = [f for f in r["findings"] if f["status"] == "clear" and f["kind"] == "fault"]
    names = [f["name"].lower() for f in clear][:5]
    if names:
        L.append(f"- These checks came back clean: {', '.join(names)}.")
    ott = next((f for f in r["findings"] if f["id"] == "over_the_top"), None)
    if ott and ott["status"] in ("watch", "clear") and W.get("path_note") and ott["ball_flight"]["link"] == "opposite":
        L.append(f"- Over the top. {W['path_note']}, the opposite pattern, so a hand-path reading that hints at it from "
                 "this camera is not worth chasing.")  # fmt: skip
    L.append("- Anything about the clubface, path in degrees, strike or how hard you hit it. Video can't measure those; "
             "a launch monitor can.")  # fmt: skip
    L.append(f"- {s['face_on_note']}")
    not_checked = [x for x in r["not_checked"] if x["reason"].startswith("Needs your own baseline")]
    if not_checked:
        L.append(f"- {len(not_checked)} checks only compare you with yourself and were skipped without a baseline: "
                 + ", ".join(x["name"].lower() for x in not_checked) + ".")  # fmt: skip
    L.append("")
    L += ["## Next session checklist", ""]
    for c in r["next_session"]["capture"]:
        L.append(f"- [ ] {c}")
    for m in r["next_session"]["measure_next"]:
        med = m.get("baseline_median")
        what = m.get("plain") or m["label"]
        L.append(f"- [ ] Re-measure {m['label'].lower()}" + (f" (your baseline median {med})" if med is not None else "")
                 + f". {m['target']}" + (f" ({what[0].lower() + what[1:]})" if m.get("plain") else ""))  # fmt: skip
    L.append(f"- [ ] {r['next_session']['coach']}")
    L += ["", "---", ""]
    L.append(f"How this was made: {r['how_it_works'][1]} {r['how_it_works'][3]} {r['how_it_works'][4]}"
             + (f" {r['how_it_works'][5]}" if len(r["how_it_works"]) > 5 else ""))  # fmt: skip
    L.append("")
    L.append("Coach Brain organises evidence from video; it does not replace a coach who has seen you swing.")
    L.append("")
    return "\n".join(L)


# ------------------------------------------------------------------------------------------ checker
NUM = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w])")


def report_numbers(o, out=None):
    out = set() if out is None else out
    if isinstance(o, bool) or o is None:
        return out
    if isinstance(o, (int, float)):
        out.add(float(o))
    elif isinstance(o, str):
        for m in NUM.finditer(o.replace("_", " ")):
            out.add(float(m.group()))
    elif isinstance(o, dict):
        for v in o.values():
            report_numbers(v, out)
    elif isinstance(o, list):
        for v in o:
            report_numbers(v, out)
    return out


def prose_numbers(md):
    text = re.sub(r"\]\([^)]*\)", "]", md)  # link targets
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"\b[A-Za-z]+[_-][\w-]+\b", " ", text)  # ids like swing-1, metric keys
    text = re.sub(r"\bP\d+\b", " ", text)  # P-positions
    text = re.sub(r":1\b", " ", text)  # ratio notation 3.7:1
    return [m.group() for m in NUM.finditer(text)]


def check_readout(md, report):
    """Numbers written in the readout that are not in the report (empty list = OK)."""
    nums = report_numbers(report)
    bad = []
    for s in prose_numbers(md):
        d = len(s.split(".")[1]) if "." in s else 0
        x = abs(float(s))
        if not any(abs(round(abs(n), d) - x) < 1e-9 for n in nums):
            bad.append(s)
    return bad
