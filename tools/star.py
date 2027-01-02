"""The north star of a game is taken by the person alone, and it holds: the half of tools/styles.py that writes, and what looks whether it still stands.

Controls: C3 (nobody but the person changes what was agreed), C7 (the places agree, and no view goes around the style), C19 (their click or their words
alone), C16 (event log: style.taken, style.drawn).
Principles: P6 (the person decides), P5 (what they saw is what is kept), P3 (enforce, don't ask).

`take` lays all of it in one go, or nothing: Assets/STYLE.txt, the three pictures of docs/star as the person saw them, the lines "The style:" and "The
picture:" under "Look" of docs/direction.md, and the event. Then it commits these, so that no piece of work waits for it and every new copy has it. They can
take a picture while its evening and its near view are still being drawn: then the event names these, and `complete` lays them beside it when they are there.
`faults` is what C7 of tools/checks.py asks: do the places agree, and has the person taken this very star? `held` is what QA says of the game beside it with
its yes (tools/worktree.py verify --star), and `last_said` what the person reads of that on their page.
Python stdlib only.
"""
import contextlib
import hashlib
import re
from pathlib import Path

import factory_common as fc
import records

LOOK = ("docs/direction.md", "Look")
SAYS, SHOWS = "The style: ", "The picture: "
SUGGESTED = "suggested"  # a line of the STYLE.txt that a sketch has before the person has chosen


class Refused(ValueError):
    """It was not taken, and nothing was changed."""


class NotThePerson(Refused):
    """Nobody has shown that the person wants it (C3, C19)."""


def _bytes(file):
    try:
        return Path(file).read_bytes()
    except OSError:
        return None


def _lines(data):
    return [line.strip() for line in (data or b"").decode("utf-8-sig", "replace").splitlines() if line.strip()]


def sign(text, pictures):
    """A fingerprint of a star: what STYLE.txt says, and its pictures."""
    return hashlib.sha256("\n".join(text).encode("utf-8") + b"".join(hashlib.sha256(one or b"").digest() for one in pictures)).hexdigest()[:16]


def _taken(slug):
    """[the data of each time that the person has taken a style], the newest last, and behind it how it was when the rest of its views had been drawn.
    None when the log does not know this game."""
    events, taken = [e for e in fc.read_log(tool_calls=False, quietly=True)[0] if e.get("project") == slug], []
    for e in events:
        data = e.get("data") if isinstance(e.get("data"), dict) else {}
        if e.get("type") == "style.taken" and e.get("actor") == "human" and data.get("sign"):  # one without a fingerprint does not say of which star it speaks
            taken.append(data)
        elif e.get("type") == "style.drawn" and data.get("sign") and taken and taken[-1]["sign"] == data.get("of"):
            taken.append(dict(taken[-1], sign=data["sign"], later=data.get("later")))
    return taken if events else None


# ---------------------------------------------------------------- taking it

def _the_persons(game, slug, name, thing, answer):
    """Raise NotThePerson when this cannot be written down as the person's own word."""
    what = "The choice of %s for the look of the whole game" % name
    why = fc.not_the_person(what, answer, slug, thing)
    if why is None and answer is not None:
        import question
        if ("take-style", thing) not in question._clicked(question.everything()[answer]):
            why = "%s is for the person alone, and in %s they did not click on it" % (what, answer)
    if why:
        fc.emit("control.blocked", "C3 spec change control (P6): " + why, project=slug, actor=fc.current_role(), control="C3", status="blocked", data={"style": thing})
        raise NotThePerson(why)


def _on_page(text, name, picture, known):
    """docs/direction.md with the style and the picture under "Look": in the place of those that stood there, below all that the person has said."""
    import drafts
    import question
    begins, ends = question._under(text, LOOK[1])
    stands = question._as_said(question._stands(text[begins:ends])).splitlines()
    was = [line.strip() for line in stands if drafts.LINE.fullmatch(line.strip())][-1:]
    said = "\n".join(line for line in stands if line.strip() not in known and not drafts.LINE.fullmatch(line.strip())).strip()
    picture = [SHOWS + "%s/%s" % (drafts.FOLDER, "scene.cs" if picture == "scene" else picture + ".svg")] if picture else was
    return question._put(text, LOOK[1], "\n\n".join(filter(None, (said, "\n".join([*picture, SAYS + name])))))


def take(game_dir, style, picture=None, answer=None):
    """The person takes this style for their game, as they saw it: the picture of docs/drafts in it, or without one the game itself as `again` has drawn it.
    Returns the data of the event, or None when it is the star already. Raises Refused."""
    import drafts
    import question
    import styles
    game, known = Path(game_dir).resolve(), styles.styles()
    slug = fc.game_slug(game) or "studio"
    if style not in known:
        raise Refused("There is no style %r. There are: %s" % (style, ", ".join(known)))
    name = known[style]["name"]
    _the_persons(game, slug, name, "%s/%s" % (picture or "now", style), answer)
    if not (game / "Assets/Game/Kit/Style.cs").is_file():
        raise Refused("This game was begun before there were styles, and cannot be drawn in another one yet.")
    saw = [game / styles.MADE / ("%s-%s-%s.webp" % (picture or "now", style, view)) for view in (styles.VIEWS if picture else "123")]
    seen = [_bytes(file) for file in saw]
    if not seen[0]:
        raise Refused("There is no picture of it yet in %s, so nobody has seen what it would look like." % name)
    seen = seen if picture else [one or seen[0] for one in seen]  # a game may have had one moment only. Of a picture the evening can still be being drawn
    if answer is not None:
        texts = question.everything()[answer]["texts"]
        its = {file.relative_to(game).as_posix() for file in saw}
        if its & set(question.other(game, its, texts)):
            raise Refused("These are not the pictures any more that the person has chosen from, so nothing was taken. Ask anew")
    with records.locked(game / styles.STYLE):
        try:
            page, text = question._page(game, LOOK[0])
            after = _on_page(text, name, picture, {SAYS + one["name"] for one in known.values()})
        except question.Refused as e:
            raise Refused("It could not be written down in %s: %s" % (LOOK[0], e)) from None
        drawn = drafts.file_of(game, picture) if picture else drafts.chosen(game)
        new = {game / styles.STYLE: styles.says(style, _bytes(drawn) if drawn and drawn.suffix == ".svg" else None).encode("utf-8"), page: after.encode("utf-8"),
               **{game / styles.STAR / (view + ".webp"): one for view, one in zip(styles.VIEWS, seen)}}
        was, later = {file: _bytes(file) for file in new}, [view for view, one in zip(styles.VIEWS, seen) if one is None]
        data = {"style": style, "picture": picture or "", "was": (_lines(was[game / styles.STYLE]) or [""])[0], "answer": answer or "", "sign": sign(_lines(new[game / styles.STYLE]), seen),
                **({"later": later} if later else {})}
        if was == new and ((_taken(slug) or [{}])[-1]).get("sign") == data["sign"]:
            return None
        try:
            for file, what in new.items():
                _put(file, what)
            why = fc.not_written(fc.emit("style.taken", "The person has chosen how the game looks: %s" % name, project=slug, actor="human", control="C3", data=data))
        except OSError as e:
            why = str(e)
        if why:
            for file, what in was.items():
                with contextlib.suppress(OSError):
                    _put(file, what)
            raise Refused("Nothing was changed, because it could not be written down: %s" % why)
    _commit(game, [*new, *_letters(game), *_photographs(game, picture or "now", style)], "the person has chosen how it looks, " + name)
    _sketch(game)
    if picture and (later or (game / styles.ROUND).is_file()):
        with contextlib.suppress(OSError):
            styles.begin(game, [(picture, style)], only=True)  # the others are not wanted any more, and what this one still lacks comes now
        complete(game)  # a view that came while this was being written down
    return data


def _put(file, what):
    """Write these bytes, or take the file away when there are none."""
    if what is not None:
        file.parent.mkdir(parents=True, exist_ok=True)
        records.write_atomic(file, what)
    elif file.is_file():
        file.unlink()


def complete(game_dir):
    """Lay the views beside the star that were still being drawn when the person took it, those that are there by now. Nothing when the star is not as they took
    it any more. Returns the views that are new."""
    import styles
    game = Path(game_dir).resolve()
    slug = fc.game_slug(game) or "studio"
    if not (_taken(slug) or [{}])[-1].get("later"):
        return []
    with records.locked(game / styles.STYLE):
        its = (_taken(slug) or [{}])[-1]
        there = {view: one for view in its.get("later") or () if view in styles.VIEWS
                 for one in [_bytes(game / styles.MADE / ("%s-%s-%s.webp" % (its.get("picture"), its.get("style"), view)))] if one}
        text, files = _lines(_bytes(game / styles.STYLE)), {view: game / styles.STAR / (view + ".webp") for view in styles.VIEWS}
        pictures = {view: _bytes(file) for view, file in files.items()}
        if not there or sign(text, pictures.values()) != its["sign"]:
            return []
        data = {"style": its["style"], "of": its["sign"], "sign": sign(text, {**pictures, **there}.values()), "later": [view for view in its["later"] if view not in there]}
        try:
            for view, one in there.items():
                _put(files[view], one)
            why = fc.not_written(fc.emit("style.drawn", "The rest of the pictures of its north star is drawn: %s" % ", ".join(there), project=slug, control="C3", data=data))
        except OSError as e:
            why = str(e)
        if why:
            for view in there:
                with contextlib.suppress(OSError):
                    _put(files[view], None)
            return []
    _commit(game, [files[view] for view in there], "the rest of the pictures of its north star")
    return list(there)


def _letters(game):
    """Give the game the letters of its style, as far as it has none of somebody else's. Returns the files that may be new."""
    import drafts
    import letters
    import styles
    with contextlib.suppress(OSError):
        name, was = drafts.font_of(drafts.chosen(game), styles.chosen(game)), letters.there(game)
        if name and letters.lay(game, name):
            return [*(game / one for one in (letters.FONT, letters.LICENCE, letters.ORIGINS, "Game.csproj")), *letters.in_tests(game, was, name)]
    return []


def _photographs(game, picture, style):
    """Give the game the photographs that this picture of it wore, as long as they are switched on (tools/photos.py). Returns the files that may be new."""
    import photos
    with contextlib.suppress(OSError):
        if photos.wears(game, style) and photos.give(game, photos.noted(game, picture, style)):
            return photos.files_in(game)
    return []


def _sketch(game):
    """The sketch wears what the person has taken from this moment on, also the one that is being built. Without it the star stands all the same."""
    import worktree as wt
    with contextlib.suppress(wt.Stop, OSError, ValueError):
        wt.dress(game)


def _commit(game, files, what):
    """Save it in git, with the line in the log. What goes wrong here takes nothing back: then the conversation commits it."""
    import worktree as wt
    with contextlib.suppress(wt.Stop, OSError):
        place = wt.find_place(game)
        changed = wt.changes(place.top)
        paths = [one for one in (*(file.resolve().relative_to(place.top.resolve()).as_posix() for file in files), wt.log_in(place)) if one in changed]
        if paths:
            wt.git(place.top, "add", "--sparse", "--", *paths)
            wt.git(place.top, "commit", "-q", "--cleanup=whitespace", "-F", "-", "--", *paths, given="%s: %s\n" % (place.slug, what))


# ---------------------------------------------------------------- does it still stand

def faults(game_dir):
    """What is wrong with the star of a game, in sentences: [] for one without any. In a ticket's copy an older choice of the person's may still stand."""
    import question
    import styles
    game, known = Path(game_dir), styles.styles()
    data, pictures = _bytes(game / styles.STYLE), [_bytes(game / styles.STAR / (view + ".webp")) for view in styles.VIEWS]
    try:
        text = question._page(game, LOOK[0])[1]
        begins, ends = question._under(question._without_comments(text), LOOK[1])
        named = [line.strip()[len(SAYS):] for line in text[begins:ends].splitlines() if line.strip().startswith(SAYS)][-1:]
    except (question.Refused, OSError):
        named = []
    instead = ". Only the person's choice writes it: `python tools/styles.py take`"
    if data is None:
        return ["%s is missing, and %s%s" % (styles.STYLE, "%s says: %s" % (LOOK[0], SAYS + named[0]) if named else "there are pictures in " + styles.STAR, instead)] if named or any(pictures) else []
    text, in_copy = _lines(data), fc.copy_of(str(game.resolve()))[1]
    style = text[0] if text else ""
    if style not in known:
        return ["%s names no style of the studio (%s)%s" % (styles.STYLE, ascii(style[:40]), instead)]
    if any(SUGGESTED in line for line in text[1:]):
        return [] if in_copy else ["%s says %s, and the person has not chosen it yet%s" % (styles.STYLE, SUGGESTED, instead)]
    taken = _taken(fc.game_slug(game))
    if in_copy and not named and not any(pictures) and (taken is None or style in [one.get("style") for one in taken]):
        return []  # a sketch wears the style alone (tools/drafts.py dress)
    wrong = []
    if named != [known[style]["name"]]:
        wrong.append("%s says %s, and %s says %s" % (styles.STYLE, style, LOOK[0], SAYS + named[0] if named else "nothing of a style"))
    theirs = [one for one in ((taken or []) if in_copy else (taken or [])[-1:]) if one["sign"] == sign(text, pictures)]
    if not all(pictures) and not theirs:  # as they took it, some can still be being drawn, and the fingerprint knows that
        wrong.append("%s lacks a picture of the star" % styles.STAR)
    if not wrong and taken is not None and not theirs:
        wrong.append("%s and %s are not as the person has taken them" % (styles.STYLE, styles.STAR))
    return [one + instead for one in wrong]


# ---------------------------------------------------------------- is it the style that draws

GENERAL = {"Frame.cs", "Curtain.cs", "DebugOverlay.cs", "BugReporter.cs", "Boot.cs"}  # of every game: the pause, the curtain and the studio's own lines lie in front of the picture on purpose
AROUND = re.compile(r"\bStyle\s*\.\s*Wear\b")
BEFORE = re.compile(r"(?:\bnew\s+CanvasLayer\b(?!\s*\{[^}]*\bLayer\s*=\s*-)|\bclass\s+\w+\s*:\s*(?:Godot\s*\.\s*)?CanvasLayer\b)")
AIR = re.compile(r"\bnew\s+(?:Godot\s*\.\s*)?WorldEnvironment\b")
BESIDE = re.compile(r"\bnew\s+(?:Godot\s*\.\s*)?(?:\w*(?:Sprite2D|Label|Rect|Particles2D|MeshInstance2D)|Line2D|Polygon2D|Control|Panel|Button)\b(?=\s*[({])")


def around(game_dir):
    """(what in the views of a game switches its style off, what may lie in front of it or beside it, for whoever looks at the pictures), both as sentences."""
    import checks
    import styles
    game = Path(game_dir)
    wrong, look = [], []
    if not (game / styles.STYLE).is_file():
        return wrong, look
    for file in sorted((game / "Assets/Game").rglob("*.cs")):
        name = file.relative_to(game).as_posix()
        if name.startswith("Assets/Game/Kit/") or file.parent == game / "Assets/Game" and file.name in GENERAL:
            continue
        code = checks._code(file)
        for into, what, says in ((wrong, AROUND, "puts on another style while the game runs (Style.Wear), and the whole game is drawn in the one that the person has chosen"),
                                 (look, BEFORE, "has a CanvasLayer of its own: what it draws lies in front of the style"), (look, AIR, "has an air of its own beside that of the style"),
                                 (look, BESIDE, "shows something with a node of Godot's own and not with the stage: it may lie in front of the style")):
            into += ["%s:%d %s" % (name, code[:one.start()].count("\n") + 1, says) for one in what.finditer(code)]
    return wrong, look


# ---------------------------------------------------------------- the game beside it

CLOSE, MOST_SAID = "close", 140


def held(copy_game, said, since):
    """(what the person is to read: "" when the game is close to its star, what is missing, in a sentence) of what somebody says about the two beside each other.
    since: when the looks of the game were saved last, in seconds. (None, "") for a game without a star."""
    import styles
    game = Path(copy_game)
    if not styles.star(game):
        return None, ""
    how = "`python tools/styles.py beside %s` lays the newest pictures of the game (`python tools/godot_run.py picture`) under it" % fc.typed(game)
    try:  # both: laid beside it now, the pictures of an older save would show what is not there any more
        taken = [path.stat().st_mtime for path in (game / ".studio/look.png", *(game / ".studio/walk").glob("*.png")) if path.is_file()]
        seen = bool(taken) and min(max(taken), (game / styles.BESIDE).stat().st_mtime) >= since
    except OSError:
        seen = False
    if not seen:
        return None, "nobody has looked at the game beside its north star as it is saved now: %s. Open it, and say with --star what you see" % how
    said = records.one_line(said or "")
    if not said:
        return None, "the person wants to know how close the game is to its north star (%s). Say it behind --star: %s, or what is different, in one short sentence, " \
                     "such as --star \"The houses are paler than in your picture.\"" % (how, CLOSE)
    if said.lower().rstrip(".") == CLOSE:
        return "", ""
    if len(said) > MOST_SAID or " " not in said:
        return None, "--star is one sentence for the person, at most %d signs, or %s" % (MOST_SAID, CLOSE)
    return said[:1].upper() + said[1:].rstrip(".") + ".", ""


def last_said(events, slug):
    """What the person reads of the newest piece in their game beside the star: "" for close, a sentence, or None while nobody has said anything."""
    last, of = None, {}
    for e in events:
        data = e.get("data") if isinstance(e.get("data"), dict) else {}
        if e.get("project") != slug:
            continue
        if e.get("type") == "style.taken":
            last, of = None, {}  # what was said was said about another one
        elif e.get("type") == "ticket.verified" and isinstance(data.get("star"), str):
            of[e.get("ticket")] = data["star"]
        elif e.get("type") == "ticket.landed":
            last = of.pop(e.get("ticket"), last)
    return last
