"""As real as it gets, and a photographed miniature: every shader of the kit has its true one, people have a face and hands, and without these styles nothing knows of them.

The first class only reads the kit. The second builds the small game of a sketch with a scene in which there is one of each kind of thing, and lets Godot read its shaders.
The third draws two small pictures of the ground.
"""
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from studio_case import GODOT, REPO
import godot_run
from test_ss_water import light, rows
from test_u_sketch_kit import lay

KIT = REPO / "templates/godot-game/Assets/Game/Kit"

# One of each kind of thing on a land with a shore, beside each other before the camera
SCENE = '''using System;
using Game.Sim;
using Godot;
namespace Game.Runtime
{
    public static class Shore { public static readonly Land Land = new Land(120, 5, Game.Sim.Land.Isle(0, 0, 60, 4), Game.Sim.Land.Path(3, -20, -10, 20, -10), Game.Sim.Land.Hill(-16, -14, 12, 4)); public static readonly Spots Wood = Land.Strew(1, 12, 0, -14, 30); }
    public sealed partial class SketchView : Stage
    {
        private Space _space; private Figure _man; private readonly System.Collections.Generic.List<Figure> _all = new System.Collections.Generic.List<Figure>();
        private static readonly Vector3 From = new Vector3(-8f, 8f, 16f), To = new Vector3(8f, 7.75f, 16f); // planks that go down a little, high above the land
        private static Vector3 Planks(float x) { return From.Lerp(To, (x - From.X) / (To.X - From.X)); }
        private readonly System.Collections.Generic.List<Animal> _beasts = new System.Collections.Generic.List<Animal>(); private Figure _holds; private Kite _kite; private Cord _line;
        private readonly Figure[] _six = new Figure[6]; private readonly Vector3[][] _shoes = new Vector3[12][]; private readonly float[] _low = { 9f, 9f, 9f, 9f, 9f, 9f }, _high = new float[6];
        protected override void Begin()
        {
            _space = new Space(); AddChild(_space); _space.Hour(15f);
            TriangleMesh jetty = _space.Jetty(From, To).Mesh.GenerateTriangleMesh();
            foreach (int i in new[] { 3, 13, 23, 33, 43 }) // the middle of a plank
            {
                Vector3 on = Planks(-8f + 16f * (i + 0.5f) / 47f);
                GD.Print(FormattableString.Invariant($"plank {i} {((Vector3)jetty.IntersectRay(on + Vector3.Up * 3f, Vector3.Down)["position"]).Y - on.Y:0.000}"));
            }
            Build[] builds = { Build.Grown, Build.Old, Build.Child, Build.Stout, Build.Grown, Build.Grown };
            for (int i = 0; i < 6; i++) _six[i] = _space.Figure(builds[i], 30 + i, skirt: i == 4 ? Colors.NavyBlue : null);
            foreach (Beast kind in System.Enum.GetValues<Beast>()) _beasts.Add(_space.Animal(kind));
            _holds = _space.Figure(Build.Child, 5); _kite = _space.Kite(Planks(3f) + new Vector3(4f, 4.6f, 1.2f), 1.3f, Colors.Red, Colors.Gold); _line = _space.Line(_holds.Fist, _kite.Ring, 0.3f);
            Color grass = new Color("86ab55");
            _space.Land(Shore.Land, grass, new Color("dccb9c"), new Color("9a8f8c")); _space.Sea(new Color("7fd0c4"), new Color("2b7fa6")); _space.Grass(grass, Colors.Gold);
            _space.Strew(Shore.Wood, _space.TreeMesh(Trees.Round, 0));
            foreach (Trees kind in new[] { Trees.Round, Trees.Fir, Trees.Birch }) _space.Tree(_space.At(-9000 + 2500 * (int)kind, -4000), kind, 1);
            _space.House(_space.At(4000, -3000), 0f, 3); _space.Post(_space.At(0, 2000)); _space.Boat(new Vector3(0f, 0f, 45f), 20f);
            _space.Ball(0.5f, Colors.Tomato, _space.At(-2000, 3000, 0.5f)); _space.Animal(Beast.Dog).Go(_space.At(-3000, 4000));
            _man = _space.Figure(Build.Old, 2, coat: new Color("2b3040"));
            _space.Rain(0.5f);
            foreach (Build build in System.Enum.GetValues<Build>()) // and somebody of each kind, with each hair, each hat and everything that one can wear and hold
                foreach (Hair hair in System.Enum.GetValues<Hair>())
                {
                    int i = _all.Count;
                    Figure one = _space.Figure(build, i, hair: hair, hat: (Hat)(i % 4), scarf: i % 3 == 0 ? Colors.Red : null, beard: i % 5 == 0, skirt: i % 2 == 0 ? Colors.NavyBlue : null, holds: (Holds)(i % 4));
                    one.Go(_space.At(-8000 + 800 * i, 6000)); _all.Add(one);
                }
            // Godot reads a shader only when somebody asks for it, and not every one is needed here
            foreach (System.Reflection.FieldInfo one in typeof(Space).GetFields(System.Reflection.BindingFlags.Static | System.Reflection.BindingFlags.NonPublic))
                if ((one.GetValue(null) as Shader ?? (one.GetValue(null) as ShaderMaterial)?.Shader) is Shader shader) { shader.GetRid(); GD.Print("read " + one.Name); }
        }
        protected override void Live()
        {
            _space.Hour(Tick < 20 ? 15f : 22f);
            _man.Go(_space.At(0, 4000));
            var ways = Talk.Ways;
            for (int i = 0; i < _all.Count; i++) { _all[i].Feels = Tick < 8 ? "" : ways[i % ways.Count]; _all[i].Talks = Tick > 30; if (Tick == 7) Tells(i, _all[i]); }
            _six[0].Go(Planks(-6f + 0.02f * Tick)); _six[1].Go(Planks(7f - 0.06f * Tick)); _six[2].Go(Planks(0f)); _six[3].Go(Planks(-1.5f)); _six[3].Sits = 0.4f; // walks, runs, stands, sits,
            _six[4].Go(Planks(2f + 0.012f * Tick), Planks(-7f)); _six[5].Go(_space.At(-11000, -14000), _space.At(-16000, -14000)); // goes backwards, and stands on a hill
            _beasts[0].Go(Planks(-4f + 0.015f * Tick)); _beasts[1].Go(Planks(4f), Planks(9f)); _beasts[2].Go(Planks(5.5f), Planks(9f)); _beasts[2].Sits = true;
            _holds.Go(Planks(3f)); _holds.Feels = "points"; _holds.PointsAt = _kite.Position;
            if (Tick == 55) Promises();
            if (Tick > 2 && Tick < 56) for (int i = 0; i < 6; i++) Soles(i);
            if (Tick == 55) for (int i = 0; i < 6; i++) GD.Print(FormattableString.Invariant($"soles {i} {_low[i]:0.000} {_high[i]:0.000}"));
            _space.Camera.LookAtFromPosition(new Vector3(-2f, 8f, 17f), new Vector3(-1f, 4f, -2f), Vector3.Up);
        }
        /// <summary>How far the lowest point of its shoes is above what it stands on: the least of all ticks, and the most.</summary>
        private void Soles(int i)
        {
            Node3D[] shoes = (Node3D[])typeof(Figure).GetField("_shoe", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Instance).GetValue(_six[i]);
            float low = 9f;
            for (int k = 0; k < 2; k++)
            {
                _shoes[2 * i + k] ??= (Vector3[])((ArrayMesh)((MeshInstance3D)shoes[k]).Mesh).SurfaceGetArrays(0)[(int)Mesh.ArrayType.Vertex];
                Transform3D at = shoes[k].GlobalTransform;
                foreach (Vector3 p in _shoes[2 * i + k]) { Vector3 on = at * p; low = Mathf.Min(low, on.Y - (i == 5 ? _space.High(on.X, on.Z) : Planks(on.X).Y)); }
            }
            _low[i] = Mathf.Min(_low[i], low); _high[i] = Mathf.Max(_high[i], low);
        }
        private static T Inner<T>(object of, string name) { return (T)of.GetType().GetField(name, System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Instance).GetValue(of); }

        /// <summary>What an animal, a kite, its line, the hand that holds it, and a knee have to be like where the world is real.</summary>
        private void Promises()
        {
            for (int i = 0; i < _beasts.Count; i++)
            {
                int skins = 0, all = 0, fur = 0; float low = 9f, x = 0f, up = -9f, down = 9f, left = 9f, right = -9f;
                foreach (Node one in _beasts[i].FindChildren("*", "MeshInstance3D", true, false))
                {
                    MeshInstance3D made = (MeshInstance3D)one;
                    skins++;
                    if (made.GetParent() is not Skeleton3D bones || made.VisibilityRangeEnd == 0f) continue;
                    Godot.Collections.Array arrays = ((ArrayMesh)made.Mesh).SurfaceGetArrays(0);
                    Vector3[] points = (Vector3[])arrays[(int)Mesh.ArrayType.Vertex]; float[] on = (float[])arrays[(int)Mesh.ArrayType.Weights], what = (float[])arrays[(int)Mesh.ArrayType.Custom0]; int[] bone = (int[])arrays[(int)Mesh.ArrayType.Bones];
                    Transform3D[] goes = new Transform3D[bones.GetBoneCount()];
                    for (int b = 0; b < goes.Length; b++) goes[b] = bones.GetBoneGlobalPose(b) * bones.GetBoneGlobalRest(b).AffineInverse();
                    float legs = Inner<float>(_beasts[i], "Legs");
                    for (int p = 0; p < points.Length; p++)
                    {
                        Vector3 at = Vector3.Zero, rest = points[p];
                        for (int k = 0; k < 4; k++) at += on[4 * p + k] * (goes[bone[4 * p + k]] * rest);
                        Vector3 there = made.GlobalTransform * at;
                        low = Mathf.Min(low, there.Y - Planks(there.X).Y); all++; if ((int)what[4 * p + 3] == (int)Runtime.Made.Fur) fur++;
                        if (on[4 * p] < 0.9f) continue;
                        if (bone[4 * p] == 0 && rest.Z > 0f && rest.Z < 0.15f * legs) { x = Mathf.Max(x, Mathf.Abs(rest.X)); up = Mathf.Max(up, rest.Y); down = Mathf.Min(down, rest.Y); }
                        if (bone[4 * p] == 8 && rest.Y > 0.3f * legs && rest.Y < 0.5f * legs) (left, right) = (Mathf.Min(left, rest.X), Mathf.Max(right, rest.X));
                    }
                }
                GD.Print(FormattableString.Invariant($"beast {i} {skins} {all} {fur} {low:0.000} {2f * x:0.000} {up - down:0.000} {right - left:0.000}"));
            }
            float glow = 0f, thick = 0f; int silk = 0, cloth = 0;
            Godot.Collections.Array sail = ((ArrayMesh)((MeshInstance3D)_kite.Ring.GetParent().FindChildren("*", "MeshInstance3D", true, false)[0]).Mesh).SurfaceGetArrays(0), line = ((ArrayMesh)_line.Mesh).SurfaceGetArrays(0);
            foreach (Vector2 way in (Vector2[])sail[(int)Mesh.ArrayType.TexUV]) glow = Mathf.Max(glow, Mathf.Abs(way.X));
            if (sail[(int)Mesh.ArrayType.Custom0].VariantType != Variant.Type.Nil) { float[] what = (float[])sail[(int)Mesh.ArrayType.Custom0]; for (int p = 3; p < what.Length; p += 4) { cloth++; if ((int)what[p] == (int)Runtime.Made.Silk) silk++; } }
            foreach (Vector2 way in (Vector2[])line[(int)Mesh.ArrayType.TexUV]) thick = Mathf.Max(thick, way.Y);
            GD.Print(FormattableString.Invariant($"kite {glow:0.000} {silk} {cloth} {thick:0.0000} {_line.GlobalPosition.DistanceTo(_holds.Fist.GlobalPosition):0.000}"));
            if (Inner<Node3D[]>(_holds, "_palm")[0] is MeshInstance3D)
            {
                float[] reach = new float[2]; float near = 9f; int hand = _holds.Fist.GetParent() == Inner<Node3D[]>(_holds, "_elbow")[0] ? 0 : 1;
                for (int i = 0; i < 2; i++)
                    foreach (Vector3 p in (Vector3[])((ArrayMesh)((MeshInstance3D)Inner<Node3D[]>(_holds, "_palm")[i]).Mesh).SurfaceGetArrays(0)[(int)Mesh.ArrayType.Vertex])
                    { reach[i] = Mathf.Max(reach[i], -p.Y); if (i == hand) near = Mathf.Min(near, (Inner<Node3D[]>(_holds, "_palm")[i].GlobalTransform * p).DistanceTo(_holds.Fist.GlobalPosition)); }
                GD.Print(FormattableString.Invariant($"hand {reach[hand] / reach[1 - hand]:0.000} {near:0.000}"));
            }
            float Knee(int k) { return Mathf.RadToDeg(Inner<Node3D[]>(_holds, "_thigh")[k].Basis.Y.AngleTo(Inner<Node3D[]>(_holds, "_shin")[k].Basis.Y)); }
            GD.Print(FormattableString.Invariant($"knees {Mathf.Min(Knee(0), Knee(1)):0.0} {Mathf.Max(Knee(0), Knee(1)):0.0}"));
        }

        /// <summary>Where its hand and its face are, and how many points it is made of: none may be nowhere, or far away from it.</summary>
        private static void Tells(int i, Figure one)
        {
            int points = 0; float far = 0f;
            void Count(Node under)
            {
                if (under is MeshInstance3D { Mesh: ArrayMesh mesh } at)
                    for (int s = 0; s < mesh.GetSurfaceCount(); s++)
                        foreach (Vector3 p in (Vector3[])mesh.SurfaceGetArrays(s)[(int)Mesh.ArrayType.Vertex]) { points++; far = p.IsFinite() ? Mathf.Max(far, (at.GlobalTransform * p).DistanceTo(one.GlobalPosition)) : 999f; }
                foreach (Node next in under.GetChildren()) Count(next);
            }
            Count(one);
            Vector3 hand = one.ToLocal(one.Hand.GlobalPosition);
            GD.Print(FormattableString.Invariant($"stands {i} {hand.X:0.000} {hand.Y:0.000} {hand.Z:0.000} {one.Head.Y - one.Position.Y:0.000} {far:0.000} {points}"));
        }
        protected override void Paint() { }
        protected override void Write() { }
    }
}
'''

# First a hill of rock, a hundred metres away, then the cobbles of a town, ten metres away
GROUND = '''using Game.Sim;
using Godot;
namespace Game.Runtime
{
    public static class Crag { public static readonly Land Land = new Land(300, 5, Game.Sim.Land.Hill(0, -90, 130, 60)); }
    public sealed partial class SketchView : Stage
    {
        private Space _space;
        protected override void Begin()
        {
            _space = new Space(); AddChild(_space); _space.Hour(16.2f);
            _space.Land(Crag.Land, new Color("86ab55"), new Color("dccb9c"), new Color("9a8f8c"));
            Shader cobbles = (Shader)typeof(Space).GetField("CobbleShader", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static).GetValue(null);
            _space.AddChild(new MeshInstance3D { Mesh = new PlaneMesh { Size = new Vector2(60f, 60f) }, Position = new Vector3(0f, 90f, 90f), MaterialOverride = new ShaderMaterial { Shader = cobbles } });
        }
        protected override void Live()
        {
            _space.Fov = Tick < 12 ? 8f : 24f;
            if (Tick < 12) _space.Camera.LookAtFromPosition(new Vector3(0f, 25f, 40f), new Vector3(-6f, 19f, -60f), Vector3.Up);
            else _space.Camera.LookAtFromPosition(new Vector3(0f, 97f, 96f), new Vector3(1f, 90f, 88f), Vector3.Up);
        }
        protected override void Paint() { }
        protected override void Write() { }
    }
}
'''


def text(name):
    return (KIT / (name + ".cs")).read_text(encoding="utf-8")


class ReadTests(unittest.TestCase):
    def test_whoever_chooses_sees_them_for_three_dimensions_and_is_told_that_a_drawing_cannot_become_real(self):
        listed = json.loads((REPO / "catalog/styles.json").read_text(encoding="utf-8"))
        for name, made in (("real", "RealStyle"), ("model", "ModelStyle")):
            self.assertIn('["%s"] = () => new %s()' % (name, made), text("Style"))
            self.assertEqual(listed[name]["for"], "deep")
        self.assertIn("A flat drawing cannot become real.", " ".join(listed["real"]["draw"]))

    def test_without_these_styles_no_surface_is_changed(self):
        self.assertIn("internal virtual bool Real { get { return false; } }", text("Style"))
        for path in KIT.glob("*.cs"):
            code = path.read_text(encoding="utf-8")
            if path.stem not in ("Surfaces", "Foliage"):
                self.assertNotRegex(code, r"Shader\.Code = (?!TrueGrass)", path.stem)
            if path.stem != "RealStyle":
                self.assertNotIn(".Truly()", code, path.stem)
        self.assertIn("if (Style.Now.Real) Remember(at, color);", text("Shapes"))
        self.assertIn("if (!Style.Now.Real) { Pebble(color, at, size, rough, number, fine); return; }", text("Foliage"))  # a bush is the round lump it was
        self.assertIn("if (Style.Now.Real) GrassShader.Code = TrueGrass;", text("Ground"))

    def test_without_these_styles_nobody_is_made_of_flesh_and_blood(self):
        """The joints are the same for both, and what is in Bodies.cs and Beasts.cs is only asked for where the world is real."""
        self.assertIn("private static bool Grown { get { return Style.Now.Real; } }", text("Bodies"))
        asks = [line for name in ("Folk", "Bandstand", "Lives") for line in text(name).splitlines() if re.search(r"\b(Born|Grows|Palms|_palm)\b", line)]
        self.assertEqual(len(asks), 5)
        for line in asks:
            self.assertIn("Grown", line)
        self.assertNotRegex(text("Bodies") + text("Beasts"), r"GD\.Rand|new Random|DateTime")  # the same number is the same person

    def test_whoever_stands_on_the_jetty_of_the_example_stands_on_its_planks(self):
        """They once stood up to their ankles in it, in every style."""
        scene, place = (REPO / "templates/scene/Scene.cs").read_text(encoding="utf-8"), r"new Vector3\((-?[\d.]+)f, (-?[\d.]+)f, (-?[\d.]+)f\)"
        ends = re.search(r"\.Jetty\(%s, %s\)" % (place, place), scene)
        a, b = [float(n) for n in ends.groups()[:3]], [float(n) for n in ends.groups()[3:]]
        people = [re.search(words + place, scene) for words in ("her = ", "him = ", r"_dog\.Go\(")]
        for x, y, z in ([float(n) for n in one.groups()] for one in people):
            t = ((x - a[0]) * (b[0] - a[0]) + (z - a[2]) * (b[2] - a[2])) / ((b[0] - a[0]) ** 2 + (b[2] - a[2]) ** 2)
            self.assertLess(math.hypot(a[0] + t * (b[0] - a[0]) - x, a[2] + t * (b[2] - a[2]) - z), 0.9)
            self.assertAlmostEqual(a[1] + t * (b[1] - a[1]), y, delta=0.01)

    def test_no_surface_is_a_photograph_and_the_same_tick_is_the_same_picture(self):
        code = text("Surfaces") + text("Foliage")
        self.assertEqual(set(re.findall(r"uniform sampler2D (\w+)\b(?! : hint_depth)", code)), {"map", "uneven", "twigs"})  # the heights of the land, and two that are reckoned. How far away what is drawn already stands is no photograph
        self.assertIn("using Image image = Image.CreateFromData(Side, Side, false, Image.Format.Rgh, made);", code)
        self.assertIn("using Image image = Image.CreateFromData(Side * 4, Side, true, Image.Format.Rgba8, made.ToArray());", code)
        self.assertNotRegex(code, r"\bTIME\b|GD\.Rand|new Random|DateTime")

    def test_what_is_there_in_the_shader_of_the_kit_is_there_in_the_true_one(self):
        """A hole for a tunnel is cut into the shader of the ground by these words, and what stands before her is seen through."""
        code = text("Surfaces")
        ground = code.partition("string TrueGround")[2].partition("string TrueCobble")[0]
        for words in ("void fragment() {", "varying vec3 at;", "worn(c, at)", "white(at)"):
            self.assertIn(words, ground)
        for name in ("TruePainted", "TrueSoft"):
            self.assertIn('" + Clear + @"', code.partition("string " + name)[2][:4200], name)

    def test_rock_and_cobbles_reckon_the_slope_of_each_pixel(self):
        """DrawnTests looks at them where there is a window, and this one reads them everywhere."""
        for name, asked in (("TrueGround", 3), ("TrueCobble", 0)):
            drawn = text("Surfaces").partition("string " + name)[2].partition("void fragment() {")[2].partition('}"; } }')[0]
            self.assertEqual(drawn.count("raised("), asked, name)
            self.assertIn("NORMAL = leant(", drawn, name)

    def test_the_words_that_true_smoke_and_true_rain_replace_are_still_there(self):
        """Nothing complains when words that are to be replaced are not found, and the smoke would only be pink again."""
        was = re.findall(r'(\w+)\.(?:Shader\.)?Code\.Replace\("([^"]+)", "', text("Surfaces"))
        self.assertEqual([name for name, _ in was], ["Smokes", "FallShader"])
        for (_, words), file in zip(was, ("Village", "Air")):
            self.assertEqual(text(file).count(words), 1, words)

    def test_the_pass_reads_the_picture_once(self):
        self.assertEqual(text("RealStyle").count("texture(screen"), 1)


@unittest.skipUnless(GODOT, "Godot is not there")
class ReadByGodotTests(unittest.TestCase):
    """Without a window Godot draws nothing, but it reads each shader that it is given and says what is wrong in it."""

    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.folder, True)
        game = lay(cls.folder / "game")
        (game / "Assets/Game/SketchView.cs").write_text(SCENE, encoding="utf-8")
        wrong = godot_run.prepare(GODOT, game, cls.folder / "made")
        if wrong:
            raise AssertionError(wrong)

    def start(self, style, *more):
        ran = godot_run.run([GODOT, "--headless", "--path", self.folder / "made", "--audio-driver", "Dummy", "--fixed-fps", "60", "--quit-after", "60", *more],
                            self.folder, 300, also={**godot_run._apart(self.folder / "home"), "STUDIO_STYLE": style})
        self.read = set(re.findall(r"^read (\w+)", ran.out, re.M))
        self.people, self.soles, self.planks, self.beasts, self.kite, self.hand, self.knees = (
            [[float(n) for n in one.split()] for one in re.findall(r"^%s ([-\d. ]+)$" % what, ran.out, re.M)] for what in ("stands", "soles", "plank", "beast", "kite", "hand", "knees"))
        return godot_run.verdict(ran, style or "the toy world")

    def test_a_scene_with_one_of_each_thing_starts_in_both_and_no_shader_is_wrong(self):
        people = {}
        for style in ("", "real", "model"):
            with self.subTest(style=style):
                self.assertIsNone(self.start(style))
                people[style] = self.people
                self.assertEqual(len(self.planks), 5)
                for plank, off in self.planks:  # a jetty goes from the one height to the other
                    self.assertLess(abs(off), 0.02, "plank %d" % plank)
                self.assertEqual(len(self.soles), 6)
                for _, low, high in self.soles:  # whoever walks, runs, stands, sits, goes backwards or stands on a hill does it on the ground and not in it
                    self.assertGreater(low, -0.015 if style else -0.2, self.soles)
                    self.assertLess(high, 0.035 if style else 0.1, self.soles)
                self.assertLessEqual({"PaintedShader", "SoftShader", "GroundShader", "CobbleShader", "SkyShader", "SeaShader", "GrassShader", "FallShader", "Smokes"}, self.read)
                self.promises(style)
        self.assertEqual(len(people["real"]), 20)
        self.assertEqual(people["real"], people["model"])
        for toy, true in zip(people[""], people["real"]): # what a game reckons with is nearly where it was: the hand, and how high somebody is
            with self.subTest(person=int(toy[0])):
                self.assertLess(math.dist(toy[1:4], true[1:4]), 0.16)
                self.assertLess(abs(toy[4] - true[4]), 0.16)
                self.assertLess(true[5], 2.2)
                self.assertLess(true[6], 40000)

    def promises(self, style):
        """An animal is one skin over its bones and no row of lumps, a kite is cloth, its line ends in a closed hand, and nobody stands on bent knees. In all other styles they are what they were."""
        (glow, silk, cloth, thick, apart), (straight, other) = self.kite[0], self.knees[0]
        self.assertLess(apart, 0.005)  # the line begins in the hand
        if not style:
            self.assertEqual((self.hand, glow, silk, [one for one in self.beasts if one[2]]), ([], 0.25, 0, []))  # no fingers, no cloth, and no bones with a skin on them
            return
        self.assertEqual(len(self.beasts), 3)
        for beast, meshes, points, fur, low, wide, high, leg in self.beasts:
            with self.subTest(beast=int(beast)):
                self.assertEqual(meshes, 2)  # one from near by, and a coarser one from far away
                self.assertLess(points, 17000)
                self.assertGreater(fur / points, 0.9)  # which does not shine
                self.assertGreater(low, -0.015)  # it walks, stands and sits on the ground and not in it
                self.assertLess(low, 0.02)
                self.assertLess(wide / high, 0.82)  # a deep and narrow chest
                self.assertLess(leg / wide, 0.4)  # on lean legs
        self.assertEqual(glow, 0)  # and is dark at night
        self.assertGreater(silk / cloth, 0.8)
        self.assertLess(thick, 0.0025)
        (bent, near), = self.hand
        self.assertLess(bent, 0.85)  # against the other hand, which hangs open
        self.assertLess(near, 0.02)
        self.assertLess(straight, 12)  # the leg that carries
        self.assertLess(other, 32)

    def test_a_wrong_shader_would_have_been_said(self):
        wrong = self.folder / "wrong.gd"
        wrong.write_text('extends SceneTree\nfunc _initialize():\n\tvar shader = Shader.new()\n\tshader.code = "shader_type spatial; void fragment() { ALBEDO = nothing; }"\n\tshader.get_rid()\n\tquit()\n', encoding="utf-8")
        self.assertRegex(self.start("real", "--script", wrong) or "", "(?i)shader")


@unittest.skipUnless(GODOT and shutil.which("dotnet") and shutil.which("xvfb-run"), "there is no Godot here, or dotnet or xvfb-run is not installed")
class DrawnTests(unittest.TestCase):
    def test_no_four_pixels_of_the_ground_share_one_slope(self):
        """What dFdx says of a height counts for two by two pixels. A rock far away ended in little stairs, with a dark line beside each."""
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        game = lay(folder / "game")
        (game / "Assets/Game/SketchView.cs").write_text(GROUND, encoding="utf-8")
        self.assertIsNone(godot_run.prepare(GODOT, game, folder / "made"))
        (folder / "seen").mkdir()
        ran = subprocess.run([shutil.which("xvfb-run"), "-a", "-s", "-screen 0 320x180x24", GODOT, "--path", str(folder / "made"), "--resolution", "320x180", "--audio-driver", "Dummy",
                              "--fixed-fps", "60", "--script", str(REPO / "tools/godot_picture.gd"), "--", f"--picture={folder / 'seen'}.png", f"--each={folder / 'seen'}", "--ticks=10,20"],
                             capture_output=True, text=True, timeout=900, env={**os.environ, "STUDIO_STYLE": "real"})
        self.assertNotRegex(ran.stdout + ran.stderr, r"SHADER ERROR|ERROR:|Unhandled")
        for tick, what in ((10, "rock"), (20, "cobbles")):
            picture = [[light(colour) for colour in row] for row in rows(folder / "seen" / f"{tick}.png")]
            for way, lines in (("across", picture), ("down", list(zip(*picture)))):
                inside, between = (sum(abs(line[i + 1] - line[i]) for line in lines for i in range(first, len(line) - 2, 2)) for first in (0, 1))
                self.assertGreater(between, len(lines) * len(lines[0]), what)  # there is something to be seen
                self.assertGreater(inside / between, 0.75, "%s, %s" % (what, way))


if __name__ == "__main__":
    unittest.main()
