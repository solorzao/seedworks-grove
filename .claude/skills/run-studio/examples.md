# Whole questions

For `python tools/question.py ask --project-dir games/frog drafts/<name>.json`. The game is a pretended one: take over the shape, and find the words anew for each game. In `then`, `<Q-id>` is the question itself: its number is not known before it is asked.
`ask` refuses more than three questions, and more than 150 words above them: aim at 120. What the studio can measure itself, such as how smoothly it runs, it measures. It asks what one feels, and lets that stay empty: {"id": "stutter", "label": "Did it stutter anywhere?", "must": false, "words": "may"}.

## The first questions about a new game
What the person wrote with their wish: "a frog that crosses a road, my kid should be able to play it". The label of a choice with `into` is a sentence that can stand on their page. The first one here stands for their own words, however long they are: it names their wish (`python tools/wish.py list --all` has its real number), the page shows the whole text below the label, and `write` puts that text under the heading. What their sentence says already is read back and not asked: here, who it is for. When they name a computer, such as "my old laptop", a field reads that back, with `["runs-on laptop"]`, `["runs-on computer"]` and `["runs-on gaming"]` in the `decides` of its choices: the plan goes by it, and nobody but the person says it. Else there is no such field, and it is an ordinary computer. A choice that answers a part of the first stage whole marks it (`decides`). The last one is their decision about the first stage: `approve` writes it down, no card comes after it, and the same yes marks what every first version needs. Nobody can tell that from a list before there is a game, so nobody is asked. No other question belongs here: the next example has the rest.
```json
{
 "title": "The Frog: what kind of game is it?",
 "text": "You want to make a game about a frog that crosses a road. Three questions, and the studio begins. Each has a suggestion, and one click takes them all. You can change everything later.\n\nWhat you answer is written into the pages of your game exactly as it stands here.",
 "fields": [
  {"id": "hook", "label": "This is your game, as you have said", "help": "When it is right as it stands, click your own words. Else write it anew, as you would say it to a friend who has ten seconds.",
   "into": "docs/concept.md#Hook", "suggest": "yours", "words": "may",
   "choices": [{"id": "yours", "label": "Your own words, as you sent them", "wish": "W-1a2b3c", "means": "They stand on the page of your game exactly like this", "decides": ["needed idea", "done idea"]},
               {"id": "longer", "label": "You are a small frog on a busy road. My kid can play it, and it is exciting but never mean.", "means": "Says also how it should feel", "decides": ["needed idea", "done idea"]}]},
  {"id": "loop", "label": "What does the player do again and again?", "help": "Three to five short steps: what their hands do, what they see then, and why they go again.",
   "into": "docs/concept.md#Core loop", "suggest": "hop", "words": "may",
   "choices": [{"id": "hop", "label": "Wait for a gap, hop one lane, see the cars pass, hop again. At the far side the road gets a little busier.", "means": "Short and quick, about finding the right moment", "decides": ["needed core-loop", "done core-loop"]},
               {"id": "collect", "label": "Hop from lane to lane and pick up flies on the way. The more flies, the more points.", "means": "Slower, about which way to take", "decides": ["needed core-loop", "done core-loop"]}]},
  {"id": "begin", "label": "Shall the studio begin with this game?", "gate": "concept", "suggest": "yes", "words": "may",
   "choices": [{"id": "yes", "label": "Yes, begin", "means": "You soon see three pictures of how it may look, and play a quick sketch. The first version is one whole round, with good controls, what one must read while playing, a first look and a few sounds",
                "decides": ["approve", "needed controls", "needed core-loop-playable", "needed one-round", "needed on-screen-info", "needed placeholder-look-and-sound"]},
               {"id": "no", "label": "Not yet", "means": "Say below what is not right. The studio asks again about that"}]}
 ],
 "about": ["frog concept", "frog idea", "frog core-loop", "frog controls", "frog core-loop-playable", "frog one-round", "frog on-screen-info", "frog placeholder-look-and-sound"],
 "then": "The game is games/frog. 1. `python tools/question.py write <Q-id>`, with `--leave-out <field>` for each field whose words answer nothing, such as \"I don't know\". 2. The clicks have marked the parts, and `show` says which. Where they wrote their own words and chose nothing, hold them against the `enough` of that part in catalog/game-map.json, and when it has every piece mark it needed and then done: `python tools/game_map.py mark --project-dir games/frog <part> needed --answer <Q-id>`. 3. Close this one, and commit games/frog/docs, games/frog/game-map.json and log/events.jsonl. 4. On begin=yes the first stage has its yes already, and whats_next.py names the rest: what is missing as one small question without `gate`, as in the next example, and the plan, which does not wait for it. On begin=no, or words alone: a new form with only what they name, and with the field `begin` once more."
}
```

## What is still missing about a new game
After their yes, beside the pictures and the sketch: nothing waits for it. How big it gets and when one stops are one question, for nobody can tell them apart before there is a game. Leave out what they have said.
```json
{
 "title": "The Frog: three more things about your game",
 "text": "Your frog game has begun, and its pictures and a quick sketch are being made. Nothing waits for your answer: until it is there, the studio goes by what it suggests.\n\nThree things only you can say: how a round ends, what somebody should remember, and when it is enough. One click takes what is suggested.",
 "fields": [
  {"id": "end", "label": "How does a round end, and what is counted?", "help": "Can one lose or win, and what does one see then?",
   "into": "docs/design.md#Mechanics", "suggest": "three", "words": "may",
   "choices": [{"id": "three", "label": "Three lives, and a car takes one. The game counts the roads crossed, shows them after the last life, and starts again at a key.", "means": "Forgiving, with a number to beat", "decides": ["needed win-lose-score", "done win-lose-score"]},
               {"id": "one", "label": "One touch of a car ends the round. The game counts the lanes, and starts again at a key.", "means": "Hard and very short", "decides": ["needed win-lose-score", "done win-lose-score"]}]},
  {"id": "moment", "label": "Which one moment should they remember?",
   "into": "docs/design.md#Feel notes", "suggest": "quiet", "words": "may",
   "choices": [{"id": "quiet", "label": "On the far side the road goes quiet for a breath, and the frog croaks once, proudly.", "means": "Relief, after all that noise"},
               {"id": "under", "label": "A truck rolls right over the frog, and there it still sits, with huge eyes.", "means": "A fright, and then a laugh"}]},
  {"id": "scope", "label": "How big may it get, and when do you stop?", "help": "How much of your own time it gets, and how you notice that it is no fun.",
   "into": "docs/concept.md#Scope", "suggest": "small", "words": "may",
   "choices": [{"id": "small", "label": "One screen, on this computer, with the arrow keys. No story and no levels. After two evenings I play three rounds: it is no fun when I want no fourth, or cannot say why a car hit me. Then I make it smaller once, and after that I stop.", "means": "Small enough to finish", "decides": ["needed size-and-platform", "done size-and-platform", "needed kill-criteria", "done kill-criteria"]},
               {"id": "more", "label": "Several roads, on this computer, with the arrow keys. No story. After ten evenings my kid tries it: it is no fun when they put it down within two minutes, or ask what to do. Then I stop.", "means": "More to see, and more that can go wrong", "decides": ["needed size-and-platform", "done size-and-platform", "needed kill-criteria", "done kill-criteria"]}]}
 ],
 "about": ["frog concept", "frog win-lose-score", "frog size-and-platform", "frog kill-criteria"],
 "then": "The game is games/frog. 1. `python tools/question.py write <Q-id>`, with `--leave-out <field>` as always. 2. The clicks have marked the parts. Their own words without a choice you hold against `enough`, as with the first form: `python tools/game_map.py done --project-dir games/frog <part> --answer <Q-id>`. 3. Close this one, and commit games/frog/docs, games/frog/game-map.json and log/events.jsonl. When a plan stands there already, the tech-lead agent changes by it what is not begun."
}
```

## Which picture is it?
Three pictures of the designer, in the order in which they lie beside each other, each in four to six `styles`, the one that suits it best first. `python tools/styles.py show` says when enough of them is there, and the page shows each style from three sides: the whole, the evening, and near. The label is the name of the picture, which tells its light, its weather or its mood and never a style, and `means` one sentence of what one sees. The names stand above the large picture and the sentence below it, and the label comes onto their page with the choice. `none` has no picture, and `ask` puts one more without a picture before it by itself: `real`, "As real as it gets", for a drawing cannot become that. In a game with three dimensions there is one scene, so one choice with a picture, `docs/drafts/scene.cs`, with `real` among its styles each time, and `none`. When they have said that they like a style, the text says what became of that: "You liked pixel art: it comes first in all three", or that it does not fit, and what is nearest. The click takes picture and style, and writes both down.
```json
{
 "title": "The Frog: which of these is your game?",
 "text": "This is how your frog game could look. It is not built yet: these are three pictures of the same moment, and the game's own code has drawn each of them in several styles. Look at them in the evening and from close by, too. What you take is the star that your whole game follows.\n\nThe studio suggests the night, as a comic: the frog is the one bright thing in it, so nobody loses sight of it between the cars.\n\nNothing waits for your answer. Until it is there, the studio goes by the picture that it suggests.",
 "fields": [
  {"id": "look", "label": "Which one is it?", "help": "Below you can say what should be different in it.", "into": "docs/direction.md#Look", "suggest": "b", "words": "may",
   "choices": [{"id": "a", "label": "Sunny road", "means": "A bright road with round, shiny cars, and a green frog that looks up at you", "picture": "docs/drafts/a.svg",
                "styles": ["book", "paper", "water", "pixel"]},
               {"id": "b", "label": "Warm night", "means": "A dark blue road, headlights that glow, and a frog as yellow as a lamp", "picture": "docs/drafts/b.svg",
                "styles": ["comic", "pixel", "water", "wood"]},
               {"id": "c", "label": "After the rain", "means": "Puddles that mirror the sky, cars that splash, and a frog in a red raincoat", "picture": "docs/drafts/c.svg",
                "styles": ["water", "paper", "book", "pixel"]},
               {"id": "none", "label": "None of these", "means": "Say below what is missing. You get three others"}]}
 ],
 "about": ["frog look"],
 "then": "The game is games/frog. Their click has taken the picture and the style already, and the sketch wears it. Only when `show` says that it is not done: `python tools/question.py write <Q-id>`, then `python tools/styles.py take games/frog <style> <picture> --answer <Q-id>`. Words of theirs are a wish about the look: they stand on their page, and who draws goes by them first. Close this one, and commit games/frog and log/events.jsonl. On none, whats_next.py names the pictures again: the designer draws the next three after their words. On real it is no look yet either: write, close, and whats_next.py names the scene that the designer builds, about which you ask them next. When they have chosen another one than b, and a ticket that draws something is being built or in the game: the tech-lead agent makes a ticket that gives the game the chosen picture. Another style alone is no work: the game wears it by itself."
}
```

## How shall the story go?
Only for a game in which somebody finds out, looks for or brings back something. Here the idea would have been "a frog finds out where its pond has gone". The designer's words stand here as they are: the name of each story is the `label`, what one feels at the end is `means`, and the story itself is the `text`. `write` puts all of the one they chose, and what they add, under Story of their page.
```json
{
 "title": "The Frog: how shall the story go?",
 "text": "Your idea says that the frog finds out where its pond has gone. Nobody has said yet where it is, and that is yours to choose. The pictures and the sketch are being made meanwhile.\n\nThe studio suggests the first: each garden can tell one piece of it, and the last picture needs no words.",
 "fields": [
  {"id": "story", "label": "Which one is your story?", "help": "Click one, mix them in your own words, or tell quite another.", "into": "docs/design.md#Story", "suggest": "cups", "words": "may",
   "choices": [{"id": "cups", "label": "A cup from everybody", "means": "Warm, and a little ashamed",
                "text": "The frog wakes up, and where the pond was there is mud. In every garden somebody has something new: a full watering can, a bird bath, a vase. Each says that they took only one cup, because the summer was so hot. None of them knew of the others. The frog tells them, one after the other, and each goes quiet. At night they all come with what is left, and it is just enough for one small frog to sit in."},
               {"id": "rain", "label": "The pond went for rain", "means": "Calm, like waiting together",
                "text": "The snail says that the pond simply left. The frog laughs, and then it finds wet, round footprints across the road and up the hill. Everybody whom it asks has shown the pond the way. The pond was running dry, and did not want the frog to notice. It lies in a hollow on the hill and waits for a cloud. They wait together, and in the last picture it rains."},
               {"id": "wall", "label": "Not finished yet", "means": "Surprised, and then glad",
                "text": "Up the stream somebody has built a wall, and behind it lies all the water, deep and still. The beaver is proud: it is to be a lake for the frog, a surprise, and it is not finished. Nobody had told the beaver that a frog has only one pond, and sleeps in it. They pull out one branch together. Then both are there, the old pond and the new lake, with a small fall of water between them."}]}
 ],
 "about": ["frog story"],
 "then": "The game is games/frog. 1. `python tools/question.py write <Q-id>`: the story and their words come under Story of docs/design.md. 2. Close this one, and commit games/frog/docs/design.md and log/events.jsonl. Then whats_next.py names the plan. When a plan stands there already, the tech-lead agent changes by it what is not begun, and for what is built another way a ticket is made."
}
```

## Is this your whole game?
Only for a game with several places: whats_next.py names it, and gives the fields of the places. The pictures stand in a row, the first place as it is in the game. Name and sentences of the others are in their pictures, so only the first has a `label` and a `help` here. Each place has room for what should be different there. The last field is the yes to all of them, and its `help` writes itself. The text gives away no more than the pictures do.
```json
{
 "title": "The Frog: is this your whole game?",
 "text": "The first garden is being built. Meanwhile the studio has drawn where the frog goes from there, in the picture that you chose: three more gardens, from the evening to the next morning.\n\nLook at them from left to right. Nothing waits for your answer, and each garden is built only when you have played the first one and said yes to it.",
 "fields": [
  {"id": "place-1", "label": "The garden with the mud", "help": "Here it begins: where the pond was, there is mud. The snail knows more than it says.", "picture": "game"},
  {"id": "place-2", "picture": "docs/drafts/place-2.svg"},
  {"id": "place-3", "picture": "docs/drafts/place-3.svg"},
  {"id": "place-4", "picture": "docs/drafts/place-4.svg"},
  {"id": "places", "label": "Shall your game go on like this?", "into": "docs/design.md#Places", "suggest": "yes",
   "choices": [{"id": "yes", "label": "Yes, this is my game", "means": "One click for all of them"},
               {"id": "again", "label": "Draw them all again", "means": "Say below the pictures what is missing"}]}
 ],
 "about": ["frog places", "frog more-to-play"],
 "then": "The game is games/frog. On yes: 1. `python tools/question.py write <Q-id>`: each place to which they wrote nothing comes under Places of docs/design.md. 2. `python tools/game_map.py mark --project-dir games/frog more-to-play needed --answer <Q-id>`. 3. Close this one, and commit games/frog/docs, games/frog/game-map.json and log/events.jsonl. On again: only close it and commit. whats_next.py names the places that are to be drawn again, and the tickets for the others when the first place has its yes. What they wrote to the first place is a wish about what is built: the item `wish` in run-studio."
}
```

## Another way for your story
Only for a game whose story stands on its page as a line, after they have pressed "Show me other ways": whats_next.py gives the field. Names and sentences are the designer's as they stand, what becomes better and what is lost. The page draws the line of each, so the text tells nothing of how they go.
```json
{
 "title": "The Frog: which way shall your story go?",
 "text": "You said that nothing ever goes wrong on the way to the last garden. The studio has drawn two ways in which something does. What is new, changed and gone is marked in each line.\n\nIt suggests the first: the frog has to ask for help there, and that is what the whole story is about.",
 "fields": [
  {"id": "way", "label": "Which way shall it go?", "help": "Click one. What should be different in it you can write below, and you see it drawn once more.", "suggest": "a", "words": "may",
   "choices": [{"id": "a", "label": "The cup falls", "means": "The frog loses all it has carried, and has to ask once more. The quiet walk over the hill is lost", "story": "docs/drafts/story-1a.txt", "decides": ["take-story story-1a"], "outcome": "Your story goes like this from now on. The studio looks what that changes in your game."},
               {"id": "b", "label": "The snail was first", "means": "Somebody else tells the frog the truth, and too early. The surprise at the pond is smaller", "story": "docs/drafts/story-1b.txt", "decides": ["take-story story-1b"], "outcome": "Your story goes like this from now on. The studio looks what that changes in your game."},
               {"id": "none", "label": "Leave it as it is", "means": "Nothing changes", "outcome": "Your story stays as it was."}]}
 ],
 "about": ["frog ways", "frog W-1a2b3c"],
 "then": "The game is games/frog. Their click has taken the way already, and whats_next.py names what it means for the plan. Only their words are left: the designer agent writes two or three more ways after them, from docs/story.txt as it is now (docs/drafts/story-2a.txt and so on), and you ask anew like this. Then close this one, and commit games/frog/docs and log/events.jsonl."
}
```

## The yes to the plan
In a game that tells a story `docs/story.txt` stands first in `show`, and the card draws its line.
It names the pieces in the order in which they come, each in a line of what one can play then, and at most seven lines: what is small or comes late is one line together, for the page lists all of them. A piece that could not be cut has its reason in its ticket (`whole:`), and the card shows it by itself.
The text says nothing about when building begins: the page does, for it can begin before the yes. The page says too that they can play the sketch first, when they have not.
Here the sketch was T-0001, and the first field is about it. What the person has said about it before stands in the text as done: "You said that the cars come too fast. They are slower now." Without a sketch the line `play`, that field and the sentence about it stay away.
```json
{
 "title": "The Frog: shall it be built like this?",
 "text": "First comes the sketch that you have played, made to last, and with slower cars as you wished. The first piece of a game can take an hour or two. Then it grows by small pieces, and you can play it after each.\n\n## In this order\n- First: the whole game, from the first hop over four lanes of cars to the next try\n- Three lives, and the number of roads crossed\n- After the last hop the road goes quiet for a breath, and the frog croaks\n\n## First numbers, chosen for you\n- A hop takes a quarter of a second, a car needs four seconds from side to side, and the gaps are two frogs wide\n\nOther numbers can be tried out when you have played it. All of it stands below in full, and you need not read it to answer.",
 "fields": [
  {"id": "sketch", "label": "You have played the sketch. What should be different?", "help": "Too fast, too hard, something is missing: a few words are enough, and it can stay empty. The plan is changed by it before anything is built.", "must": false, "words": "may"},
  {"id": "plan", "label": "The plan", "suggest": "yes", "words": "may",
   "choices": [{"id": "yes", "label": "Yes, build it", "means": "With what you have written. You hear from the studio when there is something to play"},
               {"id": "change", "label": "Change something", "means": "Say below what. You see the changed plan here"}]}
 ],
 "play": "sketch",
 "show": ["docs/spec.md", "tickets/T-0002.md", "tickets/T-0003.md", "tickets/T-0004.md"],
 "about": ["frog plan", "frog T-0002", "frog T-0003", "frog T-0004"],
 "then": "The game is games/frog. On plan=yes without words: T-0002 is in ready already, for the others build on it. Close this one, commit games/frog/tickets and log/events.jsonl, and begin T-0002 at once (the skill build). The other two go through the tech-lead agent to ready meanwhile. Words beside a yes, or under sketch: the tech-lead agent puts them into the spec and the tickets first, you commit and close this one, and begin without asking again. T-0002 does not begin before this one is closed. On plan=change: the tech-lead agent changes docs/spec.md and the tickets by their words. Commit that and close this one. whats_next.py names the plan again then: ask anew, with what is new in the text."
}
```

## A piece of work that does not go on
```json
{
 "title": "The Frog: may a car wait when the frog is in front of it?",
 "text": "Your frog game can be played up to the third lane. The piece that is being built now is the end of the road, where the frog climbs onto the far side.\n\nThe rules say two things that do not go together: a car never stops, and the frog is safe as soon as it touches the far side. In the last lane both happen at the same moment, and the studio has tried three times to do justice to both.\n\nIt suggests that the frog is safe. Whoever has come that far should not lose there. Everything else goes on meanwhile.",
 "fields": [
  {"id": "far-side", "label": "What happens when a car and the frog reach the far side at the same moment?", "suggest": "safe", "words": "may",
   "choices": [{"id": "safe", "label": "The frog is safe", "means": "The last hop always counts, and the game gets a little easier"},
               {"id": "hit", "label": "The frog is hit", "means": "The last lane stays as dangerous as the others"},
               {"id": "give-up", "label": "Leave this piece out altogether", "means": "The round ends in the last lane. What was built for the far side is thrown away", "decides": ["give-up T-0004"]}]}
 ],
 "about": ["frog T-0004"],
 "then": "The game is games/frog, the ticket T-0004, blocked after three rounds; its copy is still there with the tests of qa. On safe or hit: the tech-lead agent writes it into section 2.4 of docs/spec.md and into the ticket's Acceptance criteria. Commit that, close this one, and go on as .claude/skills/build/SKILL.md says at 'A ticket in `blocked` goes on', at step 3. On give-up their click has given the ticket up already: `python tools/worktree.py remove --project-dir games/frog T-0004`, close this one, and commit the ticket and log/events.jsonl."
}
```

## What would do your game good?
The designer's points, at most two, those that do the most, after its look at the whole game. Each is a draft of a request before you ask: `python tools/request.py new --project-dir games/frog --part more-to-play --ask ' <its first sentence>'`, which gives the number for `decides`. The label is that sentence as it stands, for the click is the yes to that request and nobody asks again, and `help` is the second one, what one sees now. What would cost money or take something away the sentence says itself. Each field is one point, and the last one is for what they have noticed themselves: it can stay empty, so one click takes all that is suggested.
```json
{
 "title": "The Frog: what would do your game good?",
 "text": "Everything that was planned for your frog game so far is built. So the studio has looked at it as somebody does who sees it for the first time, a whole round from the first hop to the last life. These two things would do it the most good, it thinks. Whether they make it more fun, only you can say: play a round first if you like.\n\nWhat you say yes to is built, and you hear when you can play it. Should it cost something or take something away, you are asked about that first. What you leave is not suggested again.",
 "fields": [
  {"id": "trucks", "label": "In the last lane long trucks come with a horn and a wide gap behind them, so that the end of each road is a moment of its own.", "help": "Now: the four lanes look alike. From the first hop to the far side the same four cars come by, and nothing new does for the whole round.", "suggest": "yes", "words": "may",
   "choices": [{"id": "yes", "label": "Yes, I want that", "means": "It comes into your game", "decides": ["approve R-0001"], "outcome": "It comes into your game."},
               {"id": "leave", "label": "Leave it", "means": "The road stays as it is", "decides": ["give-up R-0001"], "outcome": "The road stays as it is."}]},
  {"id": "far-side", "label": "The frog that has crossed stays sitting on the far side, so that you see your roads as a row of frogs.", "help": "Now: at the end of each road the frog is gone in the same moment, and only the small number in the corner goes up by one.", "suggest": "yes", "words": "may",
   "choices": [{"id": "yes", "label": "Yes, I want that", "means": "It comes into your game", "decides": ["approve R-0002"], "outcome": "It comes into your game."},
               {"id": "leave", "label": "Leave it", "means": "The number in the corner is enough", "decides": ["give-up R-0002"], "outcome": "It stays as it is."}]},
  {"id": "own", "label": "What have you noticed yourself?", "help": "Something that bothered you, or that you missed. A few words are enough, and it can stay empty.", "must": false, "words": "may"}
 ],
 "play": "game",
 "about": ["frog suggestions"],
 "then": "The game is games/frog. Their clicks have said yes to R-0001 and R-0002, or given them up. 1. What they wrote beside a yes goes into `answers` of that request, word by word. Words alone, without a click, are their wish in another way: `python tools/request.py new --project-dir games/frog --part more-to-play --ask ' <the label, and then their words>'`, and the old draft goes: `python tools/request.py reject --project-dir games/frog R-0001 --answer <Q-id>`. 2. What they say in own, and a yes with a question in it, goes the way of a wish: the item `wish` in run-studio. 3. Close this one, and commit games/frog/requests and log/events.jsonl. whats_next.py names each request then: it is written out and begun, without a second yes. The page asks only when its `needs_yes` has something that this card did not say."
}
```
