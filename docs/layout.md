# Layout

Where everything is, what the event log holds, and how a ticket lives. Hooks, tools and agents go by
this page, and `tests/test_n_documents.py` holds its names, lists and commands against the code.

What each control does is in `CONTROLS.md`. What differs from Seedworks Studio is in
`docs/engine-seams.md`.

`<studio>` is the folder with `studio.json`. `<game>` is the folder of one game, usually
`games/<slug>`. Every command here is started in `<studio>`.

## The studio

```
README.md                    for the owner, and for the agent that is to get it running: start here
CLAUDE.md                    what a session of Claude Code has to know first
AGENTS.md                    what an agent of another maker can do here, and what it cannot
PRINCIPLES.md                P1 to P7
CONTROLS.md                  C1 to C28 (C26 is not used): what enforces each one, on or off, what it cannot do
PLAYBOOK.md                  what went wrong once, and what holds it now
NEWS.md                      what is new, for whoever makes games with it. Another studio's page shows the lines that it has not (tools/newer.py)
LICENSE                      MIT: what everybody may do with the studio
studio.json                  the versions of the studio and of Godot, the budgets (C14, C27), the list of games; `"newer": false` when nobody is to ask for a newer studio
.gitattributes
.gitignore
.github/
  workflows/tests.yml        every test once more on GitHub's machines: Windows, a Mac and Linux, after a push to main
  workflows/looks.yml        every look of the games, drawn on a Mac of GitHub's with a real graphics processor, after a push to main that changes how games are drawn
.claude/
  settings.json              starts the hooks; what may run without a question, and what nobody may edit
  agents/                    one file for each role
    builder.md
    designer.md
    producer.md
    qa.md
    reviewer.md
    tech-lead.md
  skills/                    one folder each, with a SKILL.md. The first ten are typed with a slash: /build, /gate, ...
    bug/
    build/                   sketch.md is the builder's order for a sketch, which is played before there is a plan
    experiment/
    gate/
    map/
    new-game/
    playtest/
    request/
    run-studio/              works by itself, and asks the person on the dashboard (C19); examples.md holds whole questions
    verify-template/
    refine-request/          turns a wish in plain words into a request record (C25)
    run-experiment/          takes a question about the game's numbers to a decided experiment (C27)
    walk-the-map/            shows the game map, asks which parts a game needs, records the person's marks (C28)
catalog/
  game-map.json              the parts a small game needs, by stage, the same for every game (C28)
  godot/                     per topic: words, questions, and the techniques a request may choose from (C25)
  styles.json                the styles that a game can be drawn in: what one sees, and the rules for whoever draws in one (tools/styles.py)
  photos.json                the photographs that a game can wear: which one of polyhaven.com for which material, how wide the piece is that it shows, how much it counts, and where they lie (tools/photos.py)
  fonts.json                 the fonts that a game can have, and the mood of each (tools/letters.py)
  shelf.json                 what a game can have, in pictures: of each thing its name, a sentence, the wish that it becomes, and the files of the kit it stands for (tools/shelf.py)
  pulse.json                 what a game may take of a small laptop, an ordinary computer and a computer for games, from where on a look runs smoothly, and why it is that much (C11)
  fonts/                     these fonts, each as its makers gave it out, with its licence
dashboard/
  server.py                  shows the page and takes the person's clicks (C16, C19, C25)
  static/index.html          the page, one file
  static/styles/             the studio's own example in every style, three pictures each, as `tools/styles.py samples` has drawn it: the gallery where a new game begins
  static/shelf/              the pictures of catalog/shelf.json, one for each thing: "What your game can have" on the page. `python tools/kit.py shelf` cuts them from the sheets in docs/kit
docs/
  layout.md                  this page
  engine-seams.md            what was copied from Seedworks Studio, what differs, what we learned about Godot
  plans/                     what was planned, and decided on the way
  pictures/                  what README.md shows. No game has a part in them
  kit/                       all that the kit of a game can draw, in pictures, each with the line that makes it: for agents, and for whoever looks
games/                       the games, one folder each
hooks/                       started by Claude Code at every tool call (.claude/settings.json)
  session_facts.py           when a session begins: tells Claude whether this is the cloud, whether .NET and Godot are there, and
                             whether it works in a second folder, where no game belongs;
                             with each message of the person's: which of their decisions no commit holds yet, and that they
                             are there; tells a conversation that runs the studio so when it begins anew
  protect_tests.py           before an edit: which files this role may not write (C3, C5, C12, C14, C16, C24, C25, C27, C28)
  shell_guard.py             before a shell command: the same rules for the files it would write, what only the
                             person records, and who may do what with git (C3, C5, C12, C16, C19, C24, C25, C27, C28)
  keep_going.py              when the conversation that runs the studio ends a turn: sends it back until a bell is set that wakes it,
                             and notes how the run stands; wakes it again after an error, such as the usage limit;
                             keeps it from asking in its own window, and says no there when Claude Code asks and nobody answers
  shell_words.py             reads a shell command for it: which files it writes, which tools it starts
  budget_guard.py            before both: the limit of tool calls for a ticket, and of the time of an agent (C14)
  emit_event.py              after every call, and when an agent starts or ends: a line in the trace (C16)
log/
  events.jsonl               what was decided and done. In git (C16)
templates/
  docs/                      the blank documents of a new game, a ticket, a gate brief
  godot-game/                the game every new game starts as: a small Pong, and the kit for words, dots, sounds, a tune and three dimensions
                             (Assets/Game/Kit). The head of its Stage.cs names every helper
  sketch/                    what is laid over the copy of a sketch, the first thing of a new game that can be played: `Assets/` comes to the same
                             place there, and what `AWAY.txt` names goes away. After that the copy is a small game, a dot that collects three stars,
                             with a stand-in that plays it (Assets/Sim). It stands on the kit of the game
  town/                      a small town, whole and to be played: streets, people who live by the hour, a house with a room that is a file of its own, a clock to set, a book with a map.
                             `tools/sketch.py town` lays it over the copy of a sketch, and `tools/kit.py example` prints it for whoever builds a town in a game
  scene/                     one moment of a game in three dimensions, in the kit's own calls: what the `designer` begins with, and in `sample/` what the
                             studio's own examples of the styles are made from
  grown/                     what a game that grows out of its sketch has in place of Pong's tests, and speaks of no game yet
tests/                       the tests of the studio itself: python tests/side_by_side.py runs all of them.
                             test_r_real_claude.py starts the real Claude Code, and pretended_model.py stands in the place of its model
                             seen_program.py opens a finished program in its window, on GitHub's Windows and Mac
tools/
  factory_common.py          what the hooks and tools share: who is asking, where the logs are
  studio_events.py           the event log: write, read, work out the state (C16)
  records.py                 reading and writing tickets and records safely
  new_game.py                makes a game from the template; `art` lets one that began before draw pictures
  older.py                   what every new game has, for a game that began earlier: asks the person once, and lays it into the copy of its ticket (C25, C12)
  ticket.py                  makes, moves and lists tickets (C1)
  worktree.py                a copy for a ticket, what was said against it and has changed since (`points`), and the one way back into the game (C12)
  sketch.py                  the first sketch of a game: its ticket, the stand-ins that try its rules, which one is there, a small town to begin one with, and what there is to go by while nobody has answered the first form (C1, C12)
  grow.py                    lays what the sketch has into the copy of the first ticket that builds something, under the game's own names (C12, C5)
  breaks.py                  breaks one place of a game's rules at a time and says which of them its tests do not see. (C5)
  breaks.cs                  the switch at each of these places, and the program that plays the tests with it
  sketch_runner/             the small C# program with which these play, without Godot
  carry.py                   carries the work to GitHub and brings it from there, tickets in work too (C12)
  checks.py                  C7, C8, C9, C25, C27 and C28 for one game
  mixture.py                 which files two tickets have both changed, and which helpers of the one the other calls: what `worktree.py land` lets a reviewer read (C6)
  goes_on.py                 lets a check that an agent has started go on in the background before its shell ends the command, and shows the same one to whoever asks again
  kit.py                     what the kit of a game can do and what stands in the game's own files, a line each, and any one thing of them alone, so that no agent reads whole files. `example` prints a small town whole, and `show` makes docs/kit
  models.py                  what a game is made of, found while it runs: people, animals, buildings, things, drawings, sounds, each with the line that makes it, and its pictures
  godot_run.py               every start of Godot, and the boot test in several of them side by side (C8, C24)
  godot_setup.gd             lets Godot write a new game's own files
  godot_files.gd             lets Godot load a game's files, to find those that are broken
  godot_picture.gd           plays the game for a while with nobody at the keys, or a recorded game, and saves a picture or a film of it
  reached.py                 plays a game by its own rules and looks when one comes to each moment of its story, and has Godot draw those moments. `story.py play`, and by itself after a landing
  pulse.py                   how a game runs: lets its walk or its stand-in play where most is drawn and measures it, keeps the record, weighs the disk, and says what the page shows. By itself after a landing
  growth.py                  whether a game needs more with every minute one plays, out of what pulse.py measured. Reads and writes nothing
  godot_tape.cs              plays the recorded game there, in a copy of the game
  godot_pulse.gd             lets a recorded game play in real time for it, and before that looks where most is drawn, in a copy of the game. Now and then it plays it over and over, for growth.py
  godot_pulse.cs             measures an older game there, which has no Assets/Game/Pulse.cs
  godot_marks.cs             says there what words and bars of a picture cannot be read, in a copy of the game
  godot_along.gd             goes along a place that is wider than the window, for one picture of all of it
  godot_land.cs              draws a land of a game from above, and says how one gets to a place in it, for an agent. Without Godot
  godot_show.cs              the sheets of docs/kit: a line for each call of the kit, and how it is looked at
  godot_sounds.cs            lists the sounds of a game there and draws them, for an agent, who cannot hear
  godot_models.cs            finds there what the game is made of, by the line that puts it into its Space, and turns each alone in the light of the morning
  godot_play.cs              lets the stand-in of an older game play a round for it; the others do it themselves (SimTests/Program.cs)
  palette.py                 the few colours of a game in pixel art, out of its chosen picture, for Assets/STYLE.txt
  program.py                 makes a finished program out of a game, to give to somebody else, and starts it once (C8, C24)
  godot_program.gd           lets Godot write how that program is made, and Godot's own licences
  godot_names.py             finds code that makes Godot's names while the game runs (C8)
  godot_names.cs             reads the built game for it
  tests_first.py             looks through the tests of a ticket before its builder begins: what they ask of it, and what no builder could mend
  tests_first.cs             reads them for it with the compiler's own library: nothing is built or run, and nothing stands in for what is missing
  project_facts.py           what a game's project is: version of Godot, renderer, scenes
  game_schema.py             the shape of game.json (C7)
  catalog_schema.py          the shape of a catalog topic (C25)
  request.py                 makes, checks, approves and rejects requests, and begins what stands in the person's own words or has their click (C25)
  request_schema.py          the shape of a request record (C25)
  experiment.py              proposes, runs, decides and applies experiments (C27)
  experiment_schema.py       the shape of an experiment record, and what check C27 reports
  game_map.py                shows and marks the game map (C28)
  map_schema.py              the shape of both maps, and what check C28 reports
  question.py                asks the person on the dashboard, and puts the answers into their own pages; the first form holds the decision about the first stage (C19)
  letters.py                 the letters of a game: the shelf of fonts, and how one gets into a picture, a sketch and a game (C3, C7)
  drafts.py                  the three pictures of how a game may look, and one of each further place: what may stand in one, which were chosen, and all beside each other (C3, C7)
  star.py                    the north star of a game: lays in the style that the person has taken, looks whether it still stands, and keeps what QA said of the game beside it (C3, C7, C19). `styles.py` calls it
  versions.py                new versions of a model, from what the person says to their click: the ticket, each version, the question, and the one that they took (C12, C19). `models.py` calls it
  godot_drafts.gd            draws them for it, as Godot does
  godot_words.gd             writes the words of a drawing into it as shapes, for both tools that draw them
  shelf.py                   what a game can have: what of catalog/shelf.json fits a game and its kit, and what it has already. The page shows it, and a picture there becomes a wish
  styles.py                  the styles a game can be drawn in: its pictures in each of them and three views, the one that the person has taken (its star), and the star beside the game (C3, C7)
  photos.py                  photographs of real stone, wood and ground for the looks that are as real as it gets: fetches them from polyhaven.com once the person has clicked, and lays into a game those that it wears (C19)
  godot_styles.cs            draws them for it, with the kit that every game has, and times each style where a graphics card draws
  godot_settled.gd           says from when on something may be timed: when it runs as quickly as it will. For godot_styles.cs, godot_picture.gd and godot_pulse.gd
  speed.py                   how quickly each look runs on this very computer: whether a time counts, where it is kept, and the words for the person who chooses. `styles.py` calls it
  story.py                   the story of a game as a line with branches: reads it, says what is wrong and what is worth a look in it, and makes each change of the person's (C3, C7)
  wish.py                    what the person tells the studio unasked: a wish, a new game, how it was to play (C19)
  running.py                 which conversation runs the studio, and how that stands: at work, resting, held, ended; whether it waits for the yes to a plan, and to a wish (C19)
  awake.py                   keeps the computer from falling asleep while the studio works by itself, and notes when it slept all the same (C19)
  newer.py                   whether there is a newer studio, what is new in it, and how the person's click brings it in (C19, C12)
  weight.py                  what a game may take, whether it has become heavier or too heavy or needs more with every minute, the ticket that makes it lighter, and what the person says it shall run on (C11, C19)
  whats_next.py              what can go on now, from the pictures and the sketch of a new game to its last gate, with a look at what is built, what waits for the person, and the bell that wakes the run (C16)
  calls.py                   what is worth a call to somebody who is not at the page, at most one in an hour: for a message of the browser, and for the phone (C16)
  album.py                   one picture of each piece that went into a game, kept when it lands, for the dashboard
  studio_view.py             everything the dashboard shows, read from the games and the log; writes nothing
  demo_studio.py             makes a pretend studio, to look at the dashboard
  setup_computer.py          says what the studio lacks on this computer and how to get it, and fetches Godot
  cloud_setup.sh             gives a computer in the cloud .NET and Godot before a session begins (README.md)
```

These are made while the studio runs and are not in git:

| Where | What it is |
|-------|------------|
| `.studio/trace.jsonl` | the second log: tool calls, checks, blocks, who is at work |
| `.studio/kept.jsonl` | every line of `log/events.jsonl` once more: git can put that file back, and no decision may be lost by it (C16) |
| `.studio/agents/<agent id>` | the role, the ticket and the game of one agent, written once, after the first thing that it did for a ticket (C12, C14) |
| `.studio/sketch/<slug>-T-0001/` | what `tools/sketch.py try` has built of a sketch's rules, so that it builds only what has changed. It can be deleted |
| `.studio/sessions/<session id>` | an empty file, renewed at every shell command: the hooks run in this session of Claude Code (C12) |
| `.studio/goes-on/<a line>/<a run>/` | what a check says that an agent has started, how far it is and how it ended (`tools/goes_on.py`). It decides nothing: a yes is written down by the check itself. Gone after a day |
| `.studio/godot/`, `.studio/godot.txt` | the Godot that `tools/setup_computer.py` has fetched, and the path of the one that every tool starts. With `--program` also Godot's own part of a finished program, for each kind of computer that one was made for |
| `programs/` | the finished programs that `tools/program.py` has made, a `.zip` each. The name holds the version: the day, with a letter when the game has changed since the one before on that day. In the `.zip` lies `READ ME.txt`. The `.txt` beside it says whether it was started, what somebody might want to add, of which pictures and sounds nobody knows the origin, and what whoever gets it has to press |
| `.studio/pong.png` | in the cloud, where there is no screen: the picture of the small Pong that `tools/setup_computer.py` has an agent draw |
| `.studio/play.json`, `program.json`, `models.json`, `styles.json` | the game's window that the dashboard opened last, and the finished program that it began to make, the pictures of a game's models, and those of a game in other styles, for a server that is started after that (`dashboard/server.py`) |
| `.studio/run.json` | the conversation that runs the studio by itself, and how it stands (`tools/running.py`) |
| `.studio/behind.lock` | there while something is at work that the studio does by itself after a landing, such as the pictures of a story or a measuring: one after the other (`tools/running.py`) |
| `.studio/plays.lock` (and `plays-2.lock`, `plays-3.lock` for a second and a third window) | there while somebody plays a game of the studio: nothing is measured meanwhile (`tools/running.py`) |
| `.studio/calls.json` | what the person was called for, when last, since when the studio stands or has nothing left to do, and why the last message did not reach their phone (`tools/calls.py`) |
| `.studio/paused` | there while the person holds the studio: nothing new is begun |
| `.studio/play-<letters>.log` | what the game printed that the dashboard opened last |
| `.studio/program-<letters>.log` | what `tools/program.py` printed when the dashboard started it last |
| `.studio/models-<letters>.log` | what `tools/models.py show` printed when the dashboard started it last |
| `.studio/styles-<letters>.log` | what `tools/styles.py again` printed when the dashboard started it last |
| `.studio/styles/` | the project with which `tools/styles.py` draws a game in the styles, built and ready: for drawings in `ready/`, for a scene in `scene/`. It is made anew when the kit has changed, and may be deleted at any time |
| `.studio/photos/` | the photographs that the person has had fetched (`tools/photos.py`), once for all games: `<material>/colour.jpg`, `normal.jpg`, `arm.jpg` (shade, how rough, how much of metal) and `height.jpg`, and `photos.json`: of each its name, who made it, how wide it is and when it came, what did not come and why, and how many could not be deleted (`left`). Beside it `.studio/photos.lock`, held by whoever fetches or deletes them. It goes when the person switches them off |
| `.studio/photos.txt` | what `tools/photos.py` printed when the dashboard started it last |
| `drafts/` | where the conversation writes a question before it asks it (`tools/question.py ask`) |
| `games/.worktrees/<slug>-T-0001/` | the copy in which a ticket is built. The game in it is `games/<slug>` again. It is on this computer only; what is saved in it lies on the branch `ticket/<slug>-T-0001`, which can be pushed. What could not be deleted of one that was taken away, because a program had a file open, is called `.gone-` and a number. It goes when the next one is made or taken away |
| `games/.worktrees/<slug>-T-0001/.studio/landing/` | what the ticket is about to bring in, while `verify` or `land` runs the checks on it (C12) |

## A game

```
game.json                    slug, title, versions, renderer (C7), and `for`: what it shall run well on, which only the person says (C19, `tools/weight.py`)
Game.csproj                  how Godot builds the C# code
project.godot                Godot's settings. Only Godot writes it (C24)
README.md                    how the game is built up, for whoever works on it
.gitignore
Assets/
  Sim/                       the rules of the game: plain C#, no Godot, whole numbers only (C7, C9). In a game that tells a story, Talk.cs
                             reads all that is said in it from a Talk.txt beside Sim/. In a game with several places
                             each is a file (Places.cs), and one in the view (Game/Kit/PlaceView.cs). Touch.cs is what answers a press
                             (sit down, stroke the cat), Doings.cs what one does well or badly (carry, hold, in order, call), Turn.cs
                             one more of these: a clock or a valve that one takes hold of and turns until it is right.
                             Journal.cs is what one wants, knows and has said, and how much of the map one has seen.
                             Land.cs is a land to walk on, Track.cs a way along which something runs by itself, such as a train,
                             Streets.cs a town with its streets, squares and houses.
                             Lives.cs is people with a day of their own, and an hour of their own, who remember what was done and said, Crowd.cs others in the
                             streets, and Ways.cs how all of them walk round what is solid and round each other
                             Chamber.cs is a room that one goes into, with its furniture and the way in and out, and Rooms.cs how the people
                             of Lives.cs go into them, work there, and are met. House.cs: each house of a town is a file of its own,
                             which nobody lists, and one in the view (Game/Kit/HouseView.cs), so that several are built at once.
  Game/                      the thin layer that Godot runs: input, picture, F1, F3, F4, F9. Art.cs draws the pictures of Art/,
                             Frame.cs is the pause with its settings, Best.cs keeps the best score,
                             Kit/Scene.cs is the camera of a great moment, a talk and the first seconds,
                             Kit/Marks.cs is bars, dials, names over heads and who makes room for whom, Kit/Gauge.cs the same on a wall or an engine,
                             Kit/Band.cs is a tune that single instruments play, which come in one by one: Instruments.cs is how each
                             sounds, Bandstand.cs a figure that plays one,
                             Kit/Choices.cs shows what one can answer, Kit/Book.cs is the journal (Chart.cs its map, Ink.cs the pen for both),
                             Kit/Indoors.cs draws the rooms with their light, Kit/Furniture.cs what stands in them,
                             Kit/Clocks.cs clocks on walls, posts and towers that go, strike and can be set,
                             Kit/Rails.cs draws the way of a train with its bridges and tunnels, and the train,
                             Kit/Town.cs a town, and leads the camera through its alleys,
                             Kit/Style.cs is the style of the whole game and a file beside it each one of them. Kit/Surfaces.cs and Kit/Foliage.cs
                             are stone, wood, glass, water, leaves and light as they are, Kit/Brook.cs streams and banks, Kit/Walls.cs
                             windows and doors that lie in the wall, Kit/Bodies.cs people and Kit/Beasts.cs animals as they are, for RealStyle.cs,
                             and Kit/Photos.cs puts photographs of real stone, wood and ground on them where the game has any (Assets/Photos),
                             Kit/Lives.cs draws the people who have a day of their own, and what their hands do,
                             Kit/Lines.cs lays ink around the things of three dimensions, for the styles that want it, and Kit/Rim.cs around each
                             drawing of Art/, a figure of several drawings having one line around all of them,
                             Kept.cs lets a longer game go on where it was closed, Curtain.cs shows the
                             name of the game until its first picture is there, and says that this takes longer the first time.
                             Pulse.cs measures once a second how the game runs, and F1 shows it on a small board
                             Trying.cs lets the person move the game's numbers while they play: Sim/Numbers.cs says how they are listed
  Art/                       the pictures, as SVG. They go into the program itself, and Godot imports none (`.gdignore`)
  ORIGINS.txt                where each picture, sound and font comes from
  ABOUT.txt                  what the game is, its keys and who made it, for whoever plays: the pause shows it
  Scenes/                    Boot.tscn, the only scene. Only Godot writes it (C24)
  Editor/                    scripts that let Godot change its own files (godot_run.py edit)
  Tests/                     BootTest.cs, the test that starts the game in Godot (C8): what is this game's own, and
                             ForestTest.cs or the like for each place or part, found by themselves. EveryGame.cs
                             beside it holds what is true of every game, and no ticket has to touch it
SimTests/                    the tests of the rules. They run with dotnet alone (C8, C9). The game's own: Tests.cs,
                             ForestTests.cs or the like for each place or part, and Measure.cs, who plays when nobody is at
                             the keys. For every game: EveryGame.cs, Program.cs, and Walk.cs, which does what a walk in words says
tests/                       recorded games (tapes) and the result each must give (C9), and walks/*.txt, ways through the game in words
docs/                        concept, design, direction, kill criteria: the person's. spec: the tech lead's
tickets/                     T-0001.md and so on (C1)
requests/                    R-0001.json and so on (C25)
experiments/                 E-0001.json and so on (C27)
bugs/                        what F9 saved, one folder each, not in git (C21)
```

A tool adds these when they are needed:

| Where | Written by | What it is |
|-------|------------|------------|
| `<game>/game-map.json` | `tools/new_game.py`, `tools/game_map.py` | which parts of `catalog/game-map.json` this game needs, why not, and what is done |
| `<game>/Assets/tuning.json` | `tools/experiment.py` (`apply`) | the numbers the game plays with. Without it: the defaults in the rules |
| `<game>/Assets/ABOUT.txt` | the template, the agent `builder` | what somebody who plays reads: what the game is, its keys, who made it, known problems. `tools/program.py` makes `READ ME.txt` of it |
| `<game>/Assets/Talk.txt` | the agent `builder`, after the story on the person's own page and their wishes | what the figures say: a heading for each moment, and below it "Name: words", or "Name (sad): words" where one shall see how it is said, and the answers to choose from as "> words" below it. The rules read it (`Assets/Sim/Talk.cs`), and the page shows it. Most games have none |
| `<game>/Assets/Art/icon.svg` | the agent `builder` | the game's icon, when somebody has drawn one. Without it `tools/program.py` makes one from the game's pictures |
| `<game>/Assets/ORIGINS.txt` | the template, the agent `builder` | where each picture, sound and font comes from, who made it and its licence. `tools/program.py` puts it into the finished program and names the files that are missing in it |
| `<game>/Assets/STYLE.txt`, `<game>/docs/star/` | `tools/styles.py` (`take`, and the person's click on the page) | how the whole game looks: the name of the style, with its colours where it has some, and the three pictures in which the person has chosen it. A game without them is drawn as the kit does it by itself. A sketch may have a STYLE.txt alone, with the line `suggested: yes` |
| `<game>/Assets/Photos/` | `tools/photos.py`, when the person takes a look that wears photographs, and when the builder draws a picture of the game (`tools/godot_run.py picture`) | the photographs that the surfaces of this game ask for, as they lie in `.studio/photos/`, and `PHOTOS.txt`, a line for each, such as `rock: rock_face_03, 2.7 m, 0.95`: which one, how wide the piece is that it shows, and how much it counts. `Game.csproj` builds them into the program, and a `.gdignore` keeps Godot out. They stay when the person switches the photographs off |
| `<game>/docs/story.txt` | the agent `tech-lead`, until the person has said yes to the plan; then `tools/story.py` alone (`change`, `take`, `add`, and the clicks on the page) | the story as a line of moments with branches, in plain words. The head of `tools/story.py` says how it is written. A game without a story has none |
| `<game>/docs/drafts/story-1a.txt` | the agent `designer` | a way the story could go, a whole story in the same form: the number of the round and a letter |
| `<game>/docs/drafts/<name>.svg` | the agent `designer` | pictures of how the game may look, three at a time: a, b, c, then d, e, f. The dashboard shows them in a question, and the line `The picture: ...` under "Look" of `docs/direction.md` names the one that the person has clicked (`tools/question.py write`) |
| `<game>/docs/drafts/scene.cs` | the agent `designer` | the same for a game in three dimensions: one moment of it, built with the kit, after `templates/scene/Scene.cs`. `tools/styles.py show <game> scene` draws it in several styles and views, `real` among them each time, and `The picture: ...` may name it. The sketch goes on from it |
| `<game>/docs/drafts/place-2.svg` | the agent `designer` | the second place of a game that has several, drawn before it is built, with its name and its sentences in it; `place-2b.svg` is the same drawn again. Which places there are says "The places" of `docs/spec.md`, and the person's yes stands under "Places" of `docs/design.md` (`tools/question.py write`) |
| `<game>/docs/gates/<gate>-brief.md` | the agent `producer` | what the person reads before a gate is decided (C19) |
| `<game>/.studio/play/E-0001-a.json` | `tools/experiment.py` (`play-file`) | the numbers of one variant, for a person to play. Not in git |
| `<game>/.studio/tried.json` | the game itself, when `tools/godot_run.py play` has opened it and the person says "Keep these for my game" | the numbers that they have found with the sliders, each with what it was. It decides nothing: the page asks, and `tools/experiment.py tried` does what they click. In a sketch's copy `tools/sketch.py show` names them for the plan. Not in git |
| `<game>/.studio/look.png` | `tools/godot_run.py` (`picture`), `tools/worktree.py` (`land`: the one of the ticket's copy. Where there is none, or something has landed since it was made, `land` begins a new one in the background, of a round that the stand-in plays) | the picture of the game as it is now, which the dashboard shows: of several moments the one on which most is to be seen. Once it shows somebody who plays, the recording of the tests (`tests/tapes/sample.json`) never takes its place, nor by a landing. Not in git |
| `<the game in a sketch's copy>/Assets/ASSUMED.txt` | the agent `builder` | what it had to choose because nobody has said it, a sentence in each line. The page shows the first five beside the sketch |
| `<the game in a sketch's copy>/.studio/round.json` | `tools/sketch.py` (`try`) | a round that a stand-in has played, for `tools/godot_run.py picture --tape`. Not in git |
| `<game>/.studio/round.json` | `tools/godot_run.py` (`picture --played`) | the round that the game's own stand-in has played for the last such picture. It is no tape of the game's, and no check reads it. Not in git |
| `<game>/.studio/film.webp` | the same two | ten seconds of a recorded game, as many pictures in one, which the dashboard shows as a film: those from `mark film` on in a walk, in a round of the stand-in the last thing that happens before it is over, else the last ones. It says itself how many there are, and which game it shows: a later picture of the very same game leaves it there, one of a changed game takes it away. A `.studio/film.png` is that of an older studio, and is shown until there is a newer one. Not in git |
| `<game>/.studio/story/` | `tools/reached.py` (`tools/story.py play`, and by itself after `tools/worktree.py land`) | what the studio saw when it played the story: `played.json` has the tick at which one first came to each moment, or null when nobody did, `<id of a moment>.webp` is its picture, 640 wide, `made.json` what each picture was made from, and `said.txt` what was printed when a landing began it. `play.lock` is there while it plays. Not in git |
| `<game>/.studio/pulse.jsonl` | `tools/pulse.py` (`take`, and by itself after `tools/worktree.py land`; `keep`, when somebody has played) | how the game runs: a line for each measuring, the newest last, 200 at most. `grows` in it: what it needs more of with every minute one plays (`tools/growth.py`). Not in git |
| `<game>/.studio/pulse/` | `tools/pulse.py` | `studio.json` is the recording that the studio measured last, and `said.txt` what was printed when a landing began it. Not in git |
| `<game>/.studio/pulse/play-<time>.jsonl` | `Assets/Game/Pulse.cs` | what the game measures of itself while a person plays, a line a second. `tools/godot_run.py play` names it, puts it into the record when the window is gone, and takes it away. Not in git |
| `<game>/.studio/pulse/play.json` | `tools/godot_run.py` (`play`), from `Assets/Game/Pulse.cs` | the recording of the round in which the last play was slowest. Not in git |
| `<game>/.studio/pulse/slow-<by>-<tick>-<time>.png` | `dashboard/server.py`, by `tools/godot_run.py picture` | the slowest moment of the last measuring, once somebody has asked for it. Not in git |
| `<game>/.studio/look.webp` | `tools/godot_run.py` (`picture`) | the picture once more, small, for the album. It counts only while it is as old as the one that it was made with. Not in git |
| `<game>/.studio/album/` | `tools/worktree.py` (`land`, and `remove` of a sketch's copy), with `tools/album.py` | how the game has grown: of each piece its picture, `T-0002.webp`, and its film, `T-0002.film-100-10-10.webp`, which the dashboard shows. A piece without a picture is not there. Not in git |
| `<game>/.studio/models/<id>/<version>/` | `tools/versions.py` (`keep`) | a version of a model, such as `1a`: its pictures, and `version.json` with what it says, what it began at, its ticket, and what `models.json` says of a model's pictures. The page shows them. What counts is the log and the commit. Not in git |
| `<game>/.studio/walk.png`, `.studio/walk/`, `.studio/walk.json` | `tools/godot_run.py` (`picture --walk`) | the marks of a walk in words, together and each alone, and its recording, for the agent who asked. Not in git |
| `<game>/.studio/looked.txt` | `tools/worktree.py` (`land`), `tools/ticket.py` (`move`) in a sketch's copy | what was printed while the game was played for the new picture of it that a landing has begun, or a sketch that was changed after its picture. Not in git |
| `<game>/.studio/looks.png` | `tools/godot_run.py` (`picture`) | several moments of the game in one picture, for the agent who asked. Not in git |
| `<game>/.studio/moments/` | `tools/godot_run.py` (`picture`) | only when a picture had too little time: the moments that were there by then, for the next go, which takes the others. They count for the very same game and recording. Not in git |
| `<game>/.studio/along.png`, `<game>/.studio/along-<number>.png` | `tools/godot_run.py` (`picture --along`) | a place that is wider than the window from end to end in one picture, for the agent who asked, and the one with that number of several. Not in git |
| `<game>/.studio/land.png` | `tools/godot_run.py` (`land`) | a land that one walks on, from above, with a line every ten metres, for the agent who asked. Not in git |
| `<game>/.studio/sounds.png` | `tools/godot_run.py` (`sounds`) | every sound of the game drawn: how loud, and how high, for the agent who asked. Not in git |
| `<game>/.studio/models/models.json`, `<game>/.studio/models/<id>/` | `tools/models.py` (`list`, `show`) | what the game is made of, and of each its sides (`turn.webp`), its ways (`poses.webp`) or its sound (`sound.wav`), for the page. Made again only for what has changed. Not in git |
| `<game>/.studio/pointed/<W-id>.webp` | the dashboard (`POST /api/wish`, `kind`: `picture`) | the picture of the game at which the person pointed, with their numbers on it, for the agents who take up that wish (`tools/wish.py show` names it). Also `.jpg`, where the browser writes no WebP. Not in git |
| `<game>/.studio/drafts.png` | `tools/drafts.py` (`show`) | the last ones beside each other as Godot draws them, for the agent who drew them. Not in git |
| `<game>/.studio/styles/<picture>-<style>-<view>.webp` | `tools/styles.py` (`show`, `again`) | what the person chooses the look of their game from: a drawing of `<game>/docs/drafts`, or `scene`, in each style, as `whole`, `evening` and `near`; `now-<style>-1.webp` to `3` are moments of the game itself. Not in git |
| `<game>/.studio/styles/speed.json` | `tools/styles.py` (`show`, `again`), through `tools/speed.py` | how quickly each look runs on this computer, by picture and style (`now` is the game itself): pictures a second, the window, the card, when, after how many seconds it ran so quickly (`settled`), and how much other programs took meanwhile. With `busy` it does not count, for they took too much, and neither without `settled`. Only where a graphics card draws. Not in git |
| `<game>/.studio/styles/photos.json` | `tools/styles.py` (`show`, `again`), through `tools/photos.py` | which photographs the surfaces of a picture have asked for, by picture and style, such as `{"scene-real": ["rock", "path"]}`: the game gets these when the person takes it. Not in git |
| `<game>/.studio/styles/drawing.json`, `drawing.txt` | `tools/styles.py` (`show`, `go-on`, `take`) | what was asked for last for the person to choose from: `asked`, each picture with its style, in the order in which they are drawn, and `never`, what could not be drawn. And what the program said that draws them. It holds `drawing.lock` for as long as it is at work, so whoever asks the person knows what is still to come. When the dashboard starts and nobody is at work, it has the rest for an open card drawn on. Not in git |
| `<game>/.studio/styles.png`, `<game>/.studio/beside.png` | `tools/styles.py` (`show`; `beside`) | the last of these beside each other, for the agent who drew them; and the star above the newest pictures of the game, for whoever builds or checks a piece. Not in git |
| `<game>/.studio/prepared/` | `tools/godot_run.py` (`boot`, `picture`), `tools/checks.py` in a ticket's copy, `tools/tests_first.py` | what was imported and built for the last run, for the next one: each once, in place of the one before. It goes with the copy. In the game itself lies also the program with which `tools/tests_first.py` reads the tests in all its copies. Not in git |
| `<game>/.studio/crashes/` | `tools/godot_run.py` (`boot`), `tools/checks.py` (`--godot`) | what Godot had printed when it crashed in the boot test, the newest eight times. Not in git |
| `<game>/bugs/<20261225T101500Z>/` | the game itself, on F9 | `screenshot.png`, `tape.json`, `state.json`, `log.txt`, `pulse.jsonl` (how it ran in the last half minute), `meta.json`. Not in git |
| `<game>/.godot/` | Godot | its cache and the built game. Not in git |

The folders that are not the game, and `Assets/Art`, hold an empty `.gdignore`, so that Godot leaves them alone.
A file whose name ends in `.lock` is there while a tool is at work. One that was left behind does no harm.

A game may also lie outside the studio (`tools/new_game.py --dest`). Then it needs a git repository of its own, and
the tool prints the line that makes one. `studio.json` lists its full path, and its tickets' copies lie beside it.

Two computers can each begin a game before they meet in git. Then git stops at `studio.json`: keep the games of both,
each in its own `{ }` with a comma between them, and take out the lines that git has put in. When both made a ticket
with the same number git stops at that ticket. Keep the one with a line `experiment_ref` when there is one, for it
belongs to what the person has picked and `new` cannot make it. Else keep the one whose `stage` is further than `ready`,
for its work lies on the branch with this number. Else either one.
`python tools/ticket.py list --project-dir <game>` then names the one that is missing, and `new` makes it once more.
With a request or an experiment it is the same: `list` of `tools/request.py` and of `tools/experiment.py` names the
missing one, which is made again with `new` and needs the person's yes again.

## The checks

```
python tools/checks.py <game> [--controls C7,C8,C9,C25,C27,C28] [--godot] [--from-nothing] [--allow-skips]
```

Without `--controls` all of them run: C7 static gate, C8 boot smoke, C9 determinism, C25 request
contract, C27 experiment contract, C28 map contract. Only with `--godot` does C8 also start the game in Godot,
without a window, also when a test of the rules is red. Without Godot on this computer C8 is skipped.

The last line is `RESULT: PASS`, `RESULT: INCOMPLETE (skipped: ...)` or `RESULT: FAIL (...)`. Only the first
one ends with exit code 0. `--allow-skips` lets an incomplete run end with 0 too; the line still says
INCOMPLETE. When C8 passed without `--godot`, its own line says `not started in Godot`.

## The event log

Two files, one story. `log/events.jsonl` keeps what was decided and done and is in git: in the cloud the
machine is thrown away. `.studio/trace.jsonl` holds what can be measured again and is not kept. Every program
writes them through `write_event` in `tools/factory_common.py`, and `read_log` there reads both as one, in the order of
time. Nobody edits either file (C16). `.studio/kept.jsonl` holds the lines of the first one once more, on this machine, and
what git took out of the first comes back from there. A line that has to go for good has to go from both.

One JSON object per line:

| Field | What it holds |
|-------|---------------|
| `ts` | the time in UTC, such as `2026-12-25T10:15:00.123456Z` |
| `project` | the game's slug, or `studio` |
| `actor` | `designer`, `tech-lead`, `builder`, `qa`, `producer`, `reviewer`, `human` or `system` |
| `type` | one of the types below |
| `ticket` | such as `T-0007`, or null |
| `control` | such as `C8`, or null |
| `status` | `info`, `pass`, `fail`, `blocked`, `waiting` or `skipped` |
| `summary` | one short line for a person |
| `data` | the fields named below |

### Kept, in `log/events.jsonl`

| Type | Written by | When | `data` |
|------|------------|------|--------|
| `project.created` | `tools/new_game.py` | a game is made, before its first file. What the log says of that slug before this line belongs to an older game | `title`, `path` |
| `map.created` | `tools/game_map.py` | a game gets its map | `map_version`, `parts` |
| `map.marked` | `tools/game_map.py` | the person said whether a part is needed | `part`, `needed` (`yes`, `no`, `later`), `reason`, in a run `answer` (the question that the person answered) |
| `map.done` | `tools/game_map.py` | the person called a part done for a stage | `part`, `stage`, in a run `answer` |
| `map.reopened` | `tools/game_map.py` | the person took that back | `part`, in a run `answer` |
| `ticket.created` | `tools/ticket.py` | also for the tickets of a request or an experiment | `title`, `spec_ref`, `request_ref`, `kind`; when there is one `experiment_ref`, `part`, and `left_of`, the ticket whose small points it holds |
| `ticket.moved` | `tools/ticket.py` | a ticket changes its stage, or the person gives it up | `title`, `from`, `to`; to `ready` also how much it holds, `promises` and `words`, and `whole`, why it was not cut; sometimes `reason`, `given_up`, in a run `answer`, and `older_picture` of a sketch that was changed after its picture |
| `ticket.tried` | `tools/sketch.py` | `try`: the rules of a sketch stand, and the stand-ins have played them. The plan can be begun now | |
| `ticket.more_steps` | `tools/ticket.py` | the person lets builders make as many tool calls again for this ticket (C14). Each one counts | in a run `answer` |
| `ticket.copied` | `tools/worktree.py` | `create` made the ticket's copy | `commit`, `branch`, `onto`, `path`, `goes_on` (true when work that was there already goes on in it), `after` (the ticket that it was begun on, only with `--after`) |
| `ticket.saved` | `tools/worktree.py` | `save` committed work in the copy. `land` goes by this to know whose a commit is | `commit`, `role`, `files`, `count`, `message`; when QA, the reviewer or the person saved it, `lost`: the older saves that are not on the ticket's branch any more. Whoever saved was told what of them is missing. `beside` (`builder` or `qa`) stands there when that one was at work in the same copy and had changed files that are not saved yet: they are not in this save. A `message` of the builder's with `a test is wrong` asks for a look at once (`tools/whats_next.py`, `wrong-test`), and the next save of `qa` in that copy is the answer |
| `ticket.verified` | `tools/worktree.py` | `verify`: the yes of QA, the reviewer or the person, for this one commit, after the checks have passed on it | `commit`, `role`, `checks` (what each check found), `star` (how the game looks beside its north star: empty for close, else what is different), `small` and `unkept` (what it lands without, and the promises that are not wholly kept for that), `godot` (whether the game was started in it), `checked_with` (a fingerprint of the studio's `tools/`, `catalog/` and `studio.json`, of Godot and of .NET). An older one without `checks` counts as not checked |
| `ticket.landed` | `tools/worktree.py` | `land` brought the work into the game | `commit`, `onto`, `verified`, `by`, `checks` (behind one that passed at the yes and did not run again it says so, and when), `godot`, `left` (the ticket that holds what was left over) |
| `request.created` | `tools/request.py` | `new` | `request`, `ask`, sometimes `part` |
| `request.approved` | `tools/request.py` | the person's yes, or `begin` by the actor `system`: then `words` names the wish, the answer or the gate in which they have asked for it, and `agreed` stands there when that answer was a click on this very request | `request`, `topic`, `technique`, `tickets`, `supersedes`, sometimes `part`, `words`, `agreed` |
| `request.rejected` | `tools/request.py` | the person's no | `request`, sometimes `reason`, `words` (where they had asked for it), `stopped` (the tickets of one that was begun without a second yes), in a run `answer` |
| `request.superseded` | `tools/request.py` | another request took its place | `request`, `superseded_by`, `tickets`, `blocked`, `not_blocked`, `reason` |
| `request.facts_refreshed` | `tools/request.py` | the project changed after the draft | `request`, `changed`, sometimes `engine`, `misfit` |
| `request.tickets_failed` | `tools/request.py` | the tickets could not be made and were taken back | `request`, `error`, `removed`, `not_undone` |
| `request.tickets_repaired` | `tools/request.py` | `tickets` made the ones that were missing | `request`, `created`, `adopted`, `unlisted`, `outcomes` |
| `experiment.created` | `tools/experiment.py` | `new` | `experiment`, `question`, sometimes `request` |
| `experiment.approved` | `tools/experiment.py` | the person's yes to the plan | `experiment`, `variants` |
| `experiment.refused` | `tools/experiment.py` | the game, or its build, did not take the plan at the person's yes, or at a `check` after that. While the draft is that very one, the page does not offer it. Also a pick that did not count, because it was out of date | `experiment`, `plan` (its fingerprint), `reason`, `changed` (the game has other values by now); of a pick `experiment`, `choice`, `words`, `reason` |
| `experiment.mended` | `tools/experiment.py` | `check` found that the game takes a plan that was refused | `experiment` |
| `experiment.ran` | `tools/experiment.py` | the table of results is there | `experiment`, `variants`, `seeds`, `ticks` |
| `experiment.decided` | `tools/experiment.py` | the person picked a variant, or none | `experiment`, `choice`, `reason`, `ticket` |
| `experiment.applied` | `tools/experiment.py` | the pick is in the game; once more, when a ticket took one of its numbers out of the game | `experiment`, `variant`, `ticket`, `values`, `sample_hash`, sometimes `dropped` (the numbers that are gone) |
| `experiment.abandoned` | `tools/experiment.py` | given up | `experiment`, `reason`, `was`, sometimes `decision`, `ticket`, in a run `answer` |
| `experiment.ticket_failed` | `tools/experiment.py` | the ticket could not be kept and was taken back | `experiment`, `error`, `removed`, `not_undone` |
| `gate.requested` | `.claude/skills/gate/SKILL.md` | a brief waits for the person | `gate` |
| `gate.decided` | `.claude/skills/gate/SKILL.md`, `dashboard/server.py`, `tools/question.py` | the person's word at a gate (C19) | `gate` (`concept`, `slice`, `milestone`, `release`), `decision` (`approve`, `reject`, `kill`), sometimes `note`, `question` when it was given in the first form, and `parts`, those that a yes on the page has made done (a `map.done` each) |
| `question.asked` | `tools/question.py` | `ask`: a question stands on the dashboard | `question`, `title`, `text`, `fields`, `show`, `texts` (a fingerprint of each text in `show`, of each picture, and of each way for the story with the story itself), `play`, `about`, `then`, `stood` (a fingerprint of the file of each ticket, request and experiment in `about`) |
| `question.answered` | `tools/question.py` | the person's answer, on the dashboard (C19) | `question`, `answers` (for each field `choice` and `words`, and `style` when they took a picture in one) |
| `question.left_out` | `tools/question.py` | `write --leave-out`: words that answer nothing stay off the person's page | `question`, `fields` (their ids) |
| `model.begun` | `tools/versions.py` | `begin`: a round of new versions begins, from a wish or an answer | `model`, `round`, `from` (the version of an earlier round that it begins at), `said` (the wish or the answer) |
| `model.kept` | `tools/versions.py` | `keep`: a version is kept. The newest with the same name counts | `model`, `version` (`1a`), `says`, `from`, `commit` (all its difference from the game), `next` (the version that the next one begins at) |
| `model.taken` | `tools/versions.py` | the person took a version | `model`, `version`, `answer`, `laid` (the commit with which it lies in the copy, empty when it does not fit onto the game any more), `on` |
| `model.named` | `tools/versions.py` | the person gave a model a name of their own, in the dashboard's room for models. Only theirs counts (C19), and the last | `model`, `name` (empty: its old name again) |
| `question.closed` | `tools/question.py` | `close`: the studio has acted on the answer, or, with `--take-back`, needs none any more | `question`, `outcome`, `not_done` when their click could not be carried out |
| `story.changed` | `tools/story.py` | the person changed one thing in the story of their game (C3) | `what` (the change), `moment` (its name), `before`, `after` (both as sentences; for a moment that changed its place, where that was) |
| `story.taken` | `tools/story.py` | the person took another way for the story (C3) | `draft`, `differs` (each moment that is `new`, `changed`, `moved` or `gone`) |
| `style.taken` | `tools/star.py` | the person chose how their whole game looks (C3) | `style`, `picture` (empty: the game itself as they saw it in this style), `was`, `answer`, `sign` (a fingerprint of `Assets/STYLE.txt` and the pictures of the star, which C7 holds them against), `later` (the views that were still being drawn) |
| `style.drawn` | `tools/star.py` | the rest of the views of a star is drawn and laid beside it: the person had taken it before | `style`, `of` (the fingerprint of the star as they took it), `sign` (as it is now), `later` (what is still missing) |
| `pulse.heavier` | `tools/weight.py` | a measuring of the studio's has found a number grown by half or more (C11) | `piece`, `numbers` (each with `what`, `before`, `now`, `piece`, `at`, `where`, `tick`) |
| `pulse.mending` | `tools/weight.py` | `mend` wrote the ticket for what is too heavy (C11). The same number gets another one only when it has grown anew | `numbers` (each with what it was) |
| `pulse.for` | `tools/weight.py` | the person said what a game shall run well on (C19) | `for`, `was`, `answer` (the question, when they said it there) |
| `story.drawn` | `tools/story.py` | `add`: the studio filled in what it knows of a moment | `moment`, `added` |
| `pulse.measured` | `tools/pulse.py` | somebody played, or the studio measured the game after a landing | `by` (`play`, `studio`), `fps`, `low`, `cpu`, `gpu`, `memory`, `draws`, `triangles`, `real_card`, `busy`, `disk`, `grows` (when it was looked at) |
| `wish.made` | `tools/wish.py` | the person told the studio something unasked (C19) | `wish`, `kind` (`wish`, `new-game`, `played`, `story`, `model`, `picture`), `text`, `title`, `about`, with a picture also `shows`: which moment of the game is to be seen on it |
| `wish.taken` | `tools/wish.py` | `take`: what becomes of it. The newest counts | `wish`, `answer` |
| `plans.set` | `tools/running.py` | the person decided for all games whether a run begins with a plan before their yes to it (C19). The last one counts, and without one it asks first | `at_once` (true or false) |
| `wishes.set` | `tools/running.py` | the same for what they wish in their own words: whether it goes into work without a second yes | `at_once` (true or false) |
| `awake.set` | `tools/running.py` | the person decided whether a run keeps the computer awake (C19). The last one counts, and without one it does | `how` (`on`, `off`, `on-battery`) |
| `studio.fault` | `tools/studio_events.py` | `fault`: something is wrong in the studio itself, and a piece of a game waits for a newer one. The page shows it until then | `aside` (the sentence for the person), `why`, `about`, `studio` (the print of its programs and its news, by which a newer one is known) |
| `calls.set` | `tools/running.py` | the person decided whether the studio calls them when there is something to play or to answer, when it has nothing left to do, or when it stands, on their phone too (C19). The last one counts, and without one the phone is called | `on` (true or false) |
| `quiet.set` | `tools/running.py` | the person decided whether it leaves them alone between 10 pm and 8 am (C19). The last one counts, and without one it does not | `on` (true or false) |
| `photos.set` | `tools/running.py` | the person decided whether the studio fetches photographs of real materials for the looks that are as real as it gets (C19, `tools/photos.py`). The last one counts, and without one it does not | `on` (true or false) |
| `numbers.set` | `tools/running.py` | the person decided whether a game shows how it runs while they play it from the page (C19). The last one counts, and without one it does not | `on` (true or false) |
| `studio.updated` | `tools/newer.py` | the person brought a newer studio in (C19) | `from`, `to` (the commits before and after it), `newest` (the one that came) |
| `bug.reported` | `.claude/skills/bug/SKILL.md` | a bug bundle came in | `bundle` |
| `bug.reproduced` | `.claude/agents/qa.md` | a test fails because of it | `bundle` |
| `bug.fixed` | `.claude/skills/build/SKILL.md` | the fix is in the game | |
| `note` | `.claude/skills/playtest/SKILL.md`, `.claude/agents/reviewer.md`, `.claude/agents/designer.md`, `tools/worktree.py` | what the person said while playing, the reviewer's verdict (`control` is `C6`), a copy that `remove` took away, work that `create --from-main` gave up, a look at the game that found nothing to suggest, a change in the story that was followed up, a game with no story to be told (`tools/whats_next.py` names these lines), anything else worth keeping | of a no: `findings`, its words for the builder, and from QA `open`, what it had not looked at yet (`tools/worktree.py points` prints both); from the second look on also `small`, what keeps nobody from playing, and `unkept`, the promises that are not wholly kept for it, and both can stand in an approve too; from `remove`: `path`, `branch`, `commits`; from `create`: `branch`, `commits`; of a change in the story: `until`, the time of the last one that was followed |

A game's map begins with `map.created` (written by new_game.py after `project.created`, or by the first
mark in a game that has no `game-map.json`).

The types without a tool of their own are written with
`python tools/studio_events.py emit --type <type> --summary "..." --project <slug>`, with `--set <field>=<text>` for each
field of `data`. It refuses `project.created`, `ticket.verified`, what begins with `style.`, `story.` or `model.`, a gate without a game or a name that it knows, and a decision at a gate
that is not the person's (C19). An agent is the actor of what it writes, whatever `--actor` says.

### Not kept, in `.studio/trace.jsonl`

| Type | Written by | When | `data` |
|------|------------|------|--------|
| `tool.used` | `hooks/emit_event.py` | after a tool call, also one that failed or was refused. C14 counts the builder's. A call that C14 itself refused leaves none, nor does one that was cut off with Esc | `session_id`, `tool_name`, `file_path`, `agent_id`, `agent_type`, `failed`, `tool_use_id`, `wrote`: the files that it wrote in a ticket's copy, from the folder of the copy on, as far as `hooks/shell_guard.py` can read a command, with `*` for what nobody knows before it runs |
| `agent.started` | `hooks/emit_event.py` | an agent begins | `session_id`, `hook_event`, `agent_id`, `agent_type` |
| `agent.stopped` | `hooks/emit_event.py` | an agent ends or is stopped, or the conversation ends its turn | `session_id`, `hook_event`, `agent_id`, `agent_type` |
| `check.run` | `tools/checks.py`, `.claude/skills/verify-template/SKILL.md` | one line for each check of a run | `game_dir`, `run` (the same for every line of one run), `controls` (what that run was asked for) |
| `control.blocked` | `hooks/protect_tests.py`, `hooks/shell_guard.py`, `hooks/budget_guard.py`, `hooks/keep_going.py`, `tools/studio_events.py`, `tools/new_game.py`, `tools/ticket.py`, `tools/worktree.py`, `tools/godot_run.py`, `tools/request.py`, `tools/experiment.py`, `tools/game_map.py`, `tools/question.py`, `tools/wish.py`, `tools/newer.py`, `tools/story.py`, `tools/star.py`, `tools/versions.py`, `tools/weight.py` | a control said no | what was refused, for example `tool_name`, `file_path`, `command`, `agent_id`; `left_undone` when nobody answered in Claude Code's own window |

A `blocked` event also carries `data.studio_role` when `STUDIO_ROLE` was set to something that is no role.

### What is worked out from it

`python tools/studio_events.py state` prints the state that the log gives: tickets, gates, checks, open bugs,
what waits for the person. A ticket's title and stage come from its file, and at a gate only the person's
decision counts. Checks and agents are known only on the computer where they ran. The dashboard reads more, also the
games' own files (`tools/studio_view.py`), and `data.run` tells it which checks belong together. Its news comes from
both: the log says when something happened, and the files whether it still is so.

| Route of `dashboard/server.py` | What it does |
|------|------|
| `GET /api/studio` | everything the page shows; whether an update of the studio has written this server or its page anew since it was started (`current`, `page`); what the studio does next (`next`); the game's window (`playing`); the finished program that was asked for last (`program`); whether there is a screen to open one on (`screen`); what a newer studio has (`newer`), whether the studio waits for the yes to a plan, and which questions about one it does not wait for (`plans`), whether this computer is kept awake, and when it slept (`awake`), the photographs of real materials: whether they are switched on, how many are there, and what is wrong (`photos`), the last call to somebody who is not at the page (`call`), the games for which the studio has nothing left to do while nothing waits for the person (`idle`), since when this server runs (`started`), and how the newer one stands that is to take its place (`new_page`). Of each game in `games` also its look: the star (`star`), its own moments in other styles and whether the person can wish to see it as real as it gets (`styles`), and how a game that began before there were styles gets them (`to_styles`). Of each open question beside it, so that its card stays the one that it is: which of its pictures are still to come (`coming[<question>]`), and how quickly its looks run on this computer (`speeds[<question>]`, from `tools/speed.py`) |
| `GET /api/state` | the state from the log, without tool calls older than six hours |
| `GET /api/events` | the last lines of the log, without the same calls |
| `GET /api/picture` | with `?project=<slug>`: the game's `.studio/look.png`, and with `&film=1` its `.studio/film.webp`. With `&sketch=1` those of its first sketch, out of its copy, and with `&making=T-0001` the newest picture in the copy of a piece that is being made or has stopped on the way (`seen_in` of `tools/studio_view.py`: its `look.png`, or one of `.studio/walk/` or `.studio/moments/`). With `&moment=<id>` the picture of a moment of its story. With `&style=<picture>-<style>-<view>` a picture of it in a style, and with `&star=whole` its star (`tools/styles.py`). With `&slow=1` the slowest moment of the measuring that the card tells of, drawn from its recording when somebody asks for it first: until it is there the answer is 202 |
| `GET /api/story` | with `?project=<slug>&draft=story-1a`: a way the story could go, in the shape of `games[].story` of `GET /api/studio`, and of each moment whether it is new, different, moved or gone |
| `GET /api/draft` | with `?project=<slug>&name=a`: how the game may look, `<game>/docs/drafts/<name>.svg`, only when `tools/drafts.py` finds nothing wrong with it. Opened by itself it runs nothing and loads nothing |
| `GET /api/pulse` | with `?project=<slug>`: how the game runs. `card` (`tools/pulse.py`), `may` and `kinds` (what a game may take, `catalog/pulse.json`), `slow` (whether the slowest moment can be drawn), and `live` while a person plays it, else null: `ran`, `seconds` (the last two minutes) and `now` (the words for the last second). With `&live=1` that alone, and the page asks for it once a second |
| `GET /api/models` | with `?project=<slug>`: what the game is made of, its `.studio/models/models.json` (`tools/models.py`), and with each model the `version.json` of its versions |
| `GET /api/pointed` | with `?project=<slug>&wish=<W-id>`: the picture at which the person pointed, with their numbers on it |
| `GET /api/model` | with `?project=<slug>&id=hanne&version=1a&what=turn`: one file of a model, the sheet with all its sides (`what=turn`), how it stands and moves (`what=poses`) or its sound (`what=sound`). Without a `version` it is the one in the game |
| `GET /api/shelf` | what a game can have, in groups: of each thing its name, what one gets, a wish in plain words, and the address of its picture (`catalog/shelf.json`, `tools/shelf.py`). With `?project=<slug>` only what fits that game and its kit, and with each thing whether it is in the game already |
| `GET /api/styles` | every style of which there is an example, with its name, what one sees in it, and the addresses of the studio's own example in it: the whole, the evening, near. Three that lie far apart come first, and the realistic one is among them |
| `POST /api/gate` | the person's own click at a gate (C19), with a note of at most 5,000 characters. A yes first marks the parts done that the card names (C28) |
| `POST /api/request` | the person's own yes or no to a request (C25), with a no a `reason` of at most 5,000 characters when they gave one |
| `POST /api/answer` | their answer to a question (C19): `question`, `answers`, `seen`. With the yes to a plan also `at_once`: from then on the studio waits for none |
| `POST /api/wish` | what they tell the studio unasked (C19): `project` (empty or `studio` for no game), `text`, `kind`, `title`, `about`. Gives back `wish`, its id. About a model also `pins` and `picture`: the spots that they have marked, whose words go into the text, and the side that they saw with the numbers on it, at most 400 KB. About a picture of the game (`kind`: `picture`, `about`: `picture now`, `picture T-0003`, `picture draft` or `picture story/<moment>`) the same, with `at`, when it was made, and `second`, how far its film had come |
| `POST /api/models` | `project`: makes the pictures of what the game is made of, in the background (`tools/models.py show`). With `id` and `name` instead: the person gives that model a name of their own, and an empty one takes it back (`tools/versions.py`) |
| `POST /api/styles` | `project`, `do`. With `ask` a game that began before there were styles asks the person whether it shall get them (`tools/older.py ask`). With `show` it draws moments of the game itself in other styles, in the background (`tools/styles.py again`). With `take` and `style` the person takes one of those that they have seen: it is the star of their game from then on |
| `POST /api/wait` | the person waits for a picture of an open question that is still being drawn (`tools/styles.py`): `question`, `look` (scene-comic is the scene as a comic). It is drawn next, and nothing is decided |
| `POST /api/pulse` | what the game shall run well on (C19, `tools/weight.py` `runs_on`): `project`, `for` (`laptop`, `computer` or `gaming`). It goes into the game's `game.json` |
| `POST /api/story` | one change of theirs in the story of a game (C3, through `tools/story.py`): `project`, `sign` (that of the story that they saw), `do`, `moment` and what the change needs. Gives back `moment`, the one that it is about now |
| `POST /api/experiment` | their yes to the plan of an experiment, their pick, or that it is given up (C27): `project`, `experiment`, `decision` (`approve`, `decide`, `abandon`), `choice`, `reason`, `seen` |
| `POST /api/run` | holds the studio or lets it go on, or says whether it waits for the yes to a plan, and to a wish in their own words, whether it keeps the computer awake, whether a game shows its numbers while they play, whether they are called, and at night, and whether photographs are fetched for a game as real as it gets: `do` (`pause`, `go-on`, `plans-at-once`, `plans-ask-first`, `wishes-at-once`, `wishes-ask-first`, `awake-on`, `awake-off`, `awake-on-battery`, `numbers-on`, `numbers-off`, `calls-on`, `calls-off`, `quiet-on`, `quiet-off`, `photos-on`, `photos-off`) |
| `POST /api/program` | makes a finished program out of the game, for this kind of computer: `project` (`tools/program.py`) |
| `POST /api/newer` | brings a newer studio in (C19, `tools/newer.py`): `seen`, the commit that the page told of. Then a new server takes the place of this one, when it has shown that it can work |
| `POST /api/play` | opens the game's window on this computer: `project`, `variant` (empty, or such as `E-0001/a`). With `numbers` true the board with what it measures of itself is open from the beginning (`STUDIO_BOARD`). With `sketch` true that of its first sketch, out of its copy (`tools/sketch.py`) |

The routes for a gate, a request, a question and an experiment want `seen`, the fingerprint of what the person read. When it says
something else by now, nothing is decided. A `POST` that goes well is answered with `ok` true, one that a tool refuses with 409
and the `reason`, one with a wrong body with 400 and the `error`. A page from anywhere else gets no answer from `/api/`,
and a `POST` that names no page (no `Origin`), as `curl` or a script sends it, gets 403: a click comes from the page.

## The life of a ticket

A ticket is a file, `<game>/tickets/T-0001.md`. Its first lines say `id`, `title`, `stage`, `spec_ref`,
`request_ref`, `kind`, and when they apply `experiment_ref`, `part`, `whole`, `left_of` and `given_up`. Below them stand Acceptance criteria,
Out of scope and Evidence, and in one that landed without all that it promised also Still to come. The kind says how the work is proved: `code`, `sim-test`, `godot-test`, `playtest`, or `tuning`
for the pick of an experiment. The ticket of a request holds up to three outcomes that a machine can test. Each has a line
of its own that names its test, and the kind is `godot-test` as soon as one of them needs Godot. The kind `sketch` is the first sketch of a
game (`tools/sketch.py new`), which never lands. The kind `look` makes new versions of one model (`tools/models.py begin`): it changes only
`Assets/Game` and `Assets/Art`, has no tests of its own, goes from `building` to `review` when the person has taken a version, and is given up when they
leave the model as it is.

| Stage | What it means | How it goes on |
|-------|---------------|----------------|
| `backlog` | written down | the tech lead: `python tools/ticket.py move --project-dir <game> T-0001 ready`, refused while Acceptance criteria or Out of scope is empty, or while it promises more than 10 things, a line once for each 40 words, or says more than 400 words (C1). One that no cut makes smaller without breaking the game goes on with the tech lead's `--whole "<why>"`, which writes `whole:` into it. What an older studio had in `ready` or further goes on as it is |
| `ready` | may be built | `python tools/worktree.py create --project-dir <game> T-0001` makes its copy (C12) |
| `building` | in the copy QA writes tests that fail, then the builder makes them pass | both save with `python tools/worktree.py save --project-dir <game> T-0001 -m "..."` |
| `review` | handed over by the builder. A reviewer who knows nothing of it yet reads the change, and QA begins at the same time | QA moves it to `qa` |
| `qa` | QA holds the change against the ticket, while the reviewer still reads | back to `building` as soon as one of them says no, or yes: `python tools/worktree.py verify --project-dir <game> T-0001`, which runs every check first and takes minutes. After the first no only what has to be right before somebody plays is one: what is small goes with the yes, in `--small` and `--unkept` |
| `done` | in the game | `python tools/worktree.py land --project-dir <game> T-0001` leads here |
| `blocked` | cannot go on, and the person hears why | back to where it was, or left as it is. Only the person gives it up: `python tools/ticket.py move --project-dir <game> T-0001 blocked --given-up` writes `given_up: yes` into it. It is no open work then, until the person has it moved on: every move of an agent is refused (C12) |

What QA and the reviewer call small from the second look on holds no ticket back. `studio_events.py emit` refuses a no that has only such points, and says the line
of the yes for them. When the ticket lands, they come word for word into a ticket of their own, `What was left over in <title>`, with `left_of: T-0001` in its first lines. It is
in `ready` at once, for it is in the plan that the person has said yes to, and it is built before all that have not begun. A promise of the ticket that is not wholly kept for
them moves there unticked, and `## Still to come` in the ticket says what it lacks. Such a ticket leaves nothing over itself, and each other one a single one at a time: until that
is done, everything that is found is mended first.

`/build <game> T-0001` takes a ticket from `ready` to `done`. The person is not asked in between. The builder moves a
ticket only to `building`, `review` and `blocked` (C12). The stage and `given_up` are kept in the game's own folder. A copy
can show older ones, and the checks there go by the game's.

`land` lets one ticket in at a time. By who saved what, it works out what the tests and the design should be after the
landing, and stops when something else would come into the game (C3, C5), however it got into the copy. It also stops at a
commit that is not this ticket's. Then it brings the newest state of the game into the copy, runs the checks on exactly what
will land, and only then moves the game forward, sets the ticket to `done` and takes the copy away. C7, C8 and C9 do not run
a second time when they passed at the yes, with Godot, and nothing that they read has changed since: every file of the game is
the same, but for the texts in `tickets/`, `docs/`, `requests/`, `experiments/` and `game-map.json`, and so are the files right
in the folders above the game, the studio's own tools, Godot and .NET. The answer and the log say so. The checks see every other
ticket in the stage that it has in the game itself, and this one already as `done`. `verify` and `land` stop while
the studio itself, or the tests or the code of the game itself, hold a change that is not committed (C3). When that is
the pick of an experiment, their answer holds the two lines that commit it. Where the ticket and the game changed the
same lines it stops, and nothing has changed: `update` marks the places in the copy, and after they are solved and saved
QA looks again. `update --put-back` takes the marks away again. In the lists of tests, `Assets/Tests/BootTest.cs`,
`SimTests/Tests.cs` and those of a place or part beside them, there is nothing to solve where one of the two has only added whole tests, beside what the other one has
added, changed or taken away at the same place: both stay, one after the other, and the commit and the answer name the file.
It is checked like any other landing, and QA's yes holds as after any merge without something to solve. Where both have
changed a line there, or have added a test of the same name or lines inside the same test, `qa` solves it as before. Without
Godot on this computer a ticket lands only with `--without-godot`, and the log says so.

`verify` runs every check on what is saved, and writes the yes down only when all pass. Other tickets are saved, verified and
landed meanwhile. A yes holds for what was saved when it was given. Whatever is saved later needs a new one, and so does a
ticket that was sent back.

`list` shows the copies there are. `remove` takes one away, and refuses while something in it is not saved
or has not landed, unless the person has given the ticket up. `create` goes on from the branch `ticket/<slug>-T-0001` where it is still there. When the log knows
of work that was saved on another computer and is not here, it makes nothing and gives the line that brings it.
`create --from-main` does without that work, also when the copy is there already, when the person says that it is
gone or not wanted any more.

`create T-0002 --after T-0001` makes the copy from the newest save of T-0001, as soon as QA has saved the tests of that one, so that
the next tests are written meanwhile. When T-0001 is handed over, or its builder has saved "the rules are green", `update T-0002` brings its
code, and runs the new tests of the rules, which nobody has seen fail until then: it names those that pass already, and what nobody has looked
at. Then T-0002 is built, reviewed and looked at. It gets no yes and does not land before T-0001 has landed and `update` has brought the game
into it, which then names the files that a reviewer has to read again. Three tickets at most stand in such a line.

A `sketch` is something to play before there is a plan. `create` lays `templates/sketch/` over the game in its copy, and takes out what
`AWAY.txt` there names. Before anything is written there `python tools/sketch.py town <the game in the copy>` puts a small town in the place of its dot and stars (`templates/town/`).
`python tools/sketch.py try <the game in the copy>` lets three stand-ins play its rules and records a round. The
builder hands it on in `review`, and `done` means here that it is there to be played. That is refused while something in the copy is not
saved, or no picture of it lies there; its film may come later. `update`, `verify` and `land` refuse it, and no other ticket begins on it. `remove` takes the
copy of one that is done, and its branch stays. The real game grows out of it: into the copy of the first ticket that builds something `create`
lays what the sketch has (`tools/grow.py`), rules, view, pictures and words under the game's own names, with its stand-in for the tests. On another computer `python tools/carry.py fetch` makes the copy of one that is in `review` or
`done`, until it was taken away somewhere. Its pictures, which no commit of the game holds, go along on a branch of their own.

Two kinds need no copy. For a `tuning` ticket QA runs `python tools/experiment.py apply` in the game itself. A
`playtest` ticket is the person's own work: it is done when they have played and say so.

## Ids

| Looks like | What it is |
|------------|------------|
| `T-0001` | a ticket |
| `R-0001` | a request |
| `E-0001`, `E-0001/a` | an experiment, and one of its variants |
| `Q-` and six signs | a question on the dashboard |
| `W-` and six signs | what the person told the studio unasked |
| `ticket/<slug>-T-0001` | the git branch of a ticket's copy |
| `look/<slug>-T-0001` | a branch on GitHub alone, with the picture and the film of a sketch. `tools/carry.py` makes it, and nobody merges it |

## The environment variables

| Name | Who sets it | What it does |
|------|-------------|--------------|
| `GODOT_BIN` | you, only to use another Godot than the one that `tools/setup_computer.py` has fetched | the path of its .NET build, which goes before every other one. On Windows the file whose name ends in `_console.exe`. `none` stands for a computer without Godot |
| `STUDIO_ROLE` | nobody, as a rule. The guards know an agent by its name | holds a whole session to one role. A word that is no role counts as `builder` |
| `STUDIO_TICKET` | with `STUDIO_ROLE` | the ticket this session works on |
| `STUDIO_PROJECT` | nobody, as a rule | the slug that events are written under, in place of the one in `game.json` |
| `STUDIO_ROOT` | tests, and the pretend studio | the studio's folder. Without it: the nearest folder above with a `studio.json`, else the studio the tool lies in |
| `STUDIO_EVENTS` | tests, and the pretend studio | the file of the kept log. Without `STUDIO_TRACE` it takes both logs |
| `STUDIO_TRACE` | tests, and the pretend studio | the file of the trace |
| `STUDIO_GOES_ON` | `tools/goes_on.py` | the folder of the run that this program belongs to |
| `STUDIO_PULSE` | `tools/godot_run.py` (`play`), `tools/pulse.py` | the file into which the game writes each second how it runs (`Assets/Game/Pulse.cs`), and beside it, when its window is closed, `<the same name>.tape.json`, the recording with the slowest moment |
| `STUDIO_BOARD` | the dashboard, for a game that it starts | `1`: the board that F1 shows is there from the beginning |
| `STUDIO_STYLE` | `tools/styles.py` (`again`), for the pictures in which the person compares | the style in which the game draws itself this once (`Assets/Game/Kit/Style.cs`), in place of the one in its `Assets/STYLE.txt` |
| `STUDIO_CARD` | tests | the name of a graphics card that is pretended, so that `tools/godot_styles.cs` and `tools/godot_picture.gd` time the looks also where the processor draws. What they say then means nothing |
| `STUDIO_PHOTOS_FROM` | tests | where `tools/photos.py` fetches the photographs from, in place of polyhaven.com: only an address on this very computer, `http://127.0.0.1:<port>`. No agent may set it (C19) |
| `CLAUDE_PROJECT_DIR` | Claude Code | the folder it was started in; `.claude/settings.json` finds the hooks with it |
| `CLAUDECODE`, `CLAUDE_CODE_SESSION_ID` | Claude Code | tell the tools that Claude Code runs them, and whether this session has guards (C12, C19). `dashboard/server.py` forgets them at its start, and the first three above with them: a click is the person's |
| `CLAUDE_PID` | Claude Code | its process: what waits in the background for a conversation ends when that is gone |
| `CLAUDE_CODE_REMOTE` | Claude Code | `true` in the cloud: there is no screen, and what is not pushed is lost |
| `AI_AGENT` | Claude Code | its version, which `tools/setup_computer.py` looks at |
| what other makers' agents set | those agents | `OTHER_AGENTS` in `tools/factory_common.py`: the guards do not run for them, so the tools refuse them what they refuse a session without guards |
| `PATH`, `PATHEXT`, `DISPLAY`, `WAYLAND_DISPLAY`, `XDG_CURRENT_DESKTOP` | the computer | where the tools find `git` and `dotnet`, which endings Windows gives a program, and on Linux whether there is a screen and which desktop is to be asked to stay awake |
| `NoDefaultCurrentDirectoryInExePath` | `tools/factory_common.py` | keeps Windows from taking a `dotnet.cmd` that lies in the game's folder for dotnet. Python 3.11 does not know it |
| `SystemRoot` | Windows | the folder of Windows. `tools/photos.py` looks there for the system's own curl, and takes one that another program has brought along only when there is none |

An agent's name reaches a studio tool as `--as <role>` or `--as <role>/T-0001`, straight behind the tool's name.
`hooks/shell_guard.py` writes that into the command and `tools/factory_common.py` takes it out again. Nobody types it.
A program that loads the tools itself, or a script that names them, gets `STUDIO_ROLE=<role> STUDIO_TICKET=<ticket>` in front.
