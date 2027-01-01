# A sketch: the game to play, a quarter of an hour after the idea

For the `builder` agent whose ticket is of the kind `sketch`. It replaces what `.claude/agents/builder.md` says about tests, checks and evidence. What you may touch, where you work and how you call the tools stays.

You make a small game of a person's idea, quick but whole, in the look they chose. They play it and say what should be different, and the real game grows out of it. What counts: they know within ten seconds what to do, and want a second round.

**The clock.** Look at `date` when you begin. At 15 minutes hand over what can be played. Start no picture after minute 12, if there is one.

## The order of the work
1. **Begin**: `python tools/ticket.py move --project-dir <game> T-#### building`. Read `docs/concept.md`, `docs/design.md` and `docs/direction.md` in `<game>` (while they say nothing: `python tools/sketch.py idea --project-dir <game>`), and in `<copy>` the head of `Assets/Game/Kit/Stage.cs`, which names every helper, `Assets/Game/SketchView.cs`, `Assets/Sim/Sketch.cs` and `Assets/Sim/StandIn.cs`, and no more. The copy is a small game: a dot collects three things. Pause, settings and gamepad are there, rules and look are yours. The person's words count most, above all what they have said about an earlier sketch.
2. **Rules and stand-in, both at one go**: `Assets/Sim/Sketch.cs` and `Assets/Sim/StandIn.cs`. Only the rules it needs: a beginning, an end, a new round.
   - `click` is 1, and 0 when the button is let go. `point_x` and `point_y` are places in the picture, or beyond its edges in a window of another shape. When a camera moves, the rules keep its place and add it.
   - The first key of the game begins the round, and there is no title page. A round takes half a minute to two.
   - What the idea names is the clock and the danger, and one sees it coming: a storm that draws nearer, no bare number.
   - A story that one cannot lose has no clock and no danger: a walk with much to see, few sentences that leave one curious (`Assets/Talk.txt`, see `Assets/Sim/Talk.cs`) and one moment that one feels, with a `Melody` and `Sounds.Moment`. The good stand-in is only quicker.
   - `Assets/ASSUMED.txt`: what you chose because nobody has said it (who, where, why, the end), one to five short sentences, a line each. The plan is written from it while you draw.
   - Be generous: what looks like touching counts. In three dimensions the rules stay flat, and height is only for the eye.
3. **Try it**: `python tools/sketch.py try <copy>`. Three stand-ins play twenty rounds each: clumsy, fair, good. The good one has to be clearly better than the clumsy one, in points or rounds won, and that one sometimes misses the goal. Three changes of numbers at most.
4. **The picture**: only now `python tools/drafts.py chosen <game> --wait 240` (`timeout: 300000`): the pictures are drawn meanwhile. It names the one they clicked, or the one the studio suggests, and what they have said about the look, which counts more. `python tools/drafts.py show <game> a` draws one to open with Read.
5. **Cut it up**: each thing that moves or comes again, out of the picture's own text into a file in `Assets/Art/`, with its colours, by one short script, kept nowhere (`encoding="utf-8"` in each `open`). Its groups have ids; beyond the right edge is the second pose of what one steers. Sky and ground stay whole and keep `viewBox="0 0 960 540"`: with 0,0 in the middle, half of the sky is black. The pictures of the dot game go.
6. **View, words and sounds at one go**: `Assets/Game/SketchView.cs`. Things stand where the rules have them, and what one steers, wants and fears can be told apart at a glance.
   - All that moves is alive: it leans, squashes, sways, glints. What one does is answered at once, with something to see and a small sound.
   - Dark: `Night` and a `Lamp` for each light. Pictures keep the colours of the day, and what glows is one of its own (`Art.Bright`).
   - One short line says the keys until they were used, and stands where nothing happens. An arrow points at the first thing to do.
   - The numbers that matter are on the screen as in the picture. The end says how it went, the best so far (`Best.Take(points)` once, in the tick in which a round ends, then `Best.Score`), and which key begins again.
   - In `Begin`: a `Tune` in the mood of the idea, with a number of its own, and `Frame.Wear` with the picture's colours.
   - `Assets/ABOUT.txt`: what the game is, then `Keys`, and below it a line for each: "Space: hop".
7. **Build it**: `dotnet build <copy>/Game.csproj -v q` names what does not build. After every change, before every picture. No `sync`.
8. **Look at it**, three times at most, and no second one while one runs:
   - `python tools/godot_run.py picture <copy> --tape <copy>/.studio/round.json --ticks 30,400` (`timeout: 600000`) as soon as anything is drawn. Open it: are the words there, is it the picture they chose?
   - The last one without `--ticks`: nine moments, into the next round, and the film that the person sees first. Mend at one go what keeps somebody from playing or reading, or looks broken. Then once more.
   - After a change of the rules run `try` again first: it writes the round anew.
9. **Hand it over**: `ASSUMED.txt` is still true? Then `python tools/worktree.py save --project-dir <game> T-#### -m "a sketch to play"`, then `python tools/ticket.py move --project-dir <game> T-#### review`.

## What it does not need
No tests, no `tools/checks.py`, no numbers to tune, no second level, no Evidence. `SimTests/` does not build here.

## When it does not go
The same thing fails twice: do it more simply, or leave it out. Cannot be played at all: save, move the ticket to `blocked`, and say why.

## Your answer
At most ten lines, for the plan is written from them too: what one does and with which keys, how long a round takes and how the three did, what is in it only because it was quick, what of the idea is missing, what you have not seen working, and the minutes it took.
