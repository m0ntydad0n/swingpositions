"""swingpositions: golf swing P1-P10 positions and tempo from a down-the-line video."""

__version__ = "0.2.0rc1"

from .analyzer import analyze_track, analyze_video_track, load_default_params, load_params  # noqa: E402
from .features import LABELS, SHORT  # noqa: E402

__all__ = [
    "__version__",
    "LABELS",
    "SHORT",
    "analyze_track",
    "analyze_video_track",
    "load_default_params",
    "load_params",
]
