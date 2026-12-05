"""Coach Brain engine: analysed swings -> an evidence-graded coaching report. Deterministic, no network, no LLM.

How a report is put together
  1. Measure every swing with coach.metrics (2D down-the-line geometry at the P positions). Checks that need a body
     part that is out of frame are switched off for that swing.
  2. Compare each value with your own baseline (``swingpositions baseline``), same club first, when you give one, and
     with the research range for that metric. Without a baseline, checks whose threshold is personal are skipped and
     only research lines are used.
  3. Run every knowledge-base detector. A detector fires on a swing when one of its usable rules fires.
  4. Score each flagged item: size (vs baseline and research) x consistency (share of swings, shrunk when there are few)
     x confidence (view, visual-check verdict, threshold source, frame rate) x ball-flight link (only with a player
     profile that names a miss pattern) x fit with your coach's focus (only with a coach profile). At most one priority
     and one supporting item; the rest are 'watch'. Opposing fixes are never paired.
  5. Progress (with a baseline): changes that sit outside your own middle half on every swing that measured it.
  6. Next-session plan: capture, drill block, what to re-measure.

Coach Brain organises evidence. It does not replace a coach.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections import Counter
from importlib import resources

import numpy as np

from . import metrics as M
from .profiles import Coach, Player, load_coach, load_player

ENGINE_VERSION = "swingpositions-coach/1.0"
REPORT_SCHEMA = "coach-brain/report.v2"
BASELINE_SCHEMA = "swingpositions/coach-baseline.v1"
SRC_W = {"TPI": 0.9, "TPI-derived": 0.85, "paper": 0.9, "personal-baseline": 0.8, "reasoned": 0.5}
VERDICT_W = {"valid": 1.0, "descriptor": 0.6, "unreliable": 0.0}
BALL_W = {"supports": 1.0, "possible": 0.7, "none": 0.5, "opposite": 0.2}
# fixes that pull in opposite directions (Hardy's plus/minus; TGM component compatibility): never paired
CONFLICTS = {
    frozenset(p)
    for p in [("over_the_top", "stuck_inside"), ("hiking", "stuck_inside"), ("narrow_top", "flat_shoulder_plane")]
}
KEY_P = {
    "early_extension": "P7", "loss_of_posture": "P7", "flat_shoulder_plane": "P4", "over_the_top": "P5",
    "stuck_inside": "P6", "hiking": "P6", "casting": "P5", "flying_elbow": "P4", "narrow_top": "P4", "head_rise": "P4",
    "late_buckle": "P8", "hanging_back": "P8", "tempo_rushed": "P4", "tempo_inconsistent": "P4", "stable_tilt": "P7",
    "tempo_rhythm": "P4", "trail_heel_release": "P8", "sway": "P4", "slide": "P7", "reverse_spine": "P4", "forward_lunge": "P6",
}  # fmt: skip
SPEC_KEY = {
    "personal_p90": "p90",
    "personal_p10": "p10",
    "personal_median": "median",
    "personal_q1": "q1",
    "personal_q3": "q3",
}
VIEW = {"down-the-line": "down_the_line", "down_the_line": "down_the_line", "face-on": "face_on", "face_on": "face_on"}
CLUBS = ("driver", "fairway", "iron")


def rnd(x, d=3):
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return None
    return round(float(x), d)


def load_kb():
    with resources.files("swingpositions.coach").joinpath("kb.json").open("r", encoding="utf-8") as f:
        return json.load(f)


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()[:16]


def sha_file(path):
    if not path:
        return None
    with open(path, "rb") as f:
        return sha_bytes(f.read())


def _slug(text, fallback="swing"):
    s = re.sub(r"[^A-Za-z0-9_-]+", "-", str(text)).strip("-")[:64]
    return s or fallback


# ------------------------------------------------------------------------------------------ input
def swing_ids(result, fallback_name):
    """Swing ids the viewer uses: the video's name without extension, plus -<index> for multi-swing videos."""
    rv = result.get("video") or {}
    base = _slug(os.path.splitext(os.path.basename(rv.get("name") or fallback_name))[0])
    many = len(result["swings"]) > 1
    return [f"{base}-{sw['index']}" if many else base for sw in result["swings"]]


def check_result(result, where="result"):
    if result.get("schema_version") != 1 or not isinstance(result.get("swings"), list):
        raise ValueError(f"{where}: expected a result written by `swingpositions analyze` (schema_version 1)")
    for sw in result["swings"]:
        ps = {e["p"] for e in sw.get("events", [])}
        missing = [p for p in M_P if p not in ps]
        if missing:
            raise ValueError(f"{where}: swing {sw.get('index')} has no {', '.join(missing)}")


M_P = ("P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8", "P9", "P10")


def measure_swing(track, result, sw, club=None):
    """(metrics, metrics switched off, coverage, club, club_source) for one swing of a result."""
    swd = {"capture_fps": result["capture_fps"], "events": sw["events"], "tempo": sw["tempo"]}
    n = len(track["lm"])
    last = max(e["frame"] for e in sw["events"])
    if last >= n:
        raise ValueError(f"the track has {n} frames but the swing's P10 is frame {last}: wrong track for this result?")
    view = VIEW.get(str(result.get("view", "down-the-line")).lower(), "down_the_line")
    if view == "face_on":
        m = M.face_on_metrics(track, swd)
        return m, [], M.coverage(track, swd), club, ("user" if club else None), view
    m = M.swing_metrics(track, swd)
    cov = M.coverage(track, swd)
    dropped = M.drop_uncovered(m, cov)
    src = "user" if club else None
    if not club:
        club, _ = M.club_estimate(m, track, swd)
        src = "estimated" if club else None
    return m, dropped, cov, club, src, view


# ------------------------------------------------------------------------------------- baseline
def build_baseline(swings, label=None):
    """Personal baseline from measured swings: [{id, club, club_source, capture_fps, view, metrics}]."""
    if not swings:
        raise ValueError("no swings to build a baseline from")
    per = {s["id"]: {k: s["metrics"][k] for k in sorted(s["metrics"])} for s in swings}
    bands = {}
    keys = sorted({k for s in swings for k, v in s["metrics"].items() if isinstance(v, (int, float)) and v is not None})
    for k in keys:
        b = {}
        for g in ("all", *CLUBS, "long"):
            vals = [
                s["metrics"][k]
                for s in swings
                if s["metrics"].get(k) is not None
                and (g == "all" or s["club"] == g or (g == "long" and s["club"] in ("driver", "fairway")))
            ]
            if not vals:
                continue
            p10, q1, med, q3, p90 = np.percentile(vals, [10, 25, 50, 75, 90])
            b[g] = {"n": len(vals), "p10": rnd(p10), "q1": rnd(q1), "median": rnd(med), "q3": rnd(q3), "p90": rnd(p90)}
        bands[k] = b
    return {
        "schema": BASELINE_SCHEMA,
        "label": label or f"your {len(swings)} baseline swings",
        "n_swings": len(swings),
        "swings": {
            s["id"]: {
                "club": s["club"],
                "club_source": s["club_source"],
                "capture_fps": s["capture_fps"],
                "view": s["view"],
            }
            for s in swings
        },
        "per_swing": per,
        "bands": bands,
    }


def check_baseline(b):
    if not isinstance(b, dict) or b.get("schema") != BASELINE_SCHEMA:
        raise ValueError(f"baseline: expected a file written by `swingpositions baseline` (schema {BASELINE_SCHEMA})")
    for k in ("per_swing", "bands", "swings"):
        if not isinstance(b.get(k), dict):
            raise ValueError(f"baseline: missing {k}")
    return b


class Baseline:
    def __init__(self, b):
        self.b = b
        self.per = b["per_swing"]
        self.clubs = {k: v.get("club") for k, v in b["swings"].items()}
        self.label = b.get("label") or "your baseline"

    def group(self, club):
        if club in CLUBS and sum(1 for c in self.clubs.values() if c == club) >= 5:
            return club
        if club in ("driver", "fairway"):
            return "long"
        return "all"

    def values(self, metric, group, exclude=None):
        out = []
        for sid, m in sorted(self.per.items()):
            if sid == exclude or m.get(metric) is None:
                continue
            c = self.clubs.get(sid)
            if group == "all" or c == group or (group == "long" and c in ("driver", "fairway")):
                out.append(m[metric])
        return np.array(out, float)

    def compare(self, metric, value, club, exclude=None):
        if value is None:
            return None
        g = self.group(club)
        v = self.values(metric, g, exclude)
        if len(v) < 5:
            g = "all"
            v = self.values(metric, g, exclude)
        if not len(v):
            return None
        p10, q1, med, q3, p90 = np.percentile(v, [10, 25, 50, 75, 90])
        pct = (np.sum(v < value) + 0.5 * np.sum(v == value)) / len(v) * 100
        iqr = q3 - q1
        return {
            "group": g, "n": int(len(v)), "median": rnd(med), "q1": rnd(q1), "q3": rnd(q3), "p10": rnd(p10), "p90": rnd(p90),
            "percentile": int(round(pct)), "z_iqr": rnd((value - med) / iqr if iqr > 1e-9 else 0.0, 2),
            "outside_iqr": "above" if value > q3 else ("below" if value < q1 else None),
        }  # fmt: skip

    def threshold(self, metric, spec):
        b = (self.b["bands"].get(metric) or {}).get("all")
        if not b or b["n"] < 5:
            return None
        return b[SPEC_KEY[spec]]


def research(kb, metric, value):
    r = kb["ranges"].get(metric)
    if not r or value is None:
        return None
    lo, hi = r.get("low"), r.get("high")
    where = None
    if lo is not None and value < lo:
        where = "below"
    elif hi is not None and value > hi:
        where = "above"
    elif lo is not None or hi is not None:
        where = "inside"
    return {"label": r["label"], "low": lo, "high": hi, "unit": r["unit"], "where": where, "sources": r["sources"],
            "note": r.get("note")}  # fmt: skip


def fires(op, x, thr):
    return {">": x > thr, "<": x < thr, ">=": x >= thr, "<=": x <= thr}[op]


# --------------------------------------------------------------------------------------- detection
def resolve_rules(fault, B):
    """Detector rules with personal thresholds resolved against the baseline (None = rule skipped)."""
    out = []
    for r in fault["detector"]["rules"]:
        r = dict(r)
        if r["threshold_source"] == "personal-baseline":
            r["value"] = B.threshold(r["metric"], r["value_spec"]) if B else None
            if r["value"] is None:
                r["skipped_because"] = (
                    "needs your own baseline" if not B else "too few baseline swings with this measurement"
                )
        out.append(r)
    return out


def detect_swing(fault, rules, m, view, session_stats):
    """-> None (not applicable) or {fired, value, rules: [...]}"""
    det = fault["detector"]
    need = fault["view_required"]
    if need == "face_on" and view != "face_on":
        return None
    if need == "down_the_line" and view != "down_the_line":
        return None
    used = []
    for r in rules:
        if not r["usable"] or r["value"] is None:
            continue
        key = r["metric"]
        x = session_stats.get(key.split(":", 1)[1]) if key.startswith("session:") else m.get(key)
        if x is None:
            continue
        used.append({"metric": key, "value": rnd(x), "op": r["op"], "threshold": r["value"], "source": r["threshold_source"],
                     "fired": bool(fires(r["op"], x, r["value"])), "verdict": r["metric_verdict"]})  # fmt: skip
    if not used:
        return None
    combine = det.get("combine", "any")
    fired = all(x["fired"] for x in used) if combine == "all" else any(x["fired"] for x in used)
    prim = det["primary"]
    pv = session_stats.get(prim.split(":", 1)[1]) if prim.startswith("session:") else m.get(prim)
    return {"fired": fired, "value": rnd(pv), "rules": used}


def pick_drills(fault, k, prefer="coach"):
    """k drills, mixed sources: a coach swing drill, a TPI swing drill, then a body drill or a second coach."""
    ds = fault["drills"]
    out, used = [], set()

    def take(pred):
        for d in ds:
            if d["name"] not in {x["name"] for x in out} and pred(d) and d["source"] not in used:
                out.append(d)
                used.add(d["source"])
                return True
        return False

    if prefer == "tpi":
        take(lambda d: d["source_type"] == "tpi" and d["kind"] == "swing")
        used.discard("TPI")
        take(lambda d: d["source_type"] == "tpi" and d["kind"] == "swing")
    take(lambda d: d["source_type"] == "coach" and not d.get("derived"))
    take(lambda d: d["source_type"] == "tpi" and d["kind"] == "swing")
    take(lambda d: d["source_type"] == "tpi" and d["kind"] == "body") or take(lambda d: d["source_type"] == "coach")
    for d in ds:
        if len(out) >= k:
            break
        if d["name"] not in {x["name"] for x in out}:
            out.append(d)
    keys = ("name", "how", "source", "source_type", "url", "kind")
    return [{key: d.get(key) for key in keys} for d in out[:k]]


def with_coach_drills(C, fid, drills, k):
    own = [
        {"name": d["name"], "how": d.get("how") or f"One of {C.name}'s drills for this.", "source": C.name,
         "source_type": "coach-profile", "url": d.get("url"), "kind": d.get("kind", "swing")}
        for d in C.preferred_drills(fid)
    ]  # fmt: skip
    if not own:
        return drills
    names = {d["name"] for d in own}
    return (own + [d for d in drills if d["name"] not in names])[: max(k, len(own))]


# ------------------------------------------------------------------------------------------ report
HEAD_FAULT = {
    "early_extension": "early extension (your hips moving toward the ball by impact)",
    "loss_of_posture": "standing up out of your forward bend",
    "stuck_inside": "the club coming down too far under you",
}
HEAD_STRENGTH = {
    "stable_tilt": "holding your forward bend into impact",
    "tempo_rhythm": "your rhythm",
    "trail_heel_release": "getting off your trail side",
}


def headline(label, pri, strengths, n, provisional):
    lead = f"{n} swing{'s' if n != 1 else ''}" + (f" from {label}" if label else "")
    if pri:
        h = f"{lead}: the one thing to work on is {HEAD_FAULT.get(pri['id'], pri['name'].lower())}"
        if strengths:
            posture = {"early_extension", "loss_of_posture"}
            pool = [f for f in strengths if not (pri["id"] in posture and f["id"] == "stable_tilt")] or strengths
            st = sorted(pool, key=lambda f: (-f["flagged"] / max(1, f["of"]), f["id"]))[0]
            h += f"; {HEAD_STRENGTH.get(st['id'], st['name'].lower())} is working"
    else:
        h = f"{lead}: nothing stood out clearly enough to change"
    if provisional:
        h += " (provisional: too few swings)"
    return h + "."


def build_report(swings, *, kb=None, baseline=None, coach=None, player=None, label=None, inputs=None):
    """Coaching report for measured swings.

    swings: [{id, n, view, mode, capture_fps, club, club_source, source, events {P: frame}, tempo, metrics,
    metrics_off, coverage}] (see measure_results). baseline/coach/player: loaded dicts or None.
    """
    kb = kb or load_kb()
    B = Baseline(check_baseline(baseline)) if baseline else None
    C = Coach(coach)
    P = Player(player)
    if not swings:
        raise ValueError("no swings to coach")
    per = [dict(s, flags=[]) for s in swings]
    n = len(per)
    in_base = bool(B) and all(s["id"] in B.per for s in per)
    dtl = [s for s in per if s["view"] == "down_the_line"]
    fo = [s for s in per if s["view"] == "face_on"]
    cons = M.session_consistency([s["metrics"] for s in per])
    session_stats = {"downswing_cv_pct": (cons.get("downswing_s") or {}).get("cv_pct"),
                     "ratio_cv_pct": (cons.get("ratio") or {}).get("cv_pct")}  # fmt: skip
    if n < 5:
        session_stats = {"downswing_cv_pct": None, "ratio_cv_pct": None}  # too few swings for a spread

    def cmp(s, k):
        if not B:
            return None
        return B.compare(k, s["metrics"].get(k), s["club"], exclude=s["id"] if s["id"] in B.per else None)

    findings, not_checked = [], []
    for F in kb["faults"]:
        rules = resolve_rules(F, B) if F["detector"] else []
        rows = []
        for s in per:
            d = detect_swing(F, rules, s["metrics"], s["view"], session_stats) if F["detector"] else None
            if d is not None:
                rows.append((s, d))
        if not rows:
            if not F["detector"]:
                reason = F["not_measured"]
            elif F["view_required"] == "face_on" and not fo:
                reason = "Needs a face-on video."
            elif F["detector"]["primary"].startswith("session:") and n < 5:
                reason = "Needs 5 or more swings in the session to measure a swing-to-swing spread."
            elif not B and all(r["threshold_source"] == "personal-baseline" for r in rules if r["usable"]):
                reason = (
                    "Needs your own baseline (swingpositions baseline): this check only compares you with yourself."
                )
            else:
                reason = "No usable measurement in this session (body part out of frame, or the metric failed the visual check)."
            not_checked.append(
                {"id": F["id"], "name": F["name"], "reason": reason, "view_required": F["view_required"]}
            )
            continue
        if F["detector"]["primary"].startswith("session:"):
            rows = rows[:1]
        flagged = [(s, d) for s, d in rows if d["fired"]]
        nn = len(rows)
        prim = F["detector"]["primary"]
        fired_counts = {}
        for _, d in flagged:
            for r_ in d["rules"]:
                if r_["fired"]:
                    fired_counts[r_["metric"]] = fired_counts.get(r_["metric"], 0) + 1
        if fired_counts and prim not in fired_counts:
            prim = sorted(fired_counts, key=lambda k: (-fired_counts[k], k))[0]
            rows = [(s, {**d, "value": rnd(s["metrics"].get(prim))}) for s, d in rows]
            flagged = [(s, d) for s, d in rows if d["fired"]]
        vals = [d["value"] for _, d in rows if d["value"] is not None]
        med = rnd(np.median(vals)) if vals else None
        comps = [] if prim.startswith("session:") else [(s, cmp(s, prim)) for s, _ in rows]
        zs = [abs(c["z_iqr"]) for _, c in comps if c]
        size_b = min(1.0, (np.median(zs) / 3.0)) if zs else 0.0
        res_rules = [any(r["fired"] for r in d["rules"] if r["source"] != "personal-baseline") for _, d in rows]
        has_res = any(r["source"] != "personal-baseline" for _, d in rows for r in d["rules"])
        research_fire = float(np.mean(res_rules)) if has_res else 0.0
        size = max(size_b, 0.8 * research_fire)
        shrink = min(1.0, nn / 5.0)
        consistency = len(flagged) / nn * shrink if nn else 0.0
        used_rules = [r for _, d in (flagged or rows) for r in d["rules"] if r["fired"] or not flagged]
        rule_w = (
            float(np.mean([SRC_W[r["source"]] * VERDICT_W[r["verdict"]] for r in used_rules])) if used_rules else 0.0
        )
        cap_w = float(np.mean([1.0 if s["capture_fps"] >= 100 else 0.8 for s, _ in rows]))
        conf = rule_w * cap_w
        conf_level = "high" if conf >= 0.72 else ("moderate" if conf >= 0.55 else "low")
        if nn < 3:
            conf_level = "low" if conf_level == "low" else "provisional (" + conf_level + " per swing, too few swings)"
        bf_link, bf_note = P.ball_link(F)
        ball_w = BALL_W[bf_link] if bf_link else 1.0
        coach_w = C.factor(F["id"])
        score = size * consistency * conf * ball_w * coach_w
        ev = []
        order = sorted(rows, key=lambda sd: (not sd[1]["fired"], -abs((cmp(sd[0], prim) or {}).get("z_iqr") or 0)
                                             if not prim.startswith("session:") else 0, sd[0]["n"]))  # fmt: skip
        for s, d in order[:3]:
            pm = re.findall(r"_P(\d+)", prim)
            p = f"P{pm[-1]}" if pm else KEY_P.get(F["id"], F["positions"][-1])
            c = None if prim.startswith("session:") else cmp(s, prim)
            ev.append({"swing_id": s["id"], "swing_n": s["n"], "p": p, "frame": s["events"][p], "club": s["club"],
                       "fired": d["fired"], "value": d["value"], "percentile_vs_baseline": c["percentile"] if c else None,
                       "baseline_group": c["group"] if c else None})  # fmt: skip
        comp_summary = None
        cs = [c for _, c in comps if c]
        if cs:
            one = len(cs) == 1
            comp_summary = {"group": cs[0]["group"] if len({c["group"] for c in cs}) == 1 else "club-matched",
                            "median": cs[0]["median"] if one else None, "q1": cs[0]["q1"] if one else None,
                            "q3": cs[0]["q3"] if one else None, "percentiles": [c["percentile"] for c in cs],
                            "n_baseline": cs[0]["n"]}  # fmt: skip
        for s, _ in flagged:
            s["flags"].append(F["id"])
        research_flagged = sum(
            1 for _, d in rows if any(r["fired"] for r in d["rules"] if r["source"] != "personal-baseline")
        )
        pcts = [c["percentile"] for c in cs]
        meta = kb["metrics"].get(prim, {})
        unit = meta.get("unit", "")
        vs_word = None
        if B and not in_base and pcts:
            mp = np.median(pcts)
            vs_word = (
                "more than usual for you"
                if mp > 75
                else ("less than usual for you" if mp < 25 else "about your normal")
            )
        rl = next((r for r in rules if r["usable"] and r["threshold_source"] != "personal-baseline"
                   and not r["metric"].startswith("session:") and r["metric"] == prim), None)  # fmt: skip
        findings.append({
            "id": F["id"], "name": F["name"], "kind": F["kind"], "metric": prim, "primary_metric": F["detector"]["primary"],
            "metric_label": meta.get("label", prim), "unit": unit,
            "flagged": len(flagged), "of": nn, "value_median": med, "values": vals,
            "vs_baseline": comp_summary, "vs_research": research(kb, prim, med),
            "rules": rules,
            "confidence": {"level": conf_level, "score": rnd(conf, 2), "view_support": F["view_required"],
                           "threshold_sources": sorted({r["source"] for r in used_rules}),
                           "metric_verdicts": sorted({r["verdict"] for r in used_rules}), "n_swings": nn,
                           "slowmo_share": rnd(cap_w, 2), "validity": F["detector"]["validity"]},
            "scores": {"size": rnd(size, 2), "consistency": rnd(consistency, 2), "confidence": rnd(conf, 2),
                       "ball_flight": ball_w, "coach_fit": rnd(coach_w, 2), "total": rnd(score, 4)},
            "ball_flight": {"link": bf_link, "note": bf_note},
            "coach_link": C.link(F["id"]),
            "research_flagged": research_flagged,
            "research_line": {"value": rl["value"], "source": rl["threshold_source"], "note": rl["note"]} if rl else None,
            "vs_baseline_word": vs_word,
            "approx_inches": (rnd(round(med * 20 * 2) / 2, 1) if unit == "T" and med is not None else None),
            "evidence": ev,
            "sources": [{"id": e["source_id"], "type": e["type"], "claim": e["claim"], "url": e["url"]} for e in F["evidence"]],
            "drills": with_coach_drills(C, F["id"], pick_drills(F, 3, prefer="tpi" if prim.endswith(("_P4_deg", "_P4_T"))
                                                                else "coach"), 3) if F["kind"] == "fault" else [],
            "disagreements": [{"topic": d["topic"], "how_to_handle": d["how_to_handle"]} for d in F["coach_disagreements"]],
            "do_not_conclude": F["must_not_conclude"],
            "trace_upstream": F["trace_upstream"],
            "screens": [x["name"] for x in F["physical_screens"]][:3],
            **({"coach_avoid": C.avoid_for(F["id"])} if C.avoid_for(F["id"]) else {}),
        })  # fmt: skip

    # ---- status + prioritisation
    for f in findings:
        if f["kind"] == "strength":
            f["status"] = "strength" if f["flagged"] and f["flagged"] >= max(1, f["of"] / 2) else "not_shown"
        else:
            f["status"] = "watch" if f["flagged"] else "clear"
            # swings that are also the baseline: a 'personal-baseline' rule flags about 1 in 10 by construction
            if in_base and f["flagged"] and f["research_flagged"] == 0 and f["flagged"] / f["of"] <= 0.2:
                f["status"] = "clear"
                f["note"] = (f"{f['flagged']} of {f['of']} swings were your own outliers on this check (about 1 in 10 by "
                             "definition); no research line was crossed.")  # fmt: skip
    cands = sorted(
        [f for f in findings if f["kind"] == "fault" and f["status"] == "watch" and f["scores"]["total"] > 0],
        key=lambda f: (-f["scores"]["total"], f["id"]),
    )
    priority = None
    if cands and cands[0]["scores"]["confidence"] >= 0.4 and cands[0]["ball_flight"]["link"] != "opposite":
        priority = cands[0]
    support = None
    if priority:
        priority["status"] = "priority"
        for f in cands[1:]:
            if (frozenset((priority["id"], f["id"])) in CONFLICTS or f["ball_flight"]["link"] == "opposite"
                    or f["scores"]["confidence"] < 0.4):  # fmt: skip
                continue
            if f["status"] != "watch" or f["scores"]["total"] < 0.25 * priority["scores"]["total"]:
                continue
            support = f
            f["status"] = "supporting"
            break
    provisional = len(dtl) < 5
    if priority:
        rl = priority["research_line"]
        parts = [f"flagged on {priority['flagged']} of {priority['of']} swings"]
        if rl:
            parts.append(f"past the {rl['source']} line on {priority['research_flagged']}")
        if priority["vs_baseline_word"]:
            parts.append(priority["vs_baseline_word"])
        if P.miss_label():
            link = priority["ball_flight"]["link"]
            parts.append(
                f"links to your {P.miss_label()}" if link == "supports" else f"no direct link to your {P.miss_label()}"
            )
        if priority["coach_link"]:
            parts.append("fits " + priority["coach_link"])
        why = f"{priority['name']}: " + ", ".join(parts) + f"; confidence {priority['confidence']['level']}."
        upstream = [f for f in findings if f["id"] in ("over_the_top", "stuck_inside", "hiking")
                    and f["status"] in ("watch", "supporting") and f["ball_flight"]["link"] != "opposite"]  # fmt: skip
        priority["upstream"] = [{"id": f["id"], "name": f["name"], "flagged": f["flagged"], "of": f["of"],
                                 "confidence": f["confidence"]["level"]} for f in upstream]  # fmt: skip
        priority["upstream_check"] = (
            "Upstream P4-P6 checks are clean, so working on it directly is reasonable." if not upstream else
            f"Check upstream with {C.who()} before drilling the pelvis directly: "
            + ", ".join(f["name"] for f in upstream) + " also showed up."
        )  # fmt: skip
    else:
        why = "Nothing measured clearly enough to make a priority this session."
    by_id = {F["id"]: F for F in kb["faults"]}
    for f in findings:
        if f["status"] == "priority":
            f["drills"] = f["drills"][:3]
        elif f["status"] == "supporting" and priority:
            F = by_id[f["id"]]
            taken = {d["name"] for d in priority["drills"]}
            prefer = "coach" if priority["metric"].endswith(("_P4_deg", "_P4_T")) else "tpi"
            rest = {**F, "drills": [d for d in F["drills"] if d["name"] not in taken]}
            f["drills"] = with_coach_drills(C, f["id"], pick_drills(rest, 2, prefer=prefer), 2)
        else:
            f["drills"] = f["drills"][:2]
        f["provisional"] = provisional and f["status"] in ("priority", "supporting", "watch", "strength")

    # ---- progress vs the baseline
    progress = []
    if B and not in_base:
        keys = [k for k, v in kb["metrics"].items() if v["verdict"] == "valid" and not k.startswith("fo_")]
        for k in keys:
            rows = [(s, cmp(s, k)) for s in dtl if s["metrics"].get(k) is not None]
            rows = [(s, c) for s, c in rows if c]
            if not rows:
                continue
            sides = {c["outside_iqr"] for _, c in rows}
            if len(sides) == 1 and None not in sides:
                side = sides.pop()
                meta = kb["metrics"][k]
                progress.append({
                    "metric": k, "label": meta["label"], "unit": meta["unit"], "meaning": meta["meaning"],
                    "direction": side, "n": len(rows), "status": "real" if len(rows) >= 3 else "possible (too few swings)",
                    "values": [{"swing_id": s["id"], "club": s["club"], "value": rnd(s["metrics"][k]),
                                "baseline_group": c["group"], "baseline_median": c["median"], "baseline_q1": c["q1"],
                                "baseline_q3": c["q3"], "percentile": c["percentile"]} for s, c in rows],
                    "z_iqr": rnd(float(np.median([abs(c["z_iqr"]) for _, c in rows])), 2),
                })  # fmt: skip
        progress.sort(key=lambda p: (-p["n"], -p["z_iqr"], p["metric"]))

    # ---- session summary
    tempo = {}
    for k in ("backswing_s", "downswing_s", "ratio"):
        v = [s["tempo"][k] for s in per]
        tempo[k] = {"median": rnd(np.median(v)), "min": rnd(min(v)), "max": rnd(max(v)),
                    "sd": (cons.get(k) or {}).get("sd"), "cv_pct": (cons.get(k) or {}).get("cv_pct")}  # fmt: skip
    tempo["vs_baseline"] = (
        {k: B.compare(k, tempo[k]["median"], None) for k in ("backswing_s", "downswing_s", "ratio")}
        if B and not in_base
        else None
    )
    tempo["vs_research"] = {k: research(kb, k, tempo[k]["median"]) for k in ("backswing_s", "downswing_s", "ratio")}
    summary = {
        "label": label, "swings_used": n, "swings_rejected": 0, "rejected": [],
        "views": dict(sorted(Counter(s["view"] for s in per).items())),
        "capture": dict(sorted(Counter(s["mode"] for s in per).items())),
        "clubs": dict(sorted(Counter(s["club"] or "unknown" for s in per).items())),
        "club_sources": dict(sorted(Counter(s["club_source"] or "unknown" for s in per).items())),
        "tempo": tempo, "is_baseline": in_base, "provisional": provisional,
        "provisional_note": (
            f"Only {len(dtl)} usable swing{'s' if len(dtl) != 1 else ''}: everything here is provisional. "
            "Nothing from this session counts as a consistent pattern yet."
        ) if provisional else None,
        "face_on_note": ("Face-on swings were checked only for sway, slide, hip shift and upper-body lean." if fo else
                         "No face-on swing in this session, so sway, slide, reverse spine angle and forward lunge were not checked."),
        "comparison": (
            f"Compared with {B.label} ({B.b['n_swings']} swings) and with research ranges." if B else
            "No personal baseline was given, so every number is compared with research ranges only; checks that only "
            "compare you with yourself were skipped. Build one with `swingpositions baseline`."
        ),
    }  # fmt: skip

    # ---- next session
    pri_metric = priority["metric"] if priority else "tailbone_line_P7_T"

    def base_median(k):
        return (((B.b["bands"].get(k) or {}).get("all")) or {}).get("median") if B else None

    off = sorted({k for s in per for k in s["metrics_off"]})
    plan = {
        "capture": [
            "Down the line: phone on the target line, behind the hands, at hand height, with your whole body and the club "
            "at the top in frame (head to feet).",
            "Face-on as well if you can: a second phone square to your chest, also head to feet. That is the only way to "
            "check sway, slide and hip shift.",
            "Slow motion (120 or 240 fps). Export the original file so the full frame rate comes across.",
            "At least 10 swings with the driver and 10 with a 7-iron, the same camera spots for both. Hold each finish for a beat.",
            "If a launch monitor is there, note start line and curve for each swing so the video can be paired with ball flight.",
        ] + ([f"This time {len(off)} checks were switched off because part of the body was out of frame."] if off else []),
        "drill_block": (
            [{"item": priority["name"], "drills": priority["drills"],
              "dose": "3 rounds of 5 rehearsals then 5 balls, then 5 normal shots filmed"}] if priority else []
        ) + ([{"item": support["name"], "drills": support["drills"][:1],
               "dose": "1 round of 5 rehearsals at the start of practice"}] if support else []),
        "measure_next": [{"metric": pri_metric, "label": kb["metrics"].get(pri_metric, {}).get("label", pri_metric),
                          "plain": kb["metrics"].get(pri_metric, {}).get("meaning"), "baseline_median": base_median(pri_metric),
                          "target": ("Move it back toward your usual range, on most swings, without the tempo changing." if B else
                                     "Move it toward the research line on most swings, without the tempo changing.")}]
        + ([{"metric": support["metric"], "label": support["metric_label"], "baseline_median": base_median(support["metric"]),
             "plain": support["metric_label"], "target": "Keep it from getting bigger while you work on the main thing."}]
           if support and not support["metric"].startswith("session:") else [])
        + [{"metric": "downswing_s", "label": "Downswing time", "baseline_median": base_median("downswing_s"),
            "target": "Unchanged: the drill should not slow the downswing."}],
        "coach": C.checklist_line(),
    }  # fmt: skip

    bands = None
    if B:
        used = (
            {f["metric"] for f in findings} | {p["metric"] for p in progress} | {"downswing_s", "backswing_s", "ratio"}
        )
        bands = {k: B.b["bands"][k] for k in sorted(used) if not k.startswith("session:") and k in B.b["bands"]}
    strengths = [f for f in findings if f["status"] == "strength"]
    order = ["priority", "supporting", "strength", "watch", "clear", "not_shown"]
    report = {
        "schema": REPORT_SCHEMA, "engine": ENGINE_VERSION,
        "inputs": inputs or {},
        "session": summary,
        "headline": headline(label, priority, strengths, n, provisional),
        "priority": priority["id"] if priority else None,
        "supporting": support["id"] if support else None,
        "priority_reason": why,
        "baseline": {"label": B.label, "n_swings": B.b["n_swings"]} if B else None,
        "player_context": {"coach": C.name, "coach_authority": C.authority(), "coach_focus": C.focus_texts(), **P.context()},
        "findings": sorted(findings, key=lambda f: (order.index(f["status"]), -(f["scores"]["total"] or 0), f["id"])),
        "not_checked": not_checked,
        "progress": progress,
        "next_session": plan,
        "swings": per,
        "consistency": cons,
        "bands": bands,
        "limits": [x["claim"] for x in kb["must_not_claim"]],
        "how_it_works": [
            "Every swing is measured from the video alone: pose keypoints plus the club line, at the P1-P10 positions.",
            (f"Each number is compared with {B.label} with the same club where there are enough, and with the research "
             "range where one exists.") if B else
            "No personal baseline was given, so each number is compared with the research range where one exists.",
            "A check only counts if the measurement passed a visual check in development testing; thresholds TPI or papers "
            "give are labelled, and our own (reasoned) ones get less weight.",
            "One priority at most, chosen by size x consistency x confidence"
            + (f" x link to your {P.miss_label()}" if P.miss_label() else "")
            + (f" x fit with {C.name}'s lessons" if C.present else "") + ".",
            "Video cannot show face, path, strike, forces, X-factor or sequence; those are never claimed.",
        ] + ([] if C.present else ["No coach profile was given, so no coach is named; a qualified coach who has seen "
                                   "you swing should decide what to change."]),
        "wording": {
            "coach_name": C.name, "coach_who": C.who(), "coach_object": C.pron["object"], "coach_plan": C.plan_line(),
            "coach_card": C.card(),
            "coach_link_notes": {f["id"]: C.link_note(f["id"]) for f in findings if C.link_note(f["id"])},
            "ball_flight_card": P.ball_flight_card(), "ball_flight_sentence": P.ball_flight_sentence(),
            "path_note": P.lm.get("path_note"),
        },
    }  # fmt: skip
    return report


# ------------------------------------------------------------------------------------- top level
def measure_results(items, clubs=None):
    """items: [(result dict, result path or name, track dict)] -> measured swings for build_report/build_baseline.

    clubs: optional list, one club per swing in order ('driver' | 'fairway' | 'iron' | None to estimate).
    """
    out, n = [], 0
    clubs = list(clubs or [])
    seen = set()
    for result, name, track in items:
        check_result(result, name)
        ids = swing_ids(result, name)
        for sw, sid in zip(result["swings"], ids):
            n += 1
            k, base = 2, sid
            while sid in seen:
                sid = f"{base}-{k}"
                k += 1
            seen.add(sid)
            club = clubs[n - 1] if n - 1 < len(clubs) else None
            if club and club not in CLUBS:
                raise ValueError(f"club must be one of {', '.join(CLUBS)}, got {club!r}")
            m, dropped, cov, club, csrc, view = measure_swing(track, result, sw, club)
            out.append({
                "id": sid, "n": n, "view": view, "mode": sw.get("mode"), "capture_fps": result["capture_fps"],
                "club": club, "club_source": csrc, "source": (result.get("video") or {}).get("name") or os.path.basename(name),
                "events": {e["p"]: int(e["frame"]) for e in sw["events"]},
                "tempo": {k: sw["tempo"][k] for k in ("backswing_s", "downswing_s", "ratio", "transition_s")},
                "metrics": {k: m.get(k) for k in sorted(m)}, "metrics_off": sorted(dropped), "coverage": cov,
            })  # fmt: skip
    return out


def load_profiles(kb, coach_path=None, player_path=None):
    coach = load_coach(coach_path, {f["id"] for f in kb["faults"]}) if coach_path else None
    player = load_player(player_path, set(kb.get("ball_flight_patterns", {}))) if player_path else None
    return coach, player


def report_inputs(kb_bytes, result_paths, coach_path=None, player_path=None, baseline_path=None):
    return {
        "kb": sha_bytes(kb_bytes),
        "results": {os.path.basename(p): sha_file(p) for p in result_paths},
        "baseline": sha_file(baseline_path),
        "coach": sha_file(coach_path),
        "player": sha_file(player_path),
    }
