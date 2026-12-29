"""Binary search, narrated in Japanese by VOICEVOX: a Flow with a recap, a camera, and figures swapped with stages.

uv run python examples/01_binary_search/binary_search.py --sheet 2 --voice silent
"""

from pathlib import Path

import archmovie as am
from archmovie import theme as T

LOOK, FOUND = T.BLUE, T.TEAL  # the card being looked at, the card we want

CARDS = [3, 8, 12, 17, 21, 26, 30, 34, 39, 43, 48, 52, 57, 61, 66, 70]
WANT = 43
W, GAP, Y, H = 84, 14, 420, 130
LEFT = (T.W - len(CARDS) * (W + GAP) + GAP) / 2


def span(first: int, last: int) -> tuple[float, float, float, float]:
    """The box around the cards first..last."""
    return LEFT + first * (W + GAP), Y, (last - first + 1) * (W + GAP) - GAP, H


class Search(am.Scene):
    title = "二分探索"
    script = [
        am.Say("{flow}小さい順に並んだカードから、1枚を探します。", gap=1.0),
        am.Say("{dock}探すのは、{want}43のカードです。", gap=0.8),
        am.Say("まず、{look}真ん中のカードを見ます。34でした。", gap=0.8),
        am.Say("43は、34より大きいので、{half}左の半分は、もう見なくてかまいません。", gap=1.0),
        am.Say("残りの真ん中は、{again}52。今度は、{right}右側を捨てます。", gap=1.0),
        am.Say("もう一度、真ん中を見ると、{found}43が見つかりました。", gap=1.4),
        am.Say("1回見るたびに、残りは{count}半分になります。", gap=1.6),
        am.Say("だから、[16枚|じゅうろくまい]でも、{most}多くて5回で見つかります。", gap=1.6),
        am.Say("{recap}{r1}真ん中を見て、{r2}半分を捨てる。{r3}これを、くり返すだけです。", gap=1.6),
    ]
    flow = am.Flow(
        ("見る", "真ん中の\n1枚だけ", "look"),
        ("捨てる", "ない側の\n半分を", "half"),
        ("くり返す", "残りの\n真ん中へ", "again"),
        name="二分探索",
        recap=("recap", (("r1", "真ん中を見る"), ("r2", "半分を捨てる"), ("r3", "見つかるまで"))),
        recap_title="二分探索：まとめ",
    )
    camera = am.Camera(
        ("half", span(7, 15), 1.4),
        ("found", span(7, 11)),
        am.cut("count"),
    )

    def draw(self, c: am.Canvas, k: am.Clock) -> None:
        am.stages(c, k, ("want", "count", self.cards), ("count", "recap", self.halves))

    def cards(self, c: am.Canvas, k: am.Clock) -> None:
        left, right, found = k.p("half"), k.p("right"), k.p("found")
        for i, n in enumerate(CARDS):
            x, y, w, h = span(i, i)
            gone = left if i <= 7 else right if i >= 11 else 0.0
            looked = {7: k.p("look") * (1 - left), 11: k.p("again") * (1 - right)}.get(i, 0.0)
            fill = am.mix(T.PANEL, LOOK, looked)
            ink = am.mix(am.mix(T.INK, T.BG, looked), T.MUTED, gone)
            if n == WANT:
                fill, ink = am.mix(fill, FOUND, found), am.mix(ink, T.BG, found)
            with c.group(alpha=1 - 0.6 * gone, dy=40 * gone):
                c.rect(x, y, w, h, fill, radius=14)
                c.text(str(n), x + w / 2, y + h / 2, T.BODY, ink, align="center")
        asked = k.p("want") * (1 - k.p("half"))
        c.text(f"{WANT} はどこ？", T.W / 2, 290, T.LARGE, FOUND, "black", "center", asked)

    def halves(self, c: am.Canvas, k: am.Clock) -> None:
        for i, n in enumerate((16, 8, 4, 2, 1)):
            p = k.p("count", 0.5, 0.35 * i)
            y = 200 + i * 130
            c.rect(T.W / 2 - 40 * n, y - 40, 80 * n * p, 80, LOOK, 0.85, 14)
            c.text(f"{n} 枚", T.W / 2 - 40 * n - 30, y, T.BODY, T.INK, align="right", alpha=p)
        c.text("多くて 5 回", T.W / 2, 870, T.LARGE, T.INK, "black", "center", k.p("most"))


MOVIE = am.Movie(
    name="binary_search",
    title="二分探索",
    scenes=[Search],
    root=Path(__file__).parent,
    terms={"真ん中": LOOK, "43": FOUND},
)

if __name__ == "__main__":
    MOVIE.main()
