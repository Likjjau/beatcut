"""beatcut - beat-synced video cutting with Python + ffmpeg."""
from .beats import BeatGrid, track_beats
from .cutter import Segment, plan_cuts, plan_montage, render_montage

__version__ = "0.1.0"
__all__ = ["BeatGrid", "track_beats", "Segment", "plan_cuts",
           "plan_montage", "render_montage", "__version__"]
