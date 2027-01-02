# A north star for the look

A wish of the person who owns this studio, from 1 January 2027:

> To go one step above the model iteration, when a user first starts a game, there should be a graphical north star set that the game follows, aka
> ultrarealistic, pixel art, etc. Ideally we can offer multiple views of the ideas as well so they can see before they commit.

This page holds the names and shapes that several builders rely on. Who changes one changes it here.

## 1. What the person gets

They write their idea. At once, before anybody has worked, they see what a game of this studio can look like: one scene in every style, such as pixel art,
watercolour or as real as it gets, each a picture that the game engine itself has made, and a click shows it large and from other sides. Who knows already
what they want says so there. Nobody has to.

A few minutes later they see their own idea. Not one drawing but the same moment of their game in several styles, and each of them in three views: the
whole, the same in the evening with its lamps, and close up, where one sees the figure's face. What they see is no promise. The game engine has drawn it
with the same code that will draw the game. They take one with one click, or say in their own words why none is right, and see others.

What they have taken is the north star of the game. It stands at the top of the game's page, beside the game as it is now. All that is built later is
drawn in it: places, people, words, the pause, the finished program's icon. Whoever builds or checks a piece holds it against the star. Nobody but the
person changes it. They can at any time: "Show me my game in another style" draws the real moments of their game in each of them, and a click takes one.

## 2. The words

- **Style**: how everything is drawn. It has a short name in files (`pixel`) and one for people ("Pixel art").
- **Picture**: what is to be seen, and its colours. A letter: `a`, `b`, `c` are the designer's drawings in docs/drafts. `scene` is one that is built.
- **View**: `whole`, `evening`, `near`.
- **Star**: the style and the picture that the person has taken, and its three views as files.

## 3. The files

- `catalog/styles.json`: all styles, in the order in which they are shown.
  `"pixel": {"name": "Pixel art", "says": "Large square points and few colours, as on an old console.", "for": "both", "letters": "pixels", "draw": ["..."]}`.
  `for` is `flat` (two dimensions), `deep` (three) or `both`. `letters` is a font of catalog/fonts.json that comes with the style, or "". `draw` holds
  two to five short rules for whoever draws or builds in it ("No line thinner than 4 units: it would break into single points").
- `dashboard/static/styles/<style>-<view>.webp`: the studio's own example of each, at most 800 wide, under 60 KB, made by `tools/styles.py samples`.
- `Assets/STYLE.txt` in a game: the style's short name in the first line, then lines such as `palette: 0b0d1a 1b2140 323c63`, which
  `tools/palette.py` takes out of the drawing, and `points: 180`, how many points pixel art has from top to foot. Game.csproj takes it into the program, Kit/Style.cs
  reads it. Without the file the game is drawn as the kit does it by itself: `book` in two dimensions, `toy` in three.
- `docs/star/whole.webp`, `evening.webp`, `near.webp` in a game: the star, the very pictures that the person has clicked. They belong to the game and are tracked.
- `docs/direction.md`, under "Look": `The style: Pixel art`, below `The picture: docs/drafts/b.svg`.
- `.studio/styles/<picture>-<style>-<view>.webp` in a game's folder: what the person chooses from, 1280 wide, under 240 KB. Not tracked.
- `.studio/styles/speed.json` beside them: how quickly each look runs on this very computer, `{"scene": {"real": {"fps": 14.2, "settled": 3.1, "window": [1920, 1080],
  "card": "...", "others": 3, "at": "..."}}}`, as far as a graphics card draws here. `tools/speed.py` decides what counts, by the rule of `tools/pulse.py`. Not tracked.

Only the person's click writes `Assets/STYLE.txt`, `docs/star/` and the line in docs/direction.md: through `tools/styles.py take`, which wants the answer or
the click, as every decision does (C3). `tools/star.py` does it: it writes them in one go, with the very pictures that the person has chosen from, writes
`style.taken` into the log and saves all of it in git. The edit hook, the shell guard and C7 of `tools/checks.py` hold this. C7 also finds a view that switches
the style off. What only may lie in front of it is a sentence behind a check that passes, for whoever looks at the pictures. With its yes, QA says how the
game looks beside the star (`worktree.py verify --star`), and the person reads that under their star as soon as the piece is in the game.

## 4. In the game

`Assets/Game/Kit/Style.cs` is the switch, and each style is a class in a file of its own beside it. Its head says what a style can change: a pass over the
finished picture (`Pass`, and `Deep` where three dimensions need another one), whether shapes are made of few flat triangles (`Folded`), how painted
things take the light (`Light`), what three dimensions get once (`Dress`), how a drawing is changed before Godot draws it (`Cut`) and what shadow it throws on what lies behind it (`Shadow`).
With `Outline` and `Ink` each drawing has a line around it, whatever lies behind it: it is made once, as the drawing's picture is (`Kit/Rim.cs`).
`space.Lines(colour, width)` in `Dress` gives lines around things that have depth (`Kit/Lines.cs`), and `space.Over(code)` a shader that knows how far away things are.
A pass that looks at the picture more softly asks `level_(how many units)` for the copy to read. Godot's two renderers blur these copies to
a different degree, so a number that fits in one of them loses its lines in the other. Judge a pass in Forward+, as the games run, and not with `gl_compatibility`.
`Kit/Front.cs` draws the words on a page of their own in front of a pass, so they stay sharp. Nobody who builds a view thinks of any of it.

- `STUDIO_STYLE=<style>` shows a game in another style. For the studio's pictures only: nothing is written. It can say all that the
  file says, with `;` in place of a new line.
- A style holds in every window, at every hour, in motion and in the pause. Nothing flickers or swims when the camera moves slowly.
- Faces, what one steers and what one wants to reach are told at a glance, also at night, also on a small laptop.
- It costs little: at most 20 readings of the picture for each point of the window, and a style that needs more works on a smaller copy.
- The letters are those of the style, and they can be read.

## 5. `tools/styles.py`

- `styles()` gives catalog/styles.json; `fits(deep)` the names of those for three dimensions or for two; `chosen(game_dir)` the style of a game or "";
  `star(game_dir)` the files of its star, `[]` without one.
- `list [<game>]`: each style with its name and what one sees, and of a game how quickly its looks run on this computer.
- `show <game> [a b c | scene] [--in pixel,water] [--views whole,evening,near]`: draws these with Godot and says where they lie and what is wrong with one. One
  start of Godot for all of them: a prepared project lies in `.studio/styles/` of the studio, so that a picture takes a second and no build.
  `.studio/styles.png` of the game shows all of them beside each other. Behind the pictures of a style the same view runs for a second in a window of 1920 x 1080
  where a graphics card draws, and `show` says what came of that. The second begins when the view runs as quickly as it will, three to twelve seconds after the
  first picture of it, and twelve at least before one is called too much for this computer (`tools/godot_settled.gd`).
- `take <game> <style> [<picture>] --answer Q-...`: the person's choice, with everything in section 3. On the page the click does it.
- `beside <game>`: the star and the game as it is now, in one picture, for the builder, the reviewer and QA.
- `again <game> [--in ...]`: the newest moments of the game itself in other styles: `.studio/styles/now-<style>-<1 to 3>.webp`. The game is timed behind them.
- `samples`: makes the studio's own examples anew, and says how quickly each look runs here. For whoever works on the studio.

A drawing says in its first line what its views need: `<svg ... data-lamps="300,120 640,80" data-near="420,200,320">`: where lamps shine in the evening, in
units of the picture (a third number says how far one shines, else 130), and the left edge, the top and the width of the close view. Without them it has no lamps, and the near view goes to its middle.

A game in three dimensions is not drawn but built, in a few lines of the kit: `docs/drafts/scene.cs`, a class `Scene : Stage` with its `Begin`, and three cameras.
`templates/scene/` holds the example. It is built once and looks at `StudioStyles.View` in its `Live`: "whole", "evening" or "near". What one sees is then what the game can do.

## 6. On the page

- `GET /api/styles`: `[{"id", "name", "says", "for", "views": [3 addresses]}]`, for the gallery at the start.
- `GET /api/picture?project=<slug>&style=<picture>-<style>-<view>` and `&star=<view>`: one picture.
- The question about the pictures has the field `look` as it has now, and each of its choices may have `"styles": ["water", "pixel", "book"]`, the suggested one
  first. The card shows each picture in its styles and views; the answer holds both in the field `look`: `{"choice": "b", "style": "water", "words": ""}`. Both are taken with the one click.
- `GET /api/studio` says in `speeds` how the looks of each open card run on this computer: `{"Q-0007": {"scene-real": {"fps": 14.2, "tone": "poor", "says": "Too much
  for this computer: about 14 pictures a second"}}}`. The card shows the sentence under the name of the style that is large, and nothing where nothing was measured.
  It lies beside the questions, for a question whose own data change is another card to whoever has it open. The moments of a game in other styles have the same in `speed`.
- `POST /api/styles` `{"project", "do": "show"}`: the game itself in other styles, made in the background. `{"do": "take", "style"}`: the person takes one.
- The state of a game has `star`: `{"style", "name", "views": [...], "now": <address of the newest picture>, "said": <what QA said of the newest piece beside
  the star: "" for close, a sentence, or null>}` or null.

## 7. The way of a new game

1. The idea is written. The page shows the gallery. A click on a style there is a wish and no decision: it is kept with the idea, as `about: "style water"` of the wish.
   Words count as much: who writes "as real as it gets" or "a pixel art game" has named a style too (`styles.named`). What they do not want, and what is about
   something else than the look ("realistic weather"), names none.
2. The `designer` draws the three pictures as it does now, each for the style in which it is strongest, or all three for the one that the person has named. In three
   dimensions it builds the one scene, which is then in place of all three.
3. `tools/styles.py show` draws them in four to six styles that fit. The suggested style comes first. The designer does it itself, as its last look, so that the
   question can be asked at once.
4. The question. Meanwhile the sketch goes by the suggested picture and the suggested style: its copy gets a STYLE.txt of its own, which says "suggested". A scene
   is the same in every style, so the sketch takes it as soon as it is drawn, and waits for no click. Before there is any picture it wears the style that the person
   has named with their idea, from the moment its copy is made, and its ticket says which.
5. The click takes both. When it is another than the suggested one, the sketch changes its dress at once: a style is a file, and no work. What was only suggested
   never comes into the game: without a click it is drawn as the kit does it by itself.

`docs/drafts/scene.cs` is no part of the game: `Game.csproj` leaves `docs` out. An older game whose project would build it gets three drawings, also in three
dimensions, and `tools/styles.py show` says so.

A game that was begun earlier has no star. Its page offers "See your game in other styles", when its files know styles. Otherwise `tools/older.py` brings them first.

No style makes the pictures of a flat game real. So there `real` stands among the others with the studio's own example, which says that it is one, and "Show me my game like this"
is a wish about `style real`. It takes nothing: the designer builds `docs/drafts/scene.cs` of a moment of the game as it is now, and they are asked. After their yes a ticket gives the
game its view in three dimensions, and its rules stay. When they want none of it, the game keeps the look that it has.
