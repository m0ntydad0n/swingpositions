"""Exit codes and agent-friendly errors (message + one-line hint) shared by the CLI and the MCP server.

Exit codes (stable; documented in AGENTS.md):

    0  success (warnings allowed)
    1  unexpected error (file I/O, a bug)
    2  usage error or invalid input (bad arguments, a profile that does not validate, wrong file type)
    3  no swing found (the golfer was not visible enough, or the clip is too short)
    4  setup not ready (a `doctor` check failed, e.g. MediaPipe cannot be imported)
    5  network or download failure (pose model or example clips; nothing else uses the network)
"""

from __future__ import annotations

OK = 0
ERROR = 1
USAGE = 2
NO_SWING = 3
SETUP = 4
NETWORK = 5

EXIT_CODES = {
    OK: "success",
    ERROR: "unexpected error",
    USAGE: "usage error or invalid input",
    NO_SWING: "no swing found",
    SETUP: "setup not ready (see `swingpositions doctor`)",
    NETWORK: "network or download failure",
}


class SwingError(Exception):
    """An error with an exit code, a machine-readable kind and a one-line hint for the user or agent."""

    def __init__(self, message, *, code=ERROR, kind="error", hint=None):
        super().__init__(message)
        self.message = str(message)
        self.code = code
        self.kind = kind
        self.hint = hint

    def as_dict(self):
        return {"kind": self.kind, "message": self.message, "hint": self.hint, "exit_code": self.code}


NO_SWING_HINT = (
    "Film down the line with the whole body and club in frame from address to finish, one golfer in view; "
    "see `swingpositions explain filming`."
)


def classify(exc) -> SwingError:
    """Turn any exception from the pipeline into a SwingError with a code, kind and hint."""
    import urllib.error

    from .coach.profiles import ProfileError

    if isinstance(exc, SwingError):
        return exc
    msg = str(exc) or exc.__class__.__name__
    if isinstance(exc, ImportError) and "swingpositions[mcp]" in msg:
        return SwingError(msg, code=SETUP, kind="missing_extra", hint='pip install "swingpositions[mcp]"')
    if isinstance(exc, ProfileError):
        return SwingError(
            msg,
            code=USAGE,
            kind="invalid_profile",
            hint="Fix the listed fields; check with `swingpositions profile validate FILE`.",
        )
    if isinstance(exc, (urllib.error.URLError, TimeoutError, ConnectionError)):
        return SwingError(
            msg,
            code=NETWORK,
            kind="network",
            hint="Check the internet connection and retry. Only the pose model and --example clips are downloaded.",
        )
    if isinstance(exc, FileNotFoundError):
        if "pose model" in msg or "SWINGPOSITIONS_MODEL" in msg:
            return SwingError(
                msg, code=SETUP, kind="model_missing", hint="Run `swingpositions model download` while online."
            )
        if "ffmpeg not found" in msg:
            return SwingError(msg, code=USAGE, kind="ffmpeg_missing", hint="Use --ffmpeg auto or --ffmpeg none.")
        return SwingError(msg, code=ERROR, kind="file_not_found", hint="Check the path (quote paths with spaces).")
    if isinstance(exc, ValueError):
        if "golfer detected in only" in msg or "track too short" in msg:
            return SwingError(msg, code=NO_SWING, kind="no_swing_found", hint=NO_SWING_HINT)
        if "checksum mismatch" in msg:
            return SwingError(
                msg, code=NETWORK, kind="checksum", hint="The download was corrupted or changed; retry later."
            )
        return SwingError(msg, code=USAGE, kind="invalid_input", hint="Check the input files and options.")
    if isinstance(exc, OSError):
        if "checksum mismatch" in msg:
            return SwingError(
                msg,
                code=NETWORK,
                kind="checksum",
                hint="The download was corrupted or changed; retry, or `swingpositions model download --force`.",
            )
        if "cannot open video" in msg or "no frames decoded" in msg:
            return SwingError(
                msg,
                code=USAGE,
                kind="unreadable_video",
                hint="OpenCV could not decode it; re-export the clip as H.264 MP4 and retry.",
            )
        return SwingError(msg, code=ERROR, kind="os_error", hint="Check the path and permissions.")
    return SwingError(msg, code=ERROR, kind="error", hint="Run `swingpositions doctor` and retry.")
