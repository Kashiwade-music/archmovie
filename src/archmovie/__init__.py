"""Write narrated explainer videos in Python.

Example::

    import archmovie as am

    class Drop(am.Scene):
        title = "A ball falls"
        script = [am.Say("Let go of the ball, and it {fall}falls faster and faster.", gap=1.0)]

        def draw(self, c: am.Canvas, k: am.Clock) -> None:
            c.dot(960, am.lerp(200, 850, k.p("fall", 0.9, curve=lambda x: am.clamp(x) ** 2)), 40)

    MOVIE = am.Movie("drop", "A falling ball", [Drop], voice=am.Silent())

    if __name__ == "__main__":
        MOVIE.main()  # movie/drop.mp4, or stills with --still and --sheet
"""

from .camera import Camera, cut
from .canvas import Axes, Canvas
from .flow import Flow
from .motion import Clock, clamp, ease, lerp, linear, mix, out, stages, window
from .movie import Movie
from .script import Play, Say, Scene, Wait, heading
from .speech import READINGS, Silent, Speech, Voice, Voicevox
from .theme import Theme

__all__ = [
    "READINGS",
    "Axes",
    "Camera",
    "Canvas",
    "Clock",
    "Flow",
    "Movie",
    "Play",
    "Say",
    "Scene",
    "Silent",
    "Speech",
    "Theme",
    "Voice",
    "Voicevox",
    "Wait",
    "clamp",
    "cut",
    "ease",
    "heading",
    "lerp",
    "linear",
    "mix",
    "out",
    "stages",
    "window",
]
