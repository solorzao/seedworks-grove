"""What is worth a call to somebody who is not at the page: something new can be played, everything waits for their answer, the studio has nothing
left to do, or it stands.

Control: C16 (event log, read side).  Principles: P5 (everything leaves evidence), P6 (it decides nothing).

    look(view, now, rests)   is there something new to call them for, and was the last call an hour ago? Then that is the last call from now on
    last()                   that call, for the page, which shows it as a message of the browser
    to_send(view, now)       its words for the phone, once, for the conversation that runs the studio (tools/whats_next.py prints them)
    rings(view, now)         has that conversation ended its turn before it could read the last call? Then its bell wakes it, once for each call
    begins()                 a run begins: whatever kept the last message from the phone may be over
    answered(said)           what Claude Code's tool for such messages has answered (hooks/emit_event.py)

Worth a call are: the sketch, the first piece of the real game, a new place or more to play, the great moment and the finished game, and that the
studio can do nothing more without them. A piece that only makes something better is none. Each is called out once in the life of a game, and two
calls lie an hour apart: what came in between goes along with the next one, which names of each game what says the most. That all waits is said
once, until they have been there and decided something: another question in the same night changes nothing for them. What is there when somebody
looks for the first time was never missed, so that is no call.

The studio stands (`stands`) when Claude Code waits for a yes in its window, when a turn has ended with an error, and when nothing is heard of it
any more. That is said once for each such time, when it has lasted for a while, and at most once in an hour, whatever else was called out in that
hour. Most of these reach only the browser: what would send the message to the phone is what stands.

Nothing is left to do (`idle`) when the run rests, its list is empty, nothing waits for them, and neither an agent nor a program in the background is
at work. After five minutes that is called out as a stand is, once for each such rest. A rest is over when they decide something or a piece goes on:
that its bell has woken the conversation for this very call makes no new one. What is stopped is named then, for it is what they can do something about.

They can say that they want no calls at all, or none between 10 pm and 8 am by the clock of this computer (tools/running.py). What comes up in the
night is called out at eight.

It stands in .studio/calls.json, for it holds for this computer alone:
  known   the names of all that was called out, or was there before
  last    {"id", "at", "text", "keys": what it was about, "game", "card": the one that waits, as "<kind>/<game>/<id>", "" when one can play}
  waited  when they were told last that all waits for them
  stand   {"name", "since"}: how the studio stands just now, or that it has nothing left to do, and since when that was seen. {} while it goes on
  stood   when they were told last that it stands
  sent    the id of the last call that the conversation has read, and rung: of the last one that its bell rang for
  phone   why the last message did not reach their phone, in the tool's own words, "" when it did or none was sent

Python stdlib only.
"""
import datetime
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
LASTS = 120    # seconds that the studio has to stand before it is worth one: by then somebody has answered, or the computer is awake again
TRIES = 1800   # so long it has to go on failing with an error that often passes by itself
EMPTY = 300    # so long the studio has to have nothing left to do: they may just be typing what comes next
NIGHT, MORNING = 22, 8  # by the clock of this computer
TO_TYPE = "type /run-studio in the window of Claude Code"
ASKS = {"Bash": "run a command", "PowerShell": "run a command", "Edit": "change a file", "Write": "write a file",
        "WebFetch": "read a page of the internet", "WebSearch": "search the internet"}
LONGEST = 190  # characters: a phone shows no more
# Why a piece does not go on (studio_view._making, `stopped`), as the page says it (whyStopped in dashboard/static/index.html)
WHY_STOPPED = {"steps": "it needs more work than a piece may take", "other": "something is in its way"}
# A word in what Claude Code calls it, and how its tool says it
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
        for r in state["requests"]["list"]:
            its = {t["id"] for t in real if t["request_ref"] == r["id"]}
            if its and its <= done and any(whats_next.OF_PLACES in re.split(r"[\s,]+", t["part"]) for t in real if t["id"] in its):
                told.append(("more " + r["id"], 'there is more to play now: "%s"' % whats_next._short(r["goal"], 90)))
        sketches = [t["id"] for t in state["tickets"]["list"] if t["kind"] == whats_next.SKETCH and t["stage"] == "done"]
        told += [("sketch " + tid, "%s sketch can be played now." % ("the" if tid == sketches[0] else "another")) for tid in reversed(sketches)]
        found += [("%s %s" % (slug, name), slug, "%s: %s" % (whats_next._short(game["title"], 50), words)) for name, words in told]
    return found


def waits(view, now, rests):
    """[(name, the item)] of what the studio can only go on with when they have answered, [] while anything else goes on, or they hold it."""
    run = view.get("run") or {}
    if now or not rests or run.get("paused") or any(not a["quiet"] for a in view["working"]):
        return []
    return [(" ".join(("waits", w["kind"], w["game"], w["id"], w["ts"])), w) for w in view["waiting"]]


def at_night():
    """Is it the time in which they want no calls?"""
    hour = datetime.datetime.now().hour
    return (hour >= NIGHT or hour < MORNING) and running.quiet_at_night(studio_view.sound_events())


def _fresh(one):
    """Is this call not older than an hour? The night that they want to be quiet does not count."""
    gone = running.age(one["at"])
    night = (24 - NIGHT + MORNING) * 3600
    return 0 <= gone < APART or night <= gone < night + APART and running.quiet_at_night(studio_view.sound_events())


def in_time(ts):
    """A time as somebody says it: "6 pm", "6:30 pm", "6 pm on Tuesday". "" when it is none, or is over."""
    left = -running.age(ts)
    if not 0 < left < float("inf"):
        return ""
    now = datetime.datetime.now()
    then = now + datetime.timedelta(seconds=left + 30)  # the half minute: the two clocks were read one after the other
    said = "%d%s %s" % (then.hour % 12 or 12, ":%02d" % then.minute if then.minute else "", "am" if then.hour < 12 else "pm")
    return said if then.date() == now.date() or left < 12 * 3600 else said + " on " + then.strftime("%A")


def stands(view):
    """(name, its words) when something holds the studio that is no question on the page, else None."""
    how, run = view.get("run") or {}, running.read()
    state, kind, when = how.get("state"), how.get("kind"), in_time(how.get("until"))
    if how.get("paused"):
        return None
    if state == running.ASKING and not how.get("until"):
        since = next((q.get("at") for q in running.asked(run) if not q.get("until")), "") or run.get("at")
        return "asks %s" % since, "The studio waits in its window for your yes: may it %s? One click there, and it goes on." % ASKS.get(
            how.get("tool"), "do what it asks there")
    if state == "silent":
        return "%s %s" % ("gone" if how.get("gone") else "silent", run.get("at")), (  # one that was only quiet for long can still be closed later
            "The studio has stopped: its window was closed, or the computer went off. To let it go on, open Claude Code in its folder "
            "and type /run-studio."
            if how.get("gone") else "Nothing is heard of the studio any more. To let it go on, %s. That takes a minute." % TO_TYPE)
    if state != running.FAILED:
        return None
    said = {
        "limit": "The studio has used up what your plan allows for now. It goes on by itself %s, you need not do anything. "
                 "Only leave its window open." % ("at " + when if when else "when that is over"),
        "login": "The studio has stopped: Claude Code is signed out. Type /login in its window and sign in, and then /run-studio. "
                 "That takes two minutes.",
        "pay": "The studio has stopped: your account with Claude has nothing left to spend. See to it in the settings there, and then %s."
               % TO_TYPE,
        "error": "The studio has stood for half an hour: Claude Code reports an error. It tries again by itself%s. "
                 "If that goes on, look into its window." % (" at " + when if when else ""),
    }.get(kind, "The studio has stopped. To let it go on, %s. That takes a minute." % TO_TYPE)
    if kind == "error" and running.age(run.get("failing")) < TRIES:  # each try that fails as well ends its stand for a moment, so that says nothing
        return None
    return "failed %s %s" % (kind, run.get("failing") or run.get("at")), said


def idle(view, now, rests):
    """The games for which the studio has nothing left to do, [] while there is something, it waits for them or for a limit, or they hold it."""
    how, run = view.get("run") or {}, running.read()
    if now or not rests or how.get("paused") or how.get("state") not in (running.RESTING, running.WORKING) or view["waiting"] \
            or any(not a["quiet"] for a in view["working"]) or run.get("helpers") and 0 <= running.age(run.get("at")) < running.HANGS:
        return []
    return [g["slug"] for g in view["games"] if not g["problem"] and not (view["game"].get(g["slug"]) or {"stopped": True})["stopped"]]


def _stopped(view, games):
    """[(the title of its game, the title of the piece, why it does not go on)] of all that is stopped in these games, what was begun already first."""
    newer, out = {about for one in view.get("faults", []) for about in one["about"]}, []
    for g in games:
        state, why = view["game"][g["slug"]], {one["id"]: one["stopped"] for one in g.get("making") or []}
        over = studio_view.over(state)
        still = [t for t in state["tickets"]["list"] if t["stage"] == "blocked" and not t["given_up"] and not {t["request_ref"], t["experiment_ref"]} & over]
        out += [(g["title"], t["title"], "newer" if "%s %s" % (g["slug"], t["id"]) in newer else why.get(t["id"]) or "other")
                for t in sorted(still, key=lambda t: t["id"] not in why)]
    return out


def _nothing(games, stopped, most):
    """The sentence for it, with names of at most so many characters."""
    names = [whats_next._short(records.one_line(title), most) for title in dict.fromkeys(title for title, *_ in stopped or games)]
    if not stopped:
        whose = " and ".join(names) if len(names) < 3 else "your games"
        return "The studio has nothing left to do for %s. Say what you would like next, or look at what it suggests." % whose
    what = whats_next._named([{"title": whats_next._short(what, most)} for _, what, _ in stopped]).removeprefix("the piece ")
    many, whys = len(stopped) > 1, {why for *_, why in stopped}
    if whys == {"newer"}:
        how = "%s for a newer studio" % ("wait" if many else "waits")
    else:
        how = "have stopped" if many else "has stopped, for " + WHY_STOPPED.get(*whys, WHY_STOPPED["other"])
    return "%s%s %s, and nothing else is left to do. Say what you would like next." % (names[0] + ": " if len(names) == 1 else "", what, how)


def nothing_left(view, now, rests):
    """(name, its words, the seconds that it has to last, where LASTS is too short) when nothing is left to do, else None. What is stopped is said instead."""
    slugs = idle(view, now, rests)
    games = [g for g in view["games"] if g["slug"] in slugs]
    if not games:
        return None
    last = max((e.get("ts") or "" for e in studio_view.sound_events() if studio_view._decided(e) or str(e.get("type")).startswith("ticket.")), default="")
    said = [_nothing([(g["title"],) for g in games], _stopped(view, games), most) for most in (60, 40, 30)]
    return "nothing left %s" % last, next((one for one in said if len(one) <= LONGEST), said[-1]), EMPTY


def _asks(one):
    """What waits, in the words of its card, and not in those that the tools have for it."""
    if one["kind"] == "gate":
        return "said yes or no to %s." % whats_next.DECIDED.get(one["id"], "your game")
    said = "said yes or no to this:" if one["kind"] == "request" else "answered:"
    return '%s "%s"' % (said, whats_next._short(one["text"].removeprefix(one["title"] + ": "), 90))


def _in_words(new_play, waiting):
    """One sentence for each game with something new, and one when all waits."""
    said = list({slug: text for _, slug, text in reversed(new_play)}.values())[::-1]
    if waiting:
        games, one = {w["game"] for _, w in waiting}, waiting[0][1]
        whose = whats_next._short(one["title"], 50) + ": " if len(games) == 1 and one["game"] != "studio" and not said else ""
        asks = _asks(one) if len(waiting) == 1 and not said else "answered."
        said.append("%s%s studio can only go on when you have %s" % (whose, "the" if whose else "The", asks))
    return whats_next._short(" ".join(said), LONGEST)


def _came(since):
    """Has the person decided something since then?"""
    return any((e.get("ts") or "") > since and studio_view._decided(e) for e in studio_view.sound_events())


def look(view, now, rests):
    """Write down a call when one is due. now: what the studio can go on with (whats_next.items). rests: has the conversation ended its turn?
    Raises OSError."""
    play, waiting, stand, night = to_play(view), waits(view, now, rests), stands(view) or nothing_left(view, now, rests), at_night()
    its, lasts = (stand[0], (*stand, LASTS)[2]) if stand else ("", LASTS)
    names = [name for name, *_ in play + waiting]

    def new(here):
        """What they were not called for yet: what can be played, and what waits."""
        asks = [(name, w) for name, w in waiting if name not in here["known"]]
        if asks and here["waited"] and not _came(here["waited"]):
            asks = []
        return [one for one in play if one[0] not in here["known"]], asks

    def standing(here):
        return its and its == here["stand"].get("name") and its not in here["known"] and running.age(here["stand"].get("since")) >= lasts \
            and not 0 <= running.age(here["stood"]) < APART

    def due(here):
        return not night and bool(standing(here) or not 0 <= running.age((here["last"] or {}).get("at")) < APART and any(new(here)))

    def changed(here):
        return here is None or its != here["stand"].get("name", "")
    here = _sound(_read())
    if not changed(here) and not due(here):
        return
    file().parent.mkdir(parents=True, exist_ok=True)
    with records.locked(file()):
        here = _sound(_read())
        if here is None:
            return _write({"known": names, "stand": {"name": its, "since": fc._now()} if its else {}})
        if changed(here):
            here["stand"] = {"name": its, "since": fc._now()} if its else {}
            if not due(here):
                return _write(here)
        if not due(here):
            return
        (fresh, asks), at = new(here), fc._now()
        if standing(here):  # what else there is comes later, for this is what they can do something about
            last = {"id": at, "at": at, "text": stand[1], "keys": [its], "game": "", "card": ""}
            return _write(dict(here, known=[*here["known"], its], last=last, stood=at))
        keys = [name for name, *_ in fresh + asks]
        game, card = (fresh[0][1], "") if fresh else (asks[0][1]["game"], "/".join(asks[0][1][key] for key in ("kind", "game", "id")))
        last = {"id": at, "at": at, "text": _in_words(fresh, waiting if asks else []), "keys": keys, "game": game, "card": card}
        _write(dict(here, known=[*here["known"], *keys], last=last, waited=at if asks else here["waited"]))


def _sound(here):
    """What stands there with every part that it has to have. A damaged one counts as none: then nothing old is called out anew."""
    if here is None or not isinstance(here.get("known"), list):
        return None
    last = here.get("last")
    whole = isinstance(last, dict) and all(isinstance(last.get(key), str) for key in ("id", "at", "text", "game", "card"))
    return {"known": here["known"], "last": last if whole else None, "stand": here["stand"] if isinstance(here.get("stand"), dict) else {},
            **{key: str(here.get(key) or "") for key in ("waited", "stood", "sent", "rung", "phone")}}


def last():
    """For the page: {"id", "text", "game", "card"} of the last call, `phone`, whether they want calls (`on`: None when they never
    said so), and whether none at night (`quiet`). Never raises."""
    try:
        here = _sound(_read()) or {}
    except OSError:
        here = {}
    one = here.get("last") or {}
    said = {key: studio_view._text(one.get(key), 300) for key in ("id", "text", "game", "card")}
    events = studio_view.sound_events()
    return dict(said, phone=studio_view._text(here.get("phone"), 120), on=running.calls_them(events), quiet=running.quiet_at_night(events))


def _no_phone():
    return running.calls_them(studio_view.sound_events()) is False or at_night()


def to_send(view, now):
    """The words of the last call, when the conversation has not read them yet, it is not older than an hour, and it still is so; else ""."""
    here = _sound(_read())
    one = (here or {}).get("last")
    if not one or here["sent"] == one["id"] or not _fresh(one) or _no_phone():
        return ""
    with records.locked(file()):
        here = _sound(_read())
        if not here or here["sent"] == one["id"]:
            return ""
        _write(dict(here, sent=one["id"]))
    still = {name for name, *_ in to_play(view) + waits(view, now, True) + list(filter(None, [stands(view), nothing_left(view, now, True)]))}
    return one["text"] if still & set(one.get("keys") or []) else ""


def rings(view, now):
    """Is there a call that the conversation has not read, now that it rests? Once for each, and not while none of them reaches the phone:
    nothing else would come of waking it. Raises OSError."""
    look(view, now, True)
    with records.locked(file()):
        here = _sound(_read())
        one = (here or {}).get("last")
        if not one or not _fresh(one) or _no_phone() or here["phone"] or one["id"] in (here["sent"], here["rung"]):
            return False
        _write(dict(here, rung=one["id"]))
    return True


def begins():
    """A run begins. Why the last message did not reach the phone is forgotten, or no bell would ever ring for one again. Raises OSError."""
    if (_sound(_read()) or {}).get("phone"):
        with records.locked(file()):
            here = _sound(_read())
            if here:
                _write(dict(here, phone=""))


def answered(said):
    """Claude Code's tool for messages has answered: note why nothing reached the phone. said: its answer, in its own form or in words.
    Raises OSError."""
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
