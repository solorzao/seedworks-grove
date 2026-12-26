# What the tool says

The lines of the tool, what each means and what to do. `SKILL.md` beside this file says when to look here.

| Tool output | Meaning | Do |
|---|---|---|
| `controls: needed` / `saved-progress: not needed` / `menus: decide later` | the mark was recorded | tell the person in one clause |
| `reason: it's a weekend toy` | the person's words as they arrived | hold them against what they said: see "Their words in a command" |
| `controls: no change` | the mark was already that | say that nothing changed |
| `idea: done for the concept stage` / `idea: reopened` | the done mark was recorded, or removed | tell the person, with the stage's title in place of its id |
| `idea: already done for the concept stage` | it was already marked done for that stage | say so |
| `gate decision recorded: approve` (also `reject`, `kill`) under a stage's title in `show` | the person already made that stage's decision at its gate | say it in plain words beside the stage's title; do not tell them again that an approved stage is ready for its decision (see "The end of a stage") |
| `note: no finished work is labelled with this part` (after a done line) | the part was called done with no finished work recorded for it | nothing to do; it is the person's call |
| `NOTE controls: this counts, but it is not in the event log: ...` | the mark is recorded; only the studio's log has no line about it | tell the person in one sentence, with the reason |
| `Where the answer goes: docs/concept.md, heading "Hook". ...` (from `show` with a part) | the file and the heading for the person's answer. It does not say that something is written there | read the file |
| `Work may be missing here, because this cannot be read:` and under it `- requests/R-0002.json: not valid JSON: ...` or `- tickets/T-0001.md: it does not begin with a line ---, its fields and a second line ---` | nobody can tell which part that file is about, or whether its work is open. No part can be marked done meanwhile | tell the person, with the map, which request or work item it is and what is wrong. When they say so, put the file right as its line says, or take its last good version back from git: see "A damaged file" |
| ``STOP 'sound' is not a part of the game map. `show` lists the parts.`` | wrong id | use the id in brackets on the `show` line of the part they meant |
| `STOP --reason must say why the game does not need it` | a no without a reason | ask for the reason; never invent one |
| `STOP menus was not changed: --reason holds text that cannot be saved as UTF-8: ...` | the reason reached the tool with half a character in it (a damaged emoji or accent) | nothing was recorded; run the same command again with the reason typed afresh |
| `STOP controls was not changed: another command is changing game-map.json; nothing was written, so run this one again` | two commands that change the map ran at the same moment and this one waited too long for its turn | nothing was recorded; run the same command again. Marks run one after the other never meet this |
| `STOP controls was not changed: cannot lock game-map.json: [Errno 13] Permission denied: '...game-map.json.lock'` (any error after `cannot lock game-map.json:`) / `STOP controls was not changed: cannot write game-map.json: ...` | the lock file beside the game's map could not be opened, or the map itself could not be written: something else is in its place, it is read-only, the disk is full, or the game's folder takes no new file | nothing was recorded, and running it again will not help: tell the person what the line says and which file it names |
| `STOP ... is not a game folder (no game.json)` / `STOP ... is not a directory, so it cannot be a game` | the wrong folder | look for the game again: see "Before you say anything", step 1 |
| `STOP ... lies in the copy of T-0001, and the game map is kept in the game's own folder: ...` | the folder is a copy that was made for one work item and goes when that is finished; a mark made there would go with it | use the folder that the line names |
| `STOP ...game.json cannot be used: not valid JSON: ...` / `STOP ...game.json cannot be used: it has no "slug", the short name of the game` | the file that says which game this is is damaged, so nobody could tell whose map this is | tell the person. When they say so, take its last good version back from git: see "A damaged file" |
| `STOP idea is not marked done, so there is nothing to reopen` | there is no done mark to remove | tell the person the part's state |
| `BLOCKED [C28] ... menus is not marked as needed (it is "decide later"); mark it needed first` (also `"not needed"`) | only a needed part can be done | ask whether the game needs it first |
| `BLOCKED [C28] ... controls still has open work (R-0001); finish it or close it first` (more than one id is listed with commas) | a request or work item for this part is not finished | tell the person which, in plain words; it can be marked when that work is finished or set aside, and only on the person's word: an unfinished request (`status` `draft`) as in "Any other part", step 1, a ticket as `.claude/skills/build/SKILL.md` says ("The person gives a ticket up") |
| `BLOCKED [C28] ... controls cannot be marked done now: there may be open work on it in what cannot be read (requests/R-0002.json); put that right first, ...` | the file could hold open work on this very part | as for `Work may be missing here` above; then ask again whether the part is done |
| `BLOCKED [C28] ... idea is marked done for the concept stage; reopen it before changing whether the game needs it` | a done part cannot be set to not needed or to decide later | ask whether they want to reopen it |
| `BLOCKED [C28] ... The mark on controls is for the person alone, and here the role 'qa' asks. ...` (from the studio's guard: `BLOCKED [C28] ... only the person says which parts a game needs and which of them are done. ...`) | an agent with a job of its own ran this command | stop, and end your work with what you advise and why; the map is walked in the person's own conversation |
| `BLOCKED [C28] ... The mark on controls is for the person alone, and nobody can tell here whether the person asks or an agent: ...` | the studio's guards do not run in this session, so the tool takes no mark from it | do what the line says helps, once. If the same line comes again, tell the person that nothing was recorded, and give them the ways that are left: a new session in the studio's own folder (in the cloud: with this one repository and no other), or they type the command themselves, in a terminal outside Claude Code, in the studio's folder. Write it out for them. The dashboard shows the map and marks nothing |
| `BLOCKED [C3] ... role 'builder' may not edit game-map.json (...). Only the person marks a part of the map; ask the human.` | the builder ran this command, or this whole session is held to the builder's rules because `STUDIO_ROLE` is set, to `builder` or to a word that is no role (the end of the line then says so) | stop. The builder never walks the map. In the person's own conversation tell them that nothing can be marked here, and that a session started without `STUDIO_ROLE` can |
| `STOP this game's map cannot be used: game-map.json: part 'sound': is not a part of the studio map; once the person says so, delete this entry, or rename it to the part's new id (python tools/game_map.py affected lists every one)` | the studio's list no longer has a part this game still names: it was removed or renamed there | tell the person in plain words which entry it is, and ask: "Shall I take it out, or give it the part's new name?" Then do what they named: see "A damaged file". `python tools/game_map.py affected` lists every game and record that still names such a part |
| `STOP the studio's game map cannot be used: ...` / any other `STOP this game's map cannot be used: ...` | one of the two files is broken; the line says where | see "A damaged file" |
| `PROBLEM ...` lines from `python tools/game_map.py check --project-dir <game>`, or `game map ok (...)` | what the studio's check C28 would report | tell the person what the line says. A mark is changed with the commands above; a field that is wrong is put right as "A damaged file" says |

**A damaged file.** You put it right, here in the conversation and on the person's word. No agent
with a job of its own may write in a game's map or in a request, and the person need not open a
file. This is the one time that you write in `game-map.json` by hand: where `/map` says never, it
means the marks. Say in plain words which file it is, what is wrong with it and what you would do,
and wait for their yes. Then, with the file's path in place of `<file>`:

- The line names one field that is wrong, or one place where a sign is missing or too many: change
  that and nothing else. Where it leaves open what belongs there, ask the person; never guess it.
- The line says that git could not put two versions together: `git checkout --ours -- <file>`
  takes one of them, and `git show :3:<file>` shows the other one.
- Anything else, or git knows no such versions: `git log --oneline -- <file>` lists the
  versions, newest first, and `git checkout <version> -- <file>` takes one. Take the newest
  one that can be read. If there is none, tell the person so and change nothing.

When you took a version of `game-map.json` from git, marks are missing now: those that only the
other version has, and those made after the version you took. The log still has them
(`log/events.jsonl`, the later lines of this game with `map.marked`, `map.done` or
`map.reopened`). Name each of these parts to the person with what was recorded, one part per
message, and record it again on their yes. Then save: see "After a mark, a walk or a stop".
