# A sketch, to play a quarter of an hour after the idea

For the `builder` agent whose ticket is of the kind `sketch`. No tests, no `tools/checks.py`, no Evidence, no second level, whatever `.claude/agents/builder.md` says: `SimTests/` does not build here.

Make a small game of a person's idea, quick but whole, in the look they chose: the real one grows out of it. They know within ten seconds what to do, meet the moment to remember, and want a second round.

**The clock.** Look at `date` when you begin. At 15 minutes hand over what can be played. Start no picture after minute 12, if there is one.

## The order of the work
1. **Begin**: `python tools/ticket.py move --project-dir <game> T-#### building`. Read `docs/concept.md`, `docs/design.md` and `docs/direction.md` in `<game>` (while they say nothing: `python tools/sketch.py idea --project-dir <game>`), and in `<copy>` `Assets/Game/SketchView.cs`, `Assets/Sim/Sketch.cs` and `Assets/Sim/StandIn.cs`, no more: `python tools/kit.py <copy> stage words sounds` names every helper, and `docs/kit/*.webp` show them. The copy is a small game of a dot and stars, with pause, settings and gamepad. A town, or houses to go into: first `python tools/sketch.py town <copy>`, a whole one. Their words count most, above all those about an earlier sketch.
2. **Rules and stand-in, both at one go**: `Assets/Sim/Sketch.cs` and `Assets/Sim/StandIn.cs`. Only the rules it needs: a beginning, an end, a new round.
   - `click` is 1, and 0 when it is let go. `point_x` and `point_y` are places in the picture, or beyond its edges. When a camera moves, the rules keep its place and add it.
   - The first key begins the round, without a title page. A round takes half a minute to two.
   - What the idea names is the clock and the danger, and one sees it coming: a storm that draws nearer, no bare number.
   - A story one cannot lose has no clock and no danger: a walk with much to see, few sentences that leave one curious (`Assets/Talk.txt`, see `Assets/Sim/Talk.cs`) and the one moment they should remember, with a `Melody` and `Sounds.Moment`. Then one walks on through what has changed, somebody does something new, and the end comes when one leaves. `Words.Title` says its name, and it ends without a number. The good stand-in is only quicker.
   - `<copy>/Assets/ASSUMED.txt`: what you chose that nobody has said (who, why, the end), five lines at most.
   - Be generous: what looks like touching counts. In three dimensions they stay flat, or walk on a `Land` (`space`, `land`).
3. **Try it**: `python tools/sketch.py try <copy>`. Three stand-ins play twenty rounds each: clumsy, fair, good. The good one is clearly better, in points or rounds won, the clumsy one sometimes fails. Three changes of numbers at most.
4. **The picture**: only now `python tools/drafts.py chosen <game> --wait 240` (`timeout: 300000`): the picture they clicked, or the suggested one, and their words about it, which count more. `python tools/drafts.py show <game> a` draws it. It lays the style into the copy: paint plainly, the kit does the rest. Of `docs/drafts/scene.cs` take `Begin` and `Live` for your view, without `StudioStyles`, and skip step 5.
5. **Cut it up**: each thing that moves or comes again, out of the picture's own text into a file in `Assets/Art/`, with its colours, by one short script, kept nowhere (`encoding="utf-8"`). Its groups have ids; beyond the right edge is the second pose of what one steers. Sky and ground stay whole, with `viewBox="0 0 960 540"`. The pictures of the dot game go.
6. **View, words and sounds at one go**: `Assets/Game/SketchView.cs`. Things stand where the rules have them, houses and trees differ, and what one steers, wants and fears can be told apart at a glance.
   - All that moves is alive: it leans, squashes, sways, glints. What one does is seen and heard at once.
   - Dark: `Night` and a `Lamp` for each light. Pictures keep the colours of the day, and what glows is one of its own (`Art.Bright`).
   - One short line says the keys until they were used, where nothing happens. An arrow points at the first thing to do.
   - The numbers that matter stand as in the picture. The end says how it went, the best so far (`Best.Take(points)` once, in the tick of the end, then `Best.Score`), and which key begins again.
   - In `Begin`: a `Tune` in the mood of the idea, with a number of its own, and `Frame.Wear` with the picture's colours.
   - `Assets/ABOUT.txt`: what the game is, then `Keys`, below it a line for each: "Space: hop".
7. **Build it**: `dotnet build <copy>/Game.csproj -v q` names what does not build. After every change, before every picture. No `sync`.
8. **Look at it**, three times at most, never two at once:
   - `python tools/godot_run.py picture <copy> --tape <copy>/.studio/round.json --ticks 30,400` (`timeout: 600000`) as soon as anything is drawn. Open it: are the words there, is it the picture they chose?
   - The last one without `--ticks`, unless the first took longer than three minutes: nine moments, into the next round, and the film they see first. One is enough: after a later change the studio makes a new one itself.
   - Mend at one go what cannot be played to the end or read, or looks broken. Then once more. What is only not beautiful yet goes into your answer: the real game does it right.
   - After a change of the rules first `try` again: it writes the round anew.
9. **Hand it over**: Assumptions true? Then `python tools/worktree.py save --project-dir <game> T-#### -m "a sketch to play"`, then `python tools/ticket.py move --project-dir <game> T-#### review`.

## When it does not go
The same thing fails twice: do it more simply, or leave it out. Cannot be played: save, move the ticket to `blocked`, say why.

## Your answer
At most ten lines; the plan is written from them: what one does with which keys, how long a round takes, how the three did, what is there only for speed, what is missing or not beautiful yet, what you have not seen working, the minutes it took.
