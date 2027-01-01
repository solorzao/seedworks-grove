# Example: the first map of a falling-blocks game

The conversation is written by hand to show its shape. The commands and their output are
from a real run of `tools/game_map.py` and `tools/request.py` on 2027-01-01 against a game
scaffolded from the template at `games/block-drop`, in the studio's own folder.

Setup: `games/block-drop`, scaffolded from the template a minute ago and committed. Every part
of the map is undecided. The person has never made a game. The studio runs on their own
computer, not in a cloud session.

## Before the first message

```
python tools/game_map.py show --project-dir games/block-drop
```

```
Game map for block-drop

Decide what the game is
  -> decide later         The idea in two lines, and who it is for (idea)
     decide later         What the player does over and over (core-loop)
     decide later         How a round ends and how the player knows how well they did (win-lose-score)
     decide later         How big it is and what it is played on (size-and-platform)
     decide later         Signs to stop if it is not working (kill-criteria)

One short path through the game that you can really play, start to finish
     decide later         Controls that feel right (controls)
     decide later         The thing the player does over and over, working on screen (core-loop-playable)
     decide later         One complete round: a start, an end, and a way to play again (one-round)
     decide later         What the player must be able to read while playing (on-screen-info)
     decide later         A first look and a few sounds, chosen with care (placeholder-look-and-sound)

A whole game, rough
     decide later         Enough different things to do (more-to-play)
     decide later         A new player understands what to do in the first minute (first-minute)
     decide later         The game gets harder the longer you last (difficulty)
     decide later         Screens around the game: start, pause, end and settings (menus)
     decide later         The game reacts when something important happens (action-feedback)
     decide later         The real look: one style and things that move (real-look)
     decide later         Music and sound effects (music-and-sound)
     decide later         The game remembers things after you close it (saved-progress)

Finished and ready to give to other people
     decide later         New players try the game while you watch (fresh-player-check)
     decide later         Runs smoothly on the slowest computer you want to support (performance)
     decide later         Settings that let more people play: keys, text size, loudness, shaking and flashing (accessibility-basics)
     decide later         A copy of the game other people can install, with a version number and credits (installable-build)
     decide later         Known problems written down (known-problems)

In the game already, as in every new one. Nobody is asked for it, and no ticket builds it:
- controls: A gamepad works as well as the arrow keys, the space bar and Enter.
- one-round: Escape holds the game still at any time, and from there a new round begins or the game closes.
- placeholder-look-and-sound: The studio makes the sounds itself, and M turns them off and on.
- first-minute: Whoever presses Escape can read there what each key does.
- menus: Escape pauses: go on, begin again, how loud the sounds and the music are, the whole screen, close the game. M turns the sound off and on, F11 is the whole screen. The game also pauses by itself when its window is left. Nothing has to be built, unless you want more.
- music-and-sound: The studio makes the sounds and a tune for your game itself. The sounds and the music each have their own loudness in the pause.
- saved-progress: What was set in the pause is there again the next time, and so is the best score when the game counts one. A game that takes longer than a few minutes can also go on exactly where it was closed: the studio switches that on with one line. Nothing has to be built, unless you want more.
- accessibility-basics: The sounds and the music each have their own loudness in the pause, and a gamepad works as well as the keys.
- installable-build: Each finished program gets its version, an icon and a page to read by itself: how to start it, its keys, and how to remove it. The pause shows the version, and who made the game once you have given a name.
- known-problems: The list goes along with each finished program by itself, in the page to read.

Suggested next: The idea in two lines, and who it is for (idea)
Nobody has said yet whether this game needs it.
```

The skill also reads `catalog/game-map.json` for the words, the stages and each part's text.

## The conversation

**Skill:** Here is the map for Block Drop: 23 parts in four stages. A stage is one of the
four steps a game goes through, and each ends with a decision that only you make.

*(the four stage titles, each followed by its parts as `<title>: decide later`, with `->`
in front of "The idea in two lines, and who it is for")*

"Decide later" means nobody has said yet whether this game needs it.

Every new game has something already: Escape pauses it, M turns the sound off, and a gamepad works.

Suggested next: **the idea in two lines, and who it is for**. *(the part's `what`, one
sentence.)* It is the first part in order that nobody has decided yet. It is only a
suggestion; you can pick any other part. Shall we start with that, or would you rather look
at another part?

**Person:** start that

**Skill:** **The idea in two lines, and who it is for.** *(the part's `what` and `why`,
three sentences.)* Every game needs this one. Shall I put it on your list: yes, or decide
later?

**Person:** yes

```
python tools/game_map.py mark --project-dir games/block-drop idea needed
```

```
idea: needed
```

**Skill:** Recorded as needed. This part is not built, it is written. It goes in your
concept note, the one-page note that holds your answers for the first stage. The file is in
your game's folder, which is in the studio's folder: `games/block-drop/docs/concept.md`. In
it, the line `## Hook` is a heading, and your answer goes under that line. *(the part's
`enough`, two sentences.)* You do not have to find the file yourself: I can open it for you,
or write your answers into it word for word. Will you write it yourself, shall I open the
file for you, or shall I ask you a few questions and write your answers in? Say "I will write
it", "open it" or "ask me". Say "ask me everything" for the questions of this whole stage in one
message.

**Person:** later. first go through which parts I need. it's a falling blocks game for my kids

**Skill:** **The idea in two lines, and who it is for** waits for you; come back to it with
/map. For the other parts you get one list and one question. Nothing is recorded before you
answer, and every mark can be changed later.

I suggest: needed *(the titles of sixteen parts, each under the title of its stage)*

I suggest: decide later *(the titles of six parts, each with half a sentence on what it hangs on,
such as "The game remembers things after you close it: only if you want a best score kept")*

Shall I record it like this? Say yes, or tell me what to change. Say "one by one" if you want to
hear about each part first.

**Person:** one by one, I don't know what half of them are

**Skill:** One part at a time then, one stage at a time. "Decide later" is a normal answer, and you
can stop at any point: what you answered by then is kept, and the rest is asked about next time.
**What the player does over and over.** *(what, why.)* Every game needs this one. Shall I put it on
your list: yes, or decide later?

**Person:** yes, it needs that

```
python tools/game_map.py mark --project-dir games/block-drop core-loop needed
```

```
core-loop: needed
```

**Skill:** Recorded as needed. **How a round ends and how the player knows how well they
did.** *(...)* Does your game need this: yes, no, or decide later?

**Person:** yes

*(`mark ... win-lose-score needed` prints `win-lose-score: needed`)*

**Skill:** Recorded as needed. **How big it is and what it is played on.** *(...)* Every game
needs this one. Shall I put it on your list: yes, or decide later?

**Person:** hmm, probably? whatever you think

**Skill:** That stays undecided; you can say yes or no to it at any time. **Signs to stop if
it is not working.** *(...)* Does your game need this: yes, no, or decide later?

**Person:** no. it's a weekend toy for my kids, we stop when they get bored of it

```
python tools/game_map.py mark --project-dir games/block-drop kill-criteria not-needed --reason ' it'\''s a weekend toy for my kids, we stop when they get bored of it'
```

```
kill-criteria: not needed
reason: it's a weekend toy for my kids, we stop when they get bored of it
```

```
git add games/block-drop/game-map.json log/events.jsonl
git commit -m "block-drop: game map, the first stage"
```

**Skill:** Recorded as not needed, with your reason. That is the first stage, and it is saved:
three parts needed, one not needed, one still undecided. Go on to the next stage's parts, or stop
here?

**Person:** go on

**Skill:** **Controls that feel right.** *(...)* Does your game need this: yes, no, or decide
later?

**Person:** yes we need that. just mark the rest however you think, you decide

```
python tools/game_map.py mark --project-dir games/block-drop controls needed
```

```
controls: needed
```

**Skill:** **Controls that feel right** is recorded as needed. The rest I cannot mark for you: only you know the
game you want, so each one waits for your own yes or no. Shall I keep asking one at a time,
or stop here?

**Person:** stop there. start the controls one

```
git add games/block-drop/game-map.json log/events.jsonl
git commit -m "block-drop: game map, the controls are needed"
```

**Skill:** Stopped, and what you decided is saved. Eighteen parts are still undecided and will
be asked about next time. **Controls that feel right.** *(the part's `what`, one sentence.)* In
your own words, what should the controls be like in your game? If you are not sure, say so and
I will ask easier questions.

**Person:** the piece should slide left and right when I hold the arrow keys and fall faster when I hold down

```
python tools/request.py facts --project-dir games/block-drop
python tools/request.py new --project-dir games/block-drop --ask ' the piece should slide left and right when I hold the arrow keys and fall faster when I hold down' --part controls
```

```
{
  "engine": "godot",
  "editor_version": "4.8.0",
  "renderer": "forward_plus",
  "has_scene_objects": false
}
R-0001
```

From here the `refine-request` skill leads. It asks the part's starter questions first,
skipping the ones the answer above already settles, one per message.

**Person:** that's enough for today

```
git add games/block-drop/requests/R-0001.json log/events.jsonl
git commit -m "block-drop: R-0001 begun"
```

**Skill:** Stopping here. Everything you decided today is saved. Your request for **Controls
that feel right** is not finished yet. It is kept as R-0001; say `/request R-0001` to carry on.
On the map, **Controls that feel right** now shows as in progress. Nothing else changed. Next on
the map is **The idea in two lines, and who it is for**. Type /map at any time to see the map
and carry on.

## What the tool wrote

`games/block-drop/game-map.json`, the six parts that were asked about (the other seventeen
are unchanged):

```json
{
  "map_version": 1,
  "parts": {
    "idea": {
      "needed": "yes",
      "reason": "",
      "done": null
    },
    "core-loop": {
      "needed": "yes",
      "reason": "",
      "done": null
    },
    "win-lose-score": {
      "needed": "yes",
      "reason": "",
      "done": null
    },
    "size-and-platform": {
      "needed": "later",
      "reason": "",
      "done": null
    },
    "kill-criteria": {
      "needed": "no",
      "reason": "it's a weekend toy for my kids, we stop when they get bored of it",
      "done": null
    },
    "controls": {
      "needed": "yes",
      "reason": "",
      "done": null
    }
  }
}
```

Events after the scaffold's `map.created`, in order: `map.marked` for idea, core-loop, win-lose-score, kill-criteria and
controls; `request.created` for R-0001 with `data.part` "controls". No `map.done`.

## What to notice

- "Start that" on an undecided part led to one question about whether the game needs it. It
  marked nothing by itself.
- Every mark followed a question that named one part by its title, so the answer was about
  that part. Had the person said "we don't need saving" out of nowhere, the skill would
  first have said which part it took that to be and what it would record, and waited for a
  plain yes.
- The list came first. A plain yes to it would have marked its sixteen parts at once, because the
  person had seen every title. No part was suggested as not needed: that takes a reason of theirs.
- A part every game needs was still asked about, with its own question, and was marked only
  on the person's yes.
- The walk went one stage at a time and stopped when the person said so. The eighteen parts
  not marked stayed "decide later".
- "hmm, probably? whatever you think" marked nothing. The part stayed undecided and the walk
  moved on without asking twice.
- The reason for "not needed" is the person's sentence with only the "no." left out.
- "you decide" marked nothing. The clear yes in the same message, about the part just asked,
  did count.
- "start the controls one" was not used as the request's words. The skill said what the
  part is in one sentence and asked one opening question. The answer to it went into
  `--ask` unedited, with `--part controls`.
- The idea is answered in a document. The skill said where the file is, what a heading is,
  and that it can open the file or write the person's answers in. Its question named its
  three answers. The person asked for neither, so the skill did not touch the file.
- The marks were committed when the walk was over, and the unfinished request when the person
  stopped. Only then did the skill call anything saved. In a cloud session it would also have
  asked whether it may push.
- When the person stopped the walk, the skill said how many parts were still undecided. The
  person had already picked the next part in the same message, so the skill went to it.
- The last message names the way back: the unfinished request, and /map for the whole map.
- No part's id and no stage's id was ever shown to the person. The file name
  `docs/concept.md` and the words "concept note" are not stage ids.
