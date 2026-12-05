"""Coach Brain: knowledge base, profiles, neutrality without profiles, coach/player flow, baseline, determinism,
readout number check, CLI and viewer integration. No video, no network: synthetic tracks, crafted metrics, and the
repo's example tracks when they are present."""

import copy
import json
import os
import re
from pathlib import Path

import numpy as np
import pytest

from swingpositions.cli import main
from swingpositions.coach import engine as E
from swingpositions.coach.narrate import check_readout, prose_numbers, readout
from swingpositions.coach.profiles import ProfileError, load_coach, validate_coach, validate_player

REPO = Path(__file__).resolve().parents[1]
EXAMPLES = Path(os.environ.get("SWINGPOSITIONS_EXAMPLES", REPO / "examples"))
DOCS = Path(os.environ.get("SWINGPOSITIONS_DOCS", REPO / "docs"))
HAS_EXAMPLES = all((EXAMPLES / f"swing-{i}.npz").exists() for i in (1, 2, 3))
KB = E.load_kb()
FAULT_IDS = {f["id"] for f in KB["faults"]}
# spelled with character classes so this file does not trip the repo's own private-word scan
PRIVATE = re.compile(
    r"k[y]le|uneek[o]r|\bu[g]p\b|mighty netw[o]rks|lesson_hist[o]ry|st[a]rt[-_ ]right|298 [y]d|p7[9]0|aug[u]st", re.I
)
EXAMPLE_COACH = {
    "schema": "coach-brain/coach.v1", "name": "Coach Example", "pronouns": {"subject": "she", "object": "her", "possessive": "her"},
    "focus": [{"id": "x", "text": "Keep the hips back through impact",
               "links_to_faults": [{"fault": "early_extension", "weight": 1.0, "note": "the backside stays on its line"}]}],
    "fit_hints": {"hiking": 0.0},
}  # fmt: skip


def crafted_swings(n=5, tailbone=0.15, hip_rise=0.08):
    """Measured swings whose early-extension and hiking checks both cross their TPI lines."""
    out = []
    for i in range(n):
        m = {"tailbone_line_P7_T": tailbone + 0.01 * i, "trail_hip_rise_P4_P6_T": hip_rise + 0.002 * i,
             "tilt_change_P4_P7_deg": 1.0, "downswing_s": 0.26, "ratio": 3.2, "backswing_s": 0.83,
             "flat_shoulder_P4_T": -0.2}  # fmt: skip
        out.append({
            "id": f"s{i + 1}", "n": i + 1, "view": "down_the_line", "mode": "slow-motion", "capture_fps": 120, "club": "iron",
            "club_source": "user", "source": "x.mp4", "events": {f"P{k}": 10 * k for k in range(1, 11)},
            "tempo": {"backswing_s": 0.83, "downswing_s": 0.26, "ratio": 3.2, "transition_s": 0.1},
            "metrics": m, "metrics_off": [], "coverage": {},
        })  # fmt: skip
    return out


@pytest.fixture(scope="module")
def synthetic_swing():
    from swingpositions.analyzer import analyze_video_track
    from swingpositions.report import build_result
    from swingpositions.synthetic import synthetic_track

    tr, _ = synthetic_track(capture_fps=120, seed=3)
    fps, src, res = analyze_video_track(tr)
    doc = build_result(
        res, fps, src, video={"name": "synthetic.mp4", "stored_fps": 30.0, "frames": len(tr["lm"])}, track=tr
    )
    return doc, tr


# ------------------------------------------------------------------------------------------- kb
def test_kb_is_generic_and_complete():
    assert KB["schema"] == "coach-brain/kb.v2"
    assert not PRIVATE.search(json.dumps(KB))
    for f in KB["faults"]:
        assert f["evidence"], f["id"]
        if f["kind"] == "fault" and f["id"] != "tempo_inconsistent":
            assert f["drills"], f["id"]
        assert set(f["ball_flight_links"]["patterns"]) <= set(KB["ball_flight_patterns"])
        for r in (f["detector"] or {}).get("rules", []):
            assert "august_flag_rate" not in r
            if r["threshold_source"] == "personal-baseline":
                assert r["value"] is None and r["value_spec"].startswith("personal_"), (f["id"], r)


def test_kb_metrics_match_the_metrics_module():
    from swingpositions.coach import metrics as M

    assert set(KB["metrics"]) == set(M.METRIC_INFO) | set(M.FACE_ON_INFO)
    for k, (verdict, _) in M.VERDICTS.items():
        assert KB["metrics"][k]["verdict"] == verdict


# ------------------------------------------------------------------------------------- profiles
@pytest.mark.parametrize("bad, msg", [
    ({}, '"name" is required'),
    ({"name": "X", "focus": [{"text": "a", "links_to_faults": ["no_such_fault"]}]}, "unknown fault id 'no_such_fault'"),
    ({"name": "X", "fit_hints": {"early_extension": 2}}, "must be a number from 0 to 1"),
    ({"name": "X", "schema": "coach-brain/coach.v9"}, "expected 'coach-brain/coach.v1'"),
    ({"name": "X", "preferred_drills": [{"name": "d", "url": "ftp://x"}]}, "must start with http"),
    ({"name": "X", "focus": [{"links_to_faults": []}]}, 'focus[0]: "text" is required'),
    ([], "must be a JSON object"),
])  # fmt: skip
def test_coach_schema_errors_are_clear(bad, msg):
    errs = validate_coach(bad, FAULT_IDS)
    assert any(msg in e for e in errs), errs


def test_player_schema_errors_are_clear():
    errs = validate_player(
        {"launch_monitor": {"miss_pattern": "slice", "findings": "x"}}, set(KB["ball_flight_patterns"])
    )
    assert any("'slice' is not one of ['push']" in e for e in errs), errs
    assert any("findings must be a list" in e for e in errs)
    assert any("miss_label is required" in e for e in errs)


def test_load_coach_reports_every_problem(tmp_path):
    p = tmp_path / "coach.json"
    p.write_text('{"focus": [{"links_to_faults": ["nope"]}], "fit_hints": {"hiking": -1}}')
    with pytest.raises(ProfileError) as e:
        load_coach(str(p), FAULT_IDS)
    text = str(e.value)
    assert "name" in text and "'nope'" in text and "fit_hints" in text and "coach.json" in text
    p.write_text("{not json")
    with pytest.raises(ProfileError, match="not valid JSON"):
        load_coach(str(p), FAULT_IDS)


@pytest.mark.skipif(not (DOCS / "coach-profile.example.json").exists(), reason="docs not present")
def test_documented_example_profiles_validate():
    c = json.loads((DOCS / "coach-profile.example.json").read_text())
    p = json.loads((DOCS / "player-profile.example.json").read_text())
    assert validate_coach(c, FAULT_IDS) == [] and validate_player(p, set(KB["ball_flight_patterns"])) == []
    assert c["name"] == "Coach Example"


# ------------------------------------------------------------------------------- neutrality
def test_no_profile_is_neutral(synthetic_swing):
    doc, tr = synthetic_swing
    rep = E.build_report(E.measure_results([(doc, "synthetic.json", tr)]))
    md = readout(rep)
    assert rep["player_context"]["coach"] is None and rep["player_context"]["coach_focus"] == []
    for f in rep["findings"]:
        assert f["coach_link"] is None and f["scores"]["coach_fit"] == 1.0
        assert f["ball_flight"]["link"] is None and f["scores"]["ball_flight"] == 1.0
    assert rep["wording"]["coach_name"] is None and rep["wording"]["coach_card"] is None
    assert "qualified coach" in rep["next_session"]["coach"] and "qualified coach" in md
    assert "Coach Example" not in md and not PRIVATE.search(json.dumps(rep) + md)
    assert "fits " not in rep["priority_reason"] and "How it fits" not in md
    assert "No personal baseline was given" in md
    assert check_readout(md, rep) == []


def test_example_coach_changes_the_priority_and_the_text():
    plain = E.build_report(crafted_swings())
    coached = E.build_report(crafted_swings(), coach=EXAMPLE_COACH)
    assert plain["priority"] == "hiking"  # TPI line, higher threshold weight than the TPI-derived one
    assert coached["priority"] == "early_extension"
    assert "fits Coach Example's keep the hips back through impact" in coached["priority_reason"]
    md = readout(coached)
    assert "**How it fits Coach Example's plan.**" in md and "take her the clips" in md
    assert "Show Coach Example the priority clips before changing anything; her plan comes first." in md
    assert coached["wording"]["coach_card"] == {"label": "Coach Example", "suffix": "Show her the clips first."}
    assert check_readout(md, coached) == []


def test_coach_drills_and_avoid_flow_through():
    c = copy.deepcopy(EXAMPLE_COACH)
    c["preferred_drills"] = [
        {"name": "Example wall drill", "url": "https://example.com/d", "fixes": ["early_extension"]}
    ]
    c["avoid"] = [{"text": "No speed training yet", "faults": ["early_extension"]}]
    rep = E.build_report(crafted_swings(), coach=c)
    pri = next(f for f in rep["findings"] if f["id"] == "early_extension")
    assert pri["status"] == "priority"
    assert pri["drills"][0]["name"] == "Example wall drill" and pri["drills"][0]["source"] == "Coach Example"
    assert pri["coach_avoid"] == ["No speed training yet"]
    assert "Coach Example asked you to avoid: No speed training yet." in readout(rep)


def test_player_miss_pattern_weights_ball_flight():
    player = json.loads((DOCS / "player-profile.example.json").read_text()) if (DOCS / "player-profile.example.json").exists() \
        else {"launch_monitor": {"miss_pattern": "push", "miss_label": "push to the right", "findings": []}}  # fmt: skip
    rep = E.build_report(crafted_swings(), player=player)
    ee = next(f for f in rep["findings"] if f["id"] == "early_extension")
    assert ee["ball_flight"]["link"] == "supports" and ee["scores"]["ball_flight"] == 1.0
    assert "push to the right" in rep["priority_reason"]


# ----------------------------------------------------------------------------------- baseline
def test_baseline_resolves_personal_thresholds():
    base_sw = crafted_swings(8, tailbone=0.0, hip_rise=0.0)
    for i, s in enumerate(base_sw):
        s["id"] = f"b{i}"
        s["metrics"]["hands_head_dist_P4_T"] = 1.0 + 0.01 * i
    b = E.build_baseline(base_sw, label="test baseline")
    assert b["schema"] == E.BASELINE_SCHEMA and b["n_swings"] == 8
    assert b["bands"]["hands_head_dist_P4_T"]["all"]["n"] == 8
    new = crafted_swings(5)
    for s in new:
        s["metrics"]["hands_head_dist_P4_T"] = 0.5  # far narrower than every baseline top
    rep = E.build_report(new, baseline=b)
    nt = next(f for f in rep["findings"] if f["id"] == "narrow_top")
    assert nt["flagged"] == 5 and nt["vs_baseline"]["percentiles"] == [0] * 5
    assert rep["baseline"] == {"label": "test baseline", "n_swings": 8}
    assert "Compared with test baseline" in rep["session"]["comparison"]
    assert rep["bands"] and "hands_head_dist_P4_T" in rep["bands"]
    without = E.build_report(new)
    assert any(x["id"] == "narrow_top" and "baseline" in x["reason"] for x in without["not_checked"])


def test_bad_baseline_is_rejected():
    with pytest.raises(ValueError, match="swingpositions baseline"):
        E.build_report(crafted_swings(), baseline={"schema": "something else"})


# --------------------------------------------------------------------- determinism and checker
def test_report_and_readout_are_deterministic(synthetic_swing):
    doc, tr = synthetic_swing
    a = E.build_report(E.measure_results([(doc, "s.json", tr)]), coach=EXAMPLE_COACH)
    b = E.build_report(E.measure_results([(doc, "s.json", tr)]), coach=EXAMPLE_COACH)
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    assert readout(a) == readout(b)


def test_readout_checker_catches_invented_numbers():
    rep = E.build_report(crafted_swings())
    md = readout(rep)
    assert check_readout(md, rep) == []
    assert check_readout(md + "\nYour hips moved 7.77 in.", rep) == ["7.77"]
    assert prose_numbers("see swing-3 at P7 and [x](https://e.com/9.99) 3.7:1") == ["3.7"]


def test_wrong_track_for_result_is_a_clear_error(synthetic_swing):
    doc, tr = synthetic_swing
    short = {**tr, "lm": tr["lm"][:50], "club": tr["club"][:50]}
    with pytest.raises(ValueError, match="wrong track"):
        E.measure_results([(doc, "s.json", short)])


# ----------------------------------------------------------------------------- examples + CLI
@pytest.mark.skipif(not HAS_EXAMPLES, reason="example tracks not present")
def test_committed_example_output_is_reproducible(tmp_path):
    args = [str(EXAMPLES / f"swing-{i}.json") for i in (1, 2, 3)]
    assert main(["coach", *args, "--label", "the example clips", "--out", str(tmp_path)]) == 0
    for name in ("coach_report.json", "READOUT.md"):
        assert (tmp_path / name).read_text() == (EXAMPLES / "coach" / name).read_text(), name


@pytest.mark.skipif(not HAS_EXAMPLES, reason="example tracks not present")
def test_example_readout_is_neutral():
    md = (EXAMPLES / "coach" / "READOUT.md").read_text()
    rep = json.loads((EXAMPLES / "coach" / "coach_report.json").read_text())
    prose = re.sub(r"\(https?://[^)]*\)", "", md)  # drill links may point at coaches' own lesson blogs
    assert not PRIVATE.search(prose) and "lesson" not in prose.lower()
    assert "qualified coach" in md and "No personal baseline was given" in md
    assert rep["player_context"]["coach"] is None and rep["baseline"] is None
    assert check_readout(md, rep) == []


@pytest.mark.skipif(not HAS_EXAMPLES, reason="example tracks not present")
def test_cli_baseline_then_coach(tmp_path, capsys):
    args = [str(EXAMPLES / f"swing-{i}.json") for i in (1, 2, 3)]
    bp = tmp_path / "baseline.json"
    assert main(["baseline", *args, "--out", str(bp)]) == 0
    b = json.loads(bp.read_text())
    assert b["n_swings"] == 3 and set(b["per_swing"]) == {"swing-1", "swing-2", "swing-3"}
    assert main(["coach", *args, "--baseline", str(bp), "--coach", str(DOCS / "coach-profile.example.json"),
                 "--out", str(tmp_path / "c")]) == 0  # fmt: skip
    rep = json.loads((tmp_path / "c" / "coach_report.json").read_text())
    assert rep["session"]["is_baseline"] and rep["player_context"]["coach"] == "Coach Example"


def test_cli_rejects_a_bad_profile(tmp_path, capsys, synthetic_swing):
    doc, tr = synthetic_swing
    from swingpositions.tracking import save_track

    rp = tmp_path / "s.json"
    rp.write_text(json.dumps(doc))
    save_track(tr, str(tmp_path / "s.npz"))
    bad = tmp_path / "coach.json"
    bad.write_text('{"focus": "x"}')
    assert main(["coach", str(rp), "--coach", str(bad), "--out", str(tmp_path / "o")]) == 2
    err = capsys.readouterr().err
    assert "profile problem" in err and '"name" is required' in err
    assert main(["coach", str(rp), "--out", str(tmp_path / "o")]) == 0
    assert (tmp_path / "o" / "READOUT.md").exists()


@pytest.mark.skipif(not HAS_EXAMPLES, reason="example tracks not present")
def test_viewer_gets_a_coach_tab(tmp_path):
    from swingpositions.viewer import build_site, validate_data

    inputs = [(str(EXAMPLES / f"swing-{i}.json"), str(EXAMPLES / f"swing-{i}.mp4")) for i in (1, 2, 3)]
    data = build_site(inputs, str(tmp_path), ffmpeg="none", coach_report=str(EXAMPLES / "coach" / "coach_report.json"))
    assert data["coach"]["report"] == "coach/report.json" and validate_data(data) == []
    rep = json.loads((tmp_path / "coach" / "report.json").read_text())
    assert all("viewer_frame" in e for f in rep["findings"] for e in f["evidence"])
    assert (tmp_path / "coach" / "kb.json").exists() and (tmp_path / "js" / "views" / "coach.mjs").exists()
    plain = build_site(inputs, str(tmp_path / "plain"), ffmpeg="none")
    assert "coach" not in plain


def test_metrics_survive_missing_keypoints(synthetic_swing):
    doc, tr = synthetic_swing
    sw = E.measure_results([(doc, "s.json", tr)])[0]
    assert sw["metrics"]["downswing_s"] == doc["swings"][0]["tempo"]["downswing_s"]
    assert all(v is None or np.isfinite(v) for v in sw["metrics"].values() if not isinstance(v, str))
