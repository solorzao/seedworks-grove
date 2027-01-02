# How a game runs

A wish of the person who owns this studio, from 1 January 2027:

> Performance is also a very important factor we should consider during development, things like fps, GPU/CPU usage, RAM usage, and total storage
> memory. This should be constantly monitored and updated on the game details, with the option to monitor metrics real time during testing.

This page holds the names and shapes that several builders rely on. Who changes one changes it here.

## 1. What the person gets

On the page of each game stands a card, "How it runs", with five numbers: how many pictures a second it shows, how much of the processor and of the graphics
card it takes, how much memory, and how much room on the disk. Each has a word that says whether that is good, and a small line that shows how it went with
every piece that came into the game. One sentence above them says what it comes to: "Runs smoothly on this computer, with room to spare." When one moment
was slow, the card shows that moment with its picture.

The studio measures anew with every piece that lands. When the person plays from the page, the game itself measures while they play. Beside the button
"Play" one can switch on "Show the numbers while I play". Then the page shows them moving, second by second, and so does a small board in the corner of the
game. The key F1 shows and hides that board at any time (F2 opens the sliders with
the numbers of the game). When they stop playing, the card keeps what was measured: "On this computer, while you played for
six minutes."

When a piece makes the game much heavier, nobody has to notice it. The studio finds it at the landing, finds out why, and mends it.

Some games are light in the first minute and heavy in the second hour, because they make something again and again and never let go of it. The card says that too: "It needs 12 MB more with
every minute one plays. After two hours that is 1.4 GB." The studio finds out what stays, and mends it.

No number is ever guessed. A computer without a graphics card cannot say how fast the game is on one that has one, and the card says so in plain words.

## 2. The words

- **Pulse**: what a game measures of itself, once a second.
- **Measuring**: several seconds of pulse put together, with what was known beside it. By `play` (a person played) or by `studio` (the stand-in did).
- **Frames**: pictures a second. On the page "pictures a second", and "fps" small behind it, for that is the word people look for.

## 3. The pulse

`Assets/Game/Pulse.cs`, a node that Boot.cs adds to every game. It reads counters and costs about 0.04 milliseconds a frame (measured on a busy computer without a graphics card, 2300 frames) and 9 bytes of garbage.

With `STUDIO_PULSE=<file>` it adds one line of JSON to that file each second, and a last one when the window closes. Without it, it writes nothing; the board
works all the same. The first line says where it ran:

`{"pulse": 1, "computer": "AMD Ryzen 5 5600X 6-Core Processor", "cores": 12, "card": "NVIDIA GeForce RTX 3060", "real_card": true, "window": [1920, 1080], "screen": 144, "sync": true, "debug": true, "opened": 3.2}`

`real_card` is false when the processor does the drawing (`RenderingServer.GetVideoAdapterType()` says `Cpu`, or the card is called llvmpipe or such). `screen` is
`null` when the computer does not say it. `opened` is how many seconds it took until one could play, and only then this line is written. Every other line:

`{"at": 12, "tick": 720, "fps": 59.9, "slow": 21.3, "cpu_ms": 3.1, "gpu_ms": 5.0, "rules_ms": 0.4, "cpu": 11, "gpu": 30, "memory": 312, "graphics": 120, "draws": 234, "triangles": 560404, "nodes": 210, "lost": 0, "resources": 180, "objects": 2450, "garbage": 4, "fresh": 3.1, "where": "The harbour"}`

- `at`: seconds since the window opened. `tick`: the tick of the rules, so the moment can be found again in the recording.
- `fps`: the average of this second. `slow`: its longest frame, in milliseconds by the clock.
- `cpu_ms`, `gpu_ms`: what one frame takes the processor and the graphics card, the middle one of the second (`ViewportSetMeasureRenderTime`). `rules_ms`: one step of
  the rules alone, the average one. There are sixty a second on every computer, so a slow one with few frames does not make it look heavier.
- `cpu`: percent of the whole computer's processor that this game takes, as the Task Manager says it. `gpu`: percent of the time in which the graphics card works for
  this game: `gpu_ms` times the frames of the second. `null` when `real_card` is false.
- `memory`, `graphics`: megabytes of the computer's memory and of the graphics card's. `garbage`: kilobytes a second that the code throws away.
- `draws`, `triangles`, `nodes`: what is drawn in one frame. They are the same on every computer.
- `lost`, `resources`, `objects`: nodes that are in no picture any more; pictures, sounds, shapes and materials; and all that Godot counts. `fresh`: megabytes that the code has made since C#
  cleared away last. C# lets rubbish lie until some have come together, and the room for it stays with the program: that is no growth, so it has to be known. Games from before 1 January 2027
  in the evening have none of the four. Of them one still sees whether memory and nodes grow.
- `where`: the place, when the game has several or a land with names. Otherwise it is left out.

A second in which the game was paused, waited behind its curtain or had its window made small says `"idle": true` and counts for nothing. Only a Mac says that a
window lies wholly under others. A person who goes to another window pauses the game by that. The last line, when the window is closed, says `"last": true`.
Beside `how.jsonl` lies then `how.tape.json`, the recording of the round in which the slowest second was: a tick is one of a round, and a person may begin several.

## 4. `tools/pulse.py`

- `take <game> [--seconds 20]`: the studio measures: it builds the game, starts it, and its stand-in or its richest walk plays it in real time. Then it weighs
  what lies on the disk. It adds one line to the game's record. `--piece T-0012` says which piece it was for. The seconds that count begin when the game runs as
  quickly as it will, three to twelve seconds after the moment from which on it is played is drawn, and until then it stands still there
  (`tools/godot_settled.gd`): on GitHub's Mac every game draws one or two pictures a second at first, and that is no stutter of the game.
- `take <game> --grows` also plays the same recording over and over, as somebody does who begins anew each time: twelve times at least, and twelve minutes of play. Nothing is drawn meanwhile, so that
  takes half a minute for a small game, and at most five. Where the computer is too slow for that, it goes only so far in each round as the time allows, in every second one three
  times as far as in the others: so one can tell what comes with the time from what each new round leaves behind, and a busy computer makes no game look worse. Before two of the rounds C# has to
  clear away: what it still holds then is what the code never lets go. After a landing this is done by itself when it is time for it: when nobody has looked yet, when the game
  grew too much the last time or while somebody played since, and when five pieces have come in since.
- `show <game>`: the card in words, for an agent: the newest numbers, what has become heavier since when, and what is beyond what the game may take.
- `read(file)` puts a file of section 3 together; `keep(game_dir, measured, "play")` adds it to the record, with the time, the piece that came last and the disk, and writes
  the event; `card(game_dir)` is what the page shows (the head of the tool says what is in it); `after(game_dir, piece)` begins a measuring behind a landing, in the background,
  at low priority for everything but the game itself, never two at a time.

The record is `.studio/pulse.jsonl` in the game's folder: one line for each measuring, newest last, the last 200.

`{"at": "2027-01-01T14:02:00Z", "by": "play", "piece": "T-0012", "computer": "...", "card": "...", "real_card": true, "seconds": 361, "fps": 59.8, "low": 52, "cpu_ms": 3.1, "gpu_ms": 5.0, "rules_ms": 0.4, "cpu": 11, "gpu": 30, "memory": 340, "graphics": 130, "draws": 310, "triangles": 610000, "garbage": 4, "opened": 3.2, "disk": {"game": 14, "program": 182, "pictures": 2, "sounds": 1, "words": 9}, "worst": {"tick": 8123, "fps": 31, "where": "The harbour", "draws": 1204}}`

- `grows`: what the game needs more of with every minute (`tools/growth.py` says how that is judged): `{"minutes": 24.0, "rounds": 12, "memory": 15.4, "nodes": 60.0, "objects": 120.0}`.
  `memory` is in megabytes and 0 when it does not grow; `nodes`, `lost`, `resources` and `objects` are only there when they grow; `made` names the nodes that became more, and it and `rounds`
  are only there when the studio has played over and over. The line of a person's play has it from three minutes on. A line without it says nothing, and neither does `"memory": null`: there the
  game could not be begun anew, or the computer was too slow.
- The studio lets the game draw as many pictures as it can (`"sync": false`), for only so one sees how much room there is. `cpu`, `gpu` and `garbage` of such a line are told for sixty
  pictures a second, as a person would have them. `played` says who played ("the stand-in", "the walk home"), and `.studio/pulse/studio.json` is that recording.
- `low`: the slowest one in a hundred frames, as frames a second. `memory`, `draws`, `triangles`: the most there was for two seconds on end.
  Of the studio's own line `draws` and `triangles` are the most at any of 120 moments over the whole recording, for so the same game gives the same numbers on every
  computer. They are `null` when the computer was too slow to look through all of it, unless what it has seen is too much already.
- `disk` is in megabytes. `program`: the finished program as one would give it to a friend: weighed when there is one, otherwise left out and never guessed.
  `work`: what the studio has lying around for this game (kept builds, pictures, copies of pieces). `code` and `rest` are the other kinds of the game's files.
- `others`: percent of the processor that other programs took meanwhile, `null` where nobody can say it. From 25 on the line says `"busy": true`. So it
  is while a person plays, too: the studio builds on beside them, and a game is not called slow for that.
- A busy computer measures too little. With the processor full of other work (`busy` in the line) times are kept and not compared, and the page does not call the
  game slow for them. `draws`, `triangles`, `nodes`, `graphics`, `rules_ms` in relation to an empty game and `disk` are steady, and comparisons rest on them.

## 5. What a game may take

`game.json` of a game has `"for": "laptop" | "computer" | "gaming"`: what it shall run well on: a small laptop, an ordinary computer, a computer for games. Without it
it is `computer`. On the card the person can change it with one click, or they say it in an answer, and nobody else does (C19). What each means stands in `catalog/pulse.json`, with how it was
come by: frames a second, milliseconds for processor and card, memory, draws, triangles, disk, garbage. What could not be measured here is reckoned, and says so and from what. `tools/weight.py` reads it, and is asked by all others.

After every landing the new numbers are held against these and against the last ones:

- **heavier**: a steady number has grown by half or more, and by enough to matter. The reviewer and QA of the next piece read it, and the page says it in the trend.
- **too heavy**: a number is beyond what the game may take. The card names the number, what it may be, and that the studio mends it. That becomes a mending piece by itself, as a red check does: first find out why (the place and the
  moment stand in the record), then mend it, then measure again. It costs the person no click. Is the only way to make the game poorer in something that they
  asked for, they are asked, with both pictures.

- **it grows**: with every minute one plays it needs more memory, or holds more nodes, than it may (`grows` and `piles` in `catalog/pulse.json`, reckoned for an evening of two hours). That is
  too heavy as well, and the ticket says what becomes more and where such a thing usually comes from. Once is enough when the studio has played the same recording over and over, for
  there a new node is nothing new. A person may build a town meanwhile. So of their plays it has to be the last two, only their memory counts, and not any more once the studio has
  looked at a game with a newer piece.

Draws, triangles and disk are the same on every computer: one measuring is enough. Memory, what the graphics card holds and garbage differ between computers by what
Godot and the driver take, so they count between two measurings of one computer, twice in a row. Times and frames count only with a real graphics card on a computer that
did nothing else, twice in a row too. A screen with 60 pictures a second shows 59.9, so the frames count as too few only below nine tenths.
`python tools/weight.py mend <game>` writes the ticket. The same number gets another one only when it has grown by a quarter since the last one ended.

## 6. On the page

- `GET /api/pulse?project=<slug>`: `{"card", "may", "kinds", "slow", "live"}`. `live` is null, or while a person plays `{"ran": the first line of section 3, "seconds": [the last 120
  lines], "now": {"fps": {"value", "word", "tone"}, "cpu", "gpu", "memory"}}`. With `&live=1` the answer has only that, and the page asks so once a second while the card can be seen.
- `card.grows` is what the line "It needs 12 MB more with every minute one plays" is made of, and its two numbers stand in the opened field of the memory. When it was seen only once, while a person
  played, the line asks them to play once more.
- What a person plays measures itself into `.studio/pulse/play-<time>.jsonl` of the game. `tools/godot_run.py play` names the file and, when the window is gone, puts it into the
  record: it goes on when the page or its server is closed. A file with another name is nobody who plays.
- `POST /api/play` may have `"numbers": true`: the board in the corner is open from the beginning (`STUDIO_BOARD=1`). Whether it is or not, the measuring is kept
  when it ends. The switch is remembered for the whole studio: `numbers.set` in the log, by `POST /api/run` `numbers-on` or `numbers-off` (`tools/running.py`).
- `POST /api/pulse` `{"project", "for": "laptop"}`: the person's choice of section 5.
- `GET /api/picture?project=<slug>&slow=1`: the picture of the slowest moment, drawn from the recording of that round, or 202 while that goes on.
  The recordings are `studio.json` and `play.json` in `.studio/pulse/`. A game that was ended from outside leaves none, and its slow moment is named by its place alone.

`docs/layout.md` names the files, variables, routes and events. Events: `pulse.measured` (by the tool, with the numbers) `pulse.heavier`, `pulse.mending` (the ticket that makes
it lighter) and `pulse.for` (what the person wants it to run on).
