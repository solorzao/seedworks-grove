"""The required shape of a catalog topic: catalog/<engine>/<topic>.json.

Controls: C25 (request contract: a request may only choose a technique the catalog lists
and whose required project facts match the game).
Principles: P1 (a written contract before code), P3 (machine-checked, not trusted).

A topic maps everyday words ("too dark") to the questions worth asking and to the real
engine features that could answer them. The refine-request skill reads these files; it
never invents a technique.

Catalog files are written by hand, so nothing here raises on a wrong shape: the
validators return problems and the helpers return a safe value.

Python stdlib only.
"""
import json
import re
from pathlib import Path

CATALOG_ROOT = Path(__file__).resolve().parent.parent / "catalog"
CHECKS = ("sim-test", "godot-test", "measure", "human")
TESTS = ("sim-test", "godot-test")  # tools/request.py makes work for a builder out of these; the rest is the person's to play
NO_TEST = "needs at least one outcome that a test can see (%s): only these become work for a builder" % " or ".join(TESTS)
COST_LEVELS = ("none", "low", "medium", "high")
_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _text_list(value):
    return isinstance(value, list) and bool(value) and all(_text(v) for v in value)


def validate_checks(checks, where):
    """Problems with a list of {outcome, check, evidence}. Shared with request records."""
    if not isinstance(checks, list) or not checks:
        return ["%s must be a non-empty list" % where]
    problems = []
    for i, c in enumerate(checks):
        label = "%s[%d]" % (where, i)
        if not isinstance(c, dict):
            problems.append("%s must be an object" % label)
            continue
        for field in ("outcome", "evidence"):
            if not _text(c.get(field)):
                problems.append("%s: '%s' must be a non-empty string" % (label, field))
        if c.get("check") not in CHECKS:
            problems.append("%s: 'check' must be one of: %s" % (label, ", ".join(CHECKS)))
    return problems


def _slug(value):
    return isinstance(value, str) and _SLUG.fullmatch(value) is not None


def _scalar(value):
    return isinstance(value, (str, int, float, bool))


def _allowed_value(value):
    return _text(value) if isinstance(value, str) else _scalar(value)


def _same(a, b):
    """Equal, and of the same kind: true is not 1 and false is not 0."""
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    return _scalar(a) and _scalar(b) and a == b


def has_test(checks):
    return isinstance(checks, list) and any(isinstance(c, dict) and c.get("check") in TESTS for c in checks)


def _unique_ids(items, where):
    """Duplicate ids among the text ids; an id that is not text is reported per item."""
    ids = [i.get("id") for i in items if isinstance(i, dict) and _text(i.get("id"))]
    return ["%s: duplicate id '%s'" % (where, i) for i in sorted({x for x in ids if ids.count(x) > 1})]


def validate(topic, stem, engine):
    """Return a list of problems with a parsed topic file; empty means valid."""
    if not isinstance(topic, dict):
        return ["topic file must be a JSON object"]
    problems = []
    if not _slug(stem) or not _slug(engine):
        problems.append("file and folder names must be lowercase letters, digits and dashes, not '%s/%s.json'"
                        % (engine, stem))
    if topic.get("topic") != stem:
        problems.append("'topic' must equal the file name '%s'" % stem)
    if topic.get("engine") != engine:
        problems.append("'engine' must equal the folder name '%s'" % engine)
    if not _text(topic.get("summary")):
        problems.append("'summary' must be a non-empty string")
    if not _text_list(topic.get("plain_names")):
        problems.append("'plain_names' must be a non-empty list of strings")

    glossary = topic.get("glossary")
    if not isinstance(glossary, dict) or not glossary or not all(_text(k) and _text(v) for k, v in glossary.items()):
        problems.append("'glossary' must be a non-empty object of term -> plain explanation")
        glossary = {}

    def check_terms(item, label):
        terms = item.get("terms", [])
        if not isinstance(terms, list):
            problems.append("%s: 'terms' must be a list" % label)
            return
        for term in terms:
            if not _text(term):
                problems.append("%s: terms must be strings, not %s" % (label, json.dumps(term)))
            elif term not in glossary:
                problems.append("%s: term '%s' is not in the glossary" % (label, term))

    questions = topic.get("questions")
    if not isinstance(questions, list) or not questions:
        problems.append("'questions' must be a non-empty list")
        questions = []
    for i, q in enumerate(questions):
        label = "questions[%d]" % i
        if not isinstance(q, dict):
            problems.append("%s must be an object" % label)
            continue
        for field in ("id", "ask", "why"):
            if not _text(q.get(field)):
                problems.append("%s: '%s' must be a non-empty string" % (label, field))
        choices = q.get("choices")
        if (not isinstance(choices, list) or len(choices) < 2
                or not all(isinstance(c, dict) and _text(c.get("label")) and _text(c.get("means")) for c in choices)):
            problems.append("%s: 'choices' must list at least two {label, means}" % label)
        check_terms(q, label)
    problems += _unique_ids(questions, "questions")

    techniques = topic.get("techniques")
    if not isinstance(techniques, list) or len(techniques) < 2:
        problems.append("'techniques' must list at least two techniques (one alone is not a choice)")
        techniques = techniques if isinstance(techniques, list) else []
    for i, t in enumerate(techniques):
        if not isinstance(t, dict):
            problems.append("techniques[%d] must be an object" % i)
            continue
        label = "technique '%s'" % (t.get("id", i),)
        for field in ("id", "name", "engine_name", "where"):
            if not _text(t.get(field)):
                problems.append("%s: '%s' must be a non-empty string" % (label, field))
        cost = t.get("cost")
        if not isinstance(cost, dict) or cost.get("level") not in COST_LEVELS or not _text(cost.get("note")):
            problems.append("%s: 'cost' must be {level: %s, note}" % (label, "|".join(COST_LEVELS)))
        for field in ("fits", "avoid_when"):
            if not _text_list(t.get(field)):
                problems.append("%s: '%s' must be a non-empty list of strings" % (label, field))
        requires = t.get("requires")
        if not isinstance(requires, dict) or not all(
                _text(k) and isinstance(v, list) and v and all(_allowed_value(x) for x in v)
                for k, v in requires.items()):
            problems.append("%s: 'requires' must be an object of fact -> non-empty list of allowed values"
                            " (non-empty text, number, true or false)" % label)
        check_terms(t, label)
        check_problems = validate_checks(t.get("default_checks"), "%s: default_checks" % label)
        problems += check_problems
        if not check_problems and not has_test(t["default_checks"]):
            problems.append("%s: 'default_checks' %s" % (label, NO_TEST))
    problems += _unique_ids(techniques, "techniques")
    return problems


def misfits(technique, facts):
    """Reasons a technique does not fit the given project facts; empty means it fits.

    Each required fact must equal one of its allowed values. When the project's fact is a
    list (packages), it must contain at least one of them instead.
    """
    if not isinstance(technique, dict):
        return ["the technique is not an object, so its needs cannot be read"]
    requires = technique.get("requires")
    if requires is None or requires == {}:
        return []
    if not isinstance(requires, dict):
        return ["the technique's 'requires' is not an object, so its needs cannot be read"]
    if not isinstance(facts, dict):
        return ["the project facts are missing, so the technique's needs cannot be checked"]
    out = []
    for fact, allowed in sorted(requires.items()):
        if not isinstance(allowed, list):
            out.append("the allowed values for %s are not a list, so they cannot be checked" % (fact,))
            continue
        actual = facts.get(fact)
        if isinstance(actual, list):  # a fact that is a list, like packages: any one will do
            if not any(_same(have, a) for have in actual for a in allowed):
                out.append("needs %s to include one of %s, but it has none of them"
                           % (fact, json.dumps(allowed)))
        elif not any(_same(actual, a) for a in allowed):
            out.append("needs %s to be one of %s, but it is %s"
                       % (fact, json.dumps(allowed), json.dumps(actual)))
    return out


def load_topic(engine, topic, root=None):
    """Return the parsed topic, or None when the file is missing or not a JSON object.

    Engine and topic must be simple slugs (lowercase letters, digits, dashes), so a name
    taken from a request record cannot point outside the catalog.
    """
    if not _slug(engine) or not _slug(topic):
        return None
    path = Path(root or CATALOG_ROOT) / engine / ("%s.json" % topic)
    try:
        topic = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        return None
    return topic if isinstance(topic, dict) else None


def validate_all(root=None):
    """Validate every catalog/<engine>/<topic>.json. Returns (file count, problems)."""
    root = Path(root or CATALOG_ROOT)
    count, problems = 0, []
    for path in sorted(root.glob("*/*.json")):
        count += 1
        rel = "%s/%s" % (path.parent.name, path.name)
        try:
            topic = json.loads(path.read_text(encoding="utf-8-sig"))
        except OSError as e:
            problems.append("%s: cannot read: %s" % (rel, e))
            continue
        except (ValueError, RecursionError) as e:
            problems.append("%s: not valid JSON: %s" % (rel, e))
            continue
        problems += ["%s: %s" % (rel, p) for p in validate(topic, path.stem, path.parent.name)]
    return count, problems
