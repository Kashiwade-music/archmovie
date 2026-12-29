# archmovie

Write narrated explainer videos in Python: the narration drives the drawing, and the result is one MP4
(1920×1080, 60 fps) with captions and chapters. The sibling of
[archdiagram](https://github.com/Kashiwade-music/archdiagram), for things that are easier to see moving.

```sh
uv add git+https://github.com/Kashiwade-music/archmovie
```

```python
import archmovie as am
from archmovie import theme as T


class Drop(am.Scene):
    title = "A ball falls"
    script = [am.Say("Let go of the ball, and it {fall}falls faster and faster.", gap=1.0)]

    def draw(self, c: am.Canvas, k: am.Clock) -> None:
        p = k.p("fall", 0.9, curve=lambda x: am.clamp(x) ** 2)  # 0 -> 1 from the moment "falls" is spoken
        c.dot(960, am.lerp(200, 850, p), 40, T.BLUE)


MOVIE = am.Movie("drop", "A falling ball", [Drop], voice=am.Silent())

if __name__ == "__main__":
    MOVIE.main()
```

```sh
uv run python drop.py --sheet 0.5   # contact sheet: .build/drop/sheet-00.png
uv run python drop.py               # movie/drop.mp4
```

`{fall}` is a mark: the time at which the next word is spoken. Figures move to marks, not to seconds, so changing a
sentence or the voice never means retiming the animation.

[GUIDELINES.md](GUIDELINES.md) has the rules these videos are made by: where to put things, how to narrate, and what
to check before publishing.

## Requirements

- [FFmpeg](https://ffmpeg.org/) on `PATH`, to write the MP4 (stills do not need it).
- [Noto Sans JP](https://fonts.google.com/noto/specimen/Noto+Sans+JP) as OTF files (Medium, Bold, Black), or other
  fonts named in `Theme(fonts=...)`.
- For Japanese narration, [VOICEVOX](https://voicevox.hiroshiba.jp/), running while new sentences are made. See
  [Voices](#voices) for others.

## Examples

| example | shows |
| --- | --- |
| [00_quickstart](examples/00_quickstart) | marks, a curve that grows with a sound, a formula built from the figure, English captions |
| [01_binary_search](examples/01_binary_search) | a `Flow` with a recap, a `Camera`, figures swapped with `stages`, Japanese narration |

![quickstart example](examples/00_quickstart/quickstart.png)

![binary search example](examples/01_binary_search/binary_search.png)

Run one with `uv run python examples/01_binary_search/binary_search.py --voice silent`.

## The movie

```python
Movie(name, title, scenes, root=".", prepare=None, clips=None, terms={}, theme=Theme(), voice=None, readings=READINGS)
```

- The video is `<root>/movie/<name>.mp4`; working files are in `<root>/.build` (keep it out of Git).
- `prepare(work)` makes slow material and saves it in the folder `work`. It runs once, and again with `--fresh`.
- `clips(work)` returns the sounds `Play` can play: `{name: array}`, float at 48 kHz, mono or `(samples, 2)`.
- `terms` maps words to colours: captions show them in the colour they have in the figures.
- Scenes, `prepare` and `clips` must be defined at the top level of a module, and the script must be guarded by
  `if __name__ == "__main__":`, because frames are drawn in several processes.

`MOVIE.main()` is a command line; it prints the start and length of every scene, then writes:

| option | writes |
| --- | --- |
| (none) | the MP4 |
| `--still 30 95.5` | the frames at these seconds |
| `--sheet 3` | contact sheets with a frame every 3 seconds |
| `--sheet 1 --range 60 120` | the same for a part of the movie |
| `--fresh` | runs `prepare` again first |
| `--voice silent` | uses another voice |

From Python: `MOVIE.stills(30, 95.5)`, `MOVIE.sheet(1, 60, 120)`, `MOVIE.render()`.

## The script

A scene is a subclass of `Scene` with a `script` and `draw(c, k)`: `c` is the `Canvas`, `k` the `Clock`.

| in the script | does |
| --- | --- |
| `Say("The ball {drop}falls.", gap=0.55)` | speaks and captions a sentence, then rests for `gap` seconds |
| `{drop}` | a mark at the next word; not shown |
| `[1.2\|one point two]` | captioned "1.2", spoken "one point two" |
| `Play("bounce", mark="a")` | plays a sound of `clips`; sets the marks `a` and `a.end` |
| `Wait(1.5, mark="think")` | pauses; `mark` is optional |

| attribute | is |
| --- | --- |
| `title` | the heading, and the chapter name |
| `reveal` | the mark that shows the heading (default: from the start) |
| `camera` | which part of the figure is in the middle, over time |
| `flow` | an order of steps, shown in place of the heading |

A caption line holds `Theme.caption_chars` characters (30, for Japanese; about 60 suits Latin text). Longer
sentences are split at punctuation; a Japanese sentence with none in reach is an error, so add a comma.

## Motion

| call | gives |
| --- | --- |
| `k.p("drop", 0.7, 0.2)` | 0 → 1 over 0.7 s, starting 0.2 s after the mark (a negative delay starts before it) |
| `k.between("a", "b")` | 1 from mark `a` to mark `b`, else 0 |
| `k.since("drop")` | seconds since the mark, negative before it |
| `k.playing("a")` | the position in a `Play`, or `None` |
| `lerp(a, b, p)`, `mix(color, color, p)` | a value or colour between two |
| `ease`, `out`, `linear` | curves, for `k.p(..., curve=)` |
| `stages(c, k, ("a", "b", f), ("b", None, g))` | swaps figures: first mark, last mark, draw function |

## Drawing

Coordinates are always 1920×1080, and the `y` of a text is its vertical middle. A colour left out comes from the
theme.

| call | draws |
| --- | --- |
| `c.text`, `c.runs`, `c.equation` | text, text in several colours, a formula built piece by piece |
| `c.line`, `c.arrow`, `c.curve`, `c.area`, `c.measure_line` | lines, arrows, curves, surfaces, dimension lines |
| `c.rect`, `c.circle`, `c.dot`, `c.knob` | boxes, circles, points with a rim, a dial |
| `c.head`, `c.ping` | the tip of a moving line, rings that say "here" |
| `with c.group(alpha=, dx=, dy=, scale=, origin=, clip=)` | fades, moves, scales or clips what is inside |
| `Axes(x, y, w, h, xlim, ylim, log=False)` | maps data to the screen: `X`, `Y`, `plot`, and `wave` for audio |

`c.sk` is the [skia-python](https://kyamagu.github.io/skia-python/) canvas, for anything else.

### Camera

```python
camera = Camera(
    ("part", (260, 240, 500, 560)),  # from the mark "part", this box is in the middle, up to 1.9x
    ("whole", None),  # back to the whole figure
    cut("next", (0, 300, 900, 400)),  # change the framing without moving, where stages() swaps figures
)
```

Steps are `(mark, region[, delay[, seconds]])`; a region can also be a function of `k`.

### Flow

```python
flow = Flow(
    ("Look", "at the\nmiddle card", "look"),  # name, short note, mark where the step begins
    ("Discard", "the half\nwithout it", "half"),
    name="Binary search",
    recap=("recap", (("r1", "look at the middle"), ("r2", "discard a half"))),
)
```

The steps (2 to 5) appear at the mark `flow` and fold up into the heading at the mark `dock`; from then on the
current step is coloured. At the `recap` mark they come back one at a time. Draw the figure after `dock` and before
`recap`.

### Theme

`Theme(bg, ink, sub, muted, faint, panel, accent, alert, fonts, caption_size, caption_chars)` is plain data. Text
sizes, the layout and the default palette are constants in `archmovie.theme`. Give colours your own names for your
own meanings, in one module shared by all videos of a series:

```python
from archmovie import theme as T

HEIGHT, LOSS = T.BLUE, T.RED
```

## Voices

| voice | |
| --- | --- |
| `Voicevox(speaker=30)` | the default. [VOICEVOX](https://voicevox.hiroshiba.jp/), Japanese; also any engine with its API |
| `Silent(chars_per_second=8)` | no engine: silence of about the right length, for drafts and tests |

`--voice` and the environment variable `ARCHMOVIE_VOICE` come before the movie's own voice: `voicevox:30`,
`aivis:<id>` (AivisSpeech) or `silent`. For another engine, implement `Voice`: a `key` for the cache, and
`synthesize(text, positions)` returning the sound and the time at which each position is spoken.

Sentences are kept in `.build/speech` and made again only when the text, its marks or the voice change.
`Movie(readings=[*READINGS, ("辛口", "からくち")])` corrects words the engine misreads, everywhere at once.

## Sounds and measurements

`archmovie.audio` has `fade`, `rms` and `shape` (a filter given as a curve) for the sounds in `clips`.
`archmovie.rust` builds and runs a Cargo crate, so that `prepare` can take its numbers from the real program.

## License

archmovie is licensed under either of

- MIT license ([LICENSE-MIT](LICENSE-MIT))
- Apache License, Version 2.0 ([LICENSE-APACHE](LICENSE-APACHE))

at your option.

These licenses cover archmovie itself. Videos you make with it are yours, with no terms from archmovie. Speech
engines have terms of their own: VOICEVOX and its characters ask for a credit, so check them before you publish.

Unless you explicitly state otherwise, any contribution intentionally submitted for inclusion in the work by you,
as defined in the Apache-2.0 license, shall be dual licensed as above, without any additional terms or conditions.

## Development

```sh
uv sync
uv run pytest
uv run ruff check && uv run ruff format --check
uv run mypy && uv run pyright
```
