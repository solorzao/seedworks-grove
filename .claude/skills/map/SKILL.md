---
description: Show the parts a small game needs, the state of each, and one suggested next step (C28, C16; P6)
argument-hint: [game folder] [tailor | <a part, in your own words>]
---
Show the game map: $ARGUMENTS

Use the `walk-the-map` skill. With no argument, or only a game folder, show the whole map
with the one suggested next part, and ask one question. `tailor` suggests an answer for every
part nobody has decided yet, in one list with one question. Anything else is the person's own
words about one part: find the part they mean and say which one you took it to be.

Stop when the person has what they came for, or wherever they stop answering. Do not change
code or tickets, and never write `game-map.json` by hand. Mark a part needed, not
needed, decide later, done or reopened only from the human's own clear sentence about that
part in this conversation, or their yes to a list that names it; never decide for them and never infer a mark. In a run (`/run-studio`)
that word is their answer to a question on the page: see "Instead of asking" there. Never mark in the
turn in which you worked out which part they meant: say the part's title and what you will
record, and wait for a plain yes. A bare yes to
a question that offered more than one answer changes nothing: ask which they mean. A remark
is not a request to change a mark. "Start that" is
not a request: ask one opening question, and the human's answer is the request's words; then
follow `.claude/skills/request/SKILL.md` with those words. A part that is answered in a document
is answered in the human's own words. Say where the file is. Open it, or put their own
answers into it unedited, only when they ask. Never compose it. Tell the human what was
marked, that any mark can be changed later by saying so, which part is suggested next, and
that `/map` shows the map again at any time.
