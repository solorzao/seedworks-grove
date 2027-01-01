// What a game is made of, and its pictures: `python tools/models.py show` puts this file into a copy of the game and lets it begin there.
//
// Controls: C8 (boot smoke). Principle: P5: every picture is the thing itself, out of the running game, with its own shaders and colours.
// It is in no game, and in no finished program. It asks nothing of the game's own files, and of an older kit only what that has: whatever it
// uses of the kit it looks up by its name.
//
//   godot --path <copy> --script res://Assets/Game/StudioModels.cs -- --out=<folder> --had=<file> --kit=<print> [--seconds=480] [--only=hanne,house] [--list]
//
// The game plays its recording (godot_tape.cs) at once, without drawing. Meanwhile each thing that comes into a Space is asked who has made it:
// the stack names the line of the game's own file. Then each stands alone in a small room with the light of the morning, and is turned.
// In two dimensions Art.Draw says what it draws (models.py puts that line in), and a family of drawings is put together as the game did it.

using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Security.Cryptography;
using System.Text.Json;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using Godot;

namespace Game.Runtime
{
    public sealed partial class StudioModels : SceneTree
    {
        private const int Steps = 24, Across = 6, Side = 480, PoseWide = 360, PoseAcross = 4, Most = 60, Kinds = 6, Stride = 300;
        private const float Hour = 9.5f, Good = 0.86f;
        private const BindingFlags Any = BindingFlags.Instance | BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic;

        private static readonly string[] Shapes = { "Put", "Group", "Ball", "Box", "Drum", "Card", "Strew", "Row", "Build", "People", "Town", "Alive", "Under", "Scatter", "Wagon" };
        private static readonly string[] Ground = { "Land", "Sea", "Grass", "Rails", "Road", "Rope", "Sky", "Hour", "Smoke", "Mark", "Glint", "Lamp", "Tuft", "Glints", "Steam", "Snow", "Rain", "Dress", "Bed" };
        private static readonly string[] Plain = { "m", "made", "thing", "one", "node", "it", "group", "root", "part", "there", "here", "mesh", "model", "t", "a", "b", "n", "x", "all", "its", "under", "stands", "body" };
        private static readonly string[] Houses = { "House", "Lighthouse", "Halt", "Station", "Viaduct", "Bridge", "Tower", "Church", "Mill", "Barn", "Hut", "Shop", "Cabin", "Castle", "Jetty", "Harbour", "Windmill", "Chapel", "Shed", "Town", "Pier" };

        /// <summary>One thing that stands in a Space, with the place in the code that has put it there.</summary>
        private sealed class Found
        {
            public Node3D Node, Parent;
            public string File = "", Field = "", Local = "", Call = "", Method = "", Arg = "", Name = "", Kind = "things";
            public int Line, Count = 1, Ways = 1; // so many different ones the same line makes
            public Found Like; // and the first of them
            public bool Loose, Nested, Own;
            public int Looks; // so often it was what the camera looked at
            public Vector3? Was;
            public float Gone; // and so far it has been from where it was first
            public readonly List<Node3D> With = new List<Node3D>();
            public readonly Dictionary<string, int> Said = new Dictionary<string, int>();
        }

        private sealed class Shown
        {
            public string id { get; set; } = "";
            public string name { get; set; } = "";
            public string kind { get; set; } = "";
            public string from { get; set; } = "";
            public int count { get; set; } = 1;
            public int kinds { get; set; } = 1;
            public string like { get; set; } = "";
            public string tint { get; set; } = ""; // the colour of most of it: so the white cat is told from the black one
            public string size { get; set; } = "";
            public Dictionary<string, object> turn { get; set; }
            public Dictionary<string, object> poses { get; set; }
            public Dictionary<string, object> sound { get; set; }
            public string print { get; set; } = "";
        }

        private readonly List<Found> _found = new List<Found>();
        private readonly HashSet<ulong> _seen = new HashSet<ulong>();
        private readonly Dictionary<string, string[]> _texts = new Dictionary<string, string[]>();
        private readonly Dictionary<MethodBase, string> _files = new Dictionary<MethodBase, string>();
        private readonly List<Node> _spaces = new List<Node>();
        private string _out, _kit;
        private string[] _only;
        private bool _list;
        private ulong _until = ulong.MaxValue; // then it ends by itself, and the next go makes the rest
        private Dictionary<string, string> _had = new Dictionary<string, string>();

        public override void _Initialize()
        {
            string Told(string name) { return OS.GetCmdlineUserArgs().Where(one => one.StartsWith(name)).Select(one => one.Substring(name.Length)).FirstOrDefault(); }
            _out = Told("--out="); _kit = Told("--kit=") ?? ""; _list = OS.GetCmdlineUserArgs().Contains("--list");
            _only = Told("--only=")?.Split(',');
            if (ulong.TryParse(Told("--seconds="), out ulong seconds)) _until = seconds * 1000;
            string had = Told("--had=");
            if (had != null && File.Exists(had)) _had = JsonSerializer.Deserialize<Dictionary<string, string>>(File.ReadAllText(had));
            NodeAdded += Came;
            _ = Go();
        }

        private async Task Go()
        {
            int code = 1;
            try
            {
                await Play();
                NodeAdded -= Came;
                await Show();
                code = 0;
            }
            catch (Exception e) { GD.PushError("models: " + e); }
            Quit(code);
        }

        private async Task Frame() { await ToSignal(this, SceneTree.SignalName.ProcessFrame); }

        /// <summary>The game from its beginning to the end of its recording, in few frames that nobody draws.</summary>
        private async Task Play()
        {
            Root.Disable3D = true; // nobody looks at the window, and drawing takes the most time of all
            PackedScene first = ResourceLoader.Load<PackedScene>(ProjectSettings.GetSetting("application/run/main_scene").AsString());
            Node scene = first.Instantiate();
            Root.AddChild(scene);
            CurrentScene = scene;
            await Frame();
            RenderingServer.ViewportSetActive(Root.GetViewportRid(), false);
            int ticks = int.Parse(OS.GetEnvironment("STUDIO_TICKS") is { Length: > 0 } told ? told : "600"), at = 0, still = 0, far = 0;
            while (at < ticks && still < 200)
            {
                int stride = _spaces.Count > 0 ? Stride : 12; // flat drawings say what they are only when they are drawn
                if (at >= far) far = Math.Min(ticks, at + stride);
                Engine.Singleton.SetMeta("studio_far", far);
                await Frame();
                int now = Engine.Singleton.GetMeta("studio_tick", 0).AsInt32();
                still = now == at ? still + 1 : 0;
                at = now;
            }
            scene.ProcessMode = Node.ProcessModeEnum.Disabled; // from here on nothing moves by itself
            if (scene is CanvasItem flat) flat.Visible = false;
            RenderingServer.ViewportSetActive(Root.GetViewportRid(), true); // else no room in it is drawn either. Of itself it shows nothing
        }

        // ------------------------------------------------------------ who has made it

        private void Came(Node node)
        {
            if (node.GetType().Name == "Space" && node is Node3D)
            {
                _spaces.Add(node);
                Listen(node);
                return;
            }
            if (node is not Node3D thing || _spaces.Count == 0 || !_seen.Add(node.GetInstanceId())) return;
            if (thing is Light3D or Camera3D or GpuParticles3D or CpuParticles3D || thing.GetType().Name is "Mark" or "Glint") return;
            Node parent = thing.GetParent();
            bool nested = !_spaces.Contains(parent);
            if (nested && (thing.GetType() != typeof(Node3D) && thing.GetType() != typeof(MeshInstance3D) || !_spaces.Exists(space => space.IsAncestorOf(thing)))) return;
            Found one = new Found { Node = thing, Parent = parent as Node3D, Nested = nested };
            if (Made(one)) _found.Add(one);
        }

        /// <summary>Reads the stack: first the kit's calls, then the game's own line. False for the ground, the sky and what nobody of the game has made.</summary>
        private bool Made(Found one)
        {
            List<(string Method, string File, int Line)> own = new List<(string, string, int)>();
            bool inside = false; // of somebody's own making: the leg of a figure
            StackTrace stack = new StackTrace(false); // where the lines are is asked only of the few that count, for that takes time
            for (int i = 0; i < stack.FrameCount; i++)
            {
                MethodBase method = stack.GetFrame(i).GetMethod();
                if (method?.DeclaringType == null || method.DeclaringType.Assembly != typeof(StudioModels).Assembly || method.DeclaringType == typeof(StudioModels)) continue;
                if (!_files.TryGetValue(method, out string file))
                {
                    file = (new StackFrame(i, true).GetFileName() ?? "").Replace('\\', '/');
                    int at = file.LastIndexOf("/Assets/", StringComparison.Ordinal);
                    _files[method] = file = at < 0 ? "" : file.Substring(at + 1);
                }
                string name = Regex.Replace(method.Name, @"^<(\w+)>.*$", "$1");
                if (file.StartsWith("Assets/Game/Kit/", StringComparison.Ordinal) || file == "")
                {
                    if (own.Count > 0) break; // from here on it is the kit that calls the game
                    if (name == ".ctor" || name == "_Ready") inside = true;
                    if (method.DeclaringType.Name == "Space")
                    {
                        if (Ground.Contains(name)) return false;
                        if (!Shapes.Contains(name) && one.Call == "") one.Call = name;
                    }
                    continue;
                }
                if (file.StartsWith("Assets/Sim/", StringComparison.Ordinal) || IsTheStudios(file)) { if (own.Count > 0) break; continue; }
                own.Add((name, file, new StackFrame(i, true).GetFileLineNumber()));
                if (own.Count == 3) break;
            }
            if (own.Count == 0 || one.Nested && (inside || one.Call != "")) return false;
            for (int i = 0; i < own.Count; i++) // out of a method that only makes it and gives it back
            {
                string text = Text(own[i].File, own[i].Line);
                if (i == 0) { one.File = own[0].File; one.Line = own[0].Line; one.Method = own[0].Method; Reads(one, text); }
                Match given = Regex.Match(text, @"(?<![\w.])([A-Za-z_]\w*)\s*(?:\[[^\]]*\])?\s*=(?![=>])\s*(?:new\b)?[^;=]*?\(");
                if (given.Success)
                {
                    bool local = Regex.IsMatch(text, @"\b[A-Z]\w*(?:<[^>]*>)?(?:\[\])?\s+" + given.Groups[1].Value + @"\s*=") || text.Contains("var " + given.Groups[1].Value);
                    if (!Plain.Contains(given.Groups[1].Value)) { if (local) one.Local = given.Groups[1].Value; else one.Field = given.Groups[1].Value; }
                    break;
                }
                if (!Regex.IsMatch(text, @"^\s*(?:\{\s*)?return\b") || i > 0 && !text.Contains(own[i - 1].Method)) break;
            }
            if (one.Nested && one.Field == "") return false;
            one.Loose = !one.Nested && one.Field == "" && one.Local == "" && one.Call == "" && one.Arg == "";
            return true;
        }

        /// <summary>What a line says of what it strews: the shape, or where.</summary>
        private static void Reads(Found one, string text)
        {
            Match many = Regex.Match(text, @"\b(?:Strew|Row|Scatter)\((.*)\)\s*;");
            if (!many.Success) return;
            string last = many.Groups[1].Value.Split(',').Last().Trim(), word = Regex.Match(last, @"^(\w+?)(?:\.Mesh\(\))?$").Groups[1].Value;
            if (word != "" && !Plain.Contains(word) && !int.TryParse(word, out _)) one.Arg = word;
            else if (text.Contains("TreeMesh(")) one.Arg = "Tree";
            else one.Arg = Regex.Match(many.Groups[1].Value, @"^\s*\w+\.(\w+)").Groups[1].Value;
            if (text.Contains("Tuft(")) one.Arg = "Tuft";
        }

        private static readonly string[] Template = { "About", "Art", "Best", "Boot", "BugReporter", "Curtain", "DebugOverlay", "Frame", "InputSource", "Kept", "LogBuffer", "Pulse", "Settings", "SimRunner", "Trying", "TuningSource", "StudioModels" };
        private static bool IsTheStudios(string file) { return Template.Contains(Path.GetFileNameWithoutExtension(file)); }

        /// <summary>The whole statement that begins on this line.</summary>
        private string Text(string file, int line)
        {
            if (!_texts.TryGetValue(file, out string[] lines))
            {
                string path = ProjectSettings.GlobalizePath("res://" + file);
                _texts[file] = lines = File.Exists(path) ? File.ReadAllLines(path) : new string[0];
            }
            string text = "";
            for (int i = line - 1; i >= 0 && i < lines.Length && i < line + 7; i++)
            {
                text += " " + Regex.Replace(lines[i], @"//.*$", "").Trim();
                if (text.TrimEnd().EndsWith(";") || text.TrimEnd().EndsWith("{")) break;
            }
            return text.Trim();
        }

        // ------------------------------------------------------------ whose words are spoken by whom

        private static object Get(object of, string name)
        {
            if (of == null) return null;
            for (Type type = of.GetType(); type != null; type = type.BaseType)
            {
                if (type.GetProperty(name, Any | BindingFlags.DeclaredOnly) is { CanRead: true } its && its.GetIndexParameters().Length == 0) return its.GetValue(of);
                if (type.GetField(name, Any | BindingFlags.DeclaredOnly) is { } field) return field.GetValue(of);
            }
            return null;
        }

        private static bool Set(object of, string name, object value)
        {
            for (Type type = of.GetType(); type != null; type = type.BaseType)
            {
                if (type.GetProperty(name, Any | BindingFlags.DeclaredOnly) is { CanWrite: true } its) { its.SetValue(of, value); return true; }
                if (type.GetField(name, Any | BindingFlags.DeclaredOnly) is { } field) { field.SetValue(of, value); return true; }
            }
            return false;
        }

        private static object Call(object of, string name, params object[] with)
        {
            if (of == null) return null;
            for (Type type = of.GetType(); type != null; type = type.BaseType)
                foreach (MethodInfo method in type.GetMethods(Any | BindingFlags.DeclaredOnly))
                    if (method.Name == name && method.GetParameters() is var its && its.Length >= with.Length && its.Skip(with.Length).All(one => one.IsOptional)
                        && !with.Where((one, i) => one != null && !its[i].ParameterType.IsInstanceOfType(one)).Any())
                        return method.Invoke(of, with.Concat(its.Skip(with.Length).Select(one => one.DefaultValue)).ToArray());
            return null;
        }

        private static bool Is(Node3D node, string type)
        {
            for (Type one = node.GetType(); one != null; one = one.BaseType) if (one.Name == type) return true;
            return false;
        }

        /// <summary>A game tells its figures whose line it is, and the talk says the name of who speaks it.</summary>
        private void Listen(Node space)
        {
            Node stage = space.GetParent();
            EventInfo ticked = null;
            for (Type type = stage?.GetType(); type != null && ticked == null; type = type.BaseType) ticked = type.GetEvent("Ticked", Any | BindingFlags.DeclaredOnly);
            ticked?.GetAddMethod(true)?.Invoke(stage, new object[] { (Action<int>)(tick =>
            {
                if (tick % 30 == 0 && Get(space, "_look") is Vector3 look) Looks(look);
                object sim = Get(Get(Get(stage, "Runner"), "World"), "Sim"), talk = Get(sim, "Talk");
                if (Get(talk, "Who") is not string who || who == "") return;
                List<Found> speak = _found.FindAll(one => GodotObject.IsInstanceValid(one.Node) && Is(one.Node, "Figure") && Get(one.Node, "Talks") is true);
                if (speak.Count == 1) speak[0].Said[who] = speak[0].Said.GetValueOrDefault(who) + 1;
            }) });
        }

        /// <summary>What one steers is what the camera stays with, and it does not stand where it was.</summary>
        private void Looks(Vector3 look)
        {
            Found near = null;
            float far = 8f;
            foreach (Found one in _found)
            {
                if (one.Nested || one.Field == "" || !GodotObject.IsInstanceValid(one.Node) || !one.Node.IsInsideTree()) continue;
                Vector3 at = one.Node.GlobalPosition;
                one.Was ??= at;
                one.Gone = Mathf.Max(one.Gone, at.DistanceTo(one.Was.Value));
                if (at.DistanceTo(look) is float its && its < far) { near = one; far = its; }
            }
            if (near != null) near.Looks++;
        }

        // ------------------------------------------------------------ what it is called

        private static string Words(string name)
        {
            name = Regex.Replace(name.Trim('_'), @"(?<=[a-z])(?=[A-Z0-9])", " ").ToLowerInvariant();
            return name == "" ? "" : char.ToUpperInvariant(name[0]) + name.Substring(1);
        }

        private static bool Lives(Node3D node) { return Is(node, "Walker") || Is(node, "Gull") || Is(node, "Figure"); }

        private List<Found> Named()
        {
            _found.RemoveAll(one => !GodotObject.IsInstanceValid(one.Node) || one.Node.IsQueuedForDeletion());
            List<Found> all = new List<Found>();
            string[] begins = { "Begin", "_Ready", "Live", "Ready", "Build" };
            foreach (IGrouping<string, Found> line in _found.Where(one => !one.Loose).GroupBy(one =>
                Is(one.Node, "Figure") && Who(one) is { Length: > 0 } who ? "who " + who : one.Node.GetType().Name == "Gull" ? "gulls" : Each(one) ? "" + one.Node.GetInstanceId() : one.File + ":" + one.Line + " " + one.Call + one.Arg + (one.Arg == "" ? one.Node.GetType().Name : "")))
            {
                Dictionary<string, Found> kinds = new Dictionary<string, Found>();
                foreach (Found each in line) // five houses of one line may be five different ones
                {
                    string look = LookOf(each.Node);
                    if (!kinds.TryGetValue(look, out Found one))
                    {
                        kinds[look] = one = each;
                        one.Count = 0;
                        one.Like = each == line.First() ? null : line.First();
                        one.Kind = Is(one.Node, "Figure") ? "people" : Lives(one.Node) ? "animals" : "things";
                        if (kinds.Count <= Kinds) all.Add(one);
                    }
                    one.Count += each.Node is MultiMeshInstance3D many && many.Multimesh != null ? many.Multimesh.InstanceCount : 1;
                }
                line.First().Ways = kinds.Count;
            }
            foreach (IGrouping<string, Found> method in _found.Where(one => one.Loose).GroupBy(one => one.File + " " + one.Method))
            {
                List<Found> left = method.ToList();
                bool others = all.Exists(one => one.File == left[0].File && one.Method == left[0].Method);
                while (left.Count > 0) // what touches belongs together: the drums of a tower
                {
                    Found one = left[0];
                    left.RemoveAt(0);
                    Aabb box = Box(one.Node).Grow(0.15f);
                    one.With.Add(one.Node);
                    for (int i = 0; i < left.Count; i++)
                    {
                        Aabb its = Box(left[i].Node);
                        if (!box.Intersects(its) || Math.Max(box.Merge(its).Size.X, box.Merge(its).Size.Z) > 40f) continue;
                        box = box.Merge(its.Grow(0.15f)); one.With.Add(left[i].Node); left.RemoveAt(i); i = -1;
                    }
                    if (one.With.Count == 1 && others) continue; // a crate beside all that has a name
                    all.Add(one);
                }
            }
            foreach (Found one in all)
            {
                bool alone = all.Count(other => other.Like == null && other.File == one.File && other.Method == one.Method) == 1 && !begins.Contains(one.Method);
                one.Own = one.Field != "";
                one.Name = one.Kind == "animals" && _found.Count(other => other.File == one.File && other.Line == one.Line) > 1 && one.Node.GetType().Name == "Animal" ? Words(Get(one.Node, "_kind")?.ToString() ?? one.Field)
                    : one.Kind == "people" && Who(one) is { Length: > 0 } who ? who
                    : one.Field != "" ? Words(one.Field) : one.Arg != "" ? Words(one.Arg)
                    : one.Local != "" ? alone ? Words(one.Method) : Words(one.Local)
                    : one.Call != "" ? Words(one.Call) : begins.Contains(one.Method) ? "Thing" : Words(one.Method);
                string[] said = (one.Name + " " + one.Call + " " + Words(one.Method)).Split(' ');
                if (one.Kind == "things" && Array.Exists(said.Take(one.Name.Split(' ').Length + 1).ToArray(), word => Array.Exists(Houses, house => house.Equals(word, StringComparison.OrdinalIgnoreCase) || (house + "s").Equals(word, StringComparison.OrdinalIgnoreCase)))) one.Kind = "buildings";
            }
            all.RemoveAll(one => Ground.Contains(one.Name) || one.Kind != "people" && one.Kind != "animals" && Box(one.Node) is var box && (box.Size.X > 200f || box.Size.Z > 200f) && one.Node is not MultiMeshInstance3D);
            foreach (Found one in all) if (one.Like != null) { one.Name = one.Like.Name; one.Kind = one.Like.Kind; }
            all.RemoveAll(one => one.Like != null && !all.Contains(one.Like));
            Found steered = all.Where(one => one.Gone > 1f && one.Looks > 0).OrderByDescending(one => one.Looks).FirstOrDefault();
            int Rank(Found one) // what matters most is made first, for somebody may be waiting for it
            {
                return one.Like != null ? 9 : one == steered ? 0 : one.Kind == "people" ? one.Own || Who(one) != "" ? 1 : 2 : one.Kind == "animals" ? 3 : one.Own && !one.Nested ? 4 : one.Kind == "buildings" ? 5 : one.Nested ? 7 : one.Arg != "" ? 8 : 6;
            }
            if (all.Count > Most) GD.Print("@ more " + (all.Count - Most));
            return all.OrderBy(Rank).Take(Most).ToList();
        }

        private readonly Dictionary<ulong, string> _meshes = new Dictionary<ulong, string>();

        /// <summary>What tells one from another of the same line: its shapes and its paint, and neither where it stands nor how it moves.</summary>
        private string LookOf(Node3D node)
        {
            string Of(Mesh mesh)
            {
                if (mesh == null) return "";
                if (_meshes.TryGetValue(mesh.GetInstanceId(), out string known)) return known;
                using IncrementalHash hash = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
                for (int i = 0; i < mesh.GetSurfaceCount(); i++) Shape(hash, mesh, i);
                return _meshes[mesh.GetInstanceId()] = Convert.ToHexString(hash.GetHashAndReset());
            }
            string all = "";
            foreach (GeometryInstance3D one in Seen(node))
            {
                Mesh mesh = one is MeshInstance3D single ? single.Mesh : (one as MultiMeshInstance3D)?.Multimesh?.Mesh;
                all += Of(mesh) + Paint(one.MaterialOverride);
                for (int i = 0; mesh != null && one.MaterialOverride == null && i < mesh.GetSurfaceCount(); i++) all += Paint(one is MeshInstance3D its ? its.GetActiveMaterial(i) : mesh.SurfaceGetMaterial(i));
            }
            return all;
        }

        private static string Tint(Node3D node)
        {
            Dictionary<Color, int> much = new Dictionary<Color, int>();
            void More(Color color, int many) { much[color] = much.GetValueOrDefault(color) + many; }
            foreach (GeometryInstance3D one in Seen(node))
                if (one is MeshInstance3D { Mesh: { } mesh } shape)
                    for (int i = 0; i < mesh.GetSurfaceCount(); i++)
                    {
                        Godot.Collections.Array its = mesh.SurfaceGetArrays(i);
                        if (its[(int)Mesh.ArrayType.Color].AsColorArray() is { Length: > 0 } colors) foreach (Color color in colors) More(color, 1);
                        else if (shape.GetActiveMaterial(i) is BaseMaterial3D plain) More(plain.AlbedoColor, its[(int)Mesh.ArrayType.Vertex].AsVector3Array().Length);
                    }
            return much.Count == 0 ? "" : much.OrderByDescending(one => one.Value).First().Key.ToHtml(false);
        }

        private static Vector3[] Shape(IncrementalHash hash, Mesh mesh, int surface)
        {
            Godot.Collections.Array its = mesh.SurfaceGetArrays(surface);
            Vector3[] corners = its[(int)Mesh.ArrayType.Vertex].AsVector3Array();
            hash.AppendData(System.Runtime.InteropServices.MemoryMarshal.AsBytes<Vector3>(corners));
            if (its[(int)Mesh.ArrayType.Color].AsColorArray() is { Length: > 0 } colors) hash.AppendData(System.Runtime.InteropServices.MemoryMarshal.AsBytes<Color>(colors));
            return corners;
        }

        private static string Paint(Material material)
        {
            if (material is BaseMaterial3D plain) return plain.AlbedoColor.ToString();
            string said = "";
            if (material is ShaderMaterial painted && painted.Shader != null)
                foreach (Godot.Collections.Dictionary uniform in painted.Shader.GetShaderUniformList())
                    if (uniform["name"].AsString() is var name && name is not ("now" or "her" or "sun" or "night")) said += name + painted.GetShaderParameter(name);
            return said;
        }

        /// <summary>Whoever lives and has a place in a small list of the game's is somebody of his own, also when one line makes them all.</summary>
        private bool Each(Found one) { return Lives(one.Node) && one.Field != "" && _found.Count(other => other.File == one.File && other.Line == one.Line) <= 8; }

        private static string Who(Found one)
        {
            if (Get(one.Node, "Called") is string called && called != "") return called;
            return one.Said.Count > 0 ? one.Said.OrderByDescending(said => said.Value).First().Key : "";
        }

        private static IEnumerable<GeometryInstance3D> Seen(Node node)
        {
            if (node is Node3D { Visible: false } or Light3D or GpuParticles3D or CpuParticles3D || node.GetType().Name is "Mark" or "Glint") yield break;
            if (node is GeometryInstance3D one) yield return one;
            foreach (Node child in node.GetChildren()) foreach (GeometryInstance3D below in Seen(child)) yield return below;
        }

        private static Aabb Box(Node3D node)
        {
            Aabb all = default;
            bool any = false;
            foreach (GeometryInstance3D one in Seen(node)) { Aabb box = one.GlobalTransform * one.GetAabb(); all = any ? all.Merge(box) : box; any = true; }
            return all;
        }

        // ------------------------------------------------------------ the room in which each stands alone

        private SubViewport _room;
        private Camera3D _eye;
        private Node3D _pivot, _stand;
        private MeshInstance3D _floor, _stool;
        private float _yaw; // from where the camera looks: so that the sun of the morning comes from the left and a little from before
        private readonly List<Image> _shots = new List<Image>();

        private void Room()
        {
            _room = new SubViewport { Size = new Vector2I(Side, Side), OwnWorld3D = true, Msaa3D = Viewport.Msaa.Msaa4X, RenderTargetUpdateMode = SubViewport.UpdateMode.Disabled, PositionalShadowAtlasSize = 0 };
            Root.AddChild(_room);
            Node space = _spaces.Last(GodotObject.IsInstanceValid);
            bool hours = Get(space, "_hour") is float told && told >= 0f;
            if (hours) Call(space, "Hour", Hour); // the materials take the light of that hour: they ask no lamp
            Set(space, "Night", 0f);
            DirectionalLight3D sun = Get(space, "Sun") as DirectionalLight3D;
            Godot.Environment air = (Godot.Environment)((Get(space, "Air") as Godot.Environment)?.Duplicate() ?? new Godot.Environment());
            air.FogEnabled = false; air.VolumetricFogEnabled = false; air.BackgroundMode = Godot.Environment.BGMode.Canvas; air.BackgroundCanvasMaxLayer = -1;
            air.SdfgiEnabled = false; air.SsrEnabled = false; air.SsaoEnabled = false; air.SsilEnabled = false;
            _room.AddChild(new WorldEnvironment { Environment = air });
            Vector3 from = sun?.GlobalBasis.Z ?? new Vector3(0.5f, 0.8f, 0.4f);
            DirectionalLight3D light = new DirectionalLight3D { LightColor = sun?.LightColor ?? Colors.White, LightEnergy = sun?.LightEnergy ?? 0.65f, ShadowEnabled = true, ShadowBlur = 2f, ShadowOpacity = 0.6f,
                DirectionalShadowMode = DirectionalLight3D.ShadowMode.Orthogonal, DirectionalShadowMaxDistance = 60f };
            _room.AddChild(light);
            light.LookAtFromPosition(from, Vector3.Zero, Vector3.Up);
            _yaw = Mathf.Atan2(from.X, from.Z) + 0.6f;
            CanvasLayer behind = new CanvasLayer { Layer = -10 };
            Gradient soft = new Gradient { Offsets = new[] { 0f, 1f }, Colors = new[] { new Color("f6efe2"), new Color("dfd2bb") } };
            behind.AddChild(_wall = new TextureRect { Texture = new GradientTexture2D { Gradient = soft, Width = 256, Height = 256, Fill = GradientTexture2D.FillEnum.Radial, FillFrom = new Vector2(0.5f, 0.42f), FillTo = new Vector2(0.5f, 1.15f) },
                ExpandMode = TextureRect.ExpandModeEnum.IgnoreSize, Size = new Vector2(Side, Side) });
            _room.AddChild(behind);
            Wear(space);
            _room.AddChild(_eye = new Camera3D { Fov = 22f, Current = true });
            _room.AddChild(_pivot = new Node3D());
            _pivot.AddChild(_stand = new Node3D());
            StandardMaterial3D earth = new StandardMaterial3D { AlbedoColor = new Color("d8c7a5"), Roughness = 1f, MetallicSpecular = 0f };
            _pivot.AddChild(_floor = new MeshInstance3D { Mesh = new CylinderMesh { TopRadius = 1f, BottomRadius = 1.03f, Height = 0.05f, RadialSegments = 72, Rings = 1 }, MaterialOverride = earth, CastShadow = GeometryInstance3D.ShadowCastingSetting.Off });
            _pivot.AddChild(_stool = new MeshInstance3D { Mesh = new CylinderMesh { TopRadius = 0.16f, BottomRadius = 0.18f, Height = 1f, RadialSegments = 40, Rings = 1 }, Visible = false,
                MaterialOverride = new StandardMaterial3D { AlbedoColor = new Color("b08a5e"), Roughness = 1f, MetallicSpecular = 0f } });
        }
        private TextureRect _wall;

        private static object Style => Type.GetType("Game.Runtime.Style")?.GetProperty("Now", Any)?.GetValue(null);

        /// <summary>The room wears the style of the game as its world does (Kit/Style.cs): the lines that it has laid into the Space, the size of its points, and its pass.
        /// How painted things take the light they have in themselves.</summary>
        private void Wear(Node space)
        {
            foreach (MeshInstance3D one in space.GetChildren().OfType<MeshInstance3D>())
                if (one.Mesh is QuadMesh && one.MaterialOverride is ShaderMaterial { RenderPriority: (int)Material.RenderPriorityMin } over)
                    _room.AddChild(new MeshInstance3D { Mesh = one.Mesh, MaterialOverride = over, CustomAabb = one.CustomAabb, CastShadow = GeometryInstance3D.ShadowCastingSetting.Off });
            if (Call(Style, "Point", new Vector2(Side * 16f / 9f, Side)) is float point && point > 1f) { _room.Msaa3D = Viewport.Msaa.Disabled; _room.Scaling3DScale = 1f / point; }
            if (Worn(true) is { } front) _room.AddChild(front);
        }

        /// <summary>What the style of the game lays over the finished picture, in front of all that is in it. Null for one that lays nothing there.</summary>
        private static CanvasLayer Worn(bool deep)
        {
            object now = Style;
            if ((deep && Get(now, "Deep") is string other ? other : Get(now, "Pass")) is not string { Length: > 0 } pass) return null;
            ShaderMaterial over = new ShaderMaterial { Shader = new Shader { Code = pass } };
            over.SetShaderParameter("unit", Side / 540f);
            over.SetShaderParameter("now", 0f);
            Call(now, "Each", over, 0);
            CanvasLayer front = new CanvasLayer { Layer = 10 };
            front.AddChild(new BackBufferCopy { CopyMode = BackBufferCopy.CopyModeEnum.Viewport });
            front.AddChild(new ColorRect { Material = over, Size = new Vector2(Side, Side) });
            return front;
        }

        /// <summary>From where all of a body so wide around its middle and so high fills the picture, on every side.</summary>
        private void Look(float round, float high, float down, Vector2I size)
        {
            float half = Mathf.Tan(Mathf.DegToRad(_eye.Fov) * 0.5f), across = half * size.X / size.Y, tilt = Mathf.DegToRad(down);
            Vector3 back = new Basis(Vector3.Up, _yaw) * new Vector3(0f, Mathf.Sin(tilt), Mathf.Cos(tilt)), up = new Basis(Vector3.Up, _yaw) * new Vector3(0f, Mathf.Cos(tilt), -Mathf.Sin(tilt));
            float top = high * Mathf.Cos(tilt) + round * Mathf.Sin(tilt) * 0.75f, foot = -round * Mathf.Sin(tilt); // where head and ground end in the picture
            float middle = (top + foot) * 0.5f, tall = (top - foot) * 0.5f;
            float far = Mathf.Max(tall / (half * 0.9f), round / (across * 0.9f)) + round;
            _eye.LookAtFromPosition(up * middle + back * far, up * middle, Vector3.Up);
            _eye.Near = Mathf.Max(0.02f, far * 0.05f); _eye.Far = far * 3f + 10f;
            foreach (Node light in _room.GetChildren()) if (light is DirectionalLight3D one) one.DirectionalShadowMaxDistance = far * 2f;
        }

        private async Task<Image> Shot()
        {
            _room.RenderTargetUpdateMode = SubViewport.UpdateMode.Once;
            await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
            Image image = _room.GetTexture().GetImage();
            image.Convert(Image.Format.Rgb8);
            return image;
        }

        private static void Lay(List<Image> shots, int across, string file)
        {
            Vector2I size = shots[0].GetSize();
            Image sheet = Image.CreateEmpty(size.X * across, size.Y * ((shots.Count + across - 1) / across), false, Image.Format.Rgb8);
            for (int i = 0; i < shots.Count; i++) sheet.BlitRect(shots[i], new Rect2I(Vector2I.Zero, size), new Vector2I(i % across, i / across) * size);
            Directory.CreateDirectory(Path.GetDirectoryName(file));
            Error error = sheet.SaveWebp(file, true, Good);
            if (error != Error.Ok) throw new IOException(file + ": " + error);
            foreach (Image shot in shots) shot.Dispose();
            shots.Clear();
        }

        private static string Slug(string name, HashSet<string> taken)
        {
            string id = Regex.Replace(name.ToLowerInvariant(), "[^a-z0-9]+", "-").Trim('-'), one = id == "" ? id = "thing" : id;
            for (int n = 2; !taken.Add(one); n++) one = id + "-" + n;
            return one;
        }

        private async Task Show()
        {
            HashSet<string> ids = new HashSet<string>();
            List<(Shown Shown, Func<Task> Draw)> all = new List<(Shown, Func<Task>)>();
            if (_spaces.Exists(GodotObject.IsInstanceValid))
            {
                Room();
                Dictionary<Found, string> called = new Dictionary<Found, string>();
                foreach (Found one in Named())
                {
                    Shown shown = new Shown { id = Slug(one.Name, ids), kind = one.Kind, from = one.File + ":" + one.Line, count = one.Count, kinds = one.Ways, like = one.Like == null ? "" : called[one.Like], tint = one.Kind == "people" ? "" : Tint(one.Node) };
                    called[one] = shown.id;
                    shown.name = one.Name + (shown.id.Length > 2 && Regex.Match(shown.id, @"-(\d+)$") is { Success: true } more && !one.Name.EndsWith(more.Groups[1].Value) ? " " + more.Groups[1].Value : "");
                    all.Add((shown, () => Turn(one, shown)));
                }
            }
            Drawings(ids, all);
            Heard(ids, all);
            GD.Print("@ list " + JsonSerializer.Serialize(all.Select(one => one.Shown).ToList()));
            if (_list) return;
            bool some = false; // one at least in each go, however long the game took to begin
            foreach ((Shown shown, Func<Task> draw) in all)
            {
                if (_only != null && !_only.Contains(shown.id)) continue;
                if (some && Time.GetTicksMsec() > _until) return;
                try { await draw(); }
                catch (Exception e) { GD.Print("@ amiss " + shown.id + " " + (e.InnerException ?? e).Message.Split('\n')[0]); continue; }
                GD.Print("@ model " + JsonSerializer.Serialize(shown));
                some |= shown.turn != null || shown.poses != null;
            }
        }

        /// <summary>It stands in the room, is turned once around, and goes back to where it was.</summary>
        private async Task Turn(Found one, Shown shown)
        {
            Node3D node = one.Node;
            List<(Node3D Node, Node Parent, Transform3D Was, bool Seen)> back = new List<(Node3D, Node, Transform3D, bool)>();
            void Into(Node3D thing, Transform3D at) { back.Add((thing, thing.GetParent(), thing.Transform, thing.Visible)); thing.Reparent(_stand, false); thing.Transform = at; }
            if (node is MultiMeshInstance3D many) _stand.AddChild(node = new MeshInstance3D { Mesh = many.Multimesh.Mesh, MaterialOverride = many.MaterialOverride });
            else if (one.With.Count > 0) foreach (Node3D part in one.With) Into(part, part.GlobalTransform);
            else { Into(node, new Transform3D(Basis.FromScale(node.Basis.Scale), Vector3.Zero)); node.Visible = true; }
            bool walks = Is(node, "Walker");
            foreach (Node below in _stand.FindChildren("*", "Node3D", true, false))
                if (below != node && below is Node3D { Visible: true } its && (its is Light3D || below.GetType().Name is "Mark" or "Glint" || !walks && Is(its, "Walker"))) { back.Add((its, null, its.Transform, true)); its.Visible = false; }
            _stand.Position = Vector3.Zero; _pivot.Rotation = Vector3.Zero; _pivot.Position = Vector3.Zero;
            try
            {
                if (walks) Rest(node);
                bool person = Is(node, "Figure");
                (float round, float top, float foot, Vector2 middle, string print) = Measure(person, walks);
                if (round <= 0f || top - foot < 0.001f) throw new InvalidOperationException("nothing of it can be seen");
                float high = top - foot;
                shown.print = print;
                shown.size = Size(round, high, walks);
                if (_had.GetValueOrDefault(shown.id) == print && _only == null) return;
                _stand.Position = new Vector3(-middle.X, -foot, -middle.Y);
                float wide = Mathf.Max(round * 1.12f, walks ? 0.3f * high : 0.05f);
                _floor.Scale = new Vector3(wide, Mathf.Max(0.3f, wide), wide); _floor.Position = new Vector3(0f, -0.027f * Mathf.Max(0.3f, wide), 0f);
                _room.Size = new Vector2I(Side, Side); _wall.Size = _room.Size;
                Look(wide, high, walks ? 9f : 16f, _room.Size);
                float first = walks ? 0f : 0.5f; // a house is seen from its corner, and whoever lives looks at us
                for (int i = 0; i < Steps; i++)
                {
                    _pivot.Rotation = new Vector3(0f, _yaw + first - Mathf.Tau * i / Steps, 0f);
                    _shots.Add(await Shot());
                }
                Lay(_shots, Across, Path.Combine(_out, shown.id, "turn.webp"));
                shown.turn = new Dictionary<string, object> { ["steps"] = Steps, ["across"] = Across, ["wide"] = Side, ["high"] = Side };
                if (walks) await Poses(node, shown, wide, high);
            }
            finally
            {
                _stool.Visible = false;
                foreach (Image shot in _shots) shot.Dispose();
                _shots.Clear();
                if (back.Count == 0 || one.Node is MultiMeshInstance3D) node.QueueFree();
                foreach ((Node3D thing, Node parent, Transform3D was, bool seen) in back)
                {
                    if (parent != null) thing.Reparent(parent, false);
                    thing.Transform = was; thing.Visible = seen;
                }
            }
        }

        private static string Size(float round, float high, bool walks)
        {
            string Metres(float far) { return far < 1f ? Mathf.RoundToInt(far * 100f) + " cm" : far.ToString(far < 10f ? "0.0" : "0", System.Globalization.CultureInfo.InvariantCulture) + " m"; }
            return walks || high >= 2f * round * 0.7f ? Metres(high) + " tall" : Metres(2f * round) + " long";
        }

        /// <summary>How far it reaches around its middle and how high it is, by its own points, and what tells it from every other one.</summary>
        private (float Round, float Top, float Foot, Vector2 Middle, string Print) Measure(bool person, bool walks)
        {
            using IncrementalHash hash = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
            hash.AppendData(System.Text.Encoding.UTF8.GetBytes(_kit));
            List<Vector3> points = new List<Vector3>();
            foreach (GeometryInstance3D one in Seen(_stand))
            {
                List<Material> materials = new List<Material> { one.MaterialOverride };
                if (one is MeshInstance3D { Mesh: { } mesh } shape)
                {
                    for (int i = 0; i < mesh.GetSurfaceCount(); i++)
                    {
                        materials.Add(shape.GetActiveMaterial(i));
                        foreach (Vector3 corner in Shape(hash, mesh, i)) points.Add(one.GlobalTransform * corner);
                    }
                }
                else { Aabb box = one.GetAabb(); for (int i = 0; i < 8; i++) points.Add(one.GlobalTransform * box.GetEndpoint(i)); }
                foreach (Material material in materials.Where(each => each != null).Distinct())
                {
                    hash.AppendData(System.Text.Encoding.UTF8.GetBytes(Paint(material)));
                    if (material is ShaderMaterial { Shader: not null } painted) painted.SetShaderParameter("her", Vector4.Zero); // nobody stands behind it whom it would have to let through
                }
            }
            string print = Convert.ToHexString(hash.GetHashAndReset()).Substring(0, 16).ToLowerInvariant();
            if (points.Count == 0) return (0f, 0f, 0f, Vector2.Zero, print);
            Vector2 middle = person ? Vector2.Zero : new Vector2(points.Min(one => one.X) + points.Max(one => one.X), points.Min(one => one.Z) + points.Max(one => one.Z)) * 0.5f;
            return (points.Max(one => new Vector2(one.X - middle.X, one.Z - middle.Y).Length()), points.Max(one => one.Y), walks ? 0f : points.Min(one => one.Y), middle, print);
        }

        // ------------------------------------------------------------ how somebody stands, walks and feels

        private int _tick = 400;

        private void Step(Node3D who, int ticks) { for (int i = 0; i < ticks; i++) Call(who, "Step", _tick++); }

        /// <summary>It stands quietly in the middle of the room and looks straight on, as if it had never been anywhere else.</summary>
        private void Rest(Node3D who)
        {
            foreach ((string name, object value) in new (string, object)[] { ("Others", null), ("Ground", null), ("Near", null), ("Wants", false), ("Talks", false), ("Feels", ""), ("Does", ""), ("PointsAt", null) }) Set(who, name, value);
            if (Get(who, "Sits") is float) Set(who, "Sits", 0f); else Set(who, "Sits", false);
            Set(who, "Eyes", new Vector3(0f, 1.1f, 400f)); // far before it
            _stool.Visible = false;
            _stand.Position = Vector3.Zero;
            Call(who, "Go", new Vector3(50f, 0f, 0f), new Vector3(50f, 0f, 9f)); Step(who, 1); // so far that it is put there, and has walked nowhere
            Call(who, "Go", Vector3.Zero, new Vector3(0f, 0f, 9f)); Step(who, 130);
            Awake(who);
        }

        private void Awake(Node3D who) { for (int i = 0; i < 12 && Get(who, "_eyes") is Node3D { Scale: { Y: < 0.9f } }; i++) Step(who, 1); }

        private async Task Poses(Node3D who, Shown shown, float round, float high)
        {
            bool person = Is(who, "Figure");
            List<string> names = new List<string>();
            _room.Size = new Vector2I(PoseWide, Side); _wall.Size = _room.Size;
            Look(Mathf.Max(round, 0.36f * high), high * (person ? 1.1f : 1.02f), 9f, _room.Size);
            async Task Seen(string name, float turned) { Awake(who); _pivot.Rotation = new Vector3(0f, _yaw + turned, 0f); _shots.Add(await Shot()); names.Add(name); }

            await Seen("stands", person ? 0.3f : 0.7f);
            float fast = person ? 0.022f : 0.02f, widest = 0f, at = 0f;
            for (int i = 0; i < 150; i++) // it goes on through the room, and the room comes along
            {
                at += fast;
                Call(who, "Go", new Vector3(0f, 0f, at), new Vector3(0f, 0f, at + 9f)); Step(who, 1);
                float apart = Apart(who);
                if (i > 60) { if (i > 110 && apart >= widest * 0.97f) break; widest = Mathf.Max(widest, apart); }
            }
            _stand.Position = new Vector3(0f, 0f, -at);
            await Seen("walks", person ? 0.85f : 1.1f);
            Rest(who);
            if (Get(who, "Sits") is float) 
            {
                float seat = 0.66f * (Get(who, "Legs") is float legs ? legs : 0.68f);
                Set(who, "Sits", seat); _stool.Visible = true;
                _stool.Scale = new Vector3(1f, seat, 1f); _stool.Position = new Vector3(0f, seat * 0.5f, -0.07f);
            }
             else Set(who, "Sits", true);
            Step(who, 110);
            await Seen("sits", person ? 0.55f : 0.7f);
            if (person)
            {
                string[] ways = Type.GetType("Game.Sim.Talk")?.GetField("Ways", Any)?.GetValue(null) as string[] ?? new string[0];
                if (Get(who, "Feels") is not string) ways = new string[0];
                foreach (string way in ways)
                {
                    Rest(who);
                    Set(who, "Feels", way);
                    Step(who, way == "startled" ? 34 : 80);
                    await Seen(way, 0.3f);
                }
                if (ways.Length == 0) { Rest(who); Set(who, "Talks", true); Step(who, 70); await Seen("talks", 0.3f); }
            }
            Rest(who);
            int across = Math.Min(PoseAcross, names.Count);
            Lay(_shots, across, Path.Combine(_out, shown.id, "poses.webp"));
            shown.poses = new Dictionary<string, object> { ["names"] = names, ["across"] = across, ["wide"] = PoseWide, ["high"] = Side };
        }

        private static float Apart(Node3D who)
        {
            if (Get(who, "Feet") is not Array feet || feet.Length < 2) return 0f;
            float[] ahead = feet.Cast<object>().Select(foot => Get(foot, "Ahead") is float far ? far : 0f).ToArray();
            return ahead.Max() - ahead.Min();
        }

        // ------------------------------------------------------------ drawings, put together as the game does it

        private sealed class Drawn { public string Name; public Transform2D At; public Color Tint; public Rect2 Box; public float Large; }

        private static readonly Dictionary<ulong, List<Drawn>> Sheets = new Dictionary<ulong, List<Drawn>>(); // by the frame
        private static readonly Dictionary<string, Rect2> Boxes = new Dictionary<string, Rect2>();

        /// <summary>Art.Draw says it of each picture, in units of the draft.</summary>
        public static void Drew(string name, Vector2 at, float turn, Vector2? stretch, Color? tint)
        {
            ulong frame = Engine.GetProcessFrames();
            if (!Sheets.TryGetValue(frame, out List<Drawn> sheet)) Sheets[frame] = sheet = new List<Drawn>();
            Transform2D there = new Transform2D(turn, stretch ?? Vector2.One, 0f, at);
            Rect2 box = there * BoxOf(name);
            if (sheet.Count < 600) sheet.Add(new Drawn { Name = name, At = there, Tint = tint ?? Colors.White, Box = box, Large = box.Size.X });
        }

        private static string FileOf(string name) { return ProjectSettings.GlobalizePath("res://Assets/Art/" + name + ".svg"); }

        private static Rect2 BoxOf(string name)
        {
            if (Boxes.TryGetValue(name, out Rect2 box)) return box;
            string[] said = File.Exists(FileOf(name)) ? Regex.Match(File.ReadAllText(FileOf(name)), "viewBox=\"([^\"]*)\"").Groups[1].Value.Split(new[] { ' ', ',' }, StringSplitOptions.RemoveEmptyEntries) : new string[0];
            float[] its = said.Select(one => float.TryParse(one, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out float n) ? n : 0f).ToArray();
            return Boxes[name] = its.Length == 4 ? new Rect2(its[0], its[1], its[2], its[3]) : new Rect2(0f, 0f, 1f, 1f);
        }

        /// <summary>Do these two belong together: does one lie on the other as the leg does on the fox?</summary>
        private static bool On(Drawn a, Drawn b)
        {
            Rect2 both = a.Box.Intersection(b.Box);
            return both.Area > 0.2f * Mathf.Min(a.Box.Area, b.Box.Area);
        }

        private List<(string Name, List<List<Drawn>> Ways)> Families()
        {
            const float Wide = 520f; // what is wider lies behind everything
            List<List<Drawn>> sheets = Sheets.Values.Where((_, i) => Sheets.Count < 260 || i % (Sheets.Count / 260 + 1) == 0).ToList();
            Dictionary<string, int> times = new Dictionary<string, int>();
            Dictionary<(string, string), int> pairs = new Dictionary<(string, string), int>();
            foreach (List<Drawn> sheet in sheets)
            {
                foreach (string name in sheet.Select(one => one.Name).Distinct()) times[name] = times.GetValueOrDefault(name) + 1;
                HashSet<(string, string)> here = new HashSet<(string, string)>();
                foreach (IGrouping<string, Drawn> first in sheet.Where(one => one.Large < Wide).GroupBy(one => one.Name.Split('-')[0]))
                {
                    List<Drawn> some = first.ToList();
                    for (int i = 0; i < some.Count; i++) for (int k = i + 1; k < some.Count; k++)
                        if (some[i].Name != some[k].Name && On(some[i], some[k])) here.Add(string.CompareOrdinal(some[i].Name, some[k].Name) < 0 ? (some[i].Name, some[k].Name) : (some[k].Name, some[i].Name));
                }
                foreach ((string, string) pair in here) pairs[pair] = pairs.GetValueOrDefault(pair) + 1;
            }
            Dictionary<string, string> head = times.Keys.ToDictionary(one => one, one => one);
            string Head(string one) { while (head[one] != one) one = head[one]; return one; }
            foreach (((string a, string b), int many) in pairs) if (many >= 0.6f * Math.Min(times[a], times[b])) head[Head(a)] = Head(b);
            List<(string, List<List<Drawn>>)> all = new List<(string, List<List<Drawn>>)>();
            foreach (IGrouping<string, string> names in times.Keys.GroupBy(Head))
            {
                HashSet<string> its = names.ToHashSet();
                List<List<Drawn>> ways = new List<List<Drawn>>();
                foreach (List<Drawn> sheet in sheets)
                {
                    List<Drawn> left = sheet.Where(one => its.Contains(one.Name) && one.Tint.A > 0.05f).ToList();
                    List<Drawn> best = null;
                    while (left.Count > 0)
                    {
                        List<Drawn> one = new List<Drawn> { left[0] };
                        for (bool more = true; more;) { List<Drawn> next = left.Where(each => !one.Contains(each) && one.Exists(there => On(there, each)) && !(its.Count == 1)).ToList(); one.AddRange(next); more = next.Count > 0; }
                        left.RemoveAll(one.Contains);
                        if (best == null || one.Count > best.Count) best = one;
                    }
                    if (best != null) ways.Add(sheet.Where(best.Contains).ToList());
                }
                if (ways.Count > 0) all.Add((Common(its), ways));
            }
            return all.OrderByDescending(one => one.Item2.Max(way => way.Count) > 1).ThenByDescending(one => one.Item2[0].Count).ThenBy(one => one.Item2[0].Max(each => each.Large) >= Wide).ThenBy(one => one.Item1).ToList();
        }

        /// <summary>What these names begin with: fox of fox-body and fox-tail.</summary>
        private static string Common(ICollection<string> names)
        {
            string[] first = names.First().Split('-');
            int n = first.Length;
            foreach (string name in names) { string[] its = name.Split('-'); int k = 0; while (k < n && k < its.Length && its[k] == first[k]) k++; n = k; }
            return Words(string.Join(" ", first.Take(Math.Max(1, n))));
        }

        /// <summary>How differently two of them are put together.</summary>
        private static float Apart(List<Drawn> a, List<Drawn> b)
        {
            Drawn main = a.OrderByDescending(one => one.Box.Area).First(), other = b.Find(one => one.Name == main.Name);
            if (other == null) return 2f;
            float size = Mathf.Max(1f, main.Box.Size.Length()), far = 0.5f * Math.Abs(a.Count - b.Count);
            Transform2D from = main.At.AffineInverse(), to = other.At.AffineInverse();
            foreach (IGrouping<string, Drawn> name in a.GroupBy(one => one.Name))
            {
                List<Drawn> there = b.FindAll(one => one.Name == name.Key);
                int i = 0;
                foreach (Drawn one in name)
                {
                    if (i >= there.Count) { far += 0.6f; break; }
                    Transform2D x = from * one.At, y = to * there[i].At;
                    far += (x.Origin - y.Origin).Length() * 2f / size + (x.X - y.X).Length() + (x.Y - y.Y).Length() + Math.Abs(one.Tint.A - there[i].Tint.A);
                    i++;
                }
            }
            return far;
        }

        private async Task Draw(List<List<Drawn>> ways, string[] called, Shown shown)
        {
            using IncrementalHash hash = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
            foreach (string name in ways.SelectMany(way => way).Select(one => one.Name).Distinct().OrderBy(one => one, StringComparer.Ordinal)) hash.AppendData(File.ReadAllBytes(FileOf(name)));
            hash.AppendData(System.Text.Encoding.UTF8.GetBytes(_kit));
            shown.print = Convert.ToHexString(hash.GetHashAndReset()).Substring(0, 16).ToLowerInvariant();
            if (_had.GetValueOrDefault(shown.id) == shown.print && _only == null) return;
            List<List<Drawn>> picked = new List<List<Drawn>>();
            if (called != null) picked = ways;
            else
            {
                picked.Add(ways.OrderByDescending(way => way.Count).ThenByDescending(way => way.Sum(one => one.Tint.A)).First());
                while (picked.Count < 6)
                {
                    List<Drawn> next = ways.OrderByDescending(way => picked.Min(one => Apart(one, way))).First();
                    if (picked.Min(one => Apart(one, next)) < 0.12f) break;
                    picked.Add(next);
                }
            }
            SubViewport paper = new SubViewport { Size = new Vector2I(Side, Side), Disable3D = true, RenderTargetUpdateMode = SubViewport.UpdateMode.Disabled, CanvasItemDefaultTextureFilter = Viewport.DefaultCanvasItemTextureFilter.LinearWithMipmaps };
            Root.AddChild(paper);
            List<Image> shots = new List<Image>();
            foreach (List<Drawn> way in picked)
            {
                foreach (Node old in paper.GetChildren()) { paper.RemoveChild(old); old.QueueFree(); }
                float light = 0f;
                Rect2 box = way[0].Box;
                foreach (Drawn one in way) box = box.Merge(one.Box);
                float scale = Side * 0.88f / Mathf.Max(box.Size.X, box.Size.Y);
                Node2D all = new Node2D { Transform = new Transform2D(0f, new Vector2(scale, scale), 0f, new Vector2(Side, Side) * 0.5f - box.GetCenter() * scale) };
                foreach (Drawn one in way)
                {
                    Rect2 its = BoxOf(one.Name);
                    float sharp = Mathf.Min(Mathf.Max(one.At.X.Length(), one.At.Y.Length()) * scale * 1.2f, 2000f / Mathf.Max(its.Size.X, its.Size.Y));
                    using Image image = new Image();
                    if (image.LoadSvgFromString(Cut(FileOf(one.Name)), Mathf.Max(sharp, 1.01f / Mathf.Min(its.Size.X, its.Size.Y))) != Error.Ok) continue;
                    image.FixAlphaEdges();
                    light = Math.Max(light, Bright(image) * one.Tint.A);
                    image.GenerateMipmaps();
                    Sprite2D piece = new Sprite2D { Texture = ImageTexture.CreateFromImage(image), Centered = false, Modulate = one.Tint };
                    piece.Transform = one.At * new Transform2D(0f, its.Size / new Vector2(image.GetWidth(), image.GetHeight()), 0f, its.Position);
                    all.AddChild(piece);
                }
                paper.AddChild(new ColorRect { Color = light > 0.72f ? new Color("7f93ac") : new Color("efe6d4"), Size = new Vector2(Side, Side) });
                paper.AddChild(all);
                if (Worn(false) is { } front) paper.AddChild(front);
                paper.RenderTargetUpdateMode = SubViewport.UpdateMode.Once;
                await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
                Image shot = paper.GetTexture().GetImage();
                shot.Convert(Image.Format.Rgb8);
                shots.Add(shot);
            }
            paper.QueueFree();
            int across = Math.Min(PoseAcross, shots.Count);
            string[] names = called ?? shots.Select((_, i) => i == 0 ? "as it is most" : "another way" + (i > 1 ? " " + i : "")).ToArray();
            Lay(shots, across, Path.Combine(_out, shown.id, "poses.webp"));
            shown.poses = new Dictionary<string, object> { ["names"] = names, ["across"] = across, ["wide"] = Side, ["high"] = Side };
        }

        /// <summary>A drawing as the style of the game has it cut before Godot draws it.</summary>
        private static string Cut(string file) { string svg = File.ReadAllText(file); return Call(Style, "Cut", svg) as string ?? svg; }

        /// <summary>How light a drawing is where there is something of it: what is white needs a darker ground.</summary>
        private static float Bright(Image image)
        {
            float sum = 0f, all = 0.01f;
            for (int i = 0; i < 400; i++)
            {
                Color one = image.GetPixel(i % 20 * image.GetWidth() / 20, i / 20 * image.GetHeight() / 20);
                sum += one.Luminance * one.A; all += one.A;
            }
            return sum / all;
        }

        private void Drawings(HashSet<string> ids, List<(Shown, Func<Task>)> all)
        {
            string folder = Path.GetDirectoryName(FileOf("x"));
            List<(string Name, List<List<Drawn>> Ways)> seen = Families();
            foreach ((string name, List<List<Drawn>> ways) in seen)
            {
                Shown shown = new Shown { id = Slug(name, ids), name = name, kind = "drawings", from = "Assets/Art/" + ways[0][0].Name + ".svg" };
                all.Add((shown, () => Draw(ways, null, shown)));
            }
            HashSet<string> drawn = seen.SelectMany(one => one.Ways).SelectMany(one => one).Select(one => one.Name).ToHashSet();
            if (!Directory.Exists(folder)) return;
            foreach (IGrouping<string, string> family in Directory.GetFiles(folder, "*.svg").Select(Path.GetFileNameWithoutExtension).Where(one => !drawn.Contains(one) && !one.StartsWith("talk-")).OrderBy(one => one, StringComparer.Ordinal).GroupBy(one => one.Split('-')[0]))
            {
                string[] its = family.Take(12).ToArray();
                Shown shown = new Shown { id = Slug(family.Key, ids), name = Words(family.Key), kind = "drawings", from = "Assets/Art/" + its[0] + ".svg" };
                all.Add((shown, () => Draw(its.Select(one => new List<Drawn> { new Drawn { Name = one, At = Transform2D.Identity, Tint = Colors.White, Box = BoxOf(one) } }).ToList(), its.Select(one => one.Replace('-', ' ')).ToArray(), shown)));
            }
        }

        // ------------------------------------------------------------ sounds and tunes

        private void Heard(HashSet<string> ids, List<(Shown, Func<Task>)> all)
        {
            Type ear = Type.GetType("Game.Tests.Ear");
            if (ear?.GetMethod("All", Any)?.Invoke(null, null) is not IList sounds) return;
            foreach (object one in sounds)
            {
                string said = (string)Get(one, "Name"), name = Words(Regex.Replace(Regex.Replace(said, @"Sound$", ""), @"\[(\d+)\]", m => " " + (int.Parse(m.Groups[1].Value) + 1)));
                bool tune = Get(one, "Sound") is not float[];
                Shown shown = new Shown { id = Slug((tune ? "tune " : "sound ") + name, ids), name = name, kind = tune ? "music" : "sounds", from = said };
                all.Add((shown, () =>
                {
                    Call(one, "Listen");
                    float[] wave = (float[])Get(one, "Wave");
                    int rate = (int)Type.GetType("Game.Runtime.Waves").GetField("Rate", Any).GetValue(null);
                    byte[] bytes = Wav(wave, rate);
                    shown.print = Convert.ToHexString(SHA256.HashData(bytes)).Substring(0, 16).ToLowerInvariant();
                    shown.sound = new Dictionary<string, object> { ["seconds"] = Math.Round(wave.Length / (double)rate, 1) };
                    if (shown.print != _had.GetValueOrDefault(shown.id) || _only != null)
                    {
                        Directory.CreateDirectory(Path.Combine(_out, shown.id));
                        File.WriteAllBytes(Path.Combine(_out, shown.id, "sound.wav"), bytes);
                    }
                    return Task.CompletedTask;
                }));
            }
        }

        private static byte[] Wav(float[] wave, int rate)
        {
            using MemoryStream file = new MemoryStream();
            using BinaryWriter to = new BinaryWriter(file);
            void Word(string word) { to.Write(System.Text.Encoding.ASCII.GetBytes(word)); }
            Word("RIFF"); to.Write(36 + wave.Length * 2); Word("WAVEfmt "); to.Write(16); to.Write((short)1); to.Write((short)1); to.Write(rate); to.Write(rate * 2); to.Write((short)2); to.Write((short)16);
            Word("data"); to.Write(wave.Length * 2);
            foreach (float one in wave) to.Write((short)Math.Round(Math.Clamp(one, -1f, 1f) * 32767f));
            return file.ToArray();
        }
    }
}
