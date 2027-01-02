# Photographs for a game that looks as real as it gets

Status: built on 2027-01-01. The goal, in the owner's words: "yes you can build it so that the studio can fetch free photo materials". They had been asked for
stone, wood, grass and skies from polyhaven.com, for realistic games, switched off until each person turns it on.

## What a person gets

A game in the looks "As real as it gets" and "Photographed miniature" can wear photographs of real rock, bark, planks, roofs and ground. It is off until they
click "Fetch them" on their own page, in their own studio. Without it everything looks and works as it did. Skies are for later.

## The library

[Poly Haven](https://polyhaven.com) gives its photographs away for every purpose, also in a game that is sold, without naming anybody (CC0). Its service costs
nothing and needs no key. It asks programs for two things, and gets them: each request says the program's name, and where its things are offered stands where they
come from, in a plain line. `https://api.polyhaven.com/files/<id>` says for each photograph which files there are, how large, and the sum of each (md5);
`/info/<id>` its name and who made it. The files lie at `https://dl.polyhaven.org/`.

## How it goes

1. **One click, one fetch.** The click switches it on (`photos.set` in the log, C19), and the studio's own program `tools/photos.py fetch` brings the whole set once,
   in the background: 19 materials, about 50 MB. The page says how far it is. After that nothing is asked for any more, whatever is built: no agent needs the
   network, and nothing stops when the service is away for a day. What did not come is fetched by another click.
2. **Only what stands in `catalog/photos.json`.** For each material one photograph and one or two others, should the first be gone; how wide the piece is that it
   shows; how much its light, dark and colour count. Only from the two addresses above, only https, and no redirect is followed. Only jpg, each held against its
   size, its sum and how it begins; at most 8 MB a file and 120 MB altogether. At most three requests at a time, one polite second try, and a time limit for
   each. What is missing or wrong is left out and said, and the rest works. Never lies half a photograph under its real name.
3. **Where they lie.** `.studio/photos/<material>/colour.jpg`, `normal.jpg`, `arm.jpg` (shade, how rough, metal) and `height.jpg`, once for all games, not in git. A few
   have no height. `photos.json` beside them says what each is.
4. **In a game.** `Assets/Photos/<material>/` with the same files, and `Assets/Photos/PHOTOS.txt` with a line for each: `rock: rock_face_03, 2.7 m, 0.95` (which one, how many
   metres the piece is wide, how much it counts). They belong to the game and are kept with it, so a finished program has them without the network. `Game.csproj`
   builds them into the game's own code, and a `.gdignore` keeps Godot out. `Assets/ORIGINS.txt` and the READ ME of the finished program say where they come from.
5. **The kit puts them on** (`Kit/Photos.cs` and the surfaces that read it), by the name of the material, in the two looks `real` and `model` alone. Every other look ignores
   the folder. While it draws it says which ones its surfaces ask for: `[photos] grass path rock`, the last line counts.
6. **Which a game gets.** The names in that line, and no others. So the studio first lays all of them into a copy that is thrown away again, draws, and reads the line:
   - the pictures of a card, when a scene is drawn in one of the two looks (`tools/styles.py`), and a game that is there, drawn in one of them (`again`). The names
     are kept beside the pictures (`.studio/styles/photos.json`);
   - when the person takes such a look, the game and its sketch get what that picture wore (`tools/star.py`, `tools/drafts.py`);
   - when a builder draws a picture of its copy, the copy gets what is new (`tools/godot_run.py picture`), and it is saved with the piece;
   - a game that looks like that already, and that something was built in, is offered them once, "stone, wood and ground from photographs", as a request like any
     other (`tools/older.py`). With the person's yes it goes its normal way.
7. **Off again.** Nothing new is given out, and after one question `.studio/photos` is deleted. Games keep what they have.
8. **Nobody but the person switches it on.** The dashboard takes the click (`POST /api/run`, `photos-on` and `photos-off`), a guard stops every agent that tries to fetch or to
   delete, and the tool refuses whoever is not the person, and everybody while it is off. Nothing else in the studio fetches anything this way.
9. **What is sent:** the program's name and which photograph. Nothing of the person, the game or the folder. The page says so, and that the service sees the Internet
   address, as every page that one opens does.
10. **Tests never use the network.** They ask a pretended library on 127.0.0.1, and its address counts only there (`STUDIO_PHOTOS_FROM`). No agent may set it.

## What was left out, and why

- Pictures that were drawn for an open card before the photographs came stay as they are: the card is about these very pictures. The line on it says so.
- A higher resolution than 1k: four times as much to fetch and to keep in each game, for what one sees only from very near.
- A choice of photographs for the person: one set that fits together comes first. Which one a material wears can be changed in `catalog/photos.json`.
