"""What nobody has read when two tickets come together in one game: which files both have changed, and which helpers that one has
changed the other one calls.

Controls: C6 (fresh-context review: of what came together too, where it is more than two things side by side).
Principles: P2 (who builds does not grade), P3 (enforce, don't ask).

Most of the time an unrelated piece lands between the yes to a ticket and its landing, and the checks are enough. They cannot see two things:
a file that holds lines of both, which no reviewer has read as it is now, and a helper that does something else than when the other one's code
was written and read. tools/worktree.py `land` asks for a short look at only that.

It reads C# as text: a member is what stands from the line that declares it to the next such line, and a call is its name in a line that is new.
So it may name one too many, such as another thing of the same name. It never decides whether both go together.
"""
import collections
import re

_MEMBER = re.compile(r"^[ \t]*(?!new[ \t]+[\w.]+[ \t]*(?:<[^>\n]*>)?[ \t]*[\[({])"  # "new Vector2(" goes on with a line
                     r"(?:(?:public|private|protected|internal|static|override|virtual|abstract|sealed|readonly|partial|const|async|new)[ \t]+)+"
                     r"(?!class\b|struct\b|enum\b|record\b|interface\b)[^=(;{}\n]*?\b(\w+)[ \t]*(?:<[^>\n]*>[ \t]*)?(?=[=(;{\r\n]|$)", re.M)
_NOT_CODE = re.compile(r'//[^\n]*|/\*.*?\*/|@?\$?"(?:[^"\\\n]|\\.)*"', re.S)
_TYPE = re.compile(r"\b(?:class|struct)[ \t]+(\w+)(?:[ \t]*:[ \t]*([\w., \t<>]+))?")
GAME = re.compile(r"Assets/(?!Tests/).+(?<!\.uid)(?<!\.import)$")  # what the person gets. A test is not read for what it does to the game
BESIDE = ("Assets/Talk.txt",)  # whole moments stand beside each other there (worktree.LISTS)


def bare(text):
    """C# without comments and without what stands in quotation marks."""
    return _NOT_CODE.sub(lambda m: '""' if m[0][-1:] == '"' else " ", text)


def members(text):
    """{name of a method, field or property: all that stands under that name, without spaces}."""
    text, found = bare(text), {}
    at = list(_MEMBER.finditer(text))
    for n, one in enumerate(at):
        body = text[one.start():at[n + 1].start() if n + 1 < len(at) else len(text)]
        found[one[1]] = found.get(one[1], "") + re.sub(r"\s+", "", body)
    return found


def types(text):
    """The names of its classes, and of those that they are made from."""
    return {name for one in _TYPE.finditer(bare(text)) for name in re.findall(r"\w+", "%s %s" % (one[1], one[2] or ""))}


def new_lines(old, new):
    """The lines of `new` that do not stand in `old`."""
    before = {line.strip() for line in bare(old).split("\n")}
    return "\n".join(line for line in bare(new).split("\n") if line.strip() not in before)


def called(changed, callers):
    """{(path of the helper, its name): the paths that call it}. changed, callers: {path: (its text before, its text after)} of the two sides."""
    found, sides = {}, [new for side in (changed, callers) for path, (_, new) in side.items() if path.endswith(".cs")]
    owners = collections.Counter(name for new in sides for name in members(new))
    fresh = {path: (new_lines(old, new), set(members(new)), types(new)) for path, (old, new) in callers.items() if path.endswith(".cs")}
    for path, (old, new) in changed.items():
        if not path.endswith(".cs") or not old or not new:
            continue
        was, now, its = members(old), members(new), types(new)
        for name in sorted(n for n in was if n in now and was[n] != now[n]):
            for other, (lines, own, family) in fresh.items():
                # bare only within the class itself and what is made from it; else by its class, or by an object when only one file has such a name
                by = r"(?<![\w.])%s\s*[(\[;,).]" % name if family & its else r"\b(?:%s)\.%s\b" % ("|".join(map(re.escape, sorted(its))) or "-", name)
                if other != path and (re.search(by, lines) and name not in own or owners[name] == 1 and re.search(r"[\w)\]]\.%s\s*\(" % name, lines)):
                    found.setdefault((path, name), []).append(other)
    return found


def unread(ours, theirs):
    """(the files that both have changed, {(path, helper): who calls it}) of two sides, each as {path in the game: (text before, text after)}."""
    ours, theirs = ({p: t for p, t in side.items() if GAME.match(p) and p not in BESIDE} for side in (ours, theirs))
    moved = {p for side in (ours, theirs) for p, (old, new) in side.items() if old and not new and ("", old) in side.values()}  # it only has another name there
    both = sorted(p for p in ours.keys() & theirs.keys() - moved if ours[p][1] != theirs[p][1])
    return both, {**called(ours, theirs), **called(theirs, ours)}
