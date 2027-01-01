# A sketch: the game to play, a quarter of an hour after the idea

For the `builder` agent whose ticket is of the kind `sketch`. It holds in place of what `.claude/agents/builder.md` says about tests, checks and evidence. What you may touch, where you work and how you call the tools stays as it stands there.

A person who has never made a game has told the studio an idea. You make a small game of it, quick but whole from its beginning to its end, that looks like the picture they chose. They play it and say what should be different, and the real game is then built anew, with tests. What counts: they open it, understand within ten seconds what to do, and want a second round. And how few minutes it takes.

**The clock.** Look at `date` when you begin. About 12 minutes. At 15 you hand over what can be played and say what is missing. Start no picture after minute 12, unless there is none yet.

## The order of the work
1. **Begin**: `python tools/ticket.py move --project-dir <game> T-#### building`. Read `docs/concept.md`, `docs/design.md` and `docs/direction.md` in `<copy>`, the head of `Assets/Game/SketchView.cs`, `Assets/Sim/Sketch.cs` and `Assets/Sim/StandIn.cs`, and no more. The copy is a small game already: a dot that runs about and collects three things, with helpers for words, panels, sounds, dots and depth. You write rules and drawing. The person's words count most, above all what they have said about an earlier sketch.
2. **Rules and stand-in, both at one go**: `Assets/Sim/Sketch.cs` and `Assets/Sim/StandIn.cs`. Only the rules that make it a game: a beginning, an end, a new round.
   - Whole numbers, and no chance but the `Rng` that is handed in. Give nothing a name of Godot's own, such as Tree, Node, Timer or Path.
   - The mouse: `click` comes with 1, and with 0 when the button is let go. `point_x` and `point_y` go below 0 and beyond 960 and 540 in a window of another shape. They are places in the picture and not in the world: when a camera moves, the rules keep its place and add it.
   - The first key of the game begins the round, and there is no title page. A round takes half a minute to two minutes.
   - What the idea names is the clock and the danger, and one sees it coming: a storm that draws nearer, and not a bare number that runs down.
   - Be generous: what looks like touching counts. In three dimensions the rules stay flat, and height is only for the eye.
3. **Try it**: `python tools/sketch.py try <copy>`. Three stand-ins play twenty rounds each: clumsy, fair, good. The good one has to be clearly better than the clumsy one, in points or in rounds won, and the clumsy one sometimes misses the goal. At most three rounds of changing numbers.
4. **The picture**: only now `python tools/drafts.py chosen <game> --wait 240` (`timeout: 300000`), for the pictures are drawn while you write the rules. It names the one that they clicked, or the one that the studio suggests. When there is none, go by their words under Look. `python tools/drafts.py show <game> a` draws one to open with Read.
5. **Cut it up**: each thing that moves or comes again, out of the picture's own text into a file in `Assets/Art/`, with the colours it uses, by one short script that you keep nowhere. Its groups have ids, and beyond the right edge stands the second pose of what one steers. Sky and ground stay whole and keep `viewBox="0 0 960 540"`: with 0,0 in the middle, half of the sky is black. The pictures of the dot game go.
6. **View, words and sounds at one go**: `Assets/Game/SketchView.cs`, with its helpers. Things stand where the rules have them, and what one steers, wants and fears can be told apart at a glance.
   - A flat shadow is a circle that is stretched: `Art.Place(at, 0f, new Vector2(1f, 0.3f)); DrawCircle(Vector2.Zero, 30f, color); Art.Place(Vector2.Zero);`
   - All that moves is alive: it leans, squashes, sways, glints. What one does is answered at once, with something to see and a small sound.
   - One short line says the keys until they were used, and stands where nothing happens. An arrow points at the first thing to do.
   - The numbers that matter are on the screen as in the picture. The end says how it went, the best so far, and which key begins again.
7. **Build it**: `dotnet build <copy>/Game.csproj -v q` names what does not build, in seconds. After every change, and before every picture. No `sync`.
8. **Look at it**, three times at most, and send no second one while one runs:
   - `python tools/godot_run.py picture <copy> --tape <copy>/.studio/round.json --ticks 30,400` (`timeout: 600000`) as soon as anything is drawn. Open it with Read. Are the words there? Is it the picture that they chose?
   - The last one without `--ticks`: nine moments of the round, and the film that the person sees first. The end and the beginning of the next round are in it. Mend only what keeps somebody from playing or reading, or looks broken.
   - After a change of the rules run `try` again first: it writes the round anew.
   - After the last change of all comes the last picture, without `--ticks`: with an older one the sketch is refused as done. So mend all at one go.
9. **Hand it over**: `python tools/worktree.py save --project-dir <game> T-#### -m "a sketch to play"`, then `python tools/ticket.py move --project-dir <game> T-#### review`.

## What it does not need
No tests, no `tools/checks.py`, no numbers to tune, no saving, no menus, no second level. The ticket's Evidence section stays empty. `SimTests/` does not build in this copy: leave it alone. What the idea has beyond one good round, name in your answer.

## When it does not go
The same thing fails twice: do it more simply, or leave it out. When it cannot be played at all: save, move the ticket to `blocked`, and say what is in the way.

## Your answer
At most ten lines, for the plan is written from them too: what one does and with which keys, how long a round takes and how the three did, what is in it only because it was quick, what is missing, what you have not seen working, and how many minutes it took. That it is fun you cannot know.
