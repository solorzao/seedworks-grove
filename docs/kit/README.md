# The kit in pictures

What every new game has to build with, each call once, in the real game engine, with the line that makes it below. Look here before you draw something of
your own. What else goes into a call says `python tools/kit.py <game> folk`, or the file that the line comes from.

`at`, `place`, `here` and `there` are places, and a colour is called as it looks. A sheet is made anew with `python tools/kit.py show <its name>`.

## people

People: _space.Figure(...), and what they show and do

![People: _space.Figure(...), and what they show and do](people.webp)

```csharp
_space.Figure(Build.Child, 3);
_space.Figure(Build.Grown, 3);
_space.Figure(Build.Old, 3);
_space.Figure(Build.Stout, 3);
_space.Figure(Build.Grown, 4);
_space.Figure(Build.Grown, 8);
_space.Figure(Build.Old, 6, beard: true);
_space.Figure(Build.Child, 7);
_space.Figure(Build.Grown, 2, hair: Hair.Short);
_space.Figure(Build.Grown, 2, hair: Hair.Long);
_space.Figure(Build.Grown, 2, hair: Hair.Bun);
_space.Figure(Build.Child, 2, hair: Hair.Braids);
_space.Figure(Build.Stout, 2, hair: Hair.Bald, beard: true);
_space.Figure(Build.Grown, 13, hat: Hat.Cap);
_space.Figure(Build.Child, 13, hat: Hat.Wool, hats: red, scarf: red);
_space.Figure(Build.Grown, 13, hat: Hat.Straw);
_space.Figure(Build.Grown, 9, coat: blue, skirt: red);
_space.Figure(Build.Grown, 9, coat: gold, trousers: brown);
_space.Figure(Build.Grown, 9, holds: Holds.Basket);
_space.Figure(Build.Old, 9, holds: Holds.Stick);
_space.Figure(Build.Child, 9, holds: Holds.Lantern);
_man.Talks = true;
_man.Feels = "glad";
_man.Feels = "sad";
_man.Feels = "angry";
_man.Feels = "startled";
_man.Feels = "looks away";
_man.Feels = "whispers";
_man.Feels = "points";
_man.Feels = "waves";
_man.Wants = true;
_girl.Go(place);
_girl.Take();
_girl.Reach();
_girl.Sits = 0.45f;
_girl.Eyes = new Vector3(3f, 2.5f, 1.5f);
_man.Gives(_thing, _girl);
```

## houses

What stands there: houses, what lies before them, light and signs

![What stands there: houses, what lies before them, light and signs](houses.webp)

```csharp
_space.House(at, 15f, 1);   // 7.0 wide, 6.7 high, 5.9 deep
_space.House(at, 15f, 2);   // 6.4 wide, 8.7 high, 5.7 deep
_space.House(at, 15f, 3);   // 7.1 wide, 6.8 high, 6.7 deep
_space.House(at, 15f, 4);   // 5.4 wide, 6.3 high, 6.0 deep
_space.House(at, 15f, 5);   // 5.3 wide, 9.1 high, 5.5 deep
_space.House(at, 15f, 6, wide: 9f, floors: 1);   // 10.6 wide, 8.9 high, 7.3 deep
_space.House(at, 15f, 6, floors: 2);   // 5.9 wide, 8.8 high, 6.1 deep
_space.House(at, 15f, 3, wall: white, roof: blue);
_space.House(at, 15f, 5);
Space.HouseModel(m, 7, deep: 8f);
_space.Fence(5, new Vector3(-3f, 0f, 0f), at, new Vector3(3f, 0f, -1f));   // 6.1 wide, 1.1 high, 1.1 deep
_space.Bench(at);   // 1.7 wide, 1.1 high, 0.6 deep
_space.Post(at);   // 0.4 wide, 3.1 high, 0.4 deep
_space.Post(at);
Space.Lit(m, at);
_space.Jetty(new Vector3(-3f, 0.7f, -2f), new Vector3(3f, 0.7f, 2f));   // 7.3 wide, 2.4 high, 5.8 deep
_space.Boat(at, 20f);   // 4.8 wide, 4.9 high, 3.3 deep
_space.Boat(at, 20f, sail: red, hull: blue);
_space.Smoke(new Vector3(0f, 0.3f, 0f));
_space.Mark(new Vector3(0f, 0.6f, 0f));
_space.Glint(new Vector3(0f, 0.5f, 0f));
_space.Lamp(new Vector3(0f, 1.6f, 1.5f), 8f, gold);
```

## nature

Animals, trees, and what is strewn

![Animals, trees, and what is strewn](nature.webp)

```csharp
_space.Animal(Beast.Dog);   // 0.4 wide, 0.8 high, 1.0 deep
_space.Animal(Beast.Fox);   // 0.4 wide, 0.7 high, 1.3 deep
_space.Animal(Beast.Cat);   // 0.2 wide, 0.6 high, 0.7 deep
_space.Animal(Beast.Dog, white);
_space.Animal(Beast.Cat, grey);
_dog.Sits = true;
_dog.Go(place);
_space.Gull(new Vector3(0f, 2f, 0f), 2f);
_space.Tree(at, Trees.Round, 1);   // 2.7 wide, 3.4 high, 2.8 deep
_space.Tree(at, Trees.Round, 2);   // 3.0 wide, 3.4 high, 3.1 deep
_space.Tree(at, Trees.Round, 3);   // 3.3 wide, 3.5 high, 3.3 deep
_space.Tree(at, Trees.Fir, 1);   // 2.1 wide, 3.9 high, 2.2 deep
_space.Tree(at, Trees.Fir, 2);   // 2.4 wide, 3.8 high, 2.4 deep
_space.Tree(at, Trees.Birch, 1);   // 1.5 wide, 3.9 high, 1.6 deep
_space.Tree(at, Trees.Birch, 2);   // 1.7 wide, 3.9 high, 1.7 deep
_space.Grass(grass);
_space.Grass(grass, gold);
_space.Strew(Isle.Cove.Strew(5, 60, -14, -24, 40), _space.TreeMesh(Trees.Birch, 2));
_space.Strew(Isle.Cove.Rows(-14, -20, 30, 24, 0, 1500, 800), bush);
```

## land

Land and water: new Land(200, 7, Land.Isle(0, 0, 420, 4), and then one of these, in metres)

![Land and water: new Land(200, 7, Land.Isle(0, 0, 420, 4), and then one of these, in metres)](land.webp)

```csharp
Land.Isle(0, 0, 150, 6)
Land.Hill(0, -10, 110, 30)
Land.Flat(0, 0, 60, 12)
Land.Bay(0, 30, 90)
Land.Hill(0, -10, 130, 20), Land.Cliff(0, 45, 90)
Land.Path(3, -70, 40, -20, 0, 20, 20, 80, -40)
Land.Lake(0, 0, 70, 3)
Land.River(8, -60, -90, -20, 0, 20, 130)
Land.River(8, -60, -90, 0, 0, 20, 130), Land.Ford(0, 0)
Land.River(10, 0, -90, 0, 0, 10, 130), Land.Path(3, -80, 10, 0, 0, 80, 10)
_space.Land(Isle.Cove, grass, sand, rock, path); _space.Sea(shallow, deep);
_space.Build(Isle.Village);
```

## sky

The hour: _space.Hour(...), and weather over three dimensions (in Paint)

![The hour: _space.Hour(...), and weather over three dimensions (in Paint)](sky.webp)

```csharp
_space.Hour(6.3f);
_space.Hour(8f);
_space.Hour(12f);
_space.Hour(17f);
_space.Hour(18.8f);
_space.Hour(19.7f);
_space.Hour(21f);
_space.Hour(24f);
_space.Sky("sky", "hills");
Weather.Snow(1f);
Weather.Rain(1f);
Weather.Leaves(1f);
Weather.Fireflies(1f);
```

## rails

What runs on a way: a train, a cart, a cable car, a road

![What runs on a way: a train, a cart, a cable car, a road](rails.webp)

```csharp
_space.Rails(Isle.Line);
_engine = _space.Engine(Isle.Line, green);
_coach = _space.Coach(Isle.Line, red);
_coach.Roof.Visible = false;
_cart = _space.Cart(Isle.Line, brown);
_thing = _space.Halt(Isle.Line, "the harbour");
_space.Road(Isle.Line, path);
_cart = _space.Cabin(Isle.Ropeway, red);
_space.Rope(Isle.Ropeway, 40);
_cart = _space.Wagon(Isle.Line, 1.6f, model, 0.3f);
_space.Row(Isle.Line.Beside(6, 3, 0, Isle.Line.Long), bush);
```

## camera

The camera, each in Live as long as it lasts

![The camera, each in Live as long as it lasts](camera.webp)

```csharp
_space.Glide(at, new Vector3(20f, 16f, 44f));
_space.Follow(_space.At(5000, 21000));
_space.Follow(_space.At(5000, 21000), 30f, tall: 0.33f, horizon: 0.4f);
_space.Between(_girl.Head, _man.Head);
_space.Show(new Vector3(0f, 3f, 5f), 40f);
_space.Open(new Vector3(0f, 3f, 5f), 60f, false);
_space.Along(Isle.Line, g.Train.At, 7f, 4f, 2.5f);
_space.Window(_coach, _coach.In(-300, 0, 1.25f), _coach.In(6000, 800, 1f));
```

## shapes

Shapes of your own: Model m = new Model(); these; _space.Put(m, at);

![Shapes of your own: Model m = new Model(); these; _space.Put(m, at);](shapes.webp)

```csharp
m.Block(red, at, new Vector3(2f, 1f, 1f), 0.1f);
m.Raised(blue, at, 1f, 0.1f, Model.Rect(2f, 1.2f));
m.Raised(wood, at, 0.8f, 0.05f, Model.Hull(3f, 1.2f), foot: 0.7f);
m.Cut(green, at, 0.2f, 0.04f, Model.Arch(1f, 2f));
m.Turned(white, at, 9f, new Vector2(0.5f, 0f), new Vector2(0.8f, 0.6f), new Vector2(0.2f, 1.4f), new Vector2(0.4f, 1.7f));
m.Turned(red, at, 0.05f, new Vector2(1f, 0f), new Vector2(0f, 1.6f));
m.Pebble(gold, new Vector3(0f, 0.6f, 0f), new Vector3(0.9f, 0.6f, 0.6f));
m.Pebble(rock, new Vector3(0f, 0.5f, 0f), new Vector3(0.9f, 0.6f, 0.7f), 0.15f, 4);
m.Tube(brown, 0.16f, 0.05f, at, new Vector3(0.2f, 0.8f, 0f), new Vector3(1f, 1.3f, 0f));
m.Cloth(red, 0.3f, new Vector3(-1f, 2f, 0f), new Vector3(1f, 2f, 0f), new Vector3(1f, 0.6f, 0f), new Vector3(-1f, 0.6f, 0f));
m.Swept(grey, way, Model.Rect(0.6f, 0.9f));
_space.Ball(0.5f, red, new Vector3(0f, 0.5f, 0f));
_space.Box(new Vector3(1.6f, 1f, 1f), blue, new Vector3(0f, 0.5f, 0f));
_space.Drum(0.2f, 0.6f, 1f, green, new Vector3(0f, 0.5f, 0f));
_space.Put(new PrismMesh { Size = new Vector3(1.4f, 1f, 1f) }, _space.Soft(gold), new Vector3(0f, 0.5f, 0f));
_space.Put(new SphereMesh(), _space.Soft(gold, 1f), new Vector3(0f, 0.5f, 0f));
_space.Card("star", 1.5f, new Vector3(0f, 0.8f, 0f));
```

## light

Two dimensions: what is drawn, night and lamps (in Paint), and the camera (in Live)

![Two dimensions: what is drawn, night and lamps (in Paint), and the camera (in Live)](light.webp)

```csharp
Art.Draw("dot", here);
Art.Draw("fir", here, 0.3f, new Vector2(2f, 1.4f), gold);
Art.DrawLong("log", here, -10f, 10f, 200f);
Art.DrawInto("star", new Rect2(380f, 170f, 200f, 200f));
Fill(blue, gold);
Art.Fill("sky");
Art.Row("hills", 0f);
Ground(Hill, green, dark, rim: white);
Art.Strew(new[] { "fir" }, 7, 60f, Hill);
Art.Far(0.3f); Art.Row("hills", 0f); Art.Far(1f);
Night(dark, 0.8f);
Lamp(new Vector2(470f, 380f), 260f, gold);
Lamp(new Vector2(190f, 390f), 200f, red); Lamp(new Vector2(700f, 380f), 220f, gold, strong: 0.7f);
Art.Glow(new Vector2(470f, 400f), 200f, gold);
Art.Bright = true; Art.Draw("star", here); Art.Bright = false;
Art.Place(foot, 0f, new Vector2(1f, 0.3f)); DrawCircle(Vector2.Zero, 60f, new Color(0f, 0f, 0f, 0.3f)); Art.Place(Vector2.Zero);
Glide(new Vector2(690f, 330f));
Show(new Vector2(690f, 330f), 500f);
Between(new Vector2(470f, 400f), new Vector2(560f, 410f));
Open(new Vector2(690f, 330f), 400f, false);
```

## weather

Two dimensions: weather, last in Paint

![Two dimensions: weather, last in Paint](weather.webp)

```csharp
Weather.Snow(1f);
Weather.Snow(2.5f, wind: -1f);
Weather.Rain(1f);
Weather.Rain(2.5f, wind: 0.8f);
Weather.Leaves(1f);
Weather.Leaves(1f, 0.3f, white);
Weather.Mist(400f, 1f);
Weather.Sparks(1f);
Weather.Fireflies(1f);
Weather.Snow(1f);
```

## words

Words and boards, in Write

![Words and boards, in Write](words.webp)

```csharp
Words.Title(false, "a tale of a lost light");
Words.Say("Hello", 480, 270, 40, lies: 0.5f);
Words.Say("quiet and small", 480, 270, 22, Words.Gold, lies: 0.5f);
Words.Number("Stars", "2 / 3", 34, 44); Words.Number("Time", Words.Clock(3900), 926, 44, 1f);
Words.Boards = true;
Words.Line("Arrow keys: run. Space: jump");
Words.Talk("Star", "Oh. A light. I had almost forgotten what colour the snow is.", 99);
Words.Talk("Owl", "Who carries the sun up my tree?", 99);
Words.Talk("Star", "Good night.", 99, y: 380);
Words.End("All three stars!", "340", "points", "Your best so far!", "Space: once more", 90);
Words.End("The light is home", "", "and the owl sleeps", "", "Space: from the beginning", 90);
Words.Rounded(new Rect2(330f, 190f, 300f, 160f), 18f);
Words.Clear(new Vector2(480f, 490f), 60f);
```

## dots

What answers at once (from Live, but Dot, Arrow, Key and Fill from Paint)

![What answers at once (from Live, but Dot, Arrow, Key and Fill from Paint)](dots.webp)

```csharp
Dots.Burst(here, gold);
Dots.Burst(here, red, 30, speed: 5f);
Dots.Ring(here, gold);
Dots.Rise("+2", here, gold);
Dots.Fly(here, there, gold);
Dots.Leave(here, white);
Dots.Dot(there, 12f, gold);
Dots.Arrow(here - new Vector2(0f, 24f));
Dots.Key(here - new Vector2(0f, 24f), "sit down");
Dots.Fill(here - new Vector2(0f, 60f), 55f, 70f, 16f, gold);
```
