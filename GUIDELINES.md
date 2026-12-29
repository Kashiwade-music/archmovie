# Guidelines for explainer videos

The rules archmovie is built around. They are about what the viewer looks at, what they hear, and whether it is true.

## Show where to look by placement

- One sentence shows one thing, in the middle, as large as it goes.
- The screen is one column: heading, figure, caption. Draw figures between `y` = 110 and 930; the rest is cut off.
- Write names and numbers right next to what they name. No legends at the edge of the screen. Where a label crosses
  a line, use `halo=True`.
- Put a formula directly under or over its figure, centred.
- Remove what is done with. Labels and guide lines of the last sentence do not stay.
- Put things side by side only to compare them, and show each one alone first.
- To talk about a part of a figure, bring it to the middle with a `Camera`. Near the edge of a figure, take the
  region a little further in, or one side of the screen is empty.
- Do not guide the eye with boxes, or by dimming everything else.

## Say it plainly, and in full

- One sentence says one thing. Show a thing first, then give its technical name.
- Plain does not mean less. When it gets long, split it into scenes, and use a `Flow` to show where we are.
- Every motion means something. Carry the numbers of a formula out of the figure with `c.equation`.
- After an important figure, leave a `gap` of about 1 second to look at it.
- One colour has one meaning, in the whole series. Give the same words the same colour in captions with `terms`.
- No text below 40 px (`T.SMALL`).

## Show what is true

- Take curves and numbers from the real program or real data where you can: measure in `prepare`, draw the result.
- Say on the screen when a figure is a sketch or its numbers are made up.
- When sounds are compared, give them the same RMS. The louder one always seems better.
- The whole sound track is scaled so that its loudest point is at −1 dB. A clip that is much louder than the
  narration therefore makes the voice quiet.

## Captions and readings

- Punctuate long sentences: captions are split there.
- Write `[shown|spoken]` for decimals, units and anything the voice may misread. For words that come up often, add
  them to `Movie(readings=...)`.
- A mark can be used once per scene.
- Check the terms of the speech engine and voice before you publish; most ask for a credit.

## Drawing code

- `draw` depends on `k` alone. The movie is drawn in 10-second parts in parallel, so there is no previous frame.
  Give random numbers a fixed seed.
- Do heavy work in `prepare` and save it. `clips` runs in every drawing process: keep it light.
- When `ax.wave` says it is zoomed in too far, use `ax.plot`.

## Before you publish

- After a change to `prepare` or to what it measures, use `--fresh`; otherwise the old values are drawn. Changes to
  scripts and figures do not need it.
- Look at `--sheet 3` for the whole movie: overlapping text, text cut off at the edge, empty screens. Where figures
  are swapped, look at `--still` every 0.2 seconds.
- Play the finished video from start to end, and listen for misreadings and loudness.
- A video in Git (LFS) costs its full size with every commit: commit it when it is finished.
