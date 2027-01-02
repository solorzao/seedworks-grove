// The kit in pictures: each of its calls once, with the line that makes it below. `python tools/kit.py show` puts this file into a copy of the
// template, and its Boot begins with it in place of the game. Controls: C8 (boot smoke). Principle: P5. It is in no game.
//
// A new call of the kit gets one line here, in the sheet where somebody would look for it:
//   Deep(() => _space.House(at, 15f, 3));       a thing in three dimensions. The camera finds it by itself. Its words below are those of the line itself
//   Shape(m => m.Block(red, at, size));         a shape of a Model
//   Flat(() => Dots.Arrow(here));               drawn in Paint    Said(() => Words.Line("..."));  in Write
// What the words should not show stands in the other parts: begin (what is there before), live (what happens then), ticks (how long).
// at and place are places, and colours are called as they look. Then: python tools/kit.py show houses
// Somebody who does not program could wish for it, too? Then it gets its place in catalog/shelf.json, which the page shows them: python tools/kit.py shelf

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Runtime.CompilerServices;
using System.Text.RegularExpressions;
using Game.Sim;
using Godot;

namespace Game.Runtime
{
    /// <summary>Goes through the sheets, opens a view for each picture, and lays what it shows onto the sheet.</summary>
    public sealed partial class StudioShow : Node2D
    {
        private const int Gap = 12, Above = 54, Line = 17, Lines = 4;

        public SimRunner Runner;
        private ShowPic _pic;
        private List<ShowSheet> _sheets;
        private int _sheet = -1, _next, _ends;
        private string _to = "";
        private bool _draws = true;
        private SubViewport _page;
        private readonly List<(Texture2D Picture, string Words)> _done = new List<(Texture2D, string)>();

        public override void _Ready()
        {
            string[] given = OS.GetCmdlineUserArgs();
            _to = given.First(one => one.StartsWith("--show=")).Substring(7);
            string[] only = given.Where(one => one.StartsWith("--only=")).SelectMany(one => one.Substring(7).Split(',')).ToArray();
            ProjectSettings.SetSetting("application/config/name", "The Night Owl");
            _sheets = new ShowPic().Sheets.Where(one => only.Length == 0 || only.Contains(one.Name)).ToList();
            Turn();
        }

        private void Turn() { _sheet++; _next = 0; _done.Clear(); if (_sheet < _sheets.Count) Open(); else GetTree().Quit(); }

        private void Open()
        {
            Runner.Restart(1);
            Draws(false);
            _pic = new ShowPic { Runner = Runner };
            _pic.Shot = _pic.Sheets.First(one => one.Name == _sheets[_sheet].Name).Shots[_next];
            AddChild(_pic);
        }

        private void Draws(bool on)
        {
            if (on != _draws) RenderingServer.ViewportSetActive(GetViewport().GetViewportRid(), on);
            _draws = on;
        }

        public override void _Process(double delta)
        {
            if (_page != null)
            {
                if (++_ends < 3) return;
                ShowSheet made = _sheets[_sheet];
                using Image all = _page.GetTexture().GetImage();
                all.SaveWebp(Path.Combine(_to, made.Name + ".webp"), true, 0.72f);
                File.WriteAllText(Path.Combine(_to, made.Name + ".txt"), made.Title + "\n" + string.Concat(_done.Select(one => one.Words.Replace("\n", "   // ") + "\n")));
                GD.Print("@ sheet ", made.Name, " ", _done.Count);
                _page.QueueFree(); _page = null;
                Turn();
                return;
            }
            if (_pic == null) return;
            if (_pic.Tick >= _pic.Shot.Ticks - 2) Draws(true); // only what is kept is drawn: without a graphics card that is what takes the time
            if (_pic.Tick < _pic.Shot.Ticks) return;
            ShowSheet sheet = _sheets[_sheet];
            Image seen = GetViewport().GetTexture().GetImage();
            int wide = Math.Min(seen.GetWidth(), seen.GetHeight() * sheet.Wide / sheet.High);
            seen = seen.GetRegion(new Rect2I((seen.GetWidth() - wide) / 2, 0, wide, seen.GetHeight()));
            seen.Resize(sheet.Wide, sheet.High, Image.Interpolation.Lanczos);
            _done.Add((ImageTexture.CreateFromImage(seen), _pic.Shot.Words + (_pic.Size == "" ? "" : "\n" + _pic.Size)));
            GD.Print("@ picture ", sheet.Name, " ", _next + 1, " after ", Time.GetTicksMsec() / 1000, " seconds");
            RemoveChild(_pic); _pic.QueueFree(); _pic = null;
            if (++_next < sheet.Shots.Count) { Open(); return; }
            Draws(true); // Godot leaves out what lies in a window that is not drawn
            int down = (sheet.Shots.Count + sheet.Across - 1) / sheet.Across;
            _page = new SubViewport { Size = new Vector2I(Gap + sheet.Across * (sheet.Wide + Gap), Above + down * (sheet.High + Lines * Line + Gap)), RenderTargetUpdateMode = SubViewport.UpdateMode.Always };
            Node2D paper = new Node2D();
            paper.Draw += () => Lay(paper, sheet);
            _page.AddChild(paper); AddChild(_page);
            _ends = 0;
        }

        private void Lay(Node2D paper, ShowSheet sheet)
        {
            Color ink = new Color("2b2622"), quiet = new Color("7a6f63");
            paper.DrawRect(new Rect2(Vector2.Zero, _page.Size), new Color("f7f2e8"));
            paper.DrawString(Art.Heavy, new Vector2(Gap, 36f), sheet.Title, HorizontalAlignment.Left, -1f, 25, ink);
            for (int i = 0; i < _done.Count; i++)
            {
                Vector2 at = new Vector2(Gap + i % sheet.Across * (sheet.Wide + Gap), Above + i / sheet.Across * (sheet.High + Lines * Line + Gap));
                paper.DrawTextureRect(_done[i].Picture, new Rect2(at, sheet.Wide, sheet.High), false);
                string[] words = _done[i].Words.Split('\n');
                float y = at.Y + sheet.High + 15f;
                paper.DrawMultilineString(Art.Plain, new Vector2(at.X, y), words[0], HorizontalAlignment.Left, sheet.Wide, 13, words.Length > 1 ? Lines - 1 : Lines, ink);
                if (words.Length < 2) continue;
                float high = Art.Plain.GetMultilineStringSize(words[0], HorizontalAlignment.Left, sheet.Wide, 13, Lines - 1).Y;
                paper.DrawString(Art.Plain, new Vector2(at.X, y + high), words[1], HorizontalAlignment.Left, sheet.Wide, 12, quiet);
            }
        }
    }

    public sealed class ShowSheet
    {
        public string Name, Title;
        public int Across, Wide, High;
        public Vector3 From; // the direction from which its things are seen
        public float Tall;   // not 0: all of them are seen equally large, so many metres from the top of the picture to its foot
        public readonly List<ShowShot> Shots = new List<ShowShot>();
    }

    public sealed class ShowShot
    {
        public string Words = "";
        public int Ticks = 40;
        public bool Deep, Measured;
        public Action Begin, Live, Paint, Write;
        public Func<Node3D> Of; // what the camera looks at. Without it all that the line has made
        public Func<(Vector3 Look, Vector3 From)> View; // or what it looks at, and from where as seen from there
        public bool Own; // the line moves the camera itself
        public float Hour = 10f, Fov = 30f;
        public Color? Floor = new Color("9dbb78");
        public float Zoom = 1f;

        /// <summary>The line alone would look otherwise: this stands before it, too.</summary>
        public void After(string words) { Words = words + " " + Words; }
    }

    /// <summary>One picture: a view as every game has it, with the line in the place where it belongs.</summary>
    public sealed partial class ShowPic : Stage
    {
        public readonly List<ShowSheet> Sheets = new List<ShowSheet>();
        public ShowShot Shot;
        public string Size = "";

        private static readonly Color red = new Color("c8553d"), blue = new Color("3f6fa3"), green = new Color("5b8a4a"), brown = new Color("8a5a38"), gold = new Color("ffcf5a"), white = new Color("f3ead8"), grey = new Color("8d8a86");
        private static readonly Color wood = new Color("a9794d"), grass = new Color("86ad5a"), sand = new Color("e6d3a0"), rock = new Color("9a9188"), path = new Color("cdb489"), dark = new Color("232c5c"), shallow = new Color("5fb9b4"), deep = new Color("2b6f9a");
        private static readonly Vector3 at = Vector3.Zero;
        private static readonly Vector2 here = new Vector2(480f, 270f), there = new Vector2(640f, 210f), foot = new Vector2(480f, 360f);
        private Vector3 place { get { return new Vector3((Tick - Shot.Ticks) * 0.03f, 0f, 0f); } } // somebody walks, and is in the middle when the picture is taken

        private Space _space;
        private Figure _girl, _man;
        private Animal _dog, _fox;
        private Boat _boat;
        private Wagon _engine, _coach, _cart;
        private Trail _trail;
        private Node3D _thing;
        private ((int At, int Speed) Train, int Turn) g; // what a game's rules would say
        private ShowSheet _sheet;
        private int _mine; // the first child of the space that the line has made

        private void Sheet(string name, string title, int across, int wide, int high, Vector3? from = null, float tall = 0f)
        {
            Sheets.Add(_sheet = new ShowSheet { Name = name, Title = title, Across = across, Wide = wide, High = high, From = from ?? new Vector3(0.45f, 0.38f, 1f), Tall = tall });
        }

        private ShowShot Add(ShowShot shot, string words)
        {
            words = Regex.Replace(words, @"\s+", " ").Trim();
            words = Regex.Replace(words, @"^(\(\)|m) => ", "");
            if (words.StartsWith("{")) words = words.Trim('{', '}', ' ');
            if (words.StartsWith("new[]") || words.StartsWith("[")) words = words.Substring(words.IndexOfAny(new[] { '{', '[' }) + 1).TrimEnd(']', '}', ' ').Trim();
            shot.Words = words.EndsWith(";") || words.StartsWith("Land.") ? words : words + ";";
            _sheet.Shots.Add(shot);
            return shot;
        }

        /// <summary>A thing in three dimensions: made once, and seen when it has stood there for a moment.</summary>
        private ShowShot Deep(Action line, Action begin = null, Action live = null, float hour = 10f, bool size = false, [CallerArgumentExpression(nameof(line))] string words = "")
        {
            return Add(new ShowShot { Deep = true, Begin = begin + line, Live = live, Hour = hour, Measured = size }, words);
        }

        /// <summary>What somebody does, in each tick or once.</summary>
        private ShowShot Does(Action line, Action begin, int after = 0, int ticks = 40, [CallerArgumentExpression(nameof(line))] string words = "")
        {
            return Add(new ShowShot { Deep = true, Begin = begin, Live = () => { if (after == 0 || Tick == after) line(); }, Ticks = ticks }, words);
        }

        private ShowShot Shape(Action<Model> line, [CallerArgumentExpression(nameof(line))] string words = "")
        {
            return Add(new ShowShot { Deep = true, Begin = () => { Model m = new Model(); line(m); _space.Put(m, at); } }, words);
        }

        private ShowShot Flat(Action line, Action before = null, Action after = null, Action live = null, [CallerArgumentExpression(nameof(line))] string words = "")
        {
            return Add(new ShowShot { Paint = before + line + after, Live = live }, words);
        }

        private ShowShot Said(Action line, Action begin = null, Action live = null, int ticks = 60, [CallerArgumentExpression(nameof(line))] string words = "")
        {
            return Add(new ShowShot { Paint = Wood, Write = line, Begin = begin, Live = live, Ticks = ticks }, words);
        }

        /// <summary>Something that happens once, seen so many ticks later.</summary>
        private ShowShot Once(Action line, int later, [CallerArgumentExpression(nameof(line))] string words = "")
        {
            ShowShot made = null;
            return made = Add(new ShowShot { Paint = Meadow, Live = () => { if (Tick == made.Ticks - later) line(); }, Zoom = 2.4f }, words);
        }

        protected override void Begin()
        {
            Words.Board = new Color(0.17f, 0.15f, 0.36f, 0.9f); Words.Shade = new Color("2a2150");
            Zoom = Shot.Zoom;
            if (Shot.Deep)
            {
                _space = new Space(); AddChild(_space);
                _space.Fov = Shot.Fov;
                if (Shot.Floor is Color floor) _space.Drum(70f, 70f, 0.1f, floor, new Vector3(0f, -0.05f, 0f));
                _mine = _space.GetChildCount();
            }
            Shot.Begin?.Invoke();
            if (Shot.Hour >= 0f) _space?.Hour(Shot.Hour);
        }

        protected override void Live()
        {
            Shot.Live?.Invoke();
            if (_space == null || Shot.Own || Tick < Shot.Ticks - 2) return;
            (Vector3 look, Vector3 from) = Shot.View?.Invoke() ?? Fit();
            _space.Glide(look, from, 1f);
        }

        protected override void Paint() { Shot.Paint?.Invoke(); }
        protected override void Write() { Shot.Write?.Invoke(); }

        /// <summary>From where all that the line has made is seen as large as it goes.</summary>
        private (Vector3, Vector3) Fit()
        {
            Aabb all = default;
            bool any = false;
            void Walk(Node node)
            {
                if (node is Node3D { Visible: false }) return;
                if (node is GeometryInstance3D one) { Aabb box = one.GlobalTransform * one.GetAabb(); all = any ? all.Merge(box) : box; any = true; }
                foreach (Node child in node.GetChildren()) Walk(child);
            }
            if (Shot.Of != null) Walk(Shot.Of());
            else for (int i = _mine; i < _space.GetChildCount(); i++) if (_space.GetChild(i) is not Camera3D) Walk(_space.GetChild(i));
            if (Shot.Measured) Size = $"{all.Size.X:0.0} wide, {all.Size.Y:0.0} high, {all.Size.Z:0.0} deep";
            ShowSheet sheet = Sheets.First(one => one.Shots.Contains(Shot));
            Vector3 back = sheet.From.Normalized(), right = Vector3.Up.Cross(back).Normalized(), up = back.Cross(right), look = all.GetCenter();
            float y = Mathf.Tan(Mathf.DegToRad(Shot.Fov) * 0.5f) * 0.96f, x = y * sheet.Wide / sheet.High, far = 0.3f;
            if (sheet.Tall > 0f && Shot.Of == null) return (new Vector3(0f, sheet.Tall * 0.47f, 0f), back * (sheet.Tall * 0.5f / y));
            bool Fits()
            {
                for (int i = 0; i < 8; i++)
                {
                    Vector3 corner = all.GetEndpoint(i) - look - back * far;
                    float ahead = -corner.Dot(back);
                    if (ahead < 0.1f || Mathf.Abs(corner.Dot(right)) > x * ahead || Mathf.Abs(corner.Dot(up)) > y * ahead) return false;
                }
                return true;
            }
            while (!Fits() && far < 250f) far *= 1.03f;
            return (look, back * far);
        }

        // ---- what is there for the line to be seen in

        private void Wood()
        {
            Art.Fill("sky");
            Art.Far(0.2f); Art.Bright = true; Art.Draw("moon", new Vector2(690f, 330f)); Art.Bright = false; Art.Far(1f);
            Art.Row("hills", 0f);
            Ground(Hill, new Color("6c8a5a"), new Color("37503f"));
            Firs();
            Art.Draw("dot", new Vector2(470f, Hill(470f) - 28f));
        }
        private void Firs()
        {
            foreach ((float x, float size) in new[] { (80f, 1.3f), (190f, 0.9f), (330f, 1.1f), (640f, 1f), (760f, 1.4f), (900f, 0.95f) }) Art.Draw("fir", new Vector2(x, Hill(x) + 6f), 0f, new Vector2(size, size));
        }
        private void Day() { Fill(new Color("7e9ccf"), new Color("b8cfe0")); Ground(x => 330f, new Color("7ba05c"), new Color("4f7a4c")); }
        private void Meadow() { Day(); Art.Draw("dot", here, 0f, new Vector2(0.7f, 0.7f)); }
        private static float Hill(float x) { return 430f + 16f * Mathf.Sin(x * 0.011f); }

        private void Lay(Land land, bool trees = true)
        {
            _space.Land(land, grass, sand, rock, path);
            _space.Sea(shallow, deep);
            if (trees) _space.Strew(land.Strew(3, 60, 0, 0, land.Wide / Land.M, 5, 300, 2), _space.TreeMesh(Trees.Round, 2));
        }

        /// <summary>Parts of a land, laid into an even one.</summary>
        private void Laid(Func<Land.Part[]> line, float far = 120f, float turn = 0f, [CallerArgumentExpression(nameof(line))] string words = "")
        {
            ShowShot made = Add(new ShowShot { Deep = true, Floor = null, Fov = 40f, Begin = () => Lay(new Land(200, 7, new[] { Land.Isle(0, 0, 420, 4) }.Concat(line()).ToArray())) }, words);
            made.View = () => (new Vector3(0f, 3f, 0f), new Vector3(Mathf.Sin(turn), 0.5f, Mathf.Cos(turn)).Normalized() * far);
        }

        /// <summary>A small place with all that the hours and the weather fall on.</summary>
        private void Place()
        {
            Lay(Isle.Cove, false);
            _space.Build(Isle.Village);
            _space.Strew(Isle.Cove.Strew(5, 70, -6, -40, 110, 4, 500, 2, Isle.Village), _space.TreeMesh(Trees.Fir, 2));
            _space.Strew(Isle.Cove.Strew(9, 24, 10, 0, 90, 6, 500, 2, Isle.Village), _space.TreeMesh(Trees.Round, 3));
            _girl = _space.Figure(Build.Child, 3, coat: gold);
            _girl.Go(_space.At(5000, 21000));
            _boat = _space.Boat(new Vector3(18f, 0f, 46f), 200f);
        }
        private (Vector3, Vector3) Shore() { return (new Vector3(3f, 5f, 8f), new Vector3(24f, 11f, 50f)); }

        private static class Isle
        {
            public static readonly Land Cove = new Land(260, 7, Land.Isle(0, -60, 250, 4), Land.Hill(-60, -70, 130, 26), Land.Hill(70, -95, 110, 18), Land.Flat(0, 8, 46, 2), Land.Bay(30, 70, 60), Land.Path(3, 0, 34, 2, 8, -10, -20, -40, -50));
            public static readonly Spots Village = new Spots(0, Spot.House("Hanne", -8500, 8000, 25, 3), Spot.House("Ole", 10500, 4000, -20, 5), Spot.House("Ida", -4000, -9000, 10, 2), Spot.Post("the lamp", 3800, 15500), Spot.Bench("the bench", -2500, 19000, 20));
            public static readonly Track Line = new Track(4, 40, Track.Stop("the harbour", -150, 40, 60), Track.Via(-60, 30), Track.Via(20, -10), Track.Stop("the vineyard", 110, 30, 60));
            public static readonly Land Valley = new Land(420, 5, Land.Isle(0, 0, 900, 8), Land.Hill(65, 0, 90, 34), Land.River(10, -40, -150, -30, -20, -50, 240), Land.Rail(Line));
            public static readonly Track Ropeway = new Track(3, 900, Track.Via(-40, 10, 12), Track.Via(0, 0, 18), Track.Via(40, -12, 30));

            public static readonly Streets Harbour = new Streets(7, Streets.Market("the market", 0, 8, 26, 20, 9), Streets.Square("the quay", 0, 62, 56, 9, 2), Streets.Street(4, -8, 62, -12, 40, -6, 12),
                Streets.Terrace(4, 0, -28, 42, -26), Streets.Shop("the bakery", -13, 12), Streets.Home("Hanne", -12, 44), Streets.Tower("the clock tower", 13, 0));
            public static readonly Land Town = new Land(400, 7, Land.Isle(0, 0, 300, 4), Land.Hill(0, -60, 200, 24), Land.Town(Harbour), Land.Path(3, 42, -26, 80, -40));
            public static readonly Chamber Workshop = new Chamber("Hanne", 7000, 4600, Trade.Clocks, Chamber.Door(-2500), Chamber.Window(-300), Chamber.Window(1300), Chamber.Workbench(-600, 90), Chamber.Stove(2500),
                Chamber.Clock(-1400), Chamber.Shelf(0, 270), Chamber.Table(600, 300), Chamber.Chair(600, 1100, 180), Chamber.Lamp(600, 300));
            public static readonly Chamber Bakery = new Chamber("Ole", 6000, 4400, Trade.Bakery, Chamber.Door(-2100), Chamber.Stove(1700, 0, 1900), Chamber.Clock(-400, name: "the clock"), Chamber.Window(-300, 90),
                Chamber.Counter(-300, 700), Chamber.Shelf(300, 270), Chamber.Sacks(2300, 1500), Chamber.Lamp(300, 600));
        }

        // ---- the sheets

        public ShowPic()
        {
            Sheet("people", "People: _space.Figure(...), and what they show and do", 8, 180, 236, new Vector3(0.34f, 0.12f, 1f), 2.15f);
            Deep(() => _space.Figure(Build.Child, 3));
            Deep(() => _space.Figure(Build.Grown, 3));
            Deep(() => _space.Figure(Build.Old, 3));
            Deep(() => _space.Figure(Build.Stout, 3));
            Deep(() => _space.Figure(Build.Grown, 4));
            Deep(() => _space.Figure(Build.Grown, 8));
            Deep(() => _space.Figure(Build.Old, 6, beard: true));
            Deep(() => _space.Figure(Build.Child, 7));
            Deep(() => _space.Figure(Build.Grown, 2, hair: Hair.Short));
            Deep(() => _space.Figure(Build.Grown, 2, hair: Hair.Long));
            Deep(() => _space.Figure(Build.Grown, 2, hair: Hair.Bun));
            Deep(() => _space.Figure(Build.Child, 2, hair: Hair.Braids));
            Deep(() => _space.Figure(Build.Stout, 2, hair: Hair.Bald, beard: true));
            Deep(() => _space.Figure(Build.Grown, 13, hat: Hat.Cap));
            Deep(() => _space.Figure(Build.Child, 13, hat: Hat.Wool, hats: red, scarf: red));
            Deep(() => _space.Figure(Build.Grown, 13, hat: Hat.Straw));
            Deep(() => _space.Figure(Build.Grown, 9, coat: blue, skirt: red));
            Deep(() => _space.Figure(Build.Grown, 9, coat: gold, trousers: brown));
            Deep(() => _space.Figure(Build.Grown, 9, holds: Holds.Basket));
            Deep(() => _space.Figure(Build.Old, 9, holds: Holds.Stick));
            Deep(() => _space.Figure(Build.Child, 9, holds: Holds.Lantern), hour: 21f);
            void Man() { _man = _space.Figure(Build.Grown, 3, coat: green); }
            void Girl() { _girl = _space.Figure(Build.Child, 3, coat: gold, hair: Hair.Braids); }
            Does(() => _man.Talks = true, Man);
            Does(() => _man.Feels = "glad", Man);
            Does(() => _man.Feels = "sad", Man);
            Does(() => _man.Feels = "angry", Man);
            Does(() => _man.Feels = "startled", Man);
            Does(() => _man.Feels = "looks away", Man);
            Does(() => _man.Feels = "whispers", Man);
            Does(() => _man.Feels = "points", Man);
            Does(() => _man.Feels = "waves", Man);
            Does(() => _man.Wants = true, Man).Of = () => _man;
            Does(() => _girl.Go(place), Girl);
            Does(() => _girl.Take(), Girl, 20);
            Does(() => _girl.Reach(), Girl, 26);
            Does(() => _girl.Sits = 0.45f, () => { Girl(); _space.Bench(new Vector3(0f, 0f, -0.1f)); });
            Does(() => _girl.Eyes = new Vector3(3f, 2.5f, 1.5f), Girl);
            Does(() => _man.Gives(_thing, _girl), () => { Man(); Girl(); _man.Go(new Vector3(-0.42f, 0f, 0f), at); _girl.Go(new Vector3(0.42f, 0f, 0f), at); _thing = _space.Ball(0.08f, red, at, _man.Hand); }, 20);

            Sheet("houses", "What stands there: houses, what lies before them, light and signs", 5, 280, 186, new Vector3(0.45f, 0.22f, 1f));
            Deep(() => _space.House(at, 15f, 1), size: true);
            Deep(() => _space.House(at, 15f, 2), size: true);
            Deep(() => _space.House(at, 15f, 3), size: true);
            Deep(() => _space.House(at, 15f, 4), size: true);
            Deep(() => _space.House(at, 15f, 5), size: true);
            Deep(() => _space.House(at, 15f, 6, wide: 9f, floors: 1), size: true);
            Deep(() => _space.House(at, 15f, 6, floors: 2), size: true);
            Deep(() => _space.House(at, 15f, 3, wall: white, roof: blue));
            Deep(() => _space.House(at, 15f, 5), hour: 21.5f);
            Shape(m => Space.HouseModel(m, 7, deep: 8f));
            Deep(() => _space.Fence(5, new Vector3(-3f, 0f, 0f), at, new Vector3(3f, 0f, -1f)), size: true);
            Deep(() => _space.Bench(at), size: true);
            Deep(() => _space.Post(at), size: true);
            Deep(() => _space.Post(at), hour: 21.5f);
            Shape(m => Space.Lit(m, at)).Hour = 21.5f;
            Deep(() => _space.Jetty(new Vector3(-3f, 0.7f, -2f), new Vector3(3f, 0.7f, 2f)), size: true).Floor = shallow;
            Deep(() => _space.Boat(at, 20f), size: true).Floor = shallow;
            Deep(() => _space.Boat(at, 20f, sail: red, hull: blue)).Floor = shallow;
            Deep(() => _space.Smoke(new Vector3(0f, 0.3f, 0f)), () => _space.Drum(0.3f, 0.35f, 0.3f, grey, new Vector3(0f, 0.15f, 0f)));
            Deep(() => _space.Mark(new Vector3(0f, 0.6f, 0f)));
            Deep(() => _space.Glint(new Vector3(0f, 0.5f, 0f)));
            Deep(() => _space.Lamp(new Vector3(0f, 1.6f, 1.5f), 8f, gold), () => { Man(); _thing = _space.Tree(new Vector3(1.6f, 0f, -1f), Trees.Round, 2); }, hour: 22f);

            Sheet("nature", "Animals, trees, and what is strewn (Grass and Strew after _space.Land)", 5, 280, 186, new Vector3(0.45f, 0.2f, 1f));
            Deep(() => _space.Animal(Beast.Dog), size: true);
            Deep(() => _space.Animal(Beast.Fox), size: true);
            Deep(() => _space.Animal(Beast.Cat), size: true);
            Deep(() => _space.Animal(Beast.Dog, white));
            Deep(() => _space.Animal(Beast.Cat, grey));
            Does(() => _fox.Sits = true, () => _fox = _space.Animal(Beast.Fox));
            Does(() => _dog.Go(place), () => _dog = _space.Animal(Beast.Dog));
            Deep(() => _space.Gull(new Vector3(0f, 2f, 0f), 2f));
            Deep(() => _space.Tree(at, Trees.Round, 1), size: true);
            Deep(() => _space.Tree(at, Trees.Round, 2), size: true);
            Deep(() => _space.Tree(at, Trees.Round, 3), size: true);
            Deep(() => _space.Tree(at, Trees.Fir, 1), size: true);
            Deep(() => _space.Tree(at, Trees.Fir, 2), size: true);
            Deep(() => _space.Tree(at, Trees.Birch, 1), size: true);
            Deep(() => _space.Tree(at, Trees.Birch, 2), size: true);
            void Ground3() { _space.Land(Isle.Cove, grass, sand, rock, path); _space.Sea(shallow, deep); }
            (Vector3, Vector3) Low() { return (_space.At(-14000, -14000, 1f), new Vector3(6f, 2.6f, 13f)); }
            foreach (ShowShot one in new[] {
                Deep(() => _space.Grass(grass), Ground3),
                Deep(() => _space.Grass(grass, gold), Ground3),
                Deep(() => _space.Strew(Isle.Cove.Strew(5, 60, -14, -24, 40), _space.TreeMesh(Trees.Birch, 2)), Ground3),
                Deep(() => _space.Strew(Isle.Cove.Rows(-14, -20, 30, 24, 0, 1500, 800), bush), Ground3) }) { one.Floor = null; one.View = Low; one.Fov = 46f; }
            _sheet.Shots[17].View = () => (_space.At(-14000, -24000, 2f), new Vector3(10f, 12f, 22f));

            Sheet("land", "Land and water: new Land(200, 7, Land.Isle(0, 0, 420, 4), and then one of these, in metres)", 4, 352, 198);
            Laid(() => [Land.Isle(0, 0, 150, 6)], 190f);
            Laid(() => [Land.Hill(0, -10, 110, 30)]);
            Laid(() => [Land.Flat(0, 0, 60, 12)]);
            Laid(() => [Land.Bay(0, 30, 90)]);
            Laid(() => [Land.Hill(0, -10, 130, 20), Land.Cliff(0, 45, 90)]);
            Laid(() => [Land.Path(3, -70, 40, -20, 0, 20, 20, 80, -40)]);
            Laid(() => [Land.Lake(0, 0, 70, 3)]);
            Laid(() => [Land.River(8, -60, -90, -20, 0, 20, 130)]);
            Laid(() => [Land.River(8, -60, -90, 0, 0, 20, 130), Land.Ford(0, 0)], 50f);
            Laid(() => [Land.River(10, 0, -90, 0, 0, 10, 130), Land.Path(3, -80, 10, 0, 0, 80, 10)], 60f, 0.5f);
            Deep(() => { _space.Land(Isle.Cove, grass, sand, rock, path); _space.Sea(shallow, deep); });
            Deep(() => _space.Build(Isle.Village), Ground3);
            Deep(() => _space.SnowAbove(12f), Place);
            Deep(() => _space.Autumn(-20f, -20f, 120f), Place);
            Deep(() => _space.Flowers(10f, 14f, 40f, gold, white), Place);
            Deep(() => _space.Strew(Isle.Cove.Rows(-14, -20, 30, 24, 0, 1500, 800), _space.CropMesh(Crops.Vine)), Ground3);
            Deep(() => _space.Strew(Isle.Cove.Rows(-14, -20, 30, 24, 0, 1500, 800), _space.CropMesh(Crops.Corn)), Ground3);
            Deep(() => _space.Strew(Isle.Cove.Rows(-14, -20, 30, 24, 0, 1500, 800), _space.CropMesh(Crops.Tulip)), Ground3);
            Deep(() => _space.Strew(Isle.Cove.Rows(-14, -20, 30, 24, 0, 1500, 800), _space.CropMesh(Crops.Lavender)), Ground3);
            foreach (ShowShot one in _sheet.Shots.Skip(15)) { one.View = Low; one.Hour = 10f; }
            foreach (ShowShot one in _sheet.Shots.Skip(12).Take(3)) one.View = Shore;
            Deep(() => _boat.Position = _space.Afloat(0, 0), () => { Lay(new Land(200, 7, Land.Isle(0, 0, 420, 4), Land.Lake(0, 0, 70, 3))); _boat = _space.Boat(at, 0f); }).View = () => (new Vector3(0f, 3f, 0f), new Vector3(8f, 12f, 40f));
            foreach (ShowShot one in _sheet.Shots.Skip(10)) { one.Floor = null; one.Fov = 40f; }
            _sheet.Shots[0].Begin = () => Lay(new Land(260, 7, Land.Isle(0, 0, 150, 6)));
            _sheet.Shots[10].View = () => (new Vector3(0f, 0f, 5f), new Vector3(60f, 70f, 170f)); _sheet.Shots[11].View = () => (new Vector3(0f, 3f, 4f), new Vector3(8f, 13f, 32f));

            Sheet("town", "A town, rooms, a band, and dials on things", 4, 352, 198);
            void Harbour() { _space.Land(Isle.Town, grass, sand, rock, path); _space.Sea(shallow, deep); }
            ShowShot From(ShowShot one, Vector3 look, Vector3 from, float fov = 40f) { one.Floor = null; one.View = () => (look, from); one.Fov = fov; return one; }
            From(Deep(() => _space.Town(Isle.Harbour), Harbour), new Vector3(0f, 8f, 20f), new Vector3(40f, 60f, 130f));
            From(Deep(() => _space.Town(Isle.Harbour), Harbour, hour: 20.5f), new Vector3(0f, 12f, 4f), new Vector3(2f, 13f, 36f), 50f);
            From(Deep(() => _space.Town(Isle.Harbour, walls: new[] { white, sand }, roofs: new[] { red }, cloths: new[] { blue }, lean: 2f), Harbour), new Vector3(0f, 12f, 4f), new Vector3(2f, 13f, 36f), 50f);
            Lives day = null;
            From(Deep(() => _space.People(day, 24), () => { Harbour(); _space.Town(Isle.Harbour); day = new Lives(Isle.Town, Isle.Harbour.Houses).Has("Hanne", "6 the market"); day.Start(8); }), new Vector3(0f, 10f, 8f), new Vector3(3f, 15f, 30f), 50f);
            Deep(() => _space.Stall(at, 0f, 1), size: true);
            Deep(() => _space.Stall(at, 0f, 3));
            Deep(() => _space.Well(at), size: true);
            Indoors rooms = null;
            ShowShot Inside(Action line, float hour, [CallerArgumentExpression(nameof(line))] string words = "")
            {
                return Add(new ShowShot { Deep = true, Own = true, Floor = null, Hour = hour, Ticks = 120, Live = () => { int x = 0, z = 0, turn = 0; rooms.Goes(ref x, ref z, ref turn); line(); },
                    Begin = () => { Girl(); rooms = new Indoors(Isle.Village, Isle.Workshop); rooms.Go("Hanne"); _girl.Go(new Vector3(-0.8f, 0f, 1.2f)); } }, words);
            }
            Inside(() => _space.In(rooms, _girl), 10f);
            Inside(() => _space.In(rooms, _girl), 21f);
            ShowShot pink = Inside(() => _space.In(rooms, _girl), 10f); pink.Begin += () => _space.Room(Isle.Workshop, gold, brown); pink.Words = "_space.Room(Isle.Workshop, gold, brown);";
            Band song = new Band(Mood.Merry, 7, null, Plays.Accordion, Plays.Tuba, Plays.Fiddle);
            Does(() => _man.Plays(song, Plays.Accordion), Man, 1);
            Does(() => _man.Plays(song, Plays.Tuba), Man, 1);
            Does(() => _man.Plays(song, Plays.Fiddle), Man, 1);
            foreach (Plays one in Enum.GetValues<Plays>())
            {
                ShowShot alone = Deep(() => _space.Put(Model.Instrument(one), at));
                alone.Floor = null; alone.Words = "_space.Put(Model.Instrument(Plays." + one + "), at);"; // a clarinet lies below its place, and the floor hid it
            }
            Gauge dial = null;
            Deep(() => dial = _space.Gauge(new Vector3(0f, 0.4f, 0f), 0.3f, from: 0.3f, to: 0.8f), live: () => dial.Shows = 0.6f).Words = "_space.Gauge(at, 0.3f, from: 0.3f, to: 0.8f).Shows = 0.6f;";
            Deep(() => dial = _space.Thermometer(new Vector3(0f, 0.1f, 0f), 0.9f), live: () => dial.Shows = 0.7f).Words = "_space.Thermometer(at, 0.9f).Shows = 0.7f;";
            Deep(() => dial = _space.Clock(new Vector3(0f, 0.5f, 0f), 0.4f), live: () => dial.Shows = 17.5f).Words = "_space.Clock(at, 0.4f).Shows = 17.5f;";
            Shape(m => m.Things(Trade.Bakery, 3, -1f, 1f, 0.4f));

            Sheet("clocks", "Clocks that go, strike and can be set: _space.Clock(...), and who is met in a house: Doors(...)", 4, 280, 280, new Vector3(0.3f, 0.06f, 1f));
            Clock clock = null;
            foreach ((Clocks one, float above) in new[] { (Clocks.Wall, 1.9f), (Clocks.Cuckoo, 1.9f), (Clocks.Case, 0f), (Clocks.Post, 0f), (Clocks.Door, 3.2f), (Clocks.Tower, 9f) }) // at is the middle of its face, or its foot
                Deep(() => clock = _space.Clock(new Vector3(0f, above, 0f), one, one == Clocks.Door ? -55f : 0f), size: true).Words = "_space.Clock(at, Clocks." + one + ");";
            Deep(() => clock = _space.Clock(new Vector3(0f, 1.9f, 0f), Clocks.Cuckoo), live: () => { if (Tick == 26) clock.Strike(3); }).Words = "clock.Strike(3);";
            void Over(ShowShot made, Vector3 look, Vector3 from) { made.Floor = null; made.Fov = 40f; made.View = () => (clock.GlobalTransform * look, clock.GlobalBasis * from); } // before the house that has it
            void Town() { Harbour(); _space.Town(Isle.Harbour); }
            Over(Deep(() => clock = _space.Clock("the clock tower"), Town, live: () => clock.Shows = 3.17f), new Vector3(0f, 10.6f, 0f), new Vector3(7f, 2f, 15f));
            Over(Deep(() => clock = _space.Clock("the bakery"), Town, live: () => clock.Shows = 7.5f), new Vector3(0.6f, -1f, 0f), new Vector3(-6.4f, 0.4f, 4.4f));
            Turn hands = null;
            void Bakery() { Girl(); rooms = new Indoors(Isle.Village, Isle.Bakery); rooms.Go("Ole"); clock = _space.Clock(Isle.Bakery, "the clock"); hands = new Turn(-400, -1400, 900, 75, 490, 720); _girl.Go(new Vector3(-0.4f, 0f, -1.45f)); }
            ShowShot Sets(Action line, bool held, [CallerArgumentExpression(nameof(line))] string words = "")
            {
                return Add(new ShowShot { Deep = true, Own = true, Floor = null, Hour = 8.17f, Ticks = 170, Begin = Bakery, Live = () =>
                {
                    int x = 0, z = 0, turn = 0; rooms.Goes(ref x, ref z, ref turn); _space.In(rooms, _girl);
                    hands.Step(-400, -1400, held && Tick == 60, false, Array.Empty<Command>()); line();
                } }, words);
            }
            Sets(() => clock.Turns(hands, _girl), false);
            Sets(() => clock.Turns(hands, _girl), true).Words = "clock.Turns(hands, _girl);   while she has hold of it";
            HouseViews houses = null; // who lives in a house that is a file of its own, here ShowHouse at the foot of this file
            void Met()
            {
                Girl(); Harbour();
                Houses<ShowHouse> all = new Houses<ShowHouse>(); day = all.Live(new Lives(Isle.Town)); rooms = all.Doors(Isle.Harbour.Houses); all.Start(new Rng(1)); day.Start(10); rooms.Go("the bakery");
                houses = Doors(all.All, _space, _girl); _space.People(day, 24, houses.Who()); _girl.Go(new Vector3(-1.2f, 0f, 1.7f));
            }
            Add(new ShowShot { Deep = true, Own = true, Floor = null, Ticks = 170, Begin = Met, Live = () =>
            {
                int x = 0, z = 0, turn = 0; rooms.Goes(ref x, ref z, ref turn); day.Step(rooms, -1200, 1700, false); _space.In(rooms, _girl); houses.Live();
            } }, "_houses = Doors(g.Houses.All, _space, _girl); _space.People(g.Lives, 24, _houses.Who());");
            Said(() => Words.Watch(17.6f, 480f, 270f, 90f));

            Sheet("sky", "The hour: _space.Hour(...), and what falls and floats in three dimensions (once in Begin it stays)", 4, 352, 198);
            void Hours(Action line, float hour, bool paint = false, [CallerArgumentExpression(nameof(line))] string words = "")
            {
                ShowShot made = Add(new ShowShot { Deep = true, Floor = null, Hour = hour, Fov = 42f, Begin = Place, Paint = paint ? line : null, View = Shore }, words);
                if (!paint) made.Live = line;
            }
            Hours(() => _space.Hour(6.3f), 6.3f);
            Hours(() => _space.Hour(8f), 8f);
            Hours(() => _space.Hour(12f), 12f);
            Hours(() => _space.Hour(17f), 17f);
            Hours(() => _space.Hour(18.8f), 18.8f);
            Hours(() => _space.Hour(19.7f), 19.7f);
            Hours(() => _space.Hour(21f), 21f);
            Hours(() => _space.Hour(24f), 24f);
            Hours(() => { _space.Sky("sky", "hills"); _space.Air.FogLightColor = new Color("f2957f"); }, -1f);
            ShowShot still = _sheet.Shots[8]; // for a scene without a land: the picture has to reach down to where the ground ends, and the mist has its colour there
            still.Floor = green; still.Begin = () => { Man(); _space.Tree(new Vector3(-2.6f, 0f, -2f), Trees.Round, 2); _space.Tree(new Vector3(3.4f, 0f, -5f), Trees.Fir, 2); _space.Bench(new Vector3(1.6f, 0f, 0f)); };
            still.View = () => (new Vector3(0f, 2.6f, 0f), new Vector3(0f, -1.3f, 9f));
            void Falls(Action line, float hour, [CallerArgumentExpression(nameof(line))] string words = "")
            {
                Add(new ShowShot { Deep = true, Floor = null, Hour = hour, Fov = 42f, Ticks = 120, Begin = Place + line, View = Shore }, words);
            }
            Falls(() => _space.Snow(1f), 9f);
            Falls(() => _space.Rain(1f), 16f);
            Falls(() => _space.Leaves(1f), 17.5f);
            Falls(() => _space.Fireflies(1f), 21f);
            Falls(() => _space.Mist(1.5f, 1f), 7f);

            Sheet("air", "What something gives off, and what the wind moves: in Begin, and how much of it in Live", 5, 280, 186, new Vector3(0.35f, 0.16f, 1f));
            void Chimney() { _space.Drum(0.28f, 0.36f, 1.6f, rock, new Vector3(0f, 0.8f, 0f)); }
            ShowShot Gives(Action line, Action begin, float far, Vector3 look, Action live = null, float hour = 10f, [CallerArgumentExpression(nameof(line))] string words = "")
            {
                return Add(new ShowShot { Deep = true, Hour = hour, Ticks = 150, Begin = begin + line, Live = live, View = () => (look, new Vector3(0.35f, 0.16f, 1f).Normalized() * far) }, words);
            }
            Vector3 top = new Vector3(0f, 1.6f, 0f), high = new Vector3(0.6f, 2.2f, 0f);
            Gives(() => _trail = _space.Steam(top), Chimney, 8f, high);
            Gives(() => _trail.Puff(2f), () => { Chimney(); _trail = _space.Steam(top); _trail.Much = 0.1f; }, 8f, high).Live = () => { if (Tick % 36 == 0) _trail.Puff(2f); };
            Gives(() => _trail = _space.Sparks(top), Chimney, 6f, high, hour: 21.5f);
            Gives(() => _trail = _space.Spray(new Vector3(0f, 0.3f, 0f)), () => _space.Drum(0.5f, 0.6f, 0.3f, rock, new Vector3(0f, 0.15f, 0f)), 5f, new Vector3(0f, 0.9f, 0f));
            void Rolls(float fast) { _thing.Position = new Vector3((Tick - 150) * fast, 0f, 0f); }
            Gives(() => _trail = _space.Dust(at, _thing), () => { _thing = _space.Group(at); Model m = new Model(); m.Block(brown, new Vector3(0f, 0.9f, 0f), new Vector3(1.8f, 0.7f, 1.1f)); foreach (float x in new[] { -0.55f, 0.55f }) m.Tube(dark, 0.38f, 0.38f, new Vector3(x, 0.38f, -0.62f), new Vector3(x, 0.38f, 0.62f)); _space.Put(m, at, 0f, _thing); },
                7f, new Vector3(-1f, 0.8f, 0f), () => Rolls(0.05f));
            Gives(() => _trail = _space.Foam(at, _boat), () => { _boat = _space.Boat(at, 90f, sail: red); }, 11f, new Vector3(-1.2f, 1.4f, 0f), () => { _boat.Position = new Vector3((Tick - 150) * 0.06f, 0f, 0f); }).Floor = deep;
            Gives(() => _space.Roof(new Vector3(3f, 2.3f, 2f), at), () => { _space.Rain(3f); Man(); Model m = new Model(); m.Block(wood, new Vector3(0f, 2.35f, 0f), new Vector3(3f, 0.1f, 2f)); foreach (float x in new[] { -1.4f, 1.4f }) m.Block(brown, new Vector3(x, 1.15f, -0.9f), new Vector3(0.12f, 2.3f, 0.12f)); _space.Put(m, at); },
                7f, new Vector3(0f, 1.3f, 0f), hour: 16f);
            Gives(() => _space.Flag(at, red, 3f), null, 6f, new Vector3(0.4f, 1.7f, 0f));
            Gives(() => _space.Washing(new Vector3(-2f, 0f, 0f), new Vector3(2f, 0f, 0f), 3), null, 6f, new Vector3(0f, 1.2f, 0f));
            Gives(() => _space.Wind = new Vector2(3f, 0.4f), () => { _space.Flag(new Vector3(-1.2f, 0f, 0f), blue, 3f); _space.Tree(new Vector3(1.4f, 0f, -0.6f), Trees.Birch, 2); }, 8f, new Vector3(0.2f, 1.8f, 0f));
            Gives(() => _space.Line(new Vector3(-1.6f, 2.2f, 0f), new Vector3(1.8f, 1.5f, 0f), 0.4f), () => { foreach (float x in new[] { -1.6f, 1.8f }) _space.Drum(0.05f, 0.07f, x < 0f ? 2.3f : 1.6f, wood, new Vector3(x, x < 0f ? 1.15f : 0.8f, 0f)); }, 6f, new Vector3(0f, 1.2f, 0f));
            Gives(() => _space.Kite(high, 1.3f, red, gold, blue), null, 5f, new Vector3(0.6f, 2f, 0f));

            Sheet("rails", "What runs on a way: a train, a cart, a cable car, a road", 4, 352, 198);
            void Valley() { _space.Land(Isle.Valley, grass, sand, rock, path); _space.Sea(shallow, deep); _space.Rails(Isle.Line); }
            int S(float part) { return (int)(Isle.Line.Long * part); }
            ShowShot Runs(Action line, Func<Node3D> of, float part, Action begin = null, [CallerArgumentExpression(nameof(line))] string words = "")
            {
                return Add(new ShowShot { Deep = true, Floor = null, Hour = 9f, Begin = (begin ?? Valley) + line, Of = of, Live = () => (of() as Wagon)?.Go(S(part)) }, words);
            }
            Runs(() => _space.Rails(Isle.Line), null, 0f, () => { _space.Land(Isle.Valley, grass, sand, rock, path); _space.Sea(shallow, deep); });
            _sheet.Shots[0].Live = null;
            _sheet.Shots[0].View = () => (new Vector3(-20f, 8f, 12f), new Vector3(40f, 50f, 110f));
            Runs(() => _engine = _space.Engine(Isle.Line, green), () => _engine, 0.12f);
            Runs(() => _coach = _space.Coach(Isle.Line, red), () => _coach, 0.12f);
            Runs(() => _coach.Roof.Visible = false, () => _coach, 0.12f, () => { Valley(); _coach = _space.Coach(Isle.Line, blue); });
            Runs(() => _cart = _space.Cart(Isle.Line, brown), () => _cart, 0.12f);
            Runs(() => _thing = _space.Halt(Isle.Line, "the harbour"), () => _thing, 0f);
            Runs(() => _space.Road(Isle.Line, path), null, 0f, () => { _space.Land(Isle.Valley, grass, sand, rock, path); _space.Sea(shallow, deep); });
            _sheet.Shots[5].View = () => (_thing.GlobalPosition + new Vector3(0f, 1.5f, 0f), new Vector3(5f, 4f, -15f)); // from the train's side
            _sheet.Shots[6].Live = null; _sheet.Shots[6].View = _sheet.Shots[0].View;
            Runs(() => _cart = _space.Cabin(Isle.Ropeway, red), () => _cart, 0f, () => { Valley(); _space.Rope(Isle.Ropeway, 40); }).Live = () => _cart.Go(Isle.Ropeway.Long / 2);
            ShowShot mast = Runs(() => _space.Rope(Isle.Ropeway, 40), null, 0f);
            mast.Live = null; mast.View = () => (new Vector3(0f, 16f, 0f), new Vector3(15f, 14f, 90f));
            Runs(() => _cart = _space.Wagon(Isle.Line, 1.6f, model, 0.3f), () => _cart, 0.12f);
            ShowShot posts = Runs(() => _space.Row(Isle.Line.Beside(6, 3, 0, Isle.Line.Long), bush), null, 0f);
            posts.Live = null; posts.Own = true; posts.Fov = 50f; posts.Live = () => _space.Along(Isle.Line, S(0.2f), 6f, 6f, 2.5f);

            Sheet("camera", "The camera, each in Live as long as it lasts", 4, 352, 198);
            void Train() { g.Train.At = S(0.2f); Valley(); _engine = _space.Engine(Isle.Line, green); _coach = _space.Coach(Isle.Line, red); }
            ShowShot Camera(Action line, Action begin, float hour = 9f, Action also = null, [CallerArgumentExpression(nameof(line))] string words = "")
            {
                return Add(new ShowShot { Deep = true, Own = true, Floor = null, Fov = 50f, Hour = hour, Ticks = 150, Begin = begin, Live = also + line }, words);
            }
            void Two() { Place(); _man = _space.Figure(Build.Grown, 3, coat: green); _man.Go(_space.At(6600, 21000), _girl.Head); _girl.Go(_space.At(5000, 21000), _man.Head); }
            Camera(() => _space.Glide(at, new Vector3(20f, 16f, 44f)), Place);
            Camera(() => _space.Follow(_space.At(5000, 21000)), Place);
            Camera(() => _space.Follow(_space.At(5000, 21000), 30f, tall: 0.33f, horizon: 0.4f), Place);
            Camera(() => _space.Between(_girl.Head, _man.Head), Two);
            Camera(() => _space.Show(new Vector3(0f, 3f, 5f), 40f), Place);
            Camera(() => _space.Open(new Vector3(0f, 3f, 5f), 60f, false), Place, also: () => _space.Follow(_space.At(5000, 21000))).Ticks = 60;
            void Goes() { _engine.Go(g.Train.At - 3400); _coach.Go(g.Train.At - 12700); }
            Camera(() => _space.Along(Isle.Line, g.Train.At, 7f, 4f, 2.5f), Train, also: Goes);
            Camera(() => _space.Window(_coach, _coach.In(-300, 0, 1.25f), _coach.In(6000, 800, 1f)), Train, also: Goes);

            Sheet("shapes", "Shapes of your own: Model m = new Model(); these; _space.Put(m, at);", 5, 280, 186);
            Shape(m => m.Block(red, at, new Vector3(2f, 1f, 1f), 0.1f));
            Shape(m => m.Raised(blue, at, 1f, 0.1f, Model.Rect(2f, 1.2f)));
            Shape(m => m.Raised(wood, at, 0.8f, 0.05f, Model.Hull(3f, 1.2f), foot: 0.7f));
            Shape(m => m.Cut(green, at, 0.2f, 0.04f, Model.Arch(1f, 2f)));
            Shape(m => m.Turned(white, at, 9f, new Vector2(0.5f, 0f), new Vector2(0.8f, 0.6f), new Vector2(0.2f, 1.4f), new Vector2(0.4f, 1.7f)));
            Shape(m => m.Turned(red, at, 0.05f, new Vector2(1f, 0f), new Vector2(0f, 1.6f)));
            Shape(m => m.Pebble(gold, new Vector3(0f, 0.6f, 0f), new Vector3(0.9f, 0.6f, 0.6f)));
            Shape(m => m.Pebble(rock, new Vector3(0f, 0.5f, 0f), new Vector3(0.9f, 0.6f, 0.7f), 0.15f, 4));
            Shape(m => m.Tube(brown, 0.16f, 0.05f, at, new Vector3(0.2f, 0.8f, 0f), new Vector3(1f, 1.3f, 0f)));
            Shape(m => m.Cloth(red, 0.3f, new Vector3(-1f, 2f, 0f), new Vector3(1f, 2f, 0f), new Vector3(1f, 0.6f, 0f), new Vector3(-1f, 0.6f, 0f)));
            Shape(m => m.Leaf(green, 0.3f, at, new Vector3(0.3f, 0.8f, 0f), new Vector3(0.9f, 1f, 0f)));
            Shape(m => m.Swept(grey, way, Model.Rect(0.6f, 0.9f)));
            Deep(() => _space.Ball(0.5f, red, new Vector3(0f, 0.5f, 0f)));
            Deep(() => _space.Box(new Vector3(1.6f, 1f, 1f), blue, new Vector3(0f, 0.5f, 0f)));
            Deep(() => _space.Drum(0.2f, 0.6f, 1f, green, new Vector3(0f, 0.5f, 0f)));
            Deep(() => _space.Put(new PrismMesh { Size = new Vector3(1.4f, 1f, 1f) }, _space.Soft(gold), new Vector3(0f, 0.5f, 0f)));
            Deep(() => _space.Put(new SphereMesh(), _space.Soft(gold, 1f), new Vector3(0f, 0.5f, 0f)), hour: 22f);
            Deep(() => _space.Card("star", 1.5f, new Vector3(0f, 0.8f, 0f)));

            Sheet("light", "Two dimensions: what is drawn, night and lamps (in Paint), and the camera (in Live)", 4, 352, 198);
            Flat(() => Art.Draw("dot", here), Day);
            Flat(() => Art.Draw("fir", here, 0.3f, new Vector2(2f, 1.4f), gold), Day);
            Flat(() => Art.DrawLong("log", here, -10f, 10f, 200f), Day);
            Flat(() => Art.DrawInto("star", new Rect2(380f, 170f, 200f, 200f)), Day);
            Flat(() => Fill(blue, gold));
            Flat(() => Art.Fill("sky"));
            Flat(() => Art.Row("hills", 0f), () => Art.Fill("sky"));
            Flat(() => Ground(Hill, green, dark, rim: white), () => Art.Fill("sky"));
            Flat(() => Art.Strew(new[] { "fir" }, 7, 60f, Hill), () => { Art.Fill("sky"); Ground(Hill, green, dark); });
            Flat(() => { Art.Far(0.3f); Art.Row("hills", 0f); Art.Far(1f); }, () => Art.Fill("sky"), Firs, () => Look = new Vector2(900f, 270f));
            Flat(() => Night(dark, 0.8f), after: Wood);
            Flat(() => Lamp(new Vector2(470f, 380f), 260f, gold), () => Night(dark, 0.8f), Wood).After("Night(dark, 0.8f);");
            Flat(() => { Lamp(new Vector2(190f, 390f), 200f, red); Lamp(new Vector2(700f, 380f), 220f, gold, strong: 0.7f); }, () => Night(dark, 0.9f), Wood).After("Night(dark, 0.9f);");
            Flat(() => Art.Glow(new Vector2(470f, 400f), 200f, gold), Wood);
            Flat(() => { Art.Bright = true; Art.Draw("star", here); Art.Bright = false; }, () => { Night(dark, 0.9f); Wood(); }).After("Night(dark, 0.9f);");
            Flat(() => { Art.Place(foot, 0f, new Vector2(1f, 0.3f)); DrawCircle(Vector2.Zero, 60f, new Color(0f, 0f, 0f, 0.3f)); Art.Place(Vector2.Zero); }, Day,
                () => Art.Draw("dot", foot - new Vector2(0f, 30f)));

            void Pair() { Wood(); Art.Draw("star", new Vector2(560f, 410f)); }
            ShowShot Looks(Action line, [CallerArgumentExpression(nameof(line))] string words = "") { return Add(new ShowShot { Paint = Pair, Live = line, Ticks = 150 }, words); }
            Looks(() => Glide(new Vector2(690f, 330f)));
            Looks(() => Show(new Vector2(690f, 330f), 500f));
            Looks(() => Between(new Vector2(470f, 400f), new Vector2(560f, 410f)));
            Looks(() => Open(new Vector2(690f, 330f), 400f, false)).Ticks = 60;

            Sheet("weather", "Two dimensions: weather, last in Paint", 4, 352, 198);
            void Dusk() { Night(dark, 0.75f); Lamp(new Vector2(470f, 400f), 240f, gold); Wood(); }
            Flat(() => Weather.Snow(1f), Wood);
            Flat(() => Weather.Snow(2.5f, wind: -1f), Wood);
            Flat(() => Weather.Rain(1f), Wood);
            Flat(() => Weather.Rain(2.5f, wind: 0.8f), Wood);
            Flat(() => Weather.Leaves(1f), Wood);
            Flat(() => Weather.Leaves(1f, 0.3f, white), Wood);
            Flat(() => Weather.Mist(400f, 1f), Wood);
            Flat(() => Weather.Sparks(1f), Dusk).After("Night(dark, 0.75f);");
            Flat(() => Weather.Fireflies(1f), Dusk).After("Night(dark, 0.75f);");
            Flat(() => Weather.Snow(1f), Dusk).After("Night(dark, 0.75f);");
            foreach (ShowShot one in _sheet.Shots) one.Ticks = 120;

            Sheet("words", "Words and boards, in Write", 3, 470, 264);
            Said(() => Words.Title(false, "a tale of a lost light"), ticks: 110);
            Said(() => Words.Say("Hello", 480, 270, 40, lies: 0.5f));
            Said(() => Words.Say("quiet and small", 480, 270, 22, Words.Gold, lies: 0.5f));
            Said(() => { Words.Number("Stars", "2 / 3", 34, 44); Words.Number("Time", Words.Clock(3900), 926, 44, 1f); });
            Said(() => { Words.Number("Stars", "2 / 3", 34, 44); Words.Number("Time", Words.Clock(3900), 926, 44, 1f); }, () => Words.Boards = true).Words = "Words.Boards = true;";
            Said(() => Words.Line("Arrow keys: run. Space: jump"));
            Said(() => Words.Talk("Star", "Oh. A light. I had almost forgotten what colour the snow is.", 99));
            Said(() => Words.Talk("Owl", "Who carries the sun up my tree?", 99));
            Said(() => Words.Talk("Star", "Good night.", 99, y: 380));
            Said(() => Words.End("All three stars!", "340", "points", "Your best so far!", "Space: once more", 90));
            Said(() => Words.End("The light is home", "", "and the owl sleeps", "", "Space: from the beginning", 90));
            Said(() => Words.Rounded(new Rect2(330f, 190f, 300f, 160f), 18f));
            ShowShot clear = Said(() => Words.Clear(new Vector2(480f, 490f), 60f)); // the line lies lower without it, over the star
            clear.Live = clear.Write; clear.Write = () => Words.Line("The line makes room for the star");
            clear.Paint += () => Art.Draw("star", new Vector2(480f, 490f));

            Said(() => Words.Bar("Fire", 0.6f, 34f, 112f, from: 0.35f, to: 0.85f));
            Said(() => Words.Strip(0.5f, new[] { ("Vineyard", 0f), ("Forest", 0.4f), ("Sea", 1f) }));
            Said(() => Words.Dial("Steam", 0.7f, 880f, 470f, number: "7 bar", from: 0.2f));
            Said(() => Words.Name("Lise", new Vector2(470f, 360f), near: true));
            Journal journal = null;
            Said(() => Book.Show(journal), () =>
            {
                Book.Land(Isle.Town); Book.Name("The quay", 0f, 62f); journal = new Journal(); journal.Clock(2, 540); journal.Want("Bring Hanne her letter", "Hanne"); journal.Learn("The bell rings when a ship comes"); journal.Met("Hanne", "She mends clocks");
            }, () => journal.Step(Tick == 9 ? new[] { new Command(1, "journal", 1) } : Array.Empty<Command>()), 90).Words = "Book.Land(Isle.Town); Book.Name(\"The quay\", 0f, 62f); Book.Show(g.Journal);";

            Sheet("dots", "What answers at once (from Live, but Dot, Arrow, Key and Fill from Paint)", 5, 280, 158);
            Once(() => Dots.Burst(here, gold), 12);
            Once(() => Dots.Burst(here, red, 30, speed: 5f), 12);
            Once(() => Dots.Ring(here, gold), 10);
            Once(() => Dots.Rise("+2", here, gold), 20);
            Once(() => Dots.Fly(here, there, gold), 14);
            ShowShot trail = Once(() => Dots.Leave(here, white), 1);
            trail.Live = () => { if (Tick % 3 == 0) Dots.Leave(here + new Vector2((Tick - 40) * 3f, 10f * Mathf.Sin(Tick * 0.3f)), white); };
            foreach (ShowShot one in new[] {
                Flat(() => Dots.Dot(there, 12f, gold), Meadow),
                Flat(() => Dots.Arrow(here - new Vector2(0f, 24f)), Meadow),
                Flat(() => Dots.Key(here - new Vector2(0f, 24f), "sit down"), Meadow),
                Flat(() => Dots.Fill(here - new Vector2(0f, 60f), 55f, 70f, 16f, gold), Meadow) }) one.Zoom = 2.4f;

            foreach (ShowShot one in Sheets.SelectMany(sheet => sheet.Shots)) // what shines does so by night, and the same line by day looks otherwise
                if (one.Deep && one.Hour > 20f && !one.Words.Contains("Hour(")) one.After("_space.Hour(" + one.Hour.ToString(System.Globalization.CultureInfo.InvariantCulture) + "f);");
        }

        private static Mesh bush { get { Model m = new Model(); m.Pebble(green, new Vector3(0f, 0.35f, 0f), new Vector3(0.42f, 0.42f, 0.42f), 0.15f, 3); return m.Mesh(); } }
        private static Model model { get { Model m = new Model(); m.Block(wood, new Vector3(0f, 0.55f, 0f), new Vector3(1.3f, 0.16f, 2.6f)); m.Turned(brown, new Vector3(0f, 0.63f, 0f), 0.05f, new Vector2(0.4f, 0f), new Vector2(0.52f, 0.5f), new Vector2(0.4f, 1f)); return m; } }
        private static List<Transform3D> way { get { return Enumerable.Range(0, 13).Select(i => i * 0.13f).Select(a => new Transform3D(new Basis(Vector3.Up, -a), new Vector3(3f * Mathf.Cos(a) - 2f, 0.5f, 3f * Mathf.Sin(a) - 1.5f))).ToList(); } }
    }

    // A house of a town, as a game has it in a file of its own (Assets/Sim/House.cs), and what it has to show (Kit/HouseView.cs).

    public sealed class ShowHouse : House
    {
        internal static readonly Chamber Shop = new Chamber("the bakery", 6000, 4400, Trade.Bakery, Chamber.Door(-2100), Chamber.Stove(1700, 0, 1900), Chamber.Clock(-400, name: "the clock"), Chamber.Window(-300, 90),
            Chamber.Counter(-300, 300), Chamber.Shelf(300, 270), Chamber.Sacks(2300, 1500), Chamber.Lamp(300, 600));
        public override Chamber[] Rooms { get { return new[] { Shop }; } }
        public override void Live(Lives lives) { lives.Has("Greta", "6 in the bakery, behind the counter: serves").Has("Ole", "6 in the bakery, at the shelf"); }
    }

    public sealed class ShowHouseView : HouseView<ShowHouse>
    {
        public override (string, Figure)[] Who() { return new[] { ("Greta", Space.Figure(Build.Stout, 5, coat: new Color("f3ead8"), hair: Hair.Bun, skirt: new Color("c8553d"))) }; }
    }
}
