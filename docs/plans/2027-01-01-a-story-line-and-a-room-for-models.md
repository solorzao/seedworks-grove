# A story line, and a room for models

Two wishes of the person who owns this studio, from 1 January 2027:

> There should be a visual way to track the main elements of the story, like a timeline with branches, so that the user can analyze the story
> progression and choose to change parts of it.

> A model module would be great to give feedback on specific models and assets, then iterate on them.

Both belong on the page of a game, for somebody who does not program. In both the way is the same: see it, say what should be different, see two or
three ways in which it could be, take one, and it goes into the game. Each round takes minutes. This page holds the names and shapes that several
builders rely on. Who changes one changes it here.

## 1. The story line

### 1.1 What the person gets

A game with a story shows it on its page as a road, in rows as one reads, over the whole width of the page, so that all of it is seen at one look. On a
phone it runs from top to bottom. Each moment stands on the road with its picture, its name and who is in it. Where the choice of the one who plays
leads apart, the road parts and comes together again. What is done in any order runs side by side in one frame. What one can miss hangs on a dotted
line below the moment where one finds it. The places of the game are tinted stretches behind it. The road itself says how it feels: in the colour of
the feeling, and the stronger, the broader and the higher. One sees what is in the game already, what is being built and what is only planned, and
after how many minutes somebody who played came to each moment.

A click on a moment opens it: its picture, what happens, what is said in it in the game's own words, what it makes one wonder and where that is
answered, where it leads. There the person changes the story. They write it as they want it, and it stands there at once. Or they say what they miss
and press "Show me other ways": the studio draws two or three ways in which the story could go, each as a small line of its own in which what is new,
changed and gone is marked, and a click takes one. What is in the game already and is different now becomes work for the studio.

Below the line stands what the studio notices in it, in one sentence each: a question that nobody ever answers, a choice after which all goes on the
same, somebody who is seen once and never again, three minutes in which nothing new happens, a great moment that is no stronger than the one before.

A game without a story, such as a small game of skill, has no such line, and nobody asks for one.

### 1.2 The file

`docs/story.txt` of the game, in the words of the head of `tools/story.py`. That head is the one place where the form is described. The file is read by
the person too: no numbers of files, no names of the code but behind `Reached:` and `Piece:`.

The `tech-lead` writes it together with the plan, from the story that the person has chosen, before they say yes to the plan, and it stands on the card
of the plan. A story that exists already, in a game that was begun earlier, gets its line from the `tech-lead` as soon as the studio comes to it.

- What happens (the words, the names, the feelings, the order, the ways) is the person's. Once they have seen it, it changes only with their click, or
  with their words in the conversation: through `tools/story.py`, which writes down that it was they (C3, C19).
- What the studio adds goes through the tool as well and needs nobody's yes: `Talk:`, `Reached:`, `Piece:`, `Picture:`.

### 1.3 `tools/story.py`

- `read(text)` gives the story laid out; `of(game_dir)` the one of a game; `seen(game_dir, tickets)` what the page shows (1.4).
- `changed(text, what)` gives the file with one change and every other line sign by sign as it was. `what["do"]` is one of
  `say` (moment, name, text, who, feels, strong, `says`: the words on the way that leads to it, `ways`: those on each way from here: those that are given), `after` (moment, name, text: a new one behind it), `way` (moment, says, name, text:
  a way of its own from here; where the line did not part before, the way that was there stays the other one, and `other` says what one does to take it, "Simply go on" without it), `out` (moment; its ways go with it, and
  the line closes), `earlier` and `later` (moment: changes places with its neighbour on its line), `put` (moment, and `before` or `behind` another one of the same way:
  all others stay in their places, so it may come into another place of the game. `in`: a place in which nothing happens now, to put it back there).
- `change(game_dir, what, sign)` does it in the file of a game, in the person's name, with its event; `sign` is the one that they saw. It raises `story.Refused` with a
  sentence for the person, also when the story has changed since, and gives None when nothing is different. `take(game_dir, "story-1a", answer)` is the same for a draft.
- `may_write(game_dir)` says why the `tech-lead` may not write the file by hand any more. None: it may, until the yes to the plan or the person's first change.
- `differs(old, new)` gives `{id: "new" | "changed" | "gone" | "moved"}`.
- `notices(story)` gives `[{"says": one sentence, "about": [ids]}]`, the weightiest first, seven at most.
- On the command line: `show <game> [<draft>]` (the line in words, with what is noticed), `check <game> [<draft>]` (exit 1 and the lines that are
  wrong), `add <game> "<moment>" --piece T-0003 | --reached "stage = 3" | --talk "<heading>" | --picture place-2`, `take <game> story-1a --answer Q-...`,
  `change <game> <file.json> [--answer Q-...]`, `play <game>` (1.6).
- A draft is a whole story of its own, `docs/drafts/story-1a.txt`, `story-1b.txt`: the number of the round and a letter.
- Events: `story.changed` (the person: `data` = {"what": the change, "moment": its name, "before", "after": the sentences}), `story.taken` (the person:
  {"draft", "differs"}), `story.drawn` (the studio added to it: {"moment", "added"}).

### 1.4 What the page is given

`games[].story` of `GET /api/studio`, `null` without a story:

    {"title", "about",
     "places":  [{"name", "from", "to"}],                                         columns, from 0
     "moments": [{"id", "name", "text", "place", "who": [], "feels", "strong", "asks": [], "answers": [], "great", "end",
                  "x": column, "y": row (0 is the line, less is above it, halves happen), "deep": 0 on the line itself, 1 on a way of it, 2 on a way of that,
                  "way": the same for all that lie on one way, "" on the line, "ways": [{"says", "to": "" without a moment of its own}],
                  "picture": "place-2" or "", "shot": time of its picture out of the game or "", "minute": 3.4 or null,
                  "piece": "T-0003" or "", "state": "planned" | "building" | "there",
                  "said": [{"name": a heading of Talk.txt, "lines": [{"who", "how", "says"}]}]}],
     "lines":   [{"from", "to", "kind": "next" | "one" | "all" | "beside" | "jump", "says": what leads there}],
     "threads": [{"asks", "from", "to": "" when nobody answers it}],
     "notices": [{"says", "about": [ids]}],
     "size":    {"across", "up", "down"},
     "last":    the moment that the person has changed last, or "",
     "sign":    a fingerprint of the file, "wrong": [[line, sentence]], "amiss": [{"in": the name of the moment, "says"}], the same for the person}

`GET /api/story?project=<slug>&draft=story-1a` gives a draft in the same shape, and each of its moments has `mark`: "", "new", "changed" or "moved". What is gone
stands there too, with `mark` "gone", in the column where it was and on a row that is free. A moment without a `Piece:` is "there" when the studio has come to it while it played. `GET /api/picture?project=<slug>&moment=<id>` is the picture of a moment (1.6).

### 1.5 What a click does

- `POST /api/story {"project", "sign", "do", "moment", ...}` makes one change (1.3) at once, in the person's name, and answers `{"ok": true, "moment": id}`: the
  new one, or the new name of this one. What is refused is a 409 with a sentence in `reason`, as with the other routes, such as when the file has changed since they saw it.
- `POST /api/wish {"project", "kind": "story", "about": "story <id>" or "", "text"}` is "Show me other ways".
- In a question a choice may be a way the story could go: `"story": "docs/drafts/story-1a.txt"` with `"decides": ["take-story story-1a"]`. The page draws its
  line on the card. `answer` takes it.
- An address with a question behind it (`/api/story?project=`, `/api/models?project=`) is only read, by agents too. A click goes to the bare address, and with a question
  behind it the dashboard takes none.
- `take` counts only while the draft and the story are what they saw when they clicked, whether the click does it or somebody types it with `--answer`.
- After any of these the studio wakes, and `tools/whats_next.py` names what follows: three ways to be drawn (the `designer`), or what the change means
  for the plan and the tickets (the `tech-lead`). What nobody has built yet costs nothing more. What is in the game becomes a ticket.

### 1.6 When one comes to a moment

`python tools/story.py play <game>` (`tools/reached.py`) lets the game be played by its own rules, by its stand-in and by each walk in `tests/walks/`, and looks after
every tick whether the `Reached:` of a moment has become true. It writes `.studio/story/played.json` ({"<id>": tick}, and null for a moment that was looked for and that
nobody came to; what has no `Reached:`, or one that cannot be understood, does not stand there) and the picture of each moment that was reached, `.studio/story/<id>.webp`,
640 wide and under 60 KB, a good second later and before the next moment or the next words, in one start of Godot for each recording. The recording that comes to most moments tells of all that
it comes to, and the others of what is left, so the minutes follow each other as they did for one who played. Only what would look different is drawn anew.
After a landing the studio does that by itself, in the background. A moment that is in the game and that nobody has reached is named among what the studio notices.
`Reached:` is written when the moment is built: before that its names do not stand in the state.

## 2. The room for models

### 2.1 What the person gets

On the page of a game, "What it is made of": its people, animals, buildings and things, its drawings, its sounds and tunes, each with a picture out of
the game itself. A click opens one, large. One turns it with the mouse, a finger or the arrow keys, sees how somebody stands, walks, is glad or sad, and
plays a sound. Where something bothers them they click on the very spot: a numbered pin with room for a few words. Below is room for everything else, and
"Make new versions". Until somebody opens the whole shelf it shows two rows, and with them whatever waits for a choice. Minutes later two or three new versions stand beside the one that is in the game, each can be turned, and the same spot can be
compared. They take one, or say what should still be different, and the next round goes on from the one they like best. What they take goes into the
game as a piece of work with its checks. Every version stays and can be taken later.

### 2.2 `tools/models.py`

- `list <game> [--json]` says what the game is made of. `show <game> [<id> ...]` makes the pictures that are missing or out of date. Both start the real
  game in a copy, as the other tools do, and change nothing in it.
- In three dimensions a model is what the game's own files put into its `Space`, found while the game runs: its name is that of the field, of who is
  `Called` so, or of the call, and the place in the code is kept, for that is what has to be changed. What the same line makes many times counts once.
  When these look different, as five houses do, each look is a model of its own, six at most: the first says how many there are (`kinds`), the others whose kind they are (`like`).
  It is called what one sees: `CatOnTheWell` is "Well", `Houses` that five houses come from is "House", and of two drawings of one name the later has what its file says beyond it.
  A name that says nothing gets what the file says too (`far-mill` is "Far mill"), a piece of the kit its own word (a `Post` is a "Street lamp"), and two cats their colours. What the person
  calls it goes before all of these.
- In two dimensions it is a family of drawings in `Assets/Art`, whose names begin alike (`fox-body`, `fox-tail`), as the game puts them together.
- Sounds and tunes are those of `godot_run.py sounds`. Their ids begin with `sound-` and `tune-`, and their `from` is the name that they have in the code.
- It works in a game that began before there was this tool, and it asks nothing of the game's own files.
- What one steers comes first, then whoever has a name, then the animals, then the rest. Each is there as soon as it is made. After eight minutes the
  game ends by itself, and `show` begins it anew for what is missing, until all is there. Whoever ends `show` on its way loses nothing.
- 60 things in three dimensions at most: `more` says how many there are beyond them.
- A copy of a ticket has no played round of its own, for git keeps none. It plays that of its game while the rules are the same, so that it finds what comes late too.
- The list is out of date as well when `tools/models.py` itself has changed. Pictures are made anew only for what looks different.
- A game in which nothing of this is found, for it paints everything with plain shapes, has no models, and `why` says so in one sentence for the person.

It writes `.studio/models/models.json` and the pictures beside it:

    {"made": time, "of": a fingerprint of the game that this list is of, "why": "" or why there is nothing at all, for the person, "more": how many things are not in it,
     "models": [{"id": "hanne", "name": "Hanne", "kind": "people" | "animals" | "buildings" | "things" | "drawings" | "sounds" | "music",
                 "from": "Assets/Game/HarbourView.cs:321", "count": 1, "size": "1.5 m tall" or "",
                 "kinds": 5, "like": "" or the id of the first of them, "tint": the colour of most of it, such as "f4efe6", or "",
                 "turn":  {"steps": 24, "across": 6, "wide": 480, "high": 480} or null,      hanne/turn.webp, a sheet of all sides, the front first
                 "poses": {"names": ["stands", "walks", "glad"], "across": 4, "wide": 360, "high": 480} or null,      hanne/poses.webp
                 "sound": {"seconds": 1.2} or null,                                          sound-hop/sound.wav
                 "print": a fingerprint of how it looks or sounds, "of": that of the game whose pictures these are}]}

While all three are null there is no picture yet. Where `of` is not that of the list, the pictures are those of the game as it was, until the new ones come.

A version lies in `.studio/models/<id>/<round><letter>/` with the same files and `version.json` {"says": what is different, "from": "" or "1a", "ticket": "T-0012"}.

### 2.3 What the page is given

`games[].models` of `GET /api/studio`: `{"made": time or "", "making": true while the pictures are being made, "trouble": what the tool said when they could not be made, or "",
"why": in a sentence, why nothing can be shown one by one, only then, "more": how many things are not in it,
"models": [{"id", "name", "kind", "count", "print", "versions": ["1a", "1b"], "taken": "1a" or "", "there": the version that is in the game or "",
"anew": true while the one they took has to be made once more, "like", "kinds", "named": true when the name is the person's, "state": "" | "asked" | "making" | "choose"}]}`, `null` for a game that is not built yet. `GET /api/models?project=<slug>` gives `models.json` whole, with the
`version.json` of each version. `GET /api/model?project=<slug>&id=hanne&version=1a&what=turn` (or `poses`, `sound`) gives one file, `version` empty for the one in the game.

### 2.4 What a click does

- `POST /api/models {"project"}` makes the pictures, in the background. With `"id"` and `"name"` the person calls that model something else, everywhere in the studio, and an empty name gives the old one back.
- `POST /api/wish {"project", "kind": "model", "about": "model hanne/1a" or "model hanne", "text", "pins": [{"step": 5, "x": 0.43, "y": 0.2, "says"}], "picture"}`. `x` and `y` are
  parts of the picture, and a pin on a pose has `pose`, its name, instead of `step`. What they say of each pin goes into the text of the wish, a line for each:
  "Pin 1: a smaller hat". `picture` is the side with the numbered pins on it, or each side that has one beside the other, drawn by the page, as a data URL of a
  PNG, WebP or JPEG of at most 400 KB. The server lays it into `.studio/models/<id>/notes/<W-id>.webp`, `.png` or `.jpg`, so that the agent sees what they saw.
- On each large picture of the game, and on a moment of the story, "Point at something" gives the same pins: `{"kind": "picture", "about": "picture now" (or "picture T-0003" of the
  album, "picture draft", "picture story/<moment>"), "text", "pins": [{"x", "y", "says"}], "picture", "at": when it was made, "second": how far its film had come}`. The server lays the
  picture into `.studio/pointed/<W-id>.webp` and writes into the wish which moment of the game it `shows`.
  The page shows the picture again beside the words (`GET /api/pointed?project=<slug>&wish=W-...`, and `seen` says of a wish whether there is one). A ticket that names the wish, or is
  of the request it became, shows the picture with what the numbers mean, for the builder and for QA.
  It is a wish about the game, and when all of it is about the look of one
  model, `models.py begin <game> hanne --wish W-...` takes it as well.
- "I want this one after all", at a version that was not taken, is the same wish with these words and no pins.
- In a question a choice may be a version: `"model": "hanne/1a"` with `"decides": ["take-model hanne/1a"]`. The page shows it turning on the card, beside the one in the game.

### 2.5 How versions are made

- `python tools/models.py begin <game> hanne --wish W-...` makes a ticket of the kind `look` with the person's words, their pins and where the code of the model stands, and
  its copy, and answers the wish. No tests are written first: it changes how something looks, and no rule. Nobody can save or land anything in it outside `Assets/Game` and
  `Assets/Art`.
- The `builder` changes the model in that copy and saves each version with `python tools/models.py keep <copy> hanne a --says "a smaller hat, pushed back"`. That makes its
  pictures, or takes those of `show` when nothing has changed since, keeps the change as a commit on the ticket's branch, which the next commit takes back, and puts the copy
  back to where the round began, so that the next version begins there too. `--from 1a` lays an earlier one there for the next. A version with which the game does not begin is
  not kept.
- `python tools/models.py ask <game> hanne` shows the person the two or three versions of the newest round on one card, and "Leave it as it is". With `1a` behind it, those.
- The click lays that version into the copy by itself (`decides`: `take-model hanne/1a`), and the ticket stands in `review`: the reviewer, QA's yes with all checks, once, and
  the landing. An agent cannot do it, and the studio by itself only for the version that the answer names.
  Before that the ticket gets no yes and does not land, whoever moved it on. A choice that takes a version shows it: `decides` alone is refused.
- Words beside a click take nothing. They are the next round, in the same copy, from the version that was clicked: `begin <game> hanne --answer Q-...`. What they say in the
  room while a round is open is the next round too. Once one is on its way into the game, it waits until that has landed.
- When it has landed, its pictures stand in the room as the one in the game at once, and `ask` offers it no more. One that the builder had to make once more gets its
  pictures with the next `show`.
- "Leave it as it is" gives the ticket up, and its copy goes. Its versions stay: `ask <game> hanne 1a` offers one later, and the click lays it onto the game as it is by then.
  When that does not go, the ticket stays in `building`, and the builder makes that version once more.
- `model.begun`, `model.kept` and `model.taken` in the log are the truth about rounds and versions. `.studio/models/hanne/1a/` has the pictures and `version.json`, for the page.

## 3. What holds for both

- The person's own words and clicks are written down as theirs, and no agent can do in their name what is theirs (C3, C19). An agent that calls `take` or `change` is
  refused, unless the answer on the page says it.
- Nothing is lost: every change stands in the log, and the file is in git.
- On a phone and on a wide screen, with the keyboard alone, and for somebody who cannot see the picture: each moment and each model is a button with its name.
- Pictures are made by the game itself in Godot and never drawn to look like it. What could not be made says so in words.
- The page stays quick: what is large is fetched when it is looked at.
