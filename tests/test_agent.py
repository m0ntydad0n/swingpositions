"""Agent layer: doctor, quickstart, explain, profile, --json summaries, exit codes, example fetch (network mocked),
the skills' tested command blocks and the MCP server over stdio.

The example swings come from the repository's examples/ folder (or SWINGPOSITIONS_TEST_REPO/examples when the tests
run outside the clone); tests that need them are skipped when they are not there. No test touches the network.
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
from pathlib import Path

import numpy as np
import pytest

from swingpositions import __version__, cli
from swingpositions import doctor as doctor_mod
from swingpositions import examples as ex
from swingpositions.errors import EXIT_CODES, NO_SWING, SETUP, USAGE, SwingError, classify
from swingpositions.explain import POSITIONS, TOPICS, explain
from swingpositions.features import SHORT
from swingpositions.tracking import load_track, save_track

HERE = Path(__file__).resolve().parent
REPO = Path(os.environ.get("SWINGPOSITIONS_TEST_REPO") or HERE.parent)
EXAMPLES = REPO / "examples"
HAVE_EXAMPLES = (EXAMPLES / "swing-1.mp4").is_file() and ex._complete(EXAMPLES)
needs_examples = pytest.mark.skipif(not HAVE_EXAMPLES, reason="example swings not found (run inside the clone)")

POSITION_KEYS = {"p", "name", "frame", "time_s", "video_time_s", "confidence"}
SWING_KEYS = {"index", "mode", "tempo", "tempo_text", "positions", "flags", "low_confidence"}
QS_KEYS = {
    "schema", "ok", "version", "source", "examples", "pose_model", "out_dir", "n_swings", "swings", "skipped",
    "coach", "viewer", "warnings", "next_steps",
}  # fmt: skip
COACH_KEYS = {
    "headline", "priority", "priority_reason", "supporting", "provisional", "swings_used", "baseline_used",
    "coach_named", "report", "readout",
}  # fmt: skip


def _json_out(capsys):
    return json.loads(capsys.readouterr().out)


def _check_swing(s):
    assert SWING_KEYS <= set(s)
    assert set(s["tempo"]) == {"backswing_s", "downswing_s", "ratio"}
    assert [p["p"] for p in s["positions"]] == SHORT
    for p in s["positions"]:
        assert set(p) == POSITION_KEYS
        assert 0 < p["confidence"] <= 1
    assert set(s["flags"]) == {"address_before_clip", "finish_after_clip"}
    assert all(p in SHORT for p in s["low_confidence"])


# ---------------------------------------------------------------------------------------------- errors


def test_exit_codes_are_stable():
    assert EXIT_CODES == {
        0: "success",
        1: "unexpected error",
        2: "usage error or invalid input",
        3: "no swing found",
        4: "setup not ready (see `swingpositions doctor`)",
        5: "network or download failure",
    }


def test_classify_gives_codes_kinds_and_hints():
    from swingpositions.coach.profiles import ProfileError

    cases = [
        (ValueError("golfer detected in only 12% of frames; film the whole body"), 3, "no_swing_found"),
        (ProfileError("coach.json: bad"), 2, "invalid_profile"),
        (urllib.error.URLError("offline"), 5, "network"),
        (OSError("cannot open video: x.mov"), 2, "unreadable_video"),
        (FileNotFoundError("pose model not found at /x; run `swingpositions model download`"), 4, "model_missing"),
        (FileNotFoundError("nope.mov"), 1, "file_not_found"),
        (OSError("model checksum mismatch: expected a, got b"), 5, "checksum"),
        (RuntimeError("boom"), 1, "error"),
    ]
    for exc, code, kind in cases:
        err = classify(exc)
        assert (err.code, err.kind) == (code, kind), exc
        assert err.hint
        assert set(err.as_dict()) == {"kind", "message", "hint", "exit_code"}


# ---------------------------------------------------------------------------------------------- doctor


@pytest.fixture
def empty_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("SWINGPOSITIONS_CACHE", str(tmp_path / "cache"))
    monkeypatch.delenv("SWINGPOSITIONS_MODEL", raising=False)
    return tmp_path / "cache"


def test_doctor_offline_shape(empty_cache):
    doc = doctor_mod.run(offline=True)
    assert doc["schema"] == "swingpositions/doctor.v1" and doc["version"] == __version__
    ids = [c["id"] for c in doc["checks"]]
    assert ids == [
        "python", "package", "dependencies", "mediapipe", "cache_dir", "pose_model", "ffmpeg", "browser", "examples",
    ]  # fmt: skip
    for c in doc["checks"]:
        assert set(c) == {"id", "status", "summary", "fix", "details"}
        assert c["status"] in ("ok", "warn", "fail")
        if c["status"] != "ok":
            assert c["fix"], c
    model = doc["checks"][ids.index("pose_model")]
    assert model["status"] == "warn" and "model download" in model["fix"]
    assert doc["ok"] is all(c["status"] != "fail" for c in doc["checks"])
    assert doc["exit_code"] == (0 if doc["ok"] else SETUP)


class _Resp(io.BytesIO):
    def __init__(self, data=b"", status=200):
        super().__init__(data)
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def test_doctor_model_unreachable_fails_with_exit_4(empty_cache):
    def opener(req, timeout=None):
        raise urllib.error.URLError("no network")

    doc = doctor_mod.run(opener=opener)
    model = next(c for c in doc["checks"] if c["id"] == "pose_model")
    assert model["status"] == "fail" and model["details"]["reachable"] is False
    assert doc["ok"] is False and doc["exit_code"] == SETUP


def test_doctor_model_reachable_is_a_warning(empty_cache):
    doc = doctor_mod.run(opener=lambda req, timeout=None: _Resp(status=200))
    model = next(c for c in doc["checks"] if c["id"] == "pose_model")
    assert model["status"] == "warn" and model["details"]["reachable"] is True


def test_doctor_fix_reports_a_bad_download(empty_cache):
    doc = doctor_mod.run(fix=True, opener=lambda url: _Resp(b"not the model"))
    model = next(c for c in doc["checks"] if c["id"] == "pose_model")
    assert model["status"] == "fail" and "checksum" in model["summary"]
    assert not (empty_cache / "pose_landmarker_heavy.task").exists()


def test_doctor_custom_model_path(tmp_path, monkeypatch):
    f = tmp_path / "my.task"
    f.write_bytes(b"x")
    monkeypatch.setenv("SWINGPOSITIONS_MODEL", str(f))
    assert doctor_mod.check_model(offline=True)["status"] == "ok"
    monkeypatch.setenv("SWINGPOSITIONS_MODEL", str(tmp_path / "missing.task"))
    assert doctor_mod.check_model(offline=True)["status"] == "fail"


def test_doctor_cli_json(empty_cache, capsys):
    code = cli.main(["doctor", "--json", "--offline"])
    doc = _json_out(capsys)
    assert code == doc["exit_code"]
    assert doc["schema"] == "swingpositions/doctor.v1"
    assert cli.main(["doctor", "--offline"]) == code
    assert "pose_model" in capsys.readouterr().out


# ------------------------------------------------------------------------------------ explain, profile


def test_explain_every_position_and_topic(capsys):
    for p in SHORT:
        d = explain(p)
        assert d["p"] == p and d["looks_like"] and d["cue"] and d["precision"]
        assert set(d) == {"p", "name", "looks_like", "cue", "fallback", "precision"}
    assert explain("7")["p"] == "P7" and explain("p10")["p"] == "P10"
    for t in TOPICS:
        assert explain(t)["text"]
    assert explain("ratio")["topic"] == "tempo"
    overview = explain()
    assert [d["p"] for d in overview["positions"]] == SHORT
    with pytest.raises(ValueError):
        explain("P11")
    assert set(POSITIONS) == set(SHORT)
    assert cli.main(["explain", "tempo", "--json"]) == 0
    assert _json_out(capsys)["topic"] == "tempo"
    assert cli.main(["explain", "nonsense", "--json"]) == USAGE
    assert _json_out(capsys)["error"]["kind"] == "invalid_input"


def test_guide_prints_the_agent_guide(capsys):
    assert cli.main(["guide"]) == 0
    text = capsys.readouterr().out
    assert "## Onboarding script" in text and "## Exit codes" in text and "swingpositions doctor --json" in text
    docs = REPO / "docs" / "agent-guide.md"
    if docs.is_file():
        assert text == docs.read_text(encoding="utf-8")


def test_agent_guide_names_only_real_commands_and_options():
    """Every `swingpositions <cmd> --flag` in the guide is a real subcommand and option (claims traced to code)."""
    text = cli.agent_guide_text()
    code = re.findall(r"```sh\n(.*?)```", text, re.S) + re.findall(r"`([^`\n]+)`", text)
    parser = cli.build_parser()
    subs = parser._subparsers._group_actions[0].choices
    for cmd, rest in re.findall(r"swingpositions ([a-z]+)((?: [^`|\n#]*)?)", "\n".join(code)):
        assert cmd in subs, cmd
        opts = {o for a in subs[cmd]._actions for o in a.option_strings}
        for flag in re.findall(r"(--[a-z][a-z-]+)", rest):
            assert flag in opts, (cmd, flag)


def test_explain_confidence_values_match_the_analyzer():
    """Every confidence named in the text is one the analyzer can write."""
    src = (Path(cli.__file__).parent / "analyzer.py").read_text()
    used = {float(x) for x in re.findall(r"conf\[[^\]]+\] = ([0-9.]+)", src)}
    used |= {float(x) for x in re.findall(r"([0-9]\.[0-9]+) if ", src)}
    used |= {float(x) for x in re.findall(r"else ([0-9]\.[0-9]+)", src)}
    said = {float(x) for x in re.findall(r"\b0\.[0-9]+\b", TOPICS["confidence"])}
    assert said <= used, said - used


def test_profile_templates_match_docs_and_validate(tmp_path, capsys):
    for kind in ("coach", "player"):
        assert cli.main(["profile", "template", "--kind", kind]) == 0
        text = capsys.readouterr().out
        docs = REPO / "docs" / f"{kind}-profile.example.json"
        if docs.is_file():
            assert json.loads(text) == json.loads(docs.read_text())
        f = tmp_path / f"{kind}.json"
        f.write_text(text)
        assert cli.main(["profile", "validate", str(f), "--json"]) == 0
        assert _json_out(capsys) == {
            "schema": "swingpositions/profile-check.v1", "ok": True, "kind": kind, "file": str(f),
        }  # fmt: skip


def test_profile_validate_lists_problems(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"schema": "coach-brain/coach.v1", "focus": [{"links_to_faults": ["nope"]}]}))
    assert cli.main(["profile", "validate", str(bad), "--json"]) == USAGE
    err = _json_out(capsys)
    assert err["schema"] == "swingpositions/error.v1" and err["ok"] is False
    assert err["error"]["kind"] == "invalid_profile" and err["error"]["exit_code"] == USAGE
    assert '"name" is required' in err["error"]["message"] and "'nope'" in err["error"]["message"]
    assert err["error"]["hint"]


# ------------------------------------------------------------------------------ analyze / coach --json


@needs_examples
def test_analyze_json_summary(tmp_path, capsys):
    out = tmp_path / "r.json"
    assert cli.main(["analyze", str(EXAMPLES / "swing-1.npz"), "--out", str(out), "--json"]) == 0
    s = _json_out(capsys)
    assert set(s) == {
        "schema", "ok", "version", "input", "result", "capture_fps", "capture_fps_source", "stored_fps", "n_swings",
        "swings", "warnings",
    }  # fmt: skip
    assert s["schema"] == "swingpositions/analyze.v1" and s["result"] == str(out) and s["n_swings"] == 1
    _check_swing(s["swings"][0])
    committed = json.loads((EXAMPLES / "swing-1.json").read_text())
    assert [p["frame"] for p in s["swings"][0]["positions"]] == [e["frame"] for e in committed["swings"][0]["events"]]
    # without --out the full document rides along
    assert cli.main(["analyze", str(EXAMPLES / "swing-1.npz"), "--json"]) == 0
    assert _json_out(capsys)["document"]["schema_version"] == 1


def test_analyze_no_golfer_exits_3(tmp_path, capsys):
    from swingpositions.synthetic import synthetic_track

    tr, _ = synthetic_track(capture_fps=120, seed=4)
    tr["lm"] = np.full_like(np.asarray(tr["lm"], dtype=float), np.nan)
    p = tmp_path / "empty.npz"
    save_track(tr, p)
    assert cli.main(["analyze", str(p), "--json"]) == NO_SWING
    err = _json_out(capsys)["error"]
    assert err["kind"] == "no_swing_found" and err["exit_code"] == NO_SWING and "down the line" in err["hint"]


@needs_examples
def test_coach_json_summary(tmp_path, capsys):
    for n in ("swing-1", "swing-2"):
        for ext in (".json", ".npz"):
            shutil.copy(EXAMPLES / f"{n}{ext}", tmp_path / f"{n}{ext}")
    out = tmp_path / "coach"
    args = ["coach", str(tmp_path / "swing-1.json"), str(tmp_path / "swing-2.json"), "--out", str(out), "--json"]
    assert cli.main(args) == 0
    s = _json_out(capsys)
    assert set(s) == {"schema", "ok", "version"} | COACH_KEYS
    assert s["schema"] == "swingpositions/coach.v1" and s["provisional"] is True and s["coach_named"] is None
    assert Path(s["readout"]).is_file() and Path(s["report"]).is_file()


# ------------------------------------------------------------------------------------------ quickstart


@pytest.fixture(scope="module")
def example_run(tmp_path_factory):
    if not HAVE_EXAMPLES:
        pytest.skip("example swings not found")
    from swingpositions import quickstart

    old = os.environ.get("SWINGPOSITIONS_EXAMPLES_DIR")
    os.environ["SWINGPOSITIONS_EXAMPLES_DIR"] = str(EXAMPLES)
    try:
        out = tmp_path_factory.mktemp("qs") / "out"
        return quickstart.run(example=True, out=str(out), ffmpeg="none")
    finally:
        if old is None:
            os.environ.pop("SWINGPOSITIONS_EXAMPLES_DIR", None)
        else:
            os.environ["SWINGPOSITIONS_EXAMPLES_DIR"] = old


def test_quickstart_example_summary_shape(example_run):
    s = example_run
    assert set(s) == QS_KEYS
    assert s["schema"] == "swingpositions/quickstart.v1" and s["ok"] is True and s["version"] == __version__
    assert s["source"] == "example" and s["examples"]["origin"] == "local" and s["pose_model"] is None
    assert s["n_swings"] == 3 and len(s["swings"]) == 3 and s["skipped"] == []
    for sw in s["swings"]:
        _check_swing(sw)
        assert sw["capture_fps"] == 120 and Path(sw["result"]).is_file()
    assert set(s["coach"]) == COACH_KEYS
    assert set(s["viewer"]) == {"dir", "index", "url", "serve_command"} and s["viewer"]["url"] is None
    assert Path(s["viewer"]["index"]).is_file()
    assert json.loads((Path(s["out_dir"]) / "summary.json").read_text()) == s
    assert any("swingpositions quickstart" in t for t in s["next_steps"])


def test_quickstart_example_matches_the_committed_output(example_run):
    for sw in example_run["swings"]:
        committed = json.loads((EXAMPLES / sw["video"].replace(".mp4", ".json")).read_text())
        assert [p["frame"] for p in sw["positions"]] == [e["frame"] for e in committed["swings"][0]["events"]]
    readout = (EXAMPLES / "coach" / "READOUT.md").read_text()
    assert f"**{example_run['coach']['headline']}**" in readout
    data = json.loads((Path(example_run["viewer"]["dir"]) / "data.json").read_text())
    assert len(data["swings"]) == 3 and data["coach"]["headline"] == example_run["coach"]["headline"]


@needs_examples
def test_quickstart_on_local_videos_offline(tmp_path, monkeypatch, capsys):
    """The video path: pose estimation is replaced by the committed track, the model by a stub; no network."""
    import swingpositions.models as models
    import swingpositions.tracking as tracking

    def no_network(*a, **k):
        raise AssertionError("network used")

    monkeypatch.setattr("urllib.request.urlopen", no_network)
    model = tmp_path / "pose.task"
    model.write_bytes(b"stub")
    monkeypatch.setenv("SWINGPOSITIONS_MODEL", str(model))
    tracks = {f"swing-{i}.mp4": load_track(EXAMPLES / f"swing-{i}.npz") for i in (1, 3)}
    monkeypatch.setattr(tracking, "track_video", lambda path, **kw: tracks[os.path.basename(path)])
    vids = []
    for i in (1, 3):
        d = tmp_path / f"cam{i}"
        d.mkdir()
        shutil.copy(EXAMPLES / f"swing-{i}.mp4", d / f"swing-{i}.mp4")
        vids.append(str(d / f"swing-{i}.mp4"))
    out = tmp_path / "out"
    assert cli.main(["quickstart", *vids, "--out", str(out), "--ffmpeg", "none", "--json"]) == 0
    s = _json_out(capsys)
    assert s["source"] == "videos" and s["examples"] is None and s["pose_model"] == str(model)
    assert [w["video"] for w in s["swings"]] == ["swing-1.mp4", "swing-3.mp4"]
    assert sorted(os.listdir(out / "results")) == ["swing-1.json", "swing-1.npz", "swing-3.json", "swing-3.npz"]
    assert s["coach"]["swings_used"] == 2
    assert models.model_path() == model
    # the human summary
    assert cli.main(["quickstart", *vids, "--out", str(out), "--ffmpeg", "none"]) == 0
    text = capsys.readouterr().out
    assert "Analysed 2 swing(s) from 2 video(s)." in text and "Next steps:" in text and "tempo" in text


@needs_examples
def test_quickstart_skips_bad_videos_and_exits_3_when_none_work(tmp_path, monkeypatch, capsys):
    import swingpositions.tracking as tracking

    model = tmp_path / "pose.task"
    model.write_bytes(b"stub")
    monkeypatch.setenv("SWINGPOSITIONS_MODEL", str(model))
    good = load_track(EXAMPLES / "swing-1.npz")
    empty = dict(good, lm=np.full_like(np.asarray(good["lm"], dtype=float), np.nan))
    monkeypatch.setattr(
        tracking, "track_video", lambda path, **kw: good if os.path.basename(path) == "swing-1.mp4" else empty
    )
    shutil.copy(EXAMPLES / "swing-1.mp4", tmp_path / "swing-1.mp4")
    shutil.copy(EXAMPLES / "swing-2.mp4", tmp_path / "nobody.mp4")
    args = ["quickstart", str(tmp_path / "swing-1.mp4"), str(tmp_path / "nobody.mp4"), "--ffmpeg", "none"]
    assert cli.main([*args, "--out", str(tmp_path / "o1"), "--json"]) == 0
    s = _json_out(capsys)
    assert s["n_swings"] == 1 and len(s["skipped"]) == 1
    assert s["skipped"][0]["error"]["kind"] == "no_swing_found"
    assert cli.main(["quickstart", str(tmp_path / "nobody.mp4"), "--out", str(tmp_path / "o2"), "--json"]) == NO_SWING
    assert _json_out(capsys)["error"]["kind"] == "no_swing_found"


@needs_examples
def test_quickstart_without_model_offline_exits_5_with_a_hint(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("SWINGPOSITIONS_MODEL", raising=False)
    monkeypatch.setenv("SWINGPOSITIONS_CACHE", str(tmp_path / "cache"))

    def offline(url, timeout=None):
        raise urllib.error.URLError("nodename nor servname provided")

    monkeypatch.setattr("urllib.request.urlopen", offline)
    shutil.copy(EXAMPLES / "swing-1.mp4", tmp_path / "swing.mp4")
    assert cli.main(["quickstart", str(tmp_path / "swing.mp4"), "--out", str(tmp_path / "o"), "--json"]) == 5
    err = _json_out(capsys)["error"]
    assert err["kind"] == "network" and err["message"].startswith("could not download the pose model")
    assert "SWINGPOSITIONS_MODEL" in err["hint"]


def test_quickstart_usage_errors(tmp_path, capsys):
    assert cli.main(["quickstart", "--json"]) == USAGE
    assert _json_out(capsys)["error"]["kind"] == "usage"
    assert cli.main(["quickstart", str(tmp_path / "missing.mov"), "--json"]) == 1
    assert _json_out(capsys)["error"]["kind"] == "file_not_found"
    bad = tmp_path / "coach.json"
    bad.write_text("{}")
    assert cli.main(["quickstart", "--example", "--coach", str(bad), "--json"]) == USAGE
    assert _json_out(capsys)["error"]["kind"] == "invalid_profile"


# --------------------------------------------------------------------------------------- example fetch


def _fake_github(fail_refs=(), corrupt=None):
    calls = []

    def opener(url, timeout=None):
        calls.append(url)
        ref, name = url.split("/m0ntydad0n/swingpositions/")[1].split("/examples/")
        if ref in fail_refs:
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        data = (EXAMPLES / name).read_bytes()
        if corrupt == name:
            data = data[:-1] + b"x"
        return _Resp(data)

    return opener, calls


@needs_examples
def test_fetch_examples_falls_back_to_the_pinned_ref_and_verifies(tmp_path, monkeypatch):
    monkeypatch.setattr(ex, "__version__", "9.9.9")  # a version whose tag is not published yet
    assert ex.refs() == ["v9.9.9", ex.EXAMPLES_FALLBACK_REF]
    opener, calls = _fake_github(fail_refs={"v9.9.9"})
    d, ref = ex.fetch_examples(tmp_path / "ex", opener=opener)
    assert ref == ex.EXAMPLES_FALLBACK_REF
    assert ex._complete(d)
    assert all(u.startswith("https://raw.githubusercontent.com/m0ntydad0n/swingpositions/") for u in calls)
    n = len(calls)
    assert ex.fetch_examples(tmp_path / "ex", opener=opener) == (d, None)  # cached: no download
    assert len(calls) == n


@needs_examples
def test_fetch_examples_rejects_a_changed_file(tmp_path):
    opener, _ = _fake_github(corrupt="swing-2.mp4")
    with pytest.raises(ValueError, match="checksum mismatch"):
        ex.fetch_examples(tmp_path / "ex", opener=opener)
    assert not (tmp_path / "ex" / "swing-2.mp4").exists()
    assert not list((tmp_path / "ex").glob("*.part"))


@needs_examples
def test_quickstart_example_downloads_into_the_cache(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("SWINGPOSITIONS_EXAMPLES_DIR", raising=False)
    monkeypatch.setenv("SWINGPOSITIONS_CACHE", str(tmp_path / "cache"))
    monkeypatch.chdir(tmp_path)  # no examples/ folder here or above
    opener, calls = _fake_github()
    monkeypatch.setattr("urllib.request.urlopen", opener)
    out = tmp_path / "out"
    assert cli.main(["quickstart", "--example", "--out", str(out), "--ffmpeg", "none", "--json"]) == 0
    s = _json_out(capsys)
    assert s["examples"]["origin"] == f"github:v{__version__}" and len(calls) == len(ex.EXAMPLE_FILES)
    assert ex._complete(tmp_path / "cache" / "examples")
    assert cli.main(["quickstart", "--example", "--out", str(out), "--ffmpeg", "none", "--json"]) == 0
    assert _json_out(capsys)["examples"]["origin"] == "cache" and len(calls) == len(ex.EXAMPLE_FILES)


def test_quickstart_example_network_failure_exits_5(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("SWINGPOSITIONS_EXAMPLES_DIR", raising=False)
    monkeypatch.setenv("SWINGPOSITIONS_CACHE", str(tmp_path / "cache"))
    monkeypatch.chdir(tmp_path)

    def offline(url, timeout=None):
        raise urllib.error.URLError("no route to host")

    monkeypatch.setattr("urllib.request.urlopen", offline)
    assert cli.main(["quickstart", "--example", "--out", str(tmp_path / "o"), "--json"]) == 5
    assert _json_out(capsys)["error"]["kind"] == "network"


def test_example_hashes_match_the_repository():
    if not HAVE_EXAMPLES:
        pytest.skip("example swings not found")
    for name, h in ex.EXAMPLE_FILES.items():
        assert ex._sha256(EXAMPLES / name) == h, name


# ---------------------------------------------------------------------------------------------- skills


def _skill_blocks():
    out = []
    for f in sorted((REPO / "skills").glob("*/SKILL.md")):
        text = f.read_text()
        for m in re.finditer(r"<!-- skill-test[^>]*-->\s*```sh\n(.*?)```", text, re.S):
            out.append(pytest.param(f, m.group(1), id=f.parent.name))
    return out


def test_skills_follow_the_agent_skills_spec():
    files = sorted((REPO / "skills").glob("*/SKILL.md"))
    if not files:
        pytest.skip("skills/ not found (run inside the clone)")
    assert {f.parent.name for f in files} == {"swing-positions", "swing-coach"}
    for f in files:
        text = f.read_text()
        m = re.match(r"---\n(.*?)\n---\n", text, re.S)
        assert m, f
        fm = dict(re.findall(r"^([a-z-]+): (.+)$", m.group(1), re.M))
        assert fm["name"] == f.parent.name and re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", fm["name"])
        assert 20 < len(fm["description"]) <= 1024
        assert "<!-- skill-test" in text
        for cmd in re.findall(r"`swingpositions ([a-z]+)", text):
            assert cmd in cli.build_parser()._subparsers._group_actions[0].choices, (f, cmd)


@needs_examples
@pytest.mark.parametrize("skill, block", _skill_blocks())
def test_skill_command_block_runs_against_the_examples(skill, block, tmp_path):
    exe = shutil.which("swingpositions", path=os.path.dirname(sys.executable))
    if exe is None:
        pytest.skip("swingpositions console script not next to this Python")
    env = dict(os.environ, SWINGPOSITIONS_EXAMPLES_DIR=str(EXAMPLES), SWINGPOSITIONS_FFMPEG="none")
    env["PATH"] = os.path.dirname(sys.executable) + os.pathsep + env.get("PATH", "")
    env.pop("SWINGPOSITIONS_MODEL", None)
    script = "set -euo pipefail\n" + block
    r = subprocess.run(["bash", "-c", script], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, f"{skill}:\n{r.stdout[-2000:]}\n{r.stderr[-4000:]}"


# ------------------------------------------------------------------------------------------- manifests


def test_plugin_manifests_agree_on_name_and_version():
    paths = [".claude-plugin/plugin.json", ".cursor-plugin/plugin.json", "gemini-extension.json"]
    if not (REPO / paths[0]).is_file():
        pytest.skip("manifests not found (run inside the clone)")
    for p in paths:
        d = json.loads((REPO / p).read_text())
        assert d["name"] == "swingpositions" and d["version"] == __version__, p
    market = json.loads((REPO / ".claude-plugin/marketplace.json").read_text())
    assert market["plugins"][0]["version"] == __version__ and market["plugins"][0]["source"] == "./"
    gem = json.loads((REPO / "gemini-extension.json").read_text())
    assert (REPO / gem["contextFileName"]).is_file()
    mcp = json.loads((REPO / ".mcp.json").read_text())["mcpServers"]["swingpositions"]
    assert mcp["command"] == "swingpositions" and mcp["args"][0] == "mcp"
    assert gem["mcpServers"]["swingpositions"] == mcp


# ------------------------------------------------------------------------------------------------- MCP


def _mcp_roundtrip(out_dir, inputs):
    import anyio
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    def structured(r):
        return getattr(r, "structured_content", None) or getattr(r, "structuredContent", None)

    def is_error(r):
        return getattr(r, "is_error", None) if hasattr(r, "is_error") else r.isError

    async def main():
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "swingpositions", "mcp", "--out-dir", str(out_dir)],
            env=dict(os.environ, SWINGPOSITIONS_EXAMPLES_DIR=str(EXAMPLES)),
        )
        res = {}
        async with stdio_client(params) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.initialize()
                res["tools"] = sorted(t.name for t in (await session.list_tools()).tools)
                res["explain"] = structured(await session.call_tool("explain_position", {"p": "P4"}))
                res["doctor"] = structured(await session.call_tool("doctor", {}))
                r = await session.call_tool("analyze_video", {"path": str(inputs / "swing-1.npz")})
                res["analyze"] = (is_error(r), structured(r))
                r = await session.call_tool("coach", {"results": [str(inputs / "swing-1.json")]})
                res["coach"] = (is_error(r), structured(r))
                r = await session.call_tool("coach", {"results": [str(inputs / "swing-1.json")], "name": "../out"})
                res["escape"] = (is_error(r), r.content[0].text)
        return res

    return anyio.run(main)


@needs_examples
def test_mcp_stdio_roundtrip(tmp_path):
    pytest.importorskip("mcp")
    inputs = tmp_path / "in"
    inputs.mkdir()
    for ext in (".json", ".npz"):
        shutil.copy(EXAMPLES / f"swing-1{ext}", inputs / f"swing-1{ext}")
    out = tmp_path / "out"
    res = _mcp_roundtrip(out, inputs)
    assert res["tools"] == ["analyze_video", "build_viewer", "coach", "doctor", "explain_position", "quickstart"]
    assert res["explain"]["p"] == "P4" and res["explain"]["name"] == "Top"
    assert res["doctor"]["schema"] == "swingpositions/doctor.v1"
    err, a = res["analyze"]
    assert not err and a["schema"] == "swingpositions/analyze.v1" and a["n_swings"] == 1
    assert Path(a["result"]).parent == out / "results"
    err, c = res["coach"]
    assert not err and c["readout"] == str(out / "coach" / "READOUT.md") and "readout_markdown" in c
    err, text = res["escape"]
    assert err and "plain folder name" in text
    written = {str(p.relative_to(out)) for p in out.rglob("*") if p.is_file()}
    assert written == {"results/swing-1.json", "results/swing-1.npz", "coach/coach_report.json", "coach/READOUT.md"}


def test_mcp_without_the_extra_says_how_to_install(monkeypatch, capsys):
    import builtins

    real = builtins.__import__

    def fake(name, *a, **k):
        if name == "mcp" or name.startswith("mcp."):
            raise ImportError(name)
        return real(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", fake)
    assert cli.main(["mcp"]) == SETUP
    err = capsys.readouterr().err
    assert 'pip install "swingpositions[mcp]"' in err


def test_swing_error_is_an_exception():
    e = SwingError("x", code=3, kind="no_swing_found", hint="h")
    assert isinstance(e, Exception) and e.as_dict()["exit_code"] == 3
