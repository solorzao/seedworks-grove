# The kit in pictures

What every new game has to build with, each call once, in the real game engine, with the line that makes it below. Look here before you draw something of
your own. What else goes into a call says `python tools/kit.py <game> folk`, or the file that the line comes from.

`at`, `place`, `here` and `there` are places. What the other names stand for is below. A sheet is made anew with `python tools/kit.py show <its name>`.

Three dimensions begin with `_space = new Space(); AddChild(_space);` in Begin. What stands there is made in Begin, too, and what somebody does is said in Live.
Where a line belongs otherwise, the title of its sheet says so. The names, as these pictures have them:

```csharp
static readonly Color red = new Color("c8553d"), blue = new Color("3f6fa3"), green = new Color("5b8a4a"), brown = new Color("8a5a38"), gold = new Color("ffcf5a"), white = new Color("f3ead8"), grey = new Color("8d8a86");
static readonly Color wood = new Color("a9794d"), grass = new Color("86ad5a"), sand = new Color("e6d3a0"), rock = new Color("9a9188"), path = new Color("cdb489"), dark = new Color("232c5c"), shallow = new Color("5fb9b4"), deep = new Color("2b6f9a");
static float Hill(float x) { return 430f + 16f * Mathf.Sin(x * 0.011f); }
// in static class Isle
static readonly Land Cove = new Land(260, 7, Land.Isle(0, -60, 250, 4), Land.Hill(-60, -70, 130, 26), Land.Hill(70, -95, 110, 18), Land.Flat(0, 8, 46, 2), Land.Bay(30, 70, 60), Land.Path(3, 0, 34, 2, 8, -10, -20, -40, -50));
static readonly Spots Village = new Spots(0, Spot.House("Hanne", -8500, 8000, 25, 3), Spot.House("Ole", 10500, 4000, -20, 5), Spot.House("Ida", -4000, -9000, 10, 2), Spot.Post("the lamp", 3800, 15500), Spot.Bench("the bench", -2500, 19000, 20));
static readonly Track Line = new Track(4, 40, Track.Stop("the harbour", -150, 40, 60), Track.Via(-60, 30), Track.Via(20, -10), Track.Stop("the vineyard", 110, 30, 60));
static readonly Land Valley = new Land(420, 5, Land.Isle(0, 0, 900, 8), Land.Hill(65, 0, 90, 34), Land.River(10, -40, -150, -30, -20, -50, 240), Land.Rail(Line));
static readonly Track Ropeway = new Track(3, 900, Track.Via(-40, 10, 12), Track.Via(0, 0, 18), Track.Via(40, -12, 30));
static readonly Streets Harbour = new Streets(7, Streets.Market("the market", 0, 8, 26, 20, 9), Streets.Square("the quay", 0, 62, 56, 9, 2), Streets.Street(4, -8, 62, -12, 40, -6, 12),
    Streets.Terrace(4, 0, -28, 42, -26), Streets.Shop("the bakery", -13, 12), Streets.Home("Hanne", -12, 44), Streets.Tower("the clock tower", 13, 0));
static readonly Land Town = new Land(400, 7, Land.Isle(0, 0, 300, 4), Land.Hill(0, -60, 200, 24), Land.Town(Harbour), Land.Path(3, 42, -26, 80, -40));
static readonly Chamber Workshop = new Chamber("Hanne", 7000, 4600, Trade.Clocks, Chamber.Door(-2500), Chamber.Window(-300), Chamber.Window(1300), Chamber.Workbench(-600, 90), Chamber.Stove(2500),
    Chamber.Clock(-1400), Chamber.Shelf(0, 270), Chamber.Table(600, 300), Chamber.Chair(600, 1100, 180), Chamber.Lamp(600, 300));
static readonly Chamber Bakery = new Chamber("Ole", 6000, 4400, Trade.Bakery, Chamber.Door(-2100), Chamber.Stove(1700, 0, 1900), Chamber.Clock(-400, name: "the clock"), Chamber.Window(-300, 90),
    Chamber.Counter(-300, 700), Chamber.Shelf(300, 270), Chamber.Sacks(2300, 1500), Chamber.Lamp(300, 600));
static Mesh bush { get { Model m = new Model(); m.Pebble(green, new Vector3(0f, 0.35f, 0f), new Vector3(0.42f, 0.42f, 0.42f), 0.15f, 3); return m.Mesh(); } }
static Model model { get { Model m = new Model(); m.Block(wood, new Vector3(0f, 0.55f, 0f), new Vector3(1.3f, 0.16f, 2.6f)); m.Turned(brown, new Vector3(0f, 0.63f, 0f), 0.05f, new Vector2(0.4f, 0f), new Vector2(0.52f, 0.5f), new Vector2(0.4f, 1f)); return m; } }
static List<Transform3D> way { get { return Enumerable.Range(0, 13).Select(i => i * 0.13f).Select(a => new Transform3D(new Basis(Vector3.Up, -a), new Vector3(3f * Mathf.Cos(a) - 2f, 0.5f, 3f * Mathf.Sin(a) - 1.5f))).ToList(); } }
```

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
_space.Hour(21f); _space.Figure(Build.Child, 9, holds: Holds.Lantern);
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
_space.House(at, 15f, 1);   // 7.0 wide, 5.9 high, 5.9 deep
_space.House(at, 15f, 2);   // 6.4 wide, 7.8 high, 5.7 deep
_space.House(at, 15f, 3);   // 7.1 wide, 5.9 high, 6.7 deep
_space.House(at, 15f, 4);   // 5.4 wide, 5.4 high, 6.0 deep
_space.House(at, 15f, 5);   // 5.3 wide, 8.2 high, 5.5 deep
_space.House(at, 15f, 6, wide: 9f, floors: 1);   // 10.6 wide, 8.0 high, 7.3 deep
_space.House(at, 15f, 6, floors: 2);   // 5.9 wide, 7.9 high, 6.1 deep
_space.House(at, 15f, 3, wall: white, roof: blue);
_space.Hour(21.5f); _space.House(at, 15f, 5);
Space.HouseModel(m, 7, deep: 8f);
_space.Fence(5, new Vector3(-3f, 0f, 0f), at, new Vector3(3f, 0f, -1f));   // 6.1 wide, 1.1 high, 1.1 deep
_space.Bench(at);   // 1.7 wide, 1.1 high, 0.6 deep
_space.Post(at);   // 0.4 wide, 3.1 high, 0.4 deep
_space.Hour(21.5f); _space.Post(at);
_space.Hour(21.5f); Space.Lit(m, at);
_space.Jetty(new Vector3(-3f, 0.7f, -2f), new Vector3(3f, 0.7f, 2f));   // 7.3 wide, 2.4 high, 5.8 deep
_space.Boat(at, 20f);   // 4.8 wide, 4.9 high, 3.3 deep
_space.Boat(at, 20f, sail: red, hull: blue);
_space.Smoke(new Vector3(0f, 0.3f, 0f));
_space.Mark(new Vector3(0f, 0.6f, 0f));
_space.Glint(new Vector3(0f, 0.5f, 0f));
_space.Hour(22f); _space.Lamp(new Vector3(0f, 1.6f, 1.5f), 8f, gold);
```

## nature

Animals, trees, and what is strewn (Grass and Strew after _space.Land)

![Animals, trees, and what is strewn (Grass and Strew after _space.Land)](nature.webp)

```csharp
_space.Animal(Beast.Dog);   // 0.4 wide, 0.8 high, 1.0 deep
_space.Animal(Beast.Fox);   // 0.4 wide, 0.7 high, 1.3 deep
_space.Animal(Beast.Cat);   // 0.2 wide, 0.6 high, 0.7 deep
_space.Animal(Beast.Dog, white);
_space.Animal(Beast.Cat, grey);
_fox.Sits = true;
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
_space.SnowAbove(12f);
_space.Autumn(-20f, -20f, 120f);
_space.Flowers(10f, 14f, 40f, gold, white);
_space.Strew(Isle.Cove.Rows(-14, -20, 30, 24, 0, 1500, 800), _space.CropMesh(Crops.Vine));
_space.Strew(Isle.Cove.Rows(-14, -20, 30, 24, 0, 1500, 800), _space.CropMesh(Crops.Corn));
_space.Strew(Isle.Cove.Rows(-14, -20, 30, 24, 0, 1500, 800), _space.CropMesh(Crops.Tulip));
_space.Strew(Isle.Cove.Rows(-14, -20, 30, 24, 0, 1500, 800), _space.CropMesh(Crops.Lavender));
_boat.Position = _space.Afloat(0, 0);
```

## town

A town, rooms, a band, and dials on things

![A town, rooms, a band, and dials on things](town.webp)

```csharp
_space.Town(Isle.Harbour);
_space.Hour(20.5f); _space.Town(Isle.Harbour);
_space.Town(Isle.Harbour, walls: new[] { white, sand }, roofs: new[] { red }, cloths: new[] { blue }, lean: 2f);
_space.People(day, 24);
_space.Stall(at, 0f, 1);   // 2.8 wide, 2.8 high, 1.7 deep
_space.Stall(at, 0f, 3);
_space.Well(at);   // 3.7 wide, 3.0 high, 3.7 deep
_space.In(rooms, _girl);
_space.Hour(21f); _space.In(rooms, _girl);
_space.Room(Isle.Workshop, gold, brown);
_man.Plays(song, Plays.Accordion);
_man.Plays(song, Plays.Tuba);
_man.Plays(song, Plays.Fiddle);
_space.Put(Model.Instrument(Plays.Accordion), at);
_space.Put(Model.Instrument(Plays.Clarinet), at);
_space.Put(Model.Instrument(Plays.Fiddle), at);
_space.Put(Model.Instrument(Plays.Flute), at);
_space.Put(Model.Instrument(Plays.Trumpet), at);
_space.Put(Model.Instrument(Plays.Tuba), at);
_space.Put(Model.Instrument(Plays.Guitar), at);
_space.Put(Model.Instrument(Plays.Piano), at);
_space.Put(Model.Instrument(Plays.Glockenspiel), at);
_space.Put(Model.Instrument(Plays.Drum), at);
_space.Gauge(at, 0.3f, from: 0.3f, to: 0.8f).Shows = 0.6f;
_space.Thermometer(at, 0.9f).Shows = 0.7f;
_space.Clock(at, 0.4f).Shows = 17.5f;
m.Things(Trade.Bakery, 3, -1f, 1f, 0.4f);
```

## clocks

Clocks that go, strike and can be set: _space.Clock(...), and who is met in a house: Doors(...)

![Clocks that go, strike and can be set: _space.Clock(...), and who is met in a house: Doors(...)](clocks.webp)

```csharp
_space.Clock(at, Clocks.Wall);   // 0.7 wide, 1.2 high, 0.2 deep
_space.Clock(at, Clocks.Cuckoo);   // 0.7 wide, 1.6 high, 0.2 deep
_space.Clock(at, Clocks.Case);   // 0.6 wide, 2.3 high, 0.4 deep
_space.Clock(at, Clocks.Post);   // 0.9 wide, 3.6 high, 0.5 deep
_space.Clock(at, Clocks.Door);   // 1.1 wide, 1.0 high, 0.9 deep
_space.Clock(at, Clocks.Tower);   // 3.6 wide, 3.6 high, 0.3 deep
clock.Strike(3);
clock = _space.Clock("the clock tower");
clock = _space.Clock("the bakery");
clock.Turns(hands, _girl);
clock.Turns(hands, _girl);   while she has hold of it
_houses = Doors(g.Houses.All, _space, _girl); _space.People(g.Lives, 24, _houses.Who());
Words.Watch(17.6f, 480f, 270f, 90f);
```

## sky

The hour: _space.Hour(...), and what falls and floats in three dimensions (once in Begin it stays)

![The hour: _space.Hour(...), and what falls and floats in three dimensions (once in Begin it stays)](sky.webp)

```csharp
_space.Hour(6.3f);
_space.Hour(8f);
_space.Hour(12f);
_space.Hour(17f);
_space.Hour(18.8f);
_space.Hour(19.7f);
_space.Hour(21f);
_space.Hour(24f);
_space.Sky("sky", "hills"); _space.Air.FogLightColor = new Color("f2957f");
_space.Snow(1f);
_space.Rain(1f);
_space.Leaves(1f);
_space.Hour(21f); _space.Fireflies(1f);
_space.Mist(1.5f, 1f);
```

## air

What something gives off, and what the wind moves: in Begin, and how much of it in Live

![What something gives off, and what the wind moves: in Begin, and how much of it in Live](air.webp)

```csharp
_trail = _space.Steam(top);
_trail.Puff(2f);
_space.Hour(21.5f); _trail = _space.Sparks(top);
_trail = _space.Spray(new Vector3(0f, 0.3f, 0f));
_trail = _space.Dust(at, _thing);
_trail = _space.Foam(at, _boat);
_space.Roof(new Vector3(3f, 2.3f, 2f), at);
_space.Flag(at, red, 3f);
_space.Washing(new Vector3(-2f, 0f, 0f), new Vector3(2f, 0f, 0f), 3);
_space.Wind = new Vector2(3f, 0.4f);
_space.Line(new Vector3(-1.6f, 2.2f, 0f), new Vector3(1.8f, 1.5f, 0f), 0.4f);
_space.Kite(high, 1.3f, red, gold, blue);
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
m.Leaf(green, 0.3f, at, new Vector3(0.3f, 0.8f, 0f), new Vector3(0.9f, 1f, 0f));
m.Swept(grey, way, Model.Rect(0.6f, 0.9f));
_space.Ball(0.5f, red, new Vector3(0f, 0.5f, 0f));
_space.Box(new Vector3(1.6f, 1f, 1f), blue, new Vector3(0f, 0.5f, 0f));
_space.Drum(0.2f, 0.6f, 1f, green, new Vector3(0f, 0.5f, 0f));
_space.Put(new PrismMesh { Size = new Vector3(1.4f, 1f, 1f) }, _space.Soft(gold), new Vector3(0f, 0.5f, 0f));
_space.Hour(22f); _space.Put(new SphereMesh(), _space.Soft(gold, 1f), new Vector3(0f, 0.5f, 0f));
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
Night(dark, 0.8f); Lamp(new Vector2(470f, 380f), 260f, gold);
Night(dark, 0.9f); Lamp(new Vector2(190f, 390f), 200f, red); Lamp(new Vector2(700f, 380f), 220f, gold, strong: 0.7f);
Art.Glow(new Vector2(470f, 400f), 200f, gold);
Night(dark, 0.9f); Art.Bright = true; Art.Draw("star", here); Art.Bright = false;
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
Night(dark, 0.75f); Weather.Sparks(1f);
Night(dark, 0.75f); Weather.Fireflies(1f);
Night(dark, 0.75f); Weather.Snow(1f);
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
Words.Bar("Fire", 0.6f, 34f, 112f, from: 0.35f, to: 0.85f);
Words.Strip(0.5f, new[] { ("Vineyard", 0f), ("Forest", 0.4f), ("Sea", 1f) });
Words.Dial("Steam", 0.7f, 880f, 470f, number: "7 bar", from: 0.2f);
Words.Name("Lise", new Vector2(470f, 360f), near: true);
Book.Land(Isle.Town); Book.Name("The quay", 0f, 62f); Book.Show(g.Journal);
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
