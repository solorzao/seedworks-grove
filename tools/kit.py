#!/usr/bin/env python3
"""What the kit of a game can do: each of its calls in one line, so that nobody reads whole files to learn a name.

Controls: none of its own. It only reads.
Principles: P5 (evidence: it reads the files of the game itself, so what it says is what is there).

  python tools/kit.py <game_dir>                    the files of the kit, with a line each
  python tools/kit.py <game_dir> land talk folk     of these: the head of the file, which shows how it is used, and then every call
  python tools/kit.py land talk folk                the same out of the template, when there is no game yet

<game_dir> is a game, or a ticket's copy of it. The kit is what every new game has and no game writes anew: the template's own files in
Assets/Game/Kit, Assets/Game and Assets/Sim, and the helpers of the tests in Assets/Tests and SimTests. In a game that began earlier it is
those of them that it has. Two files of one name come together, as `everygame` does.

Claude Code cuts an answer off behind 30,000 characters. So when the files that are asked for are longer together, less is said about each
call, and the first line says so. What finds no room even then is named at the end.

A line is what stands in the file: what one gets, the name, what goes in, and behind // the summary. {get} can be read and not set.
What is `protected` is there for a class that is made of this one, such as the view of the game.

Exit 1 when there is no such game or no such file. Python stdlib only.
"""
import argparse
import re
import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common  # noqa: E402,F401  (it takes the `--as <role>` that a hook puts into an agent's command)

TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "godot-game"
FOLDERS = ("Assets/Game/Kit", "Assets/Game", "Assets/Sim", "Assets/Tests", "SimTests")
ITS_OWN = ("GameFactory.cs", "PongView.cs", "BootTest.cs", "Tests.cs", "Measure.cs")  # these a game writes itself
BEFORE = re.compile(r"(?:\[[^\]]*\]\s*)*((?:(?:public|protected|internal|private|static|sealed|abstract|virtual|partial|readonly|async|const|"
                    r"override|new|extern|unsafe|event|delegate)\s+)*)")
KEPT = ("static", "const", "event", "delegate", "abstract", "virtual")
OPENS, CLOSES = "([{", ")]}"
ROOM = 29000  # characters for an answer, a little less than what Claude Code passes on
SAID = (None, 160, 100, 60, 30, 0)  # characters at most for what is said about a call: all of it, or so much less until the answer has room


def bare(text):
    """The text with blanks in the place of comments and of what stands in quotes, each character where it was."""
    return re.sub(r'//[^\n]*|/\*.*?\*/|\$?@\$?"(?:[^"]|"")*"|\$?"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])+\'',
                  lambda m: re.sub(r"[^\n]", " ", m.group()), text, flags=re.S)


def members(code, start, end):
    """(from, to, where its { stands or None) of all that is declared between these two, and not of what stands inside of it."""
    depth, begun, brace, given = 0, None, None, False
    for i in range(start, end):
        c = code[i]
        if begun is None:
            if c.isspace() or c == ";":
                continue
            begun, brace, given = i, None, False
        if c in OPENS:
            if c == "{" and not depth and brace is None and not given:
                brace = i
            depth += 1
        elif c in CLOSES:
            depth -= 1
        elif c == "=" and not depth and code[i + 1] != "=" and code[i - 1] not in "=!<>":
            given = True
        if depth or not (c == ";" or c == "}" and not given and not re.match(r"\s*=[^>=]", code[i + 1:i + 200])):
            continue
        yield begun, i + 1, brace
        begun = None


def parts(text):
    """A list taken apart at the commas that stand in no bracket."""
    depth, found = 0, [""]
    for i, c in enumerate(text):
        depth += (c in OPENS + "<") - (c in CLOSES or c == ">" and text[i - 1] != "=")
        if c == "," and not depth:
            found.append("")
        else:
            found[-1] += c
    return [one.strip() for one in found]


def one_line(text):
    return re.sub(r"\s+", " ", re.sub(r"//[^\n]*", "", text)).strip()


def summary(text, at, to):
    """What is said about the declaration that begins here: the comment above it, or the one behind it on its line."""
    above, begins = [], text.rfind("\n", 0, at) + 1
    for line in reversed([] if text[begins:at].strip() else text[:begins].splitlines()):
        line = line.strip()
        if line.startswith("//") and "-----" not in line:
            above.insert(0, line.lstrip("/ "))
        elif not line.startswith("["):
            break
    behind = re.match(r"[^\n]*?// ?([^\n]*)", text[to:]) if not above else None
    said = " ".join(above) or (behind.group(1) if behind and "//" in text[to:].split("\n")[0] else "")
    said = re.sub(r'<(?:see|paramref|typeparamref)\s+\w+="([^"]*)"\s*/>', r"\1", said)
    return re.sub(r"\s+", " ", re.sub(r"</?\w+>", "", said)).strip().replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")


def calls(text, code=None, start=0, end=None, inside=None, deep=0):
    """[(how deep, the line, what is said about it)] of everything in this text that somebody else can use. inside: (name, its words) of the type."""
    code = code or bare(text)
    found = []
    for at, to, brace in members(code, start, len(code) if end is None else end):
        if code.startswith("using ", at):
            continue
        words = BEFORE.match(code, at)
        names, head_at = words.group(1).split(), words.end()
        kind = re.match(r"(namespace|class|struct|interface|enum)\s+([\w.]+)", code[head_at:to])
        if kind and kind.group(1) == "namespace":
            found += calls(text, code, brace + 1, to - 1, None, deep)
            continue
        said = summary(text, at, to)
        seen = "public" in names or inside and inside[1] == "interface" or (
            "protected" in names and "private" not in names and "abstract" in inside[2] and not kind)
        if not seen or "override" in names:
            continue
        kept = [name for name in names if name in KEPT or name == "protected" and "internal" not in names]
        if kind:
            head = one_line(text[head_at:brace])
            if kind.group(1) == "enum":
                found.append((deep, "%s { %s }" % (head, one_line(text[brace + 1:to - 1]).rstrip(", ")), said))
                continue
            found.append((deep, head, said))
            found += calls(text, code, brace + 1, to - 1, (kind.group(2), kind.group(1), names), deep + 1)
            continue
        call = re.match(r"[^={;]*?[\w>]\(", code[head_at:to])
        if call:  # a method, or how one is made
            depth, i = 1, head_at + call.end()
            while depth:
                depth += (code[i] in OPENS) - (code[i] in CLOSES)
                i += 1
            head = one_line(text[head_at:i])
            if inside and head.startswith(inside[0] + "("):
                kept.append("new")
        elif brace is not None or re.match(r"[^=]*=>", code[head_at:to]):  # a property
            head = one_line(text[head_at:brace or code.index("=>", head_at)])
            if brace is None or not re.search(r"(?<!private )(?<!internal )(?<!protected )\b(?:set|init)\b", code[brace:to]):
                head += " {get}"
        else:  # fields
            head = []
            for one in parts(one_line(text[head_at:to - 1])):
                name, _, value = (half.strip() for half in one.partition("="))
                head.append(name + (" = " + value if value and len(value) <= 24 else ""))
            head = ", ".join(head)
        found.append((deep, " ".join(kept + [head]), said))
    return found


def head(text):
    """The comment that a file begins with: what it is for, and how it is used."""
    lines = []
    for line in text.lstrip("\ufeff").splitlines():
        if not line.startswith("//"):
            break
        lines.append(line[2:].removeprefix(" "))
    return [line for i, line in enumerate(lines) if not (i == 0 and line.startswith("Controls:"))]


def files(game):
    """The files of the kit that this game has: [(path from the game on, Path)]."""
    return [(rel, game / rel) for folder in FOLDERS for rel in
            sorted("%s/%s" % (folder, one.name) for one in (TEMPLATE / folder).glob("*.cs") if one.name not in ITS_OWN) if (game / rel).is_file()]


def listed(rel, text, most=None):
    """A file of the kit as an agent reads it. most: so many characters are said about each call, and no number means all."""
    lines = ["== " + rel] + head(text) + [""]
    for deep, line, said in calls(text):
        if most is not None and len(said) > most:
            said = textwrap.shorten(said, most, placeholder=" ...") if most else ""
        lines.append("  " * deep + line + ("   // " + said if said else ""))
    return "\n".join(lines)


def in_one_piece(wanted):
    """These files, [(path from the game on, text)], in an answer that nobody cuts off in the middle."""
    for most in SAID:
        whole = [listed(rel, text, most) for rel, text in wanted]
        if sum(map(len, whole)) < ROOM:
            break
    left = []
    while len(whole) > 1 and sum(map(len, whole)) >= ROOM:
        whole.pop()
        left.insert(0, Path(wanted[len(whole)][0]).stem.lower())
    if most is not None:
        whole.insert(0, "Only a few words about each call, for together these files are too long for one answer. Ask for fewer of them to read all.")
    if left:
        whole.append("There was no room for: %s. Ask for them next." % " ".join(dict.fromkeys(left)))
    return "\n\n".join(whole)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*", help="the folder of a game or of a ticket's copy, and then the files: land talk folk")
    args = ap.parse_args(argv).names
    game = TEMPLATE
    if args and (Path(args[0]) / "Assets").is_dir():
        game, args = Path(args[0]), args[1:]
    elif args and re.search(r"[\\/]", args[0]):
        print("There is no game in %s." % args[0], file=sys.stderr)
        return 1
    there = files(game)
    if not args:
        for rel, path in there:
            said = " ".join(head(path.read_text(encoding="utf-8"))).removeprefix("Rule: ")
            print("%-29s %s" % (rel, textwrap.shorten(said.split(". ")[0], 140, placeholder=" ...")))
        return 0
    wanted = [one.lower().removesuffix(".cs") for one in args]
    missing = [one for one in wanted if one not in {path.stem.lower() for _, path in there}]
    print(in_one_piece([(rel, path.read_text(encoding="utf-8")) for name in wanted for rel, path in there if path.stem.lower() == name]))
    if missing:
        print("Not in the kit of this game: %s. It has: %s" % (", ".join(missing), ", ".join(dict.fromkeys(path.stem.lower() for _, path in there))), file=sys.stderr)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
