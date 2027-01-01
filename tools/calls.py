"""What is worth a call to somebody who is not at the page: something new can be played, or everything waits for their answer.

Control: C16 (event log, read side).  Principles: P5 (everything leaves evidence), P6 (it decides nothing).

    look(view, now, rests)   is there something new to call them for, and was the last call an hour ago? Then that is the last call from now on
    last()                   that call, for the page, which shows it as a message of the browser
    to_send(view, now)       its words for the phone, once, for the conversation that runs the studio (tools/whats_next.py prints them)
    answered(said)           what Claude Code's tool for such messages has answered (hooks/emit_event.py)

Worth a call are: the sketch, the first piece of the real game, a new place or more to play, the great moment and the finished game, and that the studio
can do nothing more without them. A piece that only makes something better is none. Each is called out once in the life of a game, and two calls lie an hour
apart: what came in between is said together in the next one. What is there when somebody looks for the first time was never missed, so that is no call.

It stands in .studio/calls.json, for it holds for this computer alone:
  known   the names of all that was called out, or was there before
  last    {"id", "at", "text", "keys": what it was about, "game", "card": the one that waits, as "<kind>/<game>/<id>", "" when there is something to play}
  sent    the id of the last call that the conversation has read
  phone   why the last message did not reach their phone, in the tool's own words, "" when it did or none was sent

Python stdlib only.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402
import map_schema  # noqa: E402
import records  # noqa: E402
import running  # noqa: E402
import studio_view  # noqa: E402
import whats_next  # noqa: E402

APART = 3600   # seconds between two calls
KNOWN = 2000   # so many names are kept
LONGEST = 190  # characters: a phone shows no more
# What Claude Code calls it, and how its tool says it
WHY = {"no_transport": "Remote Control inactive", "config": "mobile push is disabled in /config"}


def file():
    return running.home() / "calls.json"


def _read():
    """What stands there, None when there is nothing yet. Raises OSError while another program has it."""
    found, _, wrong = records.read_json(file())
    if isinstance(wrong, OSError) and not isinstance(wrong, FileNotFoundError):
        raise wrong
    return found if isinstance(found, dict) else None


def _write(now):
    file().parent.mkdir(parents=True, exist_ok=True)
    records.write_atomic(file(), (json.dumps(now, indent=1, ensure_ascii=False) + "\n").encode("utf-8", "backslashreplace"), own_temp=True)


def _great(folder, done):
    """Is the great moment of its story in the game: is the piece done that builds it?"""
    for tid in done:
        text = records.split_front_matter(records.read_text(folder / "tickets" / (tid + ".md")))[1]
        if "great moment" in records.section_text(text, "Acceptance criteria").lower():
            return True
    return False


def to_play(view):
    """[(name, game, its words)] of all that can be played by now, in each game that which says the most first."""
    found = []
    for game in studio_view.list_games(fc.load_studio_json())[0]:
        slug, folder, state = game["slug"], game["dir"], view["game"].get(game["slug"])
        if not folder or not state or state["stopped"]:
            continue
        real = [t for t in state["tickets"]["list"] if t["kind"] not in whats_next.NO_WORK]
        done, told = {t["id"] for t in real if t["stage"] == "done"}, []
        if any(w["kind"] == "gate" and w["id"] == map_schema.STAGES[-1] for w in view["waiting"] if w["game"] == slug):
            told.append(("finished", "the finished game can be played now."))
        if done:
            told.append(("first", "the first piece of the real game can be played now."))
        try:
            if _great(folder, done):
                told.append(("great", "its great moment can be played now."))
            names = whats_next.drafts.places(folder)
            for n, its in sorted(whats_next.of_places(folder, real).items(), reverse=True):
                if its <= done and 1 < n <= len(names):
                    told.append(("place %d" % n, whats_next._short(whats_next._in_line([names[n - 1]]), 70) + " can be played now."))
        except (OSError, ValueError):  # a file of it is being exchanged: the next look finds it whole
            pass
        for request in sorted({t["request_ref"] for t in real if t["request_ref"] and whats_next.OF_PLACES in re.split(r"[\s,]+", t["part"])}, reverse=True):
            if {t["id"] for t in real if t["request_ref"] == request} <= done:
                told.append(("more " + request, "there is more to play now."))
        told += [("sketch " + t["id"], "the sketch can be played now.") for t in reversed(state["tickets"]["list"]) if t["kind"] == whats_next.SKETCH and t["stage"] == "done"]
        found += [("%s %s" % (slug, name), slug, "%s: %s" % (whats_next._short(game["title"], 50), words)) for name, words in told]
    return found


def waits(view, now, rests):
    """What the studio can only go on with when they have answered: [(name, the item)], [] while anything else goes on, or they hold the studio."""
    run = view.get("run") or {}
    if now or not rests or run.get("paused") or any(not a["quiet"] for a in view["working"]):
        return []
    return [(" ".join(("waits", w["kind"], w["game"], w["id"], w["ts"])), w) for w in view["waiting"]]


def _in_words(new_play, waiting):
    """One sentence for each game with something new, and one when all waits."""
    said = list({slug: text for _, slug, text in reversed(new_play)}.values())[::-1]
    if waiting:
        games, one = {w["game"] for _, w in waiting}, waiting[0][1]
        whose = whats_next._short(one["title"], 50) + ": " if len(games) == 1 and one["game"] != "studio" and not said else ""
        ask = ' "%s"' % whats_next._short(one["text"].removeprefix(one["title"] + ": "), 90) if len(waiting) == 1 and one["kind"] == "question" and not said else ""
        said.append(whose + ("the studio" if whose else "The studio") + " can only go on when you have answered" + (":" + ask if ask else "."))
    return whats_next._short(" ".join(said), LONGEST)


def look(view, now, rests):
    """Write down a call when one is due. now: what the studio can go on with (whats_next.items). rests: has the conversation ended its turn? Raises OSError."""
    play, waiting = to_play(view), waits(view, now, rests)
    names = [name for name, *_ in play + waiting]

    def due(here):
        return here is None or any(name not in here["known"] for name in names) and not 0 <= running.age((here["last"] or {}).get("at")) < APART
    if not due(_sound(_read())):
        return
    file().parent.mkdir(parents=True, exist_ok=True)
    with records.locked(file()):
        here = _sound(_read())
        if not due(here):
            return
        if here is None:
            return _write({"known": names, "last": None, "sent": "", "phone": ""})
        new, asks = [one for one in play if one[0] not in here["known"]], [w for name, w in waiting if name not in here["known"]]
        keys, at = [name for name in names if name not in here["known"]], fc._now()
        here["last"] = {"id": at, "at": at, "text": _in_words(new, waiting if asks else []), "keys": keys, "game": new[0][1] if new else asks[0]["game"],
                        "card": "" if new else "/".join(asks[0][key] for key in ("kind", "game", "id"))}
        here["known"] = [*here["known"], *keys][-KNOWN:]
        _write(here)


def _sound(here):
    """What stands there with every part that it has to have. A damaged one counts as none: then nothing old is called out anew."""
    if here is None or not isinstance(here.get("known"), list):
        return None
    last = here.get("last")
    return {"known": here["known"], "last": last if isinstance(last, dict) and all(isinstance(last.get(k), str) for k in ("id", "at", "text", "game", "card")) else None,
            "sent": str(here.get("sent") or ""), "phone": str(here.get("phone") or "")}


def last():
    """For the page: {"id", "text", "game", "card"} of the last call, and `phone`. Never raises."""
    try:
        here = _sound(_read()) or {}
    except OSError:
        here = {}
    one = here.get("last") or {}
    return {**{key: studio_view._text(one.get(key), 300) for key in ("id", "text", "game", "card")}, "phone": studio_view._text(here.get("phone"), 120)}


def to_send(view, now):
    """The words of the last call, when the conversation has not read them yet, it is not older than an hour, and it still is so; else ""."""
    here = _sound(_read())
    one = (here or {}).get("last")
    if not one or here["sent"] == one["id"] or not 0 <= running.age(one["at"]) < APART:
        return ""
    with records.locked(file()):
        here = _sound(_read())
        if not here or here["sent"] == one["id"]:
            return ""
        _write(dict(here, sent=one["id"]))
    still = {name for name, *_ in to_play(view) + waits(view, now, True)}
    return one["text"] if still & set(one.get("keys") or []) else ""


def answered(said):
    """Claude Code's tool for messages has answered: note why nothing reached the phone. said: its answer, in its own form or in words. Raises OSError."""
    if isinstance(said, dict) and isinstance(said.get("pushSent"), bool):
        code = str(said.get("disabledReason") or "")
        why = "" if said["pushSent"] else next((words for name, words in WHY.items() if name in code), code)
    else:
        words = said if isinstance(said, str) else json.dumps(said, ensure_ascii=False)
        why = next((known for known in WHY.values() if known in words), "")
    if why == "user_present":  # they sit there, so nothing had to be sent
        return
    file().parent.mkdir(parents=True, exist_ok=True)
    with records.locked(file()):
        here = _sound(_read())
        if here and here["phone"] != why:
            _write(dict(here, phone=why))
