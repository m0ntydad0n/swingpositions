"""Coach and player profiles for Coach Brain: schema validation and the wording/weights the engine needs.

A coach profile (schema coach-brain/coach.v1) describes the golfer's real coach and what they are working
on; a player profile (coach-brain/player.v1) holds goals, launch-monitor findings and history. Both are
optional. With no coach profile every characteristic gets the same coach weight (1.0) and the text says a
qualified coach should decide; with no player profile there is no ball-flight weighting.

coach.v1
  name            str (required)
  relationship    str            e.g. "weekly lessons since 2025"
  authority_note  str            how the coach's word ranks against Coach Brain's
  pronouns        {subject, object, possessive}   default they / them / their
  focus           [{id, text, short?, since?, links_to_faults: [fault id | {fault, weight?, note?}]}]
                  a linked fault gets weight 1.0 unless given; `note` explains the link in the readout
  fit_hints       {fault id: 0..1}  weight for faults not linked to a focus item (no wording); default 0
  preferred_drills [{name, url?, fixes: [fault ids]}]
  avoid           [{text, faults?: [fault ids]}]
  notes           str

player.v1
  player          {name?, handedness?, goal?}
  launch_monitor  {device?, source?, findings: [str], limits?, miss_pattern?, miss_label?, miss_summary?, miss_card?,
                   path_note?}
                  miss_pattern must be a key of the knowledge base's ball_flight_patterns (e.g. "push")
  video_history, earlier_prescriptions, open_questions, privacy   free-form, kept for the golfer's record
"""

from __future__ import annotations

import json
import os

COACH_SCHEMA = "coach-brain/coach.v1"
PLAYER_SCHEMA = "coach-brain/player.v1"
DEFAULT_PRONOUNS = {"subject": "they", "object": "them", "possessive": "their"}
NO_COACH_AUTHORITY = (
    "No coach profile was given. Coach Brain only organizes evidence; a qualified coach who has seen "
    "you swing should decide what to change."
)


class ProfileError(ValueError):
    pass


def _is_str(x):
    return isinstance(x, str) and x.strip() != ""


def validate_coach(d, fault_ids=None):
    """List of readable problems with a coach profile (empty = valid)."""
    bad = []
    if not isinstance(d, dict):
        return ["coach profile: the top level must be a JSON object"]
    if d.get("schema", COACH_SCHEMA) != COACH_SCHEMA:
        bad.append(f"coach profile: schema is {d.get('schema')!r}, expected {COACH_SCHEMA!r}")
    if not _is_str(d.get("name")):
        bad.append('coach profile: "name" is required (the coach\'s name as it should appear in the readout)')
    for k in ("relationship", "authority_note", "notes"):
        if k in d and d[k] is not None and not isinstance(d[k], str):
            bad.append(f'coach profile: "{k}" must be text')
    pr = d.get("pronouns")
    if pr is not None:
        if not isinstance(pr, dict) or any(k not in DEFAULT_PRONOUNS or not _is_str(v) for k, v in pr.items()):
            bad.append('coach profile: "pronouns" must be an object with text fields subject / object / possessive')
    focus = d.get("focus", [])
    if not isinstance(focus, list):
        bad.append('coach profile: "focus" must be a list')
        focus = []
    seen = set()
    for i, f in enumerate(focus):
        where = f"coach profile: focus[{i}]"
        if not isinstance(f, dict):
            bad.append(f"{where} must be an object")
            continue
        if not _is_str(f.get("text")):
            bad.append(f'{where}: "text" is required')
        if f.get("id") in seen:
            bad.append(f"{where}: duplicate id {f.get('id')!r}")
        seen.add(f.get("id"))
        links = f.get("links_to_faults", [])
        if not isinstance(links, list):
            bad.append(f'{where}: "links_to_faults" must be a list')
            continue
        for j, ln in enumerate(links):
            fid = ln if isinstance(ln, str) else (ln.get("fault") if isinstance(ln, dict) else None)
            if not _is_str(fid):
                bad.append(
                    f'{where}.links_to_faults[{j}]: give a fault id or {{"fault": id, "weight": 0..1, "note": text}}'
                )
                continue
            if fault_ids is not None and fid not in fault_ids:
                bad.append(f"{where}.links_to_faults[{j}]: unknown fault id {fid!r} (see the knowledge base for ids)")
            if isinstance(ln, dict) and "weight" in ln and not _weight_ok(ln["weight"]):
                bad.append(f"{where}.links_to_faults[{j}]: weight must be a number from 0 to 1")
    hints = d.get("fit_hints", {})
    if not isinstance(hints, dict):
        bad.append('coach profile: "fit_hints" must be an object {fault id: 0..1}')
    else:
        for fid, w in hints.items():
            if fault_ids is not None and fid not in fault_ids:
                bad.append(f"coach profile: fit_hints has an unknown fault id {fid!r}")
            if not _weight_ok(w):
                bad.append(f"coach profile: fit_hints[{fid!r}] must be a number from 0 to 1")
    for i, dr in enumerate(d.get("preferred_drills", []) or []):
        if not isinstance(dr, dict) or not _is_str(dr.get("name")):
            bad.append(f'coach profile: preferred_drills[{i}] needs a "name"')
            continue
        for fid in dr.get("fixes", []) or []:
            if fault_ids is not None and fid not in fault_ids:
                bad.append(f"coach profile: preferred_drills[{i}] fixes unknown fault id {fid!r}")
        if dr.get("url") is not None and not str(dr["url"]).startswith(("http://", "https://")):
            bad.append(f"coach profile: preferred_drills[{i}].url must start with http:// or https://")
    for i, av in enumerate(d.get("avoid", []) or []):
        if not isinstance(av, dict) or not _is_str(av.get("text")):
            bad.append(f'coach profile: avoid[{i}] needs a "text"')
    return bad


def validate_player(d, patterns=None):
    bad = []
    if not isinstance(d, dict):
        return ["player profile: the top level must be a JSON object"]
    if d.get("schema", PLAYER_SCHEMA) != PLAYER_SCHEMA:
        bad.append(f"player profile: schema is {d.get('schema')!r}, expected {PLAYER_SCHEMA!r}")
    if "player" in d and not isinstance(d["player"], dict):
        bad.append('player profile: "player" must be an object')
    lm = d.get("launch_monitor")
    if lm is not None:
        if not isinstance(lm, dict):
            bad.append('player profile: "launch_monitor" must be an object')
        else:
            if not isinstance(lm.get("findings", []), list):
                bad.append("player profile: launch_monitor.findings must be a list of text")
            mp = lm.get("miss_pattern")
            if mp is not None and patterns is not None and mp not in patterns:
                bad.append(f"player profile: launch_monitor.miss_pattern {mp!r} is not one of {sorted(patterns)}")
            if mp is not None and not _is_str(lm.get("miss_label")):
                bad.append(
                    'player profile: launch_monitor.miss_label is required with miss_pattern (e.g. "push to the right")'
                )
    return bad


def _weight_ok(w):
    return isinstance(w, (int, float)) and not isinstance(w, bool) and 0 <= w <= 1


def load_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        raise ProfileError(f"{path}: not valid JSON ({e})") from None


def load_coach(path, fault_ids=None):
    if not path:
        return None
    d = load_json(path)
    bad = validate_coach(d, fault_ids)
    if bad:
        raise ProfileError(f"{os.path.basename(path)}:\n  " + "\n  ".join(bad))
    return d


def load_player(path, patterns=None):
    if not path:
        return None
    d = load_json(path)
    bad = validate_player(d, patterns)
    if bad:
        raise ProfileError(f"{os.path.basename(path)}:\n  " + "\n  ".join(bad))
    return d


# ------------------------------------------------------------------------------------------ coach
class Coach:
    """Weights and wording from an optional coach profile."""

    def __init__(self, d=None):
        self.d = d
        self.present = d is not None
        self.name = d["name"] if d else None
        p = dict(DEFAULT_PRONOUNS)
        p.update((d or {}).get("pronouns") or {})
        self.pron = p
        self.links = {}  # fault id -> (focus item, link dict)
        for f in (d or {}).get("focus", []):
            for ln in f.get("links_to_faults", []):
                ln = {"fault": ln} if isinstance(ln, str) else ln
                self.links.setdefault(ln["fault"], (f, ln))
        self.hints = (d or {}).get("fit_hints", {}) or {}

    def fit(self, fault_id):
        """0..1 closeness to the coach's focus; None without a profile."""
        if not self.present:
            return None
        if fault_id in self.links:
            return float(self.links[fault_id][1].get("weight", 1.0))
        return float(self.hints.get(fault_id, 0.0))

    def factor(self, fault_id):
        """Score multiplier: 1.0 without a profile, 0.5..1.0 with one."""
        f = self.fit(fault_id)
        return 1.0 if f is None else 0.5 + 0.5 * f

    def link(self, fault_id):
        """ "<name>'s <focus phrase>" for a fault linked to a focus item, else None."""
        if not self.present or fault_id not in self.links:
            return None
        f, _ = self.links[fault_id]
        return f"{self.name}'s {f.get('short') or f['text'][0].lower() + f['text'][1:]}"

    def link_note(self, fault_id):
        if not self.present or fault_id not in self.links:
            return None
        return self.links[fault_id][1].get("note")

    def focus_texts(self):
        return [f["text"] for f in (self.d or {}).get("focus", [])]

    def preferred_drills(self, fault_id):
        return [d for d in (self.d or {}).get("preferred_drills", []) or [] if fault_id in (d.get("fixes") or [])]

    def avoid_for(self, fault_id):
        return [a["text"] for a in (self.d or {}).get("avoid", []) or [] if fault_id in (a.get("faults") or [])]

    # wording ---------------------------------------------------------------------------------
    def who(self):
        return self.name if self.present else "a coach"

    def authority(self):
        return (
            self.d.get("authority_note")
            if self.present and self.d.get("authority_note")
            else (
                f"{self.name}'s priorities outrank Coach Brain's; Coach Brain organizes evidence and suggests, {self.name} decides."
                if self.present
                else NO_COACH_AUTHORITY
            )
        )

    def checklist_line(self):
        if self.present:
            return f"Show {self.name} the priority clips before changing anything; {self.pron['possessive']} plan comes first."
        return (
            "Show the priority clips to a qualified coach before changing anything; "
            "Coach Brain suggests, a coach who has seen you swing decides."
        )

    def plan_line(self):
        if self.present:
            return f"{self.name}'s plan comes first."
        return "A qualified coach who has seen you swing should decide what to change."

    def card(self):
        if not self.present:
            return None
        return {"label": self.name, "suffix": f"Show {self.pron['object']} the clips first."}


# ------------------------------------------------------------------------------------------ player
class Player:
    def __init__(self, d=None):
        self.d = d or {}
        self.present = d is not None
        self.lm = self.d.get("launch_monitor") or {}
        self.pattern = self.lm.get("miss_pattern")

    def ball_link(self, fault):
        """(link word or None, note) for this fault against the player's miss pattern."""
        bf = fault.get("ball_flight_links") or {}
        if not self.pattern:
            return None, bf.get("note", "")
        return (bf.get("patterns") or {}).get(self.pattern, "none"), bf.get("note", "")

    def miss_label(self):
        return self.lm.get("miss_label") if self.pattern else None

    def context(self):
        p = self.d.get("player") or {}
        return {
            "ball_flight": (self.lm.get("findings") or [])[:2],
            "ball_flight_limits": self.lm.get("limits"),
            "goal": p.get("goal"),
        }

    def ball_flight_card(self):
        if self.pattern:
            lead = (
                self.lm.get("miss_card")
                or f"Your {self.lm.get('device') or 'launch monitor'} numbers show a {self.lm['miss_label']}"
            )
            return f"{lead}; video cannot see face or path, so this is a link to check, not a proof."
        return "Video cannot see face or path, so any ball-flight link here is a lead to check on a launch monitor, not a proof."

    def ball_flight_sentence(self):
        """'Your <device> numbers say <summary>.' or None."""
        if self.pattern and self.lm.get("miss_summary"):
            return f"Your {self.lm.get('device') or 'launch monitor'} numbers say {self.lm['miss_summary']}."
        return None
