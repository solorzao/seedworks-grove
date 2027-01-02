// The world in three dimensions, behind everything that Paint and Write draw: in Begin of the view: _space = new Space(); AddChild(_space);
// One unit is about a metre, y is up, and the camera looks towards -z. Height is only for the eye, but on a Land (Ground.cs).
// This page names all helpers. Space.cs is things and the camera; Ground.cs is land, sea, what is strewn and the camera that follows; Rails.cs and Ride.cs are what runs; Hour.cs is sun, sky, stars and lamps;
// Air.cs is the wind, what falls and floats, and what something gives off while it moves.
//
// A scene   in Begin: _space.Sky("sky", "clouds"), each with viewBox="0 0 960 540"
//   _space.Ball(0.5f, color, at)  Box(size, ...)  Drum(top, bottom, high, ...)   Put(mesh, _space.Soft(color), at): any other shape
//   Lamp(at, far, color)   Group(at): things that move together   Card("tree", wide, at): a picture in the scene
//   _space.Air.FogLightColor, _space.Sun.LightColor ...: the light and the mist, from the draft   Space.Roll(ball, moved, radius)   Space.Picture(name, 512): a texture
//   in Live: _space.Glide(look, from), _space.Fov for how much it sees; set the Position of what moves.   in Write: _space.On(place) says where on the picture that is
//   Words.Clear(_space.On(door), 90f)   in Live: no board and no hint lies over the door, as long as it counts
// A world   Assets/Sim/Land.cs is hills, bays, paths and woods on a page that the rules walk on
//   _space.Land(Isle.Island, grass, sand, rock)   Sea(shallow, deep)   At(g.X, g.Z): that place on the ground   High(x, z)
//   _space.Grass(grass, flowers)   _space.Strew(Isle.Wood, mesh)   hundreds of one shape where the rules have them   Build(Isle.Village)   their houses, lanterns, benches. Bench(at, turn) alone
//   Sea draws the rivers and lakes of the land, too, and Land its bridges; a land without a sea goes on in hills as far as one sees.   Afloat(x, z): on the water there
//   _space.SnowAbove(35f)  Autumn(x, z, wide)  Flowers(x, z, wide, colors)   how the land and its trees look there   Strew(Isle.Vines, _space.CropMesh(Crops.Vine))   a field in rows (Valley.cs)
//   Follow as the chosen picture has it: _space.Follow(her, g.Turn, 0.33f, 0.4f)   she is a third of its height, and the horizon is 0.4 from its top. What hides her is seen through
//   in Live: _space.Hour(17.5f)   sun, sky, clouds, mist, stars, the light of that hour. By itself lit at night: Lamp(at, far, color), Soft(color, 1f).   Dark: 0 to 1
//   in Begin, or in Live for as long as it lasts: _space.Snow(1f)  Rain(1f)  Leaves(1f)  Fireflies(1f)  Mist(y, 1f) in the valleys.   Wind = new Vector2(1f, 0.4f) moves all of it (Air.cs)
//   Roof(size, at, carriage): in there nothing falls.   What comes out of something and stays behind: _steam = Steam(at, engine), _steam.Puff(2f)  Dust(at, wheel)  Foam(at, boat)  Spray(at)  Sparks(at)
//   in Live: _space.Follow(her, g.Turn)   the camera behind and above somebody, never in a hill. In place of it, for as long as it lasts (Scene.cs):
//   _space.Between(_girl.Head, _man.Head)   while they talk     Show(place, 30f)   a great moment, 30 m wide     Open(tower, 40f, g.Walked > 0)   the first seconds
// What runs along a way by itself, a train, a cart, a boat (Rails.cs)   Assets/Sim/Track.cs is the way on a page: a curve through a few points, its stops, and what pulls and brakes
//   _space.Rails(Isle.Line)   bed, rails, bridges, tunnels   Halt(Isle.Line, "the vineyard") a platform (Road(...) without rails, Rope(...) a cable car)   Row(Isle.Line.Beside(25, 3, 0, Isle.Line.Long), mesh)   what rushes past close beside it
//   _coach = _space.Coach(Isle.Line, red)   Engine(...)  Cart(...)  Cabin(...)  Wagon(Isle.Line, 3f, model, 0.35f) a thing of your own   in Live: _coach.Go(g.Train.At - 12000)
//   _coach.Takes(_girl); _girl.Go(_coach.In(g.Right, g.Ahead)): she is in there and goes along   Out(_girl)   World(place): where that is outside
//   in Live (Ride.cs): _space.Along(Isle.Line, g.Train.At, 7f, 4f, 2.5f)   the camera beside it     Window(_coach, from, to)   out of its window     _rolls.Live(Sounds, g.Train)   its sounds
// A town (Town.cs)   Assets/Sim/Streets.cs is a town on a page: squares and streets, and houses along them by themselves. Only what counts has a name
//   _space.Town(Isle.Harbour)   after Land: cobbles, steps, houses, shops, lamps, a market. Follow finds its way through the alleys     Stall(at, turn, 3)  Well(at)  one of them alone
// One goes into the houses (Indoors.cs)   Assets/Sim/Chamber.cs is a room on a page: its door, windows and furniture, which stop her, and the way in and out
//   in Live, behind Hour and Follow: _space.In(g.In, _girl)   she is in there or out again, softly: light through the windows, lamps in the evening, fire, clocks, a camera that sees it all
//   _space.At(g.In, g.X, g.Z)   where she is, in there or on the land     In(Isle.Bakery, _baker)   he is in that room (null: outside)     Room(Isle.Bakery, wall, floor)   its colours, and what Put puts things into
//   m.Things(Trade.Bakery, 3, -1f, 1f, 0.4f)   small things in a row on a shelf or a stall of your own
//   _houses = Doors(g.Houses.All, _space, _girl)   in Begin, in a town whose houses are files of their own (HouseView.cs)     in Live: _houses.Live()     in Write: _houses.Write()     _space.People(g.Lives, 24, _houses.Who())
// Clocks that go, tick and strike by themselves (Clocks.cs)   _clock = _space.Clock(at, Clocks.Wall)   Clock("the clock tower")   Clock(Isle.Bakery, "the clock")   in Live: _clock.Shows = 5.5f, Limps = 0.6f, Goes, Strike(3)
//   in Live: _clock.Turns(g.Clock, _girl)   she takes hold of its hands and sets it (Assets/Sim/Turn.cs), and the camera is before its face meanwhile     in Write: Words.Watch(17.5f, 900f, 70f)   a pocket watch
// Who walks there and what stands there, in three dimensions (one line each in Begin; what else they can do is at the head of Folk.cs, Village.cs, Shapes.cs)
//   _girl = _space.Figure(Build.Child, 3, coat: red, hat: Hat.Wool)   in Live: _girl.Go(place); she walks by herself. Sits, Eyes, Wants, Take(), Reach()
//   _girl.Says(g.Talk, "Girl")   in Live: she talks while it is her line, and her body shows how: "Girl (looks away): ..."   Feels = "sad", PointsAt, Gives(thing, _man), Does = "sweeps"
//   _otto.Plays(Song, Plays.Tuba)   in Begin: it holds its instrument and plays its part in a Band (Bandstand.cs)   Model.Instrument(Plays.Fiddle): that alone
//   _space.People(g.Lives, 24)   all who have a day of their own (Assets/Sim/Lives.cs), in the streets and in their rooms, and 24 others. Nothing in Live
//   _dog = _space.Animal(Beast.Dog): Go(place), too     Gull(around, far, seat) flies by itself
//   _space.House(at, turn, 3)  Tree(at, Trees.Fir, 5)  Fence(5, a, b, c)  Jetty(from, to)  Boat(at, turn)  Post(at) a lantern  Smoke(at)  Flag(at, color)  Washing(from, to)   windows and lanterns shine at night: by the Hour, or _space.Night = 1f
//   _kite = _space.Kite(at, 1.3f, red, gold)   it sways in the wind     _space.Line(_girl.Fist, _kite.Ring, 0.3f)   a line that sags, from hand to kite, or between two places: of a boat, a lead, a tent
//   _lise.Called = "Lise"   in Begin: her name stands over her when one is near     _steam = _space.Gauge(at, 0.2f, turn, _engine)  Thermometer(at, 0.8f)  Clock(at, 0.4f)   in Live: _steam.Shows = 0.7f (Gauge.cs)
//   _space.Mark(at)  here is something to do     Glint(at)  here is something to take     TreeMesh(kind, number)  a tree for a MultiMesh
//   Model m = new Model(); your own shapes with soft edges, drawn as one: m.Block(color, at, size)  Turned(...) a lathe  Raised(...) an outline pulled up  Cut(...) a board
//   m.Pebble(...)  Leaf(...)  Tube(...)  Swept(...) an outline along a way  Cloth(...)  Lit(m, at) a lantern  HouseModel(m, 3)  m.Place = Model.Turn(at, degrees)   outlines: Model.Rect(2f, 3f) Hull(4f, 2f) Arch(1f, 2f)
//   _space.Put(m, at, turn) puts it there; m.Mesh() for more of it     Model.Part(number, what)  0 to 1, always the same: what makes one differ from the next

using System.Collections.Generic;
using System.IO;
using Godot;

namespace Game.Runtime
{
    public sealed partial class Space : Node3D
    {
        private const int Behind = -10; // the layer of the sky. With any other number than its own the words would lie behind the scene, too

        /// <summary>Light from the sun's side and shade on the other, whatever the lamp does: that is what makes a scene look painted.</summary>
        private static readonly Shader SoftShader = new Shader { Code = @"shader_type spatial; render_mode specular_disabled;
uniform vec3 dark : source_color; uniform vec3 mid : source_color; uniform vec3 bright : source_color; uniform float glow = 0.0; uniform vec3 sun = vec3(0.54, 0.81, 0.36);" + Clears + @"
varying vec3 n; varying " + Whole + @"vec3 shade;
" + Noise + Breeze + Painting + @"
void vertex() { n = normalize(mat3(MODEL_MATRIX) * NORMAL); shade = cloudy((MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz); }
void fragment() {
  " + Clear + @"
  NORMAL = lies(NORMAL, VERTEX);
  float t = tone(0.5 + 0.5 * dot(facing(normalize(n), VERTEX, INV_VIEW_MATRIX), sun));
  ALBEDO = (t < 0.7 ? mix(dark, mid, t / 0.7) : mix(mid, bright, (t - 0.7) / 0.3)) * shade;
  EMISSION = ALBEDO * glow + edge(NORMAL, VIEW, n.y); " + Marked + " }" + Lamps };
        private static readonly StringName DarkName = "dark", MidName = "mid", LightName = "bright", GlowName = "glow";

        public readonly Camera3D Camera = new Camera3D { Near = 0.2f, Far = 300f };
        /// <summary>How much the camera sees, in degrees from the top of the picture to its foot. Not Camera.Fov: that follows from this and the window.</summary>
        public float Fov = 50f;
        /// <summary>To change its colour, its strength and where it stands: Sun.LookAtFromPosition(from, Vector3.Zero, Vector3.Up).</summary>
        public readonly DirectionalLight3D Sun = new DirectionalLight3D
        {
            LightColor = new Color("fff3dc"), LightEnergy = 0.65f, ShadowEnabled = true, ShadowBlur = 1.6f, ShadowOpacity = 0.75f,
            DirectionalShadowMaxDistance = 60f, DirectionalShadowMode = DirectionalLight3D.ShadowMode.Parallel2Splits,
        };
        /// <summary>The light from everywhere, and the mist: Air.FogLightColor in the colour of the sky at its edge makes what is far away lie in it.</summary>
        public readonly Environment Air = new Environment
        {
            BackgroundMode = Environment.BGMode.Canvas, BackgroundCanvasMaxLayer = Behind,
            AmbientLightSource = Environment.AmbientSource.Color, AmbientLightColor = new Color("e2ecff"), AmbientLightEnergy = 0.55f,
            FogEnabled = true, FogMode = Environment.FogModeEnum.Depth, FogLightColor = new Color("dcebef"), FogDepthBegin = 25f, FogDepthEnd = 110f,
            FogDensity = 0.75f, FogSkyAffect = 0f,
        };

        private readonly Backdrop _backdrop = new Backdrop();
        private readonly Dictionary<(Color, float), Material> _soft = new Dictionary<(Color, float), Material>();
        private Vector3 _look, _from = new Vector3(0f, 6f, 10f);
        private Vector2 _lean;
        private bool _placed, _low, _late; // _late: it has glided long ago, and the camera is not there yet

        public Space() { Night = 0f; } // the windows of the one before may still be lit

        public override void _Ready()
        {
            GetViewport().Msaa3D = Viewport.Msaa.Msaa4X;
            CanvasLayer behind = new CanvasLayer { Layer = Behind };
            behind.AddChild(_backdrop);
            AddChild(behind);
            AddChild(new WorldEnvironment { Environment = Air });
            AddChild(Sun);
            Sun.LookAtFromPosition(new Vector3(6f, 12f, 5f), Vector3.Zero, Vector3.Up);
            AddChild(Camera);
            Goes(Painted); Goes(Standing); Goes(Smokes); // what is made of Models takes the light of the hour, too
            Dress();
            Style.Now.Dress(this);
            if (GetParent() is Stage stage) { stage.Ticked += Stages; stage.Ticked += Lives; stage.Ticked += Rests; stage.Drawing += Names; stage.Drawing += Dials; } // the camera of a great moment; what walks, rocks and flies by itself
            _Process(0.0);
        }

        /// <summary>In a window narrower than the picture it sees more above and below, and still all from the left to the right.</summary>
        public override void _Process(double delta)
        {
            Vector2 window = GetViewport().GetVisibleRect().Size;
            float higher = Mathf.Max(1f, window.Y / Stage.H * Stage.W / Mathf.Max(1f, window.X));
            Camera.Fov = Mathf.RadToDeg(2f * Mathf.Atan(Mathf.Tan(Mathf.DegToRad(Fov) * 0.5f) * higher * _wider));
            Moves(); Photos.Say();
        }

        /// <summary>The sky: pictures of Assets/Art with viewBox="0 0 960 540", the farthest first, such as Sky("sky", "clouds").
        /// The nearer ones move more with the camera.</summary>
        public void Sky(params string[] pictures) { _backdrop.Pictures = pictures; }

        /// <summary>In Live: the camera glides, so that it sees this place from there. lean (-1 to 1) tilts it a little with the keys.</summary>
        public void Glide(Vector3 look, Vector3 from, float by = 0.08f, Vector2 lean = default) { Glides(look, from, by, lean, false); }

        /// <summary>low: it stays above the ground. What was long ago is only counted, for the camera may have stood still there ever since.</summary>
        private void Glides(Vector3 look, Vector3 from, float by, Vector2 lean, bool low)
        {
            if (!_placed) by = 1f; // it begins there
            _placed = true;
            _look = _look.Lerp(look, by);
            _from = _from.Lerp(from, by);
            _lean = _lean.Lerp(lean, 0.1f);
            (_low, _late) = (low, Ease.Ago);
            if (!_late) Placed();
        }

        private void Placed()
        {
            _late = false;
            Camera.LookAtFromPosition(_look + _from, _look, Vector3.Up);
            Camera.RotateObjectLocal(Vector3.Back, _lean.X * 0.06f);
            Camera.RotateObjectLocal(Vector3.Right, -_lean.Y * 0.03f);
            _backdrop.Shift = new Vector2(-_look.X * 3f, _lean.Y * 14f);
            _backdrop.Turn = _lean.X * 0.06f;
            if (!_low) return;
            float lowest = Mathf.Max(0f, High(Camera.Position.X, Camera.Position.Z)) + 0.5f;
            if (Camera.Position.Y < lowest) Camera.LookAtFromPosition(new Vector3(Camera.Position.X, lowest, Camera.Position.Z), _look, Vector3.Up);
        }

        /// <summary>Where on the picture (960 x 540) a place of the scene is seen: for Dots.Arrow, Dots.Rise and Words.Say.</summary>
        public Vector2 On(Vector3 place)
        {
            Vector2 window = GetViewport().GetVisibleRect().Size, picture = new Vector2(Stage.W, Stage.H);
            float scale = Mathf.Max(0.001f, Mathf.Min(window.X / picture.X, window.Y / picture.Y));
            return (Camera.UnprojectPosition(place) - (window - picture * scale) * 0.5f) / scale;
        }

        /// <summary>A soft material in this colour, lighter towards the sun and darker below. glow (0 to 1) makes it shine by itself.</summary>
        public Material Soft(Color color, float glow = 0f)
        {
            if (_soft.TryGetValue((color, glow), out Material there)) return there;
            ShaderMaterial made = new ShaderMaterial { Shader = SoftShader };
            made.SetShaderParameter(DarkName, color.Darkened(0.3f).Lerp(new Color("3a5a8c"), 0.18f));
            made.SetShaderParameter(MidName, color);
            made.SetShaderParameter(LightName, color.Lightened(0.22f).Lerp(new Color("fff0b8"), 0.12f));
            made.SetShaderParameter(GlowName, glow);
            Goes(made); // it takes the light of the hour, too
            return _soft[(color, glow)] = made;
        }

        /// <summary>Puts a thing there. under: what it moves with, such as a Node3D that Group has made, and at is a place on that; without it the scene.</summary>
        public MeshInstance3D Put(Mesh mesh, Material material, Vector3 at, Node3D under = null, bool shadow = true)
        {
            MeshInstance3D made = new MeshInstance3D { Mesh = mesh, MaterialOverride = material, Position = at };
            if (!shadow) made.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
            (under ?? this).AddChild(made);
            return made;
        }

        /// <summary>In Live: turns a ball as far as it has rolled since the last tick.</summary>
        public static void Roll(Node3D ball, Vector3 moved, float radius)
        {
            moved.Y = 0f;
            if (moved.Length() < 0.00001f) return;
            Basis turn = new Basis(new Vector3(moved.Z, 0f, -moved.X).Normalized(), moved.Length() / radius);
            ball.Basis = (turn * ball.Basis).Orthonormalized();
        }

        /// <summary>For things that move together: what is put under it moves with it.</summary>
        public Node3D Group(Vector3 at, Node3D under = null)
        {
            Node3D made = new Node3D { Position = at };
            (under ?? this).AddChild(made);
            return made;
        }

        /// <summary>A ball: its middle is at this place.</summary>
        public MeshInstance3D Ball(float radius, Color color, Vector3 at, Node3D under = null)
        {
            return Put(new SphereMesh { Radius = radius, Height = 2f * radius, RadialSegments = Style.Now.Folded ? 9 : 40, Rings = Style.Now.Folded ? 5 : 20 }, Soft(color), at, under);
        }

        /// <summary>A block, so wide, high and deep: its middle is at this place.</summary>
        public MeshInstance3D Box(Vector3 size, Color color, Vector3 at, Node3D under = null)
        {
            return Put(new BoxMesh { Size = size }, Soft(color), at, under);
        }

        /// <summary>A post, a disc, a cone: its middle is at this place.</summary>
        public MeshInstance3D Drum(float top, float bottom, float high, Color color, Vector3 at, Node3D under = null)
        {
            CylinderMesh drum = new CylinderMesh { TopRadius = top, BottomRadius = bottom, Height = high, RadialSegments = Style.Now.Folded ? 9 : 48, Rings = 1 };
            return Put(drum, Soft(color), at, under);
        }

        /// <summary>A picture of Assets/Art that always looks at the camera, so many units wide: a cloud, a sign.</summary>
        public Sprite3D Card(string picture, float wide, Vector3 at, Node3D under = null)
        {
            Texture2D texture = Picture(picture, 512);
            Sprite3D made = new Sprite3D { Texture = texture, PixelSize = wide / texture.GetWidth(),
                Billboard = BaseMaterial3D.BillboardModeEnum.Enabled, Shaded = false, Position = at };
            (under ?? this).AddChild(made);
            return made;
        }

        /// <summary>A picture of Assets/Art as a texture so many pixels wide.</summary>
        public static Texture2D Picture(string name, int wide)
        {
            using Stream file = typeof(Space).Assembly.GetManifestResourceStream("Art/" + name)
                ?? throw new FileNotFoundException("there is no Assets/Art/" + name + ".svg in the program");
            using StreamReader reader = new StreamReader(file);
            string svg = Style.Now.Cut(reader.ReadToEnd());
            using Image image = new Image();
            Error error = image.LoadSvgFromString(svg, 1f);
            if (error == Error.Ok) error = image.LoadSvgFromString(svg, wide / (float)Mathf.Max(1, image.GetWidth()));
            if (error != Error.Ok) throw new InvalidDataException("Godot cannot draw Assets/Art/" + name + ".svg: " + error);
            image.FixAlphaEdges();
            image.GenerateMipmaps();
            return ImageTexture.CreateFromImage(image);
        }
    }

    /// <summary>The pictures behind the scene. Each is a little larger than the window, so that it can move.</summary>
    public sealed partial class Backdrop : Node2D
    {
        public string[] Pictures = new string[0];
        public Vector2 Shift;
        public float Turn;

        private Art _art;

        public override void _Ready() { _art = new Art(this); }

        public override void _Process(double delta) { QueueRedraw(); }

        public override void _Draw()
        {
            Vector2 window = GetViewportRect().Size, half = new Vector2(Stage.W, Stage.H) * 0.5f;
            _art.Begin(window * 0.5f, Mathf.Max(window.X / Stage.W, window.Y / Stage.H));
            for (int i = 0; i < Pictures.Length; i++)
            {
                float size = 1.12f + 0.08f * i, near = i / (float)Mathf.Max(1, Pictures.Length), room = half.X * (size - 1f) * 0.6f;
                Vector2 at = new Vector2(Mathf.Clamp(Shift.X * near, -room, room), Shift.Y * near) - half * size;
                _art.Draw(Pictures[i], at.Rotated(Turn), Turn, new Vector2(size, size));
            }
        }
    }
}
