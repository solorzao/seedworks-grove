"""What the studio asks the person on the dashboard: ask, show, answer and close a question.

Controls: C19 (human gates: only the person answers), C16 (event log: question.asked, question.answered, question.closed).
Principles: P6 (the person decides), P5 (everything leaves evidence), P3 (enforce, don't ask).

  python tools/question.py ask    --project-dir <game> <file.json>
  python tools/question.py list   [--project-dir <game>] [--all]
  python tools/question.py show   <Q-id>
  python tools/question.py answer <Q-id> <file.json>       (only what the person has said themselves)
  python tools/question.py close  <Q-id> --outcome "<one sentence for the person: what became of it>"

A studio that works by itself has nobody beside it whom it could ask. So it asks on the dashboard, goes on with what does not
hang on the answer, and comes back when the answer is there. A question is a small form: a title, a text in plain words, and one
to twelve fields. A field has choices to click, or room for the person's own words, or both.

A question lives in the event log and nowhere else, so nobody can change it, or an answer, afterwards. It is
  open       asked, and the person has not answered yet
  answered   the person has answered, and the studio has not acted on it yet
  closed     the studio has acted on it, or does not need the answer any more; `outcome` says what became of it

The conversation that acts on an answer may know nothing of the one that asked. So a question says in `then` what has to be done
with the answer, and in `about` what waits for it: the game and an id of tools/whats_next.py, such as "frog plan" or "frog T-0004".
What a question is about does not count as something that the studio could go on with, as long as the question is open.

The file for `ask` (it is taken away once the question is asked; drafts/ in the studio's folder is the place for it):
  {"title": "Shall it be built like this?",
   "text": "What it is about, in plain words. Lines that begin with ## are headings, and with - a list.",
   "fields": [{"id": "plan", "label": "The plan", "help": "", "must": true, "suggest": "yes",
               "choices": [{"id": "yes", "label": "Yes, build it", "means": "The studio begins at once"},
                           {"id": "change", "label": "Change something first", "means": "Say below what"}],
               "words": "may"}],
   "show": ["docs/spec.md", "tickets/T-0001.md"],     texts of the game that belong to it
   "play": "",                                        "game", or "E-0001/a": a button that opens the game stands beside it
   "about": ["frog plan"], "then": "On yes: commit the plan, then build. On change: ..."}
`words` of a field is "no", "may" or "must": whether there is room for their own words, and whether some are needed.

The file for `answer`: {"<field id>": {"choice": "<choice id>", "words": "<their words, unedited>"}}

Every refusal is a line on stderr and exit 1, and writes nothing. Python stdlib only.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402
import records  # noqa: E402

QUESTION_ID = re.compile(r"Q-[0-9a-f]{6}")
FIELD_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
KINDS = ("question.asked", "question.answered", "question.closed")
OPEN, ANSWERED, CLOSED = "open", "answered", "closed"
WORDS = ("no", "may", "must")
MOST = {"title": 200, "text": 8000, "then": 4000, "label": 300, "help": 1000, "means": 300, "words": 5000, "outcome": 1000}
MOST_FIELDS, MOST_CHOICES, MOST_SHOWN, MOST_ABOUT = 12, 6, 20, 20
SHOWN = (".md", ".txt")  # what `show` may name: texts


class Refused(Exception):
    """The question was not asked, answered or closed; str() says why, in a sentence."""


def is_question_id(value):
    return isinstance(value, str) and QUESTION_ID.fullmatch(value) is not None


def new_id(letter, *said):
    """An id that no other computer gives to something else: the letter, and a few signs out of what is said and when."""
    return "%s-%s" % (letter, hashlib.sha256("\0".join((fc._now(), *map(str, said))).encode("utf-8", "replace")).hexdigest()[:6])


# ---------------------------------------------------------------- what a question may be

def _is_text(value, most, empty=False):
    return isinstance(value, str) and len(value) <= most and (empty or bool(value.strip()))


def problems_of(spec, game_dir=None):
    """What is wrong with what `ask` was given, in sentences; [] when it can be asked."""
    if not isinstance(spec, dict):
        return ["the question must be a JSON object"]
    out = ["unknown key %r" % key for key in sorted(spec, key=str) if key not in ("title", "text", "fields", "show", "play", "about", "then")]
    if not _is_text(spec.get("title"), MOST["title"]) or len(str(spec.get("title")).splitlines()) != 1:
        out.append("'title' must be one line of at most %d characters" % MOST["title"])
    for name in ("text", "then"):
        if not _is_text(spec.get(name, ""), MOST[name], empty=name == "text"):
            out.append("'%s' must be text of at most %d characters" % (name, MOST[name]))
    if spec.get("play", "") not in ("", "game") and not re.fullmatch(r"E-[0-9]{4}/[a-z]", str(spec.get("play"))):
        out.append("'play' must be \"\", \"game\", or a version of an experiment, such as \"E-0001/a\"")
    about = spec.get("about", [])
    if not isinstance(about, list) or len(about) > MOST_ABOUT or not all(_is_text(a, 200) for a in about):
        out.append("'about' must be a list such as [\"frog T-0004\"]: the game and what waits for the answer")
    show = spec.get("show", [])
    if not isinstance(show, list) or len(show) > MOST_SHOWN or not all(_is_text(s, 300) for s in show):
        out.append("'show' must be a list of at most %d texts in the game's folder" % MOST_SHOWN)
    elif game_dir is not None:
        out += ["'show' names %s, which is no text (%s) in the game's folder" % (s, ", ".join(SHOWN)) for s in show if shown_file(game_dir, s) is None]
    fields = spec.get("fields")
    if not isinstance(fields, list) or not 1 <= len(fields) <= MOST_FIELDS:
        return out + ["'fields' must be a list of 1 to %d fields" % MOST_FIELDS]
    ids = []
    for i, field in enumerate(fields):
        if not isinstance(field, dict):
            out.append("field %d must be an object" % (i + 1))
            continue
        name = "field %r" % field.get("id")
        out += ["%s: unknown key %r" % (name, key) for key in sorted(field, key=str) if key not in ("id", "label", "help", "must", "suggest", "choices", "words")]
        if not isinstance(field.get("id"), str) or not FIELD_ID.fullmatch(field["id"]):
            out.append("%s: 'id' must be a short name of small letters, digits and hyphens" % name)
        ids.append(field.get("id"))
        if not _is_text(field.get("label"), MOST["label"]):
            out.append("%s: 'label' must be text of at most %d characters" % (name, MOST["label"]))
        if not _is_text(field.get("help", ""), MOST["help"], empty=True):
            out.append("%s: 'help' must be text of at most %d characters" % (name, MOST["help"]))
        if not isinstance(field.get("must", True), bool):
            out.append("%s: 'must' must be true or false" % name)
        choices, words = field.get("choices", []), field.get("words", "no" if field.get("choices") else "must")
        if words not in WORDS:
            out.append("%s: 'words' must be one of: %s" % (name, ", ".join(WORDS)))
        if not isinstance(choices, list) or len(choices) == 1 or len(choices) > MOST_CHOICES:
            out.append("%s: 'choices' must be a list of 2 to %d choices, or empty" % (name, MOST_CHOICES))
            continue
        known = []
        for c in choices:
            if not isinstance(c, dict) or not isinstance(c.get("id"), str) or not FIELD_ID.fullmatch(c["id"]) \
                    or not _is_text(c.get("label"), MOST["label"]) or not _is_text(c.get("means", ""), MOST["means"], empty=True):
                out.append("%s: each choice is {\"id\", \"label\", \"means\"}, the id a short name of small letters" % name)
            else:
                known.append(c["id"])
        if len(set(known)) != len(known):
            out.append("%s: two of its choices have the same id" % name)
        if field.get("suggest", "") not in ("", *known):
            out.append("%s: 'suggest' names no choice of it" % name)
        if not choices and words == "no":
            out.append("%s: it has neither choices nor room for words, so nobody can answer it" % name)
    if len({str(i) for i in ids}) != len(ids):
        out.append("two fields have the same id")
    return out


def _whole(spec):
    """A spec that has no problems, with everything that was left out put in, so that nobody who reads it has to ask what is missing."""
    fields = []
    for f in spec["fields"]:
        choices = [{"id": c["id"], "label": c["label"], "means": c.get("means", "")} for c in f.get("choices", [])]
        fields.append({"id": f["id"], "label": f["label"], "help": f.get("help", ""), "must": f.get("must", True), "suggest": f.get("suggest", ""),
                       "choices": choices, "words": f.get("words", "no" if choices else "must")})
    return {"title": spec["title"].strip(), "text": spec.get("text", ""), "fields": fields, "show": list(spec.get("show", [])),
            "play": spec.get("play", ""), "about": list(spec.get("about", [])), "then": spec["then"]}


def shown_file(game_dir, name):
    """The file of a game that a question shows, or None: only a text, and only one that lies in the game's own folder."""
    try:
        home, file = Path(game_dir).resolve(), (Path(game_dir) / name).resolve()
        return file if file.suffix.lower() in SHOWN and file.is_file() and file.relative_to(home) else None
    except (OSError, ValueError, RuntimeError):
        return None


# ---------------------------------------------------------------- reading

def read(events):
    """{id: question} out of the events of the log, in the order of time, the oldest question first.

    A question: id, project, state, title, text, fields, show, play, about, then, asked (its time), answers ({} while it is open),
    answered, outcome, closed (times, "" while it is not), and seen: the fingerprint of what the person reads, which their answer
    brings back. An event that is no question, or whose question nobody asked, is passed over.
    """
    found = {}
    for e in events:
        if e.get("type") not in KINDS:
            continue
        data = e.get("data") if isinstance(e.get("data"), dict) else {}
        qid = data.get("question")
        if not is_question_id(qid):
            continue
        if e["type"] == "question.asked":
            spec = {k: data[k] for k in ("title", "text", "fields", "show", "play", "about", "then") if k in data}
            if qid not in found and not problems_of(spec):
                spec = _whole(spec)
                found[qid] = dict(spec, id=qid, project=e.get("project") or "studio", state=OPEN, asked=e.get("ts") or "", answers={}, answered="",
                                  outcome="", closed="", seen=records.fingerprint([qid, spec]))
        elif qid not in found:
            continue
        elif e["type"] == "question.answered":
            if e.get("actor") == "human" and found[qid]["state"] == OPEN and not answer_problems(found[qid], data.get("answers")):
                found[qid].update(state=ANSWERED, answers=data["answers"], answered=e.get("ts") or "")
        elif found[qid]["state"] != CLOSED:
            said = data.get("outcome")
            found[qid].update(state=CLOSED, outcome=said if isinstance(said, str) else "", closed=e.get("ts") or "")
    return found


def everything():
    """read() of the log as it is now, without its single tool calls."""
    return read(fc.read_log(tool_calls=False, quietly=True)[0])


def answer_problems(question, answers):
    """What an answer lacks, in sentences for the person; [] when it answers the question."""
    if not isinstance(answers, dict):
        return ["the answer must name what was said to each field"]
    fields, out = {f["id"]: f for f in question["fields"]}, []
    out += ["there is no field %r in this question" % key for key in answers if key not in fields]
    for fid, field in fields.items():
        one = answers.get(fid, {})
        if not isinstance(one, dict) or not all(isinstance(one.get(k, ""), str) for k in ("choice", "words")) or set(one) - {"choice", "words"}:
            out.append("%s: an answer is a choice, words, or both" % field["label"])
            continue
        choice, words = one.get("choice", ""), one.get("words", "")
        if len(words) > MOST["words"]:
            out.append("%s: the words are longer than %d characters" % (field["label"], MOST["words"]))
        if choice and choice not in [c["id"] for c in field["choices"]]:
            out.append("%s: %r is none of its choices" % (field["label"], choice))
        if words.strip() and field["words"] == "no":
            out.append("%s: it has no room for words" % field["label"])
        try:
            words.encode("utf-8")
        except UnicodeEncodeError:
            out.append("%s: there is half a character in the words, which no file can hold" % field["label"])
        nothing = not choice and not words.strip()
        if nothing and not field["must"]:
            continue
        if field["choices"] and not choice and not (field["words"] != "no" and words.strip()):
            out.append("%s: nothing was chosen" % field["label"])
        elif field["words"] == "must" and not words.strip():
            out.append("%s: nothing was written" % field["label"])
    return out


def in_words(question, answers=None):
    """[(the field's label, what was said to it)] of an answer, the choice by its label and then the person's own words."""
    answers, out = question["answers"] if answers is None else answers, []
    for f in question["fields"]:
        one = answers.get(f["id"], {})
        chosen = next((c["label"] for c in f["choices"] if c["id"] == one.get("choice")), "")
        said = [t for t in (chosen, one.get("words", "").strip()) if t]
        if said:
            out.append((f["label"], ". ".join(said) if len(said) == 1 or chosen[-1:] not in ".!?" else " ".join(said)))
    return out


# ---------------------------------------------------------------- writing

def _written(event):
    why = fc.not_written(event)
    if why:
        raise Refused("nothing was written down: %s" % why)
    return event


def _turn():
    """Hold this while a question is looked at and something is written about it."""
    beside = fc.log_files()[1] or fc.events_path()
    beside.parent.mkdir(parents=True, exist_ok=True)
    return records.locked(beside.with_name("questions"))


def ask(project, spec, game_dir=None):
    """Write a question into the log. Returns its id. Raises Refused."""
    role = fc.current_role()
    if role == "builder":
        raise Refused("the builder asks nobody: it says in its answer what it needs to know, and the conversation asks")
    wrong = problems_of(spec, game_dir)
    if wrong:
        raise Refused("; ".join(wrong))
    spec = _whole(spec)
    same = next((q["id"] for q in everything().values() if q["state"] == OPEN and q["project"] == project and q["title"] == spec["title"]
                 and q["about"] == spec["about"]), None)
    if same:
        raise Refused("%s asks this already and is still open. Close it first when it is out of date" % same)
    qid = new_id("Q", project, spec["title"])
    _written(fc.emit("question.asked", spec["title"], project=project, actor="system" if role == "human" else role, control="C19", status="waiting",
                     data=dict(spec, question=qid)))
    return qid


def answer(qid, answers, seen=None):
    """Write the person's answer into the log. `seen`: the fingerprint of the question as they read it. Returns the event. Raises Refused."""
    refused = fc.not_the_person("The answer to %s" % qid)
    if refused:
        fc.emit("control.blocked", "C19 human gates (P6): " + refused, actor=fc.current_role(), control="C19", status="blocked", data={"question": qid})
        raise Refused(refused)
    with _turn():
        question = everything().get(qid)
        if question is None:
            raise Refused("there is no question %s" % qid)
        if question["state"] != OPEN:
            raise Refused("this question is %s already" % question["state"])
        if seen is not None and seen != question["seen"]:
            raise Refused("this question says something else by now. Read it again, then answer")
        wrong = answer_problems(question, answers)
        if wrong:
            raise Refused("; ".join(wrong))
        answers = {f["id"]: {"choice": answers[f["id"]].get("choice", ""), "words": answers[f["id"]].get("words", "")}
                   for f in question["fields"] if f["id"] in answers}
        said = "; ".join("%s: %s" % one for one in in_words(question, answers)) or "nothing to say"
        return _written(fc.emit("question.answered", "%s %s" % (question["title"], said), project=question["project"], actor="human", control="C19",
                                data={"question": qid, "answers": answers}))


def close(qid, outcome):
    """Say what became of a question. An open one is taken back with it. Returns the event. Raises Refused."""
    if not _is_text(outcome, MOST["outcome"]):
        raise Refused("--outcome must say in a sentence what became of it")
    with _turn():
        question = everything().get(qid)
        if question is None:
            raise Refused("there is no question %s" % qid)
        if question["state"] == CLOSED:
            raise Refused("%s is closed already: %s" % (qid, question["outcome"]))
        role = fc.current_role()
        return _written(fc.emit("question.closed", outcome, project=question["project"], actor="system" if role == "human" else role, control="C19",
                                data={"question": qid, "outcome": outcome}))


# ---------------------------------------------------------------- the command

def tell(question):
    """A question as the conversation reads it, with everything that it needs to act on the answer."""
    lines = ["%s  %s  (%s, %s)" % (question["id"], question["title"], question["project"], question["state"])]
    if question["state"] == OPEN:
        lines += [question["text"]] if question["text"] else []
        lines += ["- %s%s" % (f["label"], " [%s]" % " | ".join(c["label"] for c in f["choices"]) if f["choices"] else "") for f in question["fields"]]
    else:
        for f in question["fields"]:
            one = question["answers"].get(f["id"], {})
            lines.append("- %s (%s): %s" % (f["label"], f["id"], "choice=%s" % one["choice"] if one.get("choice") else "no choice" if f["choices"] else ""))
            if one.get("words", "").strip():
                lines += ["    in their own words:"] + ["    | " + line for line in one["words"].splitlines()]
    if question["state"] == ANSWERED:
        lines.append("What to do with it: " + question["then"])
        lines.append('When that is done: python tools/question.py close %s --outcome "<what became of it, for the person>"' % question["id"])
    elif question["outcome"]:
        lines.append("What became of it: " + question["outcome"])
    return "\n".join(lines)


def _json_in(path):
    value, _, error = records.read_json(Path(path))
    if error is not None:
        raise Refused("%s cannot be read as JSON: %s" % (path, error))
    return value


def _project(game_dir):
    slug = fc.game_slug(game_dir)
    if not slug:
        raise Refused("%s is not the folder of a game" % game_dir)
    return slug


def main(argv=None):
    ap = argparse.ArgumentParser(description="What the studio asks the person on the dashboard (C19)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ask")
    a.add_argument("--project-dir", required=True)
    a.add_argument("file", help="the question as a JSON file; it is taken away once the question is asked")
    ls = sub.add_parser("list")
    ls.add_argument("--project-dir")
    ls.add_argument("--all", action="store_true", help="also those that are closed")
    sub.add_parser("show").add_argument("question")
    an = sub.add_parser("answer")
    an.add_argument("question")
    an.add_argument("file", help="what the person said, as a JSON file; it is taken away once it is written down")
    c = sub.add_parser("close")
    c.add_argument("question")
    c.add_argument("--outcome", required=True)
    args = ap.parse_args(argv)
    try:
        if args.cmd == "ask":
            qid = ask(_project(args.project_dir), _json_in(args.file), args.project_dir)
            Path(args.file).unlink(missing_ok=True)
            print("%s: asked. It stands on the dashboard now." % qid)
        elif args.cmd == "answer":
            answer(args.question, _json_in(args.file))
            Path(args.file).unlink(missing_ok=True)
            print(tell(everything()[args.question]))
        elif args.cmd == "close":
            close(args.question, args.outcome)
            print("%s: closed" % args.question)
        elif args.cmd == "show":
            question = everything().get(args.question)
            if question is None:
                raise Refused("there is no question %s" % args.question)
            print(tell(question))
        else:
            only = _project(args.project_dir) if args.project_dir else None
            some = [q for q in everything().values() if (args.all or q["state"] != CLOSED) and only in (None, q["project"])]
            print("\n".join("%s  %-8s  %s  %s" % (q["id"], q["state"], q["project"], q["title"]) for q in some) or "No question is open.")
    except (Refused, OSError) as e:
        print("STOP %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
