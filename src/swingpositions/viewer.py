"""Static viewer: turn `analyze` results plus their videos into a self-contained web site.

    swingpositions viewer RESULT.json [RESULT2.json ...] --video VIDEO [--video VIDEO2 ...] --out DIR [--serve PORT]

The site is plain HTML, CSS and ES modules (``viewer_static/``) plus ``data.json`` (documented in
docs/viewer-data.md), ``media/`` (one clip per swing) and ``stills/`` (one JPEG per position per swing). It
needs no server-side code: any static host works, and ``--serve`` runs a loopback preview with HTTP Range
support (browsers need 206 responses to seek in video).

Media: when ffmpeg is on PATH every swing is cut to its own clip (address minus a margin to finish plus a
margin), cropped around the golfer, and re-encoded as H.264 with a 6-frame GOP and no B-frames so that frame
stepping is exact. Every stored frame is kept and placed on a 30 fps timeline, so slow motion plays slowed
down exactly as phones export it. Without ffmpeg the original video is copied as-is (with a warning): it
plays only if the browser can decode it, and each swing's frames then count from the start of the file.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import re
import shutil
import subprocess
import sys
from importlib import resources

from . import __version__
from .features import LABELS, SHORT
from .report import still_crop

KIND = "swingpositions-viewer"
SCHEMA_VERSION = 1
TIMELINE_FPS = 30  # re-encoded clips put every stored frame on this timeline
DEFAULT_WIDTH = 432  # clip width in pixels (height follows the 3:4 crop)
STILL_SIZE = (360, 480)
PAD_S = 0.5  # real seconds kept before P1 and after P10 when cutting a clip
DEFAULT_TITLE = "Swing positions"
DEFAULT_REFERENCE_LABEL = "Reference pick"
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
MODES = ("slow-motion", "real-time")


def _warn(msg):
    print(f"warning: {msg}", file=sys.stderr)


def _info(msg):
    print(msg, file=sys.stderr)


# ---------------------------------------------------------------------------------------------- helpers


def static_files():
    """(relative path, Traversable) for every file of the viewer's static source."""
    root = resources.files("swingpositions").joinpath("viewer_static")
    out = []

    def walk(node, prefix):
        for child in sorted(node.iterdir(), key=lambda c: c.name):
            if child.name.startswith(".") or child.name == "__pycache__":
                continue
            rel = f"{prefix}{child.name}"
            if child.is_dir():
                walk(child, rel + "/")
            else:
                out.append((rel, child))

    walk(root, "")
    return out


def find_ffmpeg(ffmpeg="auto"):
    """Path to ffmpeg, or None. `ffmpeg` is 'auto' (PATH, or $SWINGPOSITIONS_FFMPEG), 'none', or a path."""
    choice = ffmpeg
    if choice in (None, "auto"):
        choice = os.environ.get("SWINGPOSITIONS_FFMPEG", "auto")
    if choice in ("none", "off", "0", ""):
        return None
    if choice == "auto":
        return shutil.which("ffmpeg")
    path = shutil.which(choice) or (choice if os.path.isfile(choice) else None)
    if path is None:
        raise FileNotFoundError(f"ffmpeg not found: {choice}")
    return path


def slug(text, fallback="swing"):
    s = re.sub(r"[^A-Za-z0-9_-]+", "-", str(text)).strip("-_")[:48]
    return s or fallback


def _even(x):
    return int(x) // 2 * 2


def check_back_link(link):
    """Validate a {href, label} back link: relative, or absolute http(s). Returns the cleaned dict."""
    if link is None:
        return None
    href = str(link.get("href", "")).strip()
    label = str(link.get("label", "")).strip()
    if not href or not label:
        raise ValueError("back link needs both a URL and a label")
    if re.match(r"^[a-z][a-z0-9+.-]*:", href, re.I) and not re.match(r"^https?://", href, re.I):
        raise ValueError(f"back link must be a relative or http(s) URL: {href}")
    if href.startswith("//") or re.search(r"[\s\\]", href):
        raise ValueError(f"back link must be a relative or http(s) URL: {href}")
    return {"href": href, "label": label}


def load_accuracy(spec="bundled"):
    """The About page's accuracy section: 'bundled' (default parameters), 'none', or an evaluate rows file."""
    if spec in (None, "none", "off"):
        return None
    if spec == "bundled":
        with resources.files("swingpositions").joinpath("data/default_accuracy.json").open() as f:
            return json.load(f)
    from .evaluate import summary

    with open(spec) as f:
        rows = json.load(f)
    if not isinstance(rows, list):
        raise ValueError(f"{spec}: expected the per-position rows written by `swingpositions evaluate --out`")
    table = [
        {
            "p": p,
            "reference": str(tier),
            "capture_fps": int(fps),
            "n": int(n),
            "mae": round(mae, 2),
            "within1": round(a1, 4),
            "within2": round(a2, 4),
            "within3": round(a3, 4),
        }
        for p, tier, fps, n, mae, a1, a2, a3 in summary(rows)
    ]
    return {
        "title": "How close it gets",
        "caption": "Analyzer vs hand-marked positions (error in frames)",
        "note": f"Measured with `swingpositions evaluate` on {os.path.basename(spec)}.",
        "rows": table,
    }


def load_reference(path):
    """Labels file (docs/labels.md format) -> {swing id: [10 frames or None]}."""
    with open(path) as f:
        doc = json.load(f)
    swings = doc.get("swings", doc) if isinstance(doc, dict) else None
    if not isinstance(swings, dict):
        raise ValueError(f"{path}: expected {{'swings': {{id: {{'frames': [...]}}}}}}")
    out = {}
    for sid, entry in swings.items():
        frames = entry.get("frames") if isinstance(entry, dict) else entry
        if not isinstance(frames, list) or len(frames) != len(SHORT):
            raise ValueError(f"{path}: {sid} needs ten frames (P1-P10, null for unlabelled)")
        out[str(sid)] = [int(f) if isinstance(f, (int, float)) and f is not True else None for f in frames]
    return out


def _video_meta(path):
    """(stored fps, frame count, width, height) of a video, via OpenCV."""
    from .video import probe

    info = probe(path)
    return info.stored_fps, info.frames, info.width, info.height


def _count_frames(path):
    import cv2

    cap = cv2.VideoCapture(str(path))
    n = 0
    try:
        while cap.grab():
            n += 1
    finally:
        cap.release()
    return n


def _encode_clip(ffmpeg, src, dst, t0, t1, box, out_size):
    """Cut stored frames t0..t1 (inclusive), crop to box, scale, H.264 on a 30 fps timeline."""
    x0, y0, w, h = box
    W, H = out_size
    vf = (
        f"select='between(n\\,{t0}\\,{t1})',setpts=N/{TIMELINE_FPS}/TB,"
        f"crop={w}:{h}:{x0}:{y0},scale={W}:{H}:flags=lanczos"
    )
    cmd = [
        ffmpeg, "-v", "error", "-y", "-i", str(src), "-vf", vf, "-r", str(TIMELINE_FPS),
        "-c:v", "libx264", "-preset", "medium", "-crf", "23", "-g", "6", "-bf", "0", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", "-an", str(dst),
    ]  # fmt: skip
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def _write_stills(src, wanted, box, out_dir):
    """wanted: {absolute frame: [file names]}. Crop to box, resize to STILL_SIZE, JPEG."""
    import cv2

    from .video import iter_frames

    x0, y0, w, h = box
    last = max(wanted) if wanted else -1
    done = set()
    for i, f in iter_frames(src):
        if i > last:
            break
        if i in wanted:
            im = cv2.resize(f[y0 : y0 + h, x0 : x0 + w], STILL_SIZE, interpolation=cv2.INTER_AREA)
            for name in wanted[i]:
                cv2.imwrite(os.path.join(out_dir, name), im, [cv2.IMWRITE_JPEG_QUALITY, 85])
                done.add(name)
    missing = sorted(n for names in wanted.values() for n in names if n not in done)
    if missing:
        raise OSError(f"{src}: could not read the frames for {', '.join(missing[:3])}")


# ---------------------------------------------------------------------------------------------- build


def build_site(
    inputs,
    out_dir,
    *,
    title=None,
    intro=None,
    back_link=None,
    accuracy="bundled",
    reference=None,
    reference_label=DEFAULT_REFERENCE_LABEL,
    ffmpeg="auto",
    width=DEFAULT_WIDTH,
    generated=None,
    coach_report=None,
):
    """Build the static site in out_dir. Returns the data.json document.

    inputs: list of (result document or path to it, video path). reference: {swing id: [10 frames]} with
    frames counted in the original video (see load_reference); a swing's id is its video's file name
    without extension, plus "-<swing index>" when the video holds more than one swing.
    coach_report: optional coach_report.json (or its dict) from `swingpositions coach` on the same results; adds
    the Coach tab and the knowledge library (data.coach).
    """
    ff = find_ffmpeg(ffmpeg)
    if ff is None:
        _warn(
            "ffmpeg not found: copying the original videos unchanged. They play only if the browser can "
            "decode them (H.264/MP4 is safest), and frame stepping is only exact with short keyframe intervals."
        )
    if not inputs:
        raise ValueError("no results given")
    back_link = check_back_link(back_link)
    os.makedirs(out_dir, exist_ok=True)
    media_dir = os.path.join(out_dir, "media")
    stills_dir = os.path.join(out_dir, "stills")
    for d in (media_dir, stills_dir):
        if os.path.isdir(d):
            shutil.rmtree(d)
        os.makedirs(d)

    swings = []
    used_ids = set()
    copied = {}
    n = 0
    for result, video_path in inputs:
        if isinstance(result, (str, os.PathLike)):
            with open(result) as f:
                result = json.load(f)
        if result.get("schema_version") != 1 or not isinstance(result.get("swings"), list):
            raise ValueError("expected a result written by `swingpositions analyze` (schema_version 1)")
        if not os.path.isfile(video_path):
            raise FileNotFoundError(video_path)
        stored_fps, n_frames, vw, vh = _video_meta(video_path)
        rv = result.get("video") or {}
        stored_fps = float(result.get("stored_fps") or rv.get("stored_fps") or stored_fps)
        total = int(rv.get("frames") or n_frames)
        vw = int(rv.get("width") or vw)
        vh = int(rv.get("height") or vh)
        crop = result.get("crop") or [0, 0, vw, vh]
        box = still_crop(crop, (vw, vh))
        out_w = _even(width)
        out_h = _even(round(out_w * box[3] / box[2]))
        capture = int(result["capture_fps"])
        base = slug(os.path.splitext(os.path.basename(rv.get("name") or video_path))[0])
        many = len(result["swings"]) > 1
        stills_wanted = {}
        for sw in result["swings"]:
            n += 1
            sid = f"{base}-{sw['index']}" if many else base
            k = 2
            while sid in used_ids:
                sid = f"{base}-{sw['index'] if many else 1}-{k}"
                k += 1
            used_ids.add(sid)
            ev_abs = [int(e["frame"]) for e in sw["events"]]
            ref_abs = (reference or {}).get(sid)
            lo, hi = sw.get("frame_range") or [0, total - 1]
            hi = min(int(hi), total - 1)
            if ff:
                pad = int(round(PAD_S * capture))
                known = ev_abs + [f for f in (ref_abs or []) if f is not None and lo <= f <= hi]
                t0 = max(int(lo), min(known) - pad)
                t1 = min(hi, max(known) + pad)
                rel = f"media/{sid}.mp4"
                try:
                    _encode_clip(ff, video_path, os.path.join(out_dir, rel), t0, t1, box, (out_w, out_h))
                except subprocess.CalledProcessError as exc:
                    raise OSError(
                        f"ffmpeg failed on {video_path}: {exc.stderr.decode(errors='replace').strip()}"
                    ) from exc
                frames = t1 - t0 + 1
                got = _count_frames(os.path.join(out_dir, rel))
                if got != frames:
                    _warn(f"{sid}: expected {frames} frames in the clip, ffmpeg wrote {got}")
                    frames = min(frames, got) if got else frames
                timeline, size = TIMELINE_FPS, (out_w, out_h)
            else:
                t0, frames = 0, total
                key = os.path.abspath(video_path)
                if key not in copied:
                    ext = os.path.splitext(video_path)[1].lower() or ".mp4"
                    name = f"media/{base}{ext}"
                    i = 2
                    while name in copied.values():
                        name = f"media/{base}-{i}{ext}"
                        i += 1
                    shutil.copyfile(video_path, os.path.join(out_dir, name))
                    copied[key] = name
                rel = copied[key]
                timeline, size = stored_fps, (vw, vh)
            events = []
            for e in sw["events"]:
                events.append(
                    {
                        "p": e["p"],
                        "name": e.get("name") or LABELS[e["p"]],
                        "frame": int(e["frame"]) - t0,
                        "video_frame": int(e["frame"]),
                        "time_s": e.get("time_s"),
                        "cue": e.get("cue"),
                        "confidence": e.get("confidence"),
                    }
                )
            stills = {}
            for e in events:
                name = f"{sid}_{e['p']}.jpg"
                stills[e["p"]] = f"stills/{name}"
                stills_wanted.setdefault(e["video_frame"], []).append(name)
            entry = {
                "id": sid,
                "n": n,
                "source": {
                    "result_video": rv.get("name"),
                    "video": os.path.basename(video_path),
                    "swing_index": sw["index"],
                    "clip_start": t0,
                    "start_s": round(t0 / stored_fps, 3) if stored_fps else 0.0,
                },
                "mode": sw.get("mode") or ("slow-motion" if capture > 1.5 * stored_fps else "real-time"),
                "capture_fps": capture,
                "capture_fps_source": result.get("capture_fps_source"),
                "stored_fps": stored_fps,
                "timeline_fps": timeline,
                "frames": frames,
                "width": int(size[0]),
                "height": int(size[1]),
                "video": rel,
                "stills": stills,
                "events": events,
                "tempo": sw["tempo"],
                "flags": sw.get("flags", {}),
            }
            if ref_abs:
                rf = {p: f - t0 for p, f in zip(SHORT, ref_abs) if f is not None and 0 <= f - t0 < frames}
                if rf:
                    entry["reference"] = {"label": reference_label or DEFAULT_REFERENCE_LABEL, "frames": rf}
            swings.append(entry)
        _write_stills(video_path, stills_wanted, box, stills_dir)

    if reference:
        unknown = sorted(set(reference) - used_ids)
        if unknown:
            _warn(f"reference labels for unknown swing ids ignored: {', '.join(unknown[:5])}")

    site = {"title": (title or DEFAULT_TITLE).strip() or DEFAULT_TITLE}
    if intro:
        site["intro"] = intro.strip()
    if back_link:
        site["back_link"] = back_link
    data = {
        "kind": KIND,
        "schema_version": SCHEMA_VERSION,
        "generated": generated or _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat(),
        "tool": {"name": "swingpositions", "version": __version__},
        "site": site,
        "positions": [{"p": p, "name": LABELS[p]} for p in SHORT],
        "swings": swings,
    }
    acc = load_accuracy(accuracy)
    if acc:
        data["accuracy"] = acc
    if coach_report is not None:
        data["coach"] = write_coach(coach_report, swings, out_dir)
    problems = validate_data(data)
    if problems:
        raise ValueError("data.json would be invalid: " + "; ".join(problems[:5]))

    for rel, node in static_files():
        dst = os.path.join(out_dir, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with node.open("rb") as src, open(dst, "wb") as out:
            shutil.copyfileobj(src, out)
    with open(os.path.join(out_dir, "data.json"), "w") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
        f.write("\n")
    return data


def write_coach(report, swings, out_dir):
    """Viewer copy of a coach report (frames moved onto the clips) plus the knowledge base -> data.coach."""
    from .coach.engine import load_kb

    if isinstance(report, (str, os.PathLike)):
        with open(report) as f:
            report = json.load(f)
    if not isinstance(report, dict) or report.get("schema") != "coach-brain/report.v2":
        raise ValueError("--coach-report: expected coach_report.json from `swingpositions coach`")
    r = json.loads(json.dumps(report))
    starts = {s["id"]: s["source"]["clip_start"] for s in swings}
    unknown = sorted({s["id"] for s in r["swings"]} - set(starts))
    if unknown:
        _warn(
            f"coach report swings not in this site: {', '.join(unknown[:5])} "
            "(build the viewer from the same results as the report); their links are shown without video"
        )
    for f in r["findings"]:
        f.pop("rules", None)
        for e in f["evidence"]:
            if e["swing_id"] in starts:
                e["viewer_frame"] = e["frame"] - starts[e["swing_id"]]
    for s in r["swings"]:
        s.pop("coverage", None)
        if s["id"] in starts:
            s["viewer_events"] = {p: fr - starts[s["id"]] for p, fr in s["events"].items()}
    r.pop("inputs", None)
    kb = load_kb()
    kb["sources"]["tpi"].pop("videos", None)
    os.makedirs(os.path.join(out_dir, "coach"), exist_ok=True)
    for name, doc in (("report.json", r), ("kb.json", kb)):
        with open(os.path.join(out_dir, "coach", name), "w") as f:
            json.dump(doc, f, separators=(",", ":"), ensure_ascii=False)
    return {"report": "coach/report.json", "knowledge": "coach/kb.json", "headline": r["headline"]}


# ---------------------------------------------------------------------------------------------- schema


def validate_data(data):
    """Structural check of a viewer data.json document (docs/viewer-data.md). Returns a list of problems."""
    bad = []
    if data.get("kind") != KIND:
        bad.append(f"kind must be {KIND!r}")
    if data.get("schema_version") != SCHEMA_VERSION:
        bad.append(f"schema_version must be {SCHEMA_VERSION}")
    site = data.get("site")
    if not isinstance(site, dict) or not isinstance(site.get("title"), str):
        bad.append("site.title missing")
    elif site.get("back_link") is not None:
        try:
            check_back_link(site["back_link"])
        except ValueError as exc:
            bad.append(str(exc))
    if [x.get("p") for x in data.get("positions", [])] != SHORT:
        bad.append("positions must list P1..P10 in order")
    coach = data.get("coach")
    if coach is not None and not (
        isinstance(coach, dict) and isinstance(coach.get("report"), str) and isinstance(coach.get("knowledge"), str)
    ):
        bad.append("coach must be {report, knowledge} paths")
    swings = data.get("swings")
    if not isinstance(swings, list) or not swings:
        return bad + ["swings must be a non-empty list"]
    ids = set()
    for s in swings:
        sid = s.get("id")
        where = f"swing {sid!r}"
        if not isinstance(sid, str) or not ID_RE.match(sid):
            bad.append(f"{where}: id must match {ID_RE.pattern}")
        if sid in ids:
            bad.append(f"{where}: duplicate id")
        ids.add(sid)
        for k, typ in (
            ("n", int), ("frames", int), ("capture_fps", int), ("video", str),
            ("events", list), ("tempo", dict), ("stills", dict),
        ):  # fmt: skip
            if not isinstance(s.get(k), typ):
                bad.append(f"{where}: {k} missing or not {typ.__name__}")
        if not isinstance(s.get("timeline_fps"), (int, float)) or s.get("timeline_fps", 0) <= 0:
            bad.append(f"{where}: timeline_fps must be a positive number")
        if s.get("mode") not in MODES:
            bad.append(f"{where}: mode must be one of {MODES}")
        frames = s.get("frames") if isinstance(s.get("frames"), int) else 0
        evs = s.get("events") if isinstance(s.get("events"), list) else []
        if [e.get("p") for e in evs] != SHORT:
            bad.append(f"{where}: events must be P1..P10 in order")
        for e in evs:
            f = e.get("frame")
            if not isinstance(f, int) or not 0 <= f < frames:
                bad.append(f"{where}: {e.get('p')} frame {f!r} outside the clip (0..{frames - 1})")
        if isinstance(s.get("stills"), dict) and sorted(s["stills"]) != sorted(SHORT):
            bad.append(f"{where}: stills must have one path per position")
        for k in ("backswing_s", "downswing_s", "ratio"):
            if k not in (s.get("tempo") or {}):
                bad.append(f"{where}: tempo.{k} missing")
        ref = s.get("reference")
        if ref is not None:
            if not isinstance(ref, dict) or not isinstance(ref.get("frames"), dict):
                bad.append(f"{where}: reference must be {{label, frames: {{P: frame}}}}")
            else:
                for p, f in ref["frames"].items():
                    if p not in SHORT or not isinstance(f, int) or not 0 <= f < frames:
                        bad.append(f"{where}: reference {p}={f!r} invalid")
        for rel in [s.get("video")] + list((s.get("stills") or {}).values()):
            if isinstance(rel, str) and (rel.startswith("/") or ".." in rel.split("/") or "://" in rel):
                bad.append(f"{where}: asset path must be relative inside the site: {rel}")
    acc = data.get("accuracy")
    if acc is not None and not (isinstance(acc, dict) and isinstance(acc.get("rows"), list)):
        bad.append("accuracy must be {title, note, rows: [...]}")
    return bad


# ---------------------------------------------------------------------------------------------- serve


def make_server(directory, port=0, host="127.0.0.1"):
    """A threading HTTP server for `directory` with byte-range support. Call serve_forever() on it."""
    import http.server
    from functools import partial

    class Handler(http.server.SimpleHTTPRequestHandler):
        extensions_map = {
            **http.server.SimpleHTTPRequestHandler.extensions_map,
            ".mjs": "text/javascript",
            ".js": "text/javascript",
            ".json": "application/json",
            ".woff2": "font/woff2",
            ".svg": "image/svg+xml",
            ".mp4": "video/mp4",
        }

        def log_message(self, fmt, *args):  # quiet by default
            pass

        def end_headers(self):
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if not getattr(self, "_range_sent", False):
                self.send_header("Accept-Ranges", "bytes")
            super().end_headers()

        def send_head(self):
            self._range_sent = False
            rng = self.headers.get("Range")
            path = self.translate_path(self.path)
            if not rng or os.path.isdir(path):
                return super().send_head()
            m = re.fullmatch(r"bytes=(\d*)-(\d*)", rng.strip())
            if not m or not (m.group(1) or m.group(2)) or not os.path.isfile(path):
                return super().send_head()
            size = os.path.getsize(path)
            if m.group(1):
                start = int(m.group(1))
                end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
            else:
                start = max(0, size - int(m.group(2)))
                end = size - 1
            if start > end or start >= size:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return None
            f = open(path, "rb")  # noqa: SIM115 - closed by copyfile below
            f.seek(start)
            self.send_response(206)
            self.send_header("Content-Type", self.guess_type(path))
            self.send_header("Accept-Ranges", "bytes")
            self._range_sent = True
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Length", str(end - start + 1))
            self.end_headers()
            self._remaining = end - start + 1
            return f

        def copyfile(self, source, outputfile):
            remaining = getattr(self, "_remaining", None)
            if remaining is None:
                return super().copyfile(source, outputfile)
            try:
                while remaining > 0:
                    chunk = source.read(min(65536, remaining))
                    if not chunk:
                        break
                    outputfile.write(chunk)
                    remaining -= len(chunk)
            finally:
                self._remaining = None

    class Server(http.server.ThreadingHTTPServer):
        request_queue_size = 128  # browsers open many connections at once; the default backlog (5) resets some
        daemon_threads = True

    handler = partial(Handler, directory=os.path.abspath(directory))
    return Server((host, port), handler)


def serve(directory, port=8000, host="127.0.0.1"):
    if not os.path.isfile(os.path.join(directory, "index.html")):
        raise FileNotFoundError(f"no viewer site in {directory} (build it first)")
    srv = make_server(directory, port, host)
    url = f"http://{host}:{srv.server_address[1]}/"
    _info(f"serving {directory} at {url}  (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0
