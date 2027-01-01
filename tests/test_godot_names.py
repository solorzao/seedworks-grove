"""Tests for the check that finds Godot's names (C8): tools/godot_names.py and tools/godot_names.cs.

MARKS below is a file of small methods, each called Good... or Bad... by whether it makes a name. BuiltTests puts it into a
copy of the template, builds that once, and compares what is found with the marks, in both directions. It also runs these
methods in the real Godot and counts the names that they make, which proves the marks. BuiltTests is skipped when dotnet is
not installed, and the part with Godot when there is no Godot here. All other classes need neither.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "templates" / "godot-game"

sys.path.insert(0, str(ROOT / "tools"))
import checks  # noqa: E402
import godot_names  # noqa: E402
import godot_run  # noqa: E402
from studio_case import GODOT  # noqa: E402

DOTNET = shutil.which("dotnet")
KEPT = 'Keep it in a "static readonly StringName" field.'


def place(sort="text", what="StringName", where="Boot._Ready", file="Assets/Game/Boot.cs", line=16):
    return {"file": file, "line": line, "sort": sort, "what": what, "where": where}


def answer(*places, methods=9):
    return json.dumps({"methods": methods, "places": places})


class TempFolder(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)


class FoundTests(TempFolder):
    """What `found` makes of the reader's answer, with the reader stubbed out."""

    def found(self, out="", code=0, err="", dotnet="dotnet"):
        dll = self.tmp / "Game.dll"
        dll.touch()
        with mock.patch.object(godot_names, "_build_reader", return_value=self.tmp / "godot_names.dll"), \
                mock.patch.object(godot_names.shutil, "which", return_value=dotnet), \
                mock.patch.object(godot_run, "run", return_value=godot_run.Ran(code, out, err, 1.0)):
            return godot_names.found(dll)

    def test_a_place_is_told_in_plain_words(self):
        self.assertEqual(self.found(answer(place())), [f"Assets/Game/Boot.cs:16: makes a name each time it runs (Boot._Ready). {KEPT}"])

    def test_every_sort_has_its_words(self):
        for sort in godot_names.WORDS:
            line, = self.found(answer(place(sort, "Node.Name")))
            self.assertRegex(line, r"^Assets/Game/Boot\.cs:16: .*\b(Node\.Name|Boot\._Ready)\b.*\.$", sort)

    def test_a_place_without_a_line_or_a_file_is_told_all_the_same(self):
        self.assertTrue(self.found(answer(place(line=0)))[0].startswith("Assets/Game/Boot.cs: makes a name"))
        self.assertTrue(self.found(answer(place(line=0, file="")))[0].startswith("Game.dll: makes a name"))

    def test_nothing_found_is_an_empty_list(self):
        self.assertEqual(self.found(answer()), [])

    def test_an_answer_that_proves_nothing_is_never_an_empty_list(self):
        for said, words in ((dict(out=""), "cannot be read"), (dict(out=answer(place())[:-9]), "cannot be read"), (dict(out="[]"), "cannot be read"),
                            (dict(out='{"methods": 9}'), "cannot be read"), (dict(out=answer(place("something new"))), "cannot be read"),
                            (dict(out=answer(methods=0)), "nothing is proven"), (dict(out=answer(), code=1), "exit code 1"),
                            (dict(out=answer(), err="Unhandled exception"), "Unhandled exception"), (dict(code=None), "did not end within"),
                            (dict(out=answer(), dotnet=None), "dotnet not found")):
            with self.subTest(said), self.assertRaisesRegex(godot_run.Problem, words):
                self.found(**said)

    def test_a_game_that_is_not_built_is_a_problem(self):
        with mock.patch.object(godot_names.shutil, "which", return_value="dotnet"), self.assertRaisesRegex(godot_run.Problem, "the game is not built"):
            godot_names.found(self.tmp / godot_names.BUILT)

    def test_a_reader_that_is_built_ahead_is_waited_for_and_built_once(self):
        go_on, started, built = threading.Event(), threading.Event(), []

        def run(cmd, folder, limit):
            if cmd[1] != "build":
                return godot_run.Ran(0, answer(), "")
            started.set()
            go_on.wait(10)
            built.append(cmd)
            dll = folder / "out" / "bin" / "godot_names" / "debug" / "godot_names.dll"
            dll.parent.mkdir(parents=True)
            dll.touch()
            return godot_run.Ran(0, "", "")
        dll = self.tmp / "Game.dll"
        dll.touch()
        with mock.patch.object(godot_names, "_reader", None), mock.patch.object(godot_names.shutil, "which", return_value="dotnet"), \
                mock.patch.object(godot_run, "run", run):
            godot_names.build_ahead("dotnet")
            self.assertTrue(started.wait(10))
            threading.Timer(0.2, go_on.set).start()
            self.assertEqual((godot_names.found(dll), len(built)), ([], 1))

    def test_a_reader_that_does_not_build_ahead_is_named_when_it_is_needed(self):
        dll = self.tmp / "Game.dll"
        dll.touch()
        with mock.patch.object(godot_names, "_reader", None), mock.patch.object(godot_names.shutil, "which", return_value="dotnet"), \
                mock.patch.object(godot_run, "run", return_value=godot_run.Ran(1, "error CS1002: ; expected", "")):
            godot_names.build_ahead("dotnet")
            with self.assertRaisesRegex(godot_run.Problem, "does not build: error CS1002"):
                godot_names.found(dll)

    def test_a_reader_that_does_not_build_is_a_problem(self):
        for ran, words in ((godot_run.Ran(1, "error CS1002: ; expected", ""), "does not build: error CS1002"),
                           (godot_run.Ran(0, "", ""), "said nothing, ended with exit code 0, and there is no out/bin/godot_names/debug/godot_names.dll"), (godot_run.Ran(None, "", ""), "did not end within")):
            with mock.patch.object(godot_names, "_reader", None), mock.patch.object(godot_run, "run", return_value=ran), \
                    self.assertRaisesRegex(godot_run.Problem, words):
                godot_names._build_reader("dotnet")


class TierTests(TempFolder):
    """What C8 with --godot makes of it, with Godot stubbed out."""

    def tier(self, found):
        found = dict(side_effect=found) if isinstance(found, Exception) else dict(return_value=found)
        with mock.patch.object(godot_run, "version", return_value="4.8.0"), mock.patch.object(godot_run, "prepare", return_value=None) as prepare, \
                mock.patch.object(godot_run, "amiss", create=True, return_value=None), \
                mock.patch.object(godot_run, "boot_test", return_value=(True, "4/4")) as self.boot, \
                mock.patch.object(godot_names, "build_ahead", side_effect=lambda dotnet: prepare.assert_not_called()) as self.ahead, \
                mock.patch.object(godot_names, "found", **found) as self.asked, mock.patch.object(tempfile, "tempdir", str(self.tmp)):
            return checks.godot_tier(checks.Runner(TEMPLATE), "godot")

    def test_a_game_that_makes_none_goes_on_to_the_boot_test(self):
        self.assertEqual(self.tier([]), (True, "godot 4.8.0: 4/4 boot tests"))
        self.ahead.assert_called_once()  # while Godot imports, so that nobody waits for it
        (dll,), _ = self.asked.call_args
        self.assertEqual(dll.parts[-6:], (".godot", "mono", "temp", "bin", "Debug", "Game.dll"))
        self.assertEqual(dll.parents[6].parent, self.tmp, "it looked at another game than the copy that was built")

    ELSE = "; and nothing else: all of the boot test passed, 4/4"

    def test_one_place_is_a_fail_and_what_else_is_amiss_is_said_with_it(self):
        self.assertEqual(self.tier(["a.cs:1: x"]),
                         (False, "godot: 1 place makes one of Godot's names while the game runs, which can crash it: a.cs:1: x" + self.ELSE))
        self.boot.assert_called_once()

    def test_it_says_how_many_and_shows_the_first_three(self):
        ok, text = self.tier([f"a.cs:{n}: x" for n in range(1, 6)])
        self.assertFalse(ok)
        self.assertIn("5 places make one of Godot's names", text)
        self.assertTrue(text.endswith("a.cs:1: x | a.cs:2: x | a.cs:3: x | all of them: python tools/godot_names.py <game_dir>" + self.ELSE), text)

    def test_what_cannot_be_known_is_a_fail(self):
        ok, text = self.tier(godot_run.Problem("dotnet not found"))
        self.assertEqual((ok, text), (False, "godot: whether the game makes Godot's names while it runs cannot be known: dotnet not found" + self.ELSE))


class CommandTests(TempFolder):
    """The command line, without a build."""

    def main(self, **stubs):
        (self.tmp / "Game.csproj").touch()
        said = []
        with mock.patch.multiple(godot_run, copy=mock.DEFAULT, **stubs), mock.patch("builtins.print", lambda *a, **_: said.append(*a)):
            return godot_names.main([str(self.tmp)]), said

    def test_a_folder_that_is_no_game(self):
        p = subprocess.run([sys.executable, str(ROOT / "tools" / "godot_names.py"), str(self.tmp)], capture_output=True,
                           encoding="utf-8", errors="replace", timeout=60)
        self.assertEqual((p.returncode, p.stdout), (1, ""))
        self.assertTrue(p.stderr.startswith("PROBLEM: ") and "is not a Godot game of this studio" in p.stderr and p.stderr.count("\n") == 1, p.stderr)

    def test_a_game_that_does_not_build(self):
        self.assertEqual(self.main(build=lambda _: "the game does not build: error CS1002"), (1, ["PROBLEM: the game does not build: error CS1002"]))

    def test_none_and_some(self):
        with mock.patch.object(godot_names, "found", return_value=[]):
            self.assertEqual(self.main(build=lambda _: None), (0, ["None found: after the start, no code that this can see makes a name of Godot's."]))
        with mock.patch.object(godot_names, "found", return_value=["a", "b"]):
            self.assertEqual(self.main(build=lambda _: None), (1, ["a", "b", "2 found."]))


# --------------------------------------------------------------------------- the marked game
MARKS = r'''
// Each method here is called Good... or Bad..., by whether one of Godot's names is made when it runs.
// Behind a line with a finding stands of which sort it is. With BadElsewhere... it stands behind another line.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Godot;

namespace Game.Tests
{
    public partial class Marks : Node2D
    {
        private static readonly StringName Kept = "kept";
        private static readonly StringName Other = new StringName("other");
        private static readonly StringName Look = "look";
        private static readonly NodePath Below = "Below";
        private static readonly NodePath Place = new NodePath("position");
        private static readonly StringName[] Many = { "one", "two" };
        private static readonly List<StringName> Listed = new List<StringName> { "one", Kept };
        private static readonly Dictionary<StringName, int> Table = new Dictionary<StringName, int> { { "one", 1 }, { Kept, 2 } };
        private static StringName Shared { get; } = "shared";
        private static StringName Now = Kept;
        private static class Names { public static readonly StringName Deep = "deep"; }

        [Signal] public delegate void MovedEventHandler(int steps);
        [Signal] public delegate void NamedEventHandler(StringName name);
        [Export] public int Speed = 3;
        [Export] public Node Target;
        [Export] public string Title { get; set; } = "title";
        public event Action<StringName> Picked;
        public AnimationPlayer Player;
        public Wired Partner;
        public Variant Held = "text";
        private StringName _current = Kept;
        private int _count;

        // ---- what a game does all the time, with names that are kept
        public void GoodSetName() { Name = Kept; Name = Names.Deep; SetName("a text, and Godot makes the name itself"); }
        public void GoodGetNode() { GetNode(Below); GetNode<Node>(Below); GetNodeOrNull<Node>(Below); HasNode(Below); }
        public void GoodInput()
        {
            if (!InputMap.HasAction(Kept)) InputMap.AddAction(Kept);
            Input.IsActionPressed(Kept);
            Input.GetAxis(Kept, Kept);
        }
        public void GoodInputEvent()
        {
            InputEventAction e = new InputEventAction { Action = Kept };
            e.IsActionPressed(Kept);
            e.IsAction(Kept);
            e.AsText();
        }
        public void GoodGroups()
        {
            AddToGroup(Kept);
            IsInGroup(Kept);
            foreach (Node n in GetTree().GetNodesInGroup(Kept)) _count++;
        }
        public void GoodMeta() { SetMeta(Kept, 1); HasMeta(Kept); _count += GetMeta(Kept).AsInt32(); RemoveMeta(Kept); }
        public void GoodTween()
        {
            Tween t = CreateTween();
            t.TweenProperty(this, Place, Vector2.One, 0.01);
            t.TweenCallback(Callable.From(() => _count++));
            t.TweenMethod(Callable.From<float>(v => _count++), 0f, 1f, 0.01);
            t.CustomStep(1);
        }
        public void GoodAnimation() { Player.Play(Look); Player.Stop(); Player.HasAnimation(Look); Player.GetAnimation(Look); }
        public void GoodTheme()
        {
            Label l = new Label { Text = "a" };
            l.AddThemeColorOverride(Kept, Colors.Red);
            l.AddThemeFontSizeOverride(Kept, 9);
            l.Free();
        }
        public void GoodChildren()
        {
            foreach (Node n in GetChildren()) _count += n.GetIndex();
            GetParent();
            GetChild(0);
            GetViewport();
        }
        public void GoodTexts()
        {
            ProjectSettings.GetSetting("application/config/name").AsString();
            ResourceLoader.Exists("res://nothing");
            OS.HasFeature("editor");
            GD.Print("text ", 1, Kept);
            Tr(Kept);
            using FileAccess f = FileAccess.Open("res://project.godot", FileAccess.ModeFlags.Read);
            _count += f.GetLine().Length;
        }

        // ---- signals and calls by name
        public void GoodSignal() { Moved += OnMoved; EmitSignal(SignalName.Moved, 3); EmitSignalMoved(3); Moved -= OnMoved; }
        public void GoodSignalOfGodot()
        {
            Player.CachesCleared += OnCleared;
            Player.EmitSignal(AnimationMixer.SignalName.CachesCleared);
            Player.CachesCleared -= OnCleared;
        }
        public void GoodEmitName() { EmitSignal(SignalName.Named, Kept); EmitSignalNamed(Kept); }
        public void GoodCallByName()
        {
            Call(MethodName.OnMoved, 3);
            Call(Node.MethodName.GetChildCount);
            CallDeferred(MethodName.OnMoved, 3);
            Set(PropertyName.Speed, 4);
            Get(PropertyName.Speed);
        }
        public void GoodConnect()
        {
            Callable c = new Callable(this, MethodName.OnMoved);
            Connect(SignalName.Moved, c);
            EmitSignalMoved(1);
            Disconnect(SignalName.Moved, c);
        }
        public void GoodConnectText()
        {
            Callable c = Callable.From<string>(OnText);
            Player.Connect(AnimationMixer.SignalName.AnimationFinished, c);
            Player.EmitSignal(AnimationMixer.SignalName.AnimationFinished, Look);
            Player.Disconnect(AnimationMixer.SignalName.AnimationFinished, c);
        }
        public void GoodCallWithText() { Call(MethodName.OnText, Kept); }
        public void GoodEventOfTheGame() { Picked += OnPicked; Picked(Kept); Picked -= OnPicked; }
        public void GoodVariant()
        {
            Variant v = Kept;
            v = Variant.From(Kept);
            v = Variant.CreateFrom(Below);
            _count += v.AsString().Length;
        }
        private void OnMoved(int steps) { _count += steps; }
        private void OnCleared() { _count++; }
        private void OnText(string text) { _count += text.Length; }
        private void OnName(StringName name) { _count++; }
        private void OnlyForGodot(StringName name) { _count++; }
        private void OnPicked(StringName name) { _current = name; }

        // ---- names among themselves
        public void GoodCompare()
        {
            if (Kept == Other || Kept != Other || Kept.Equals(Other) || _current == Kept || Kept.IsEmpty) _count++;
            Kept.GetHashCode();
        }
        public void GoodPassOn()
        {
            OnName(Kept);
            OnPicked(Pick(true));
            _current = Many[1];
            _count += Table[Many[0]] + Listed.IndexOf(Kept);
        }
        public void GoodCallOfOther() { Partner.Used(Kept); Partner.OnText("a"); }
        public void GoodCollections()
        {
            foreach (StringName n in Many) _current = n;
            foreach (StringName n in Listed.Where(n => n != Kept)) _current = n;
            foreach (KeyValuePair<StringName, int> p in Table) _current = p.Key;
            Table.TryGetValue(Kept, out _count);
        }
        public void GoodShared() { _current = Shared; Now = Other; Now = Kept; }
        public void GoodSwitch()
        {
            switch (_current) { case "kept": _count++; break; case null: break; default: _count--; break; }
            switch (Kept.ToString()) { case "kept": _count++; break; }
        }
        public void GoodAsText()
        {
            string s = $"{Kept} {_current}" + Kept;
            _count += s.Length + ((string)Kept).Length;
            if (s == "kept") _count++;
        }
        private static StringName Pick(bool first) => first ? Kept : Other;

        // ---- a text is turned into a name
        public void BadGetNode()
        {
            GetNode(Below);
            GetNode("Below"); // text
        }
        public void BadSetName() { Name = "marks"; } // text
        public void BadInput() { Input.IsActionPressed("ui_accept"); } // text
        public void BadNew() { _current = new StringName("new"); } // text
        public void BadNewPath() { HasNode(new NodePath("Below")); } // text
        public void BadCompareWithText() { if (_current == "kept") _count++; } // text
        public void BadPassOn() { OnName("passed"); } // text
        public void BadEmit() { EmitSignal("Moved", 3); } // text
        public void BadAdd() { StringName n = Kept + "more"; } // text
        public void BadTable() { Table.TryGetValue("one", out _count); } // text
        public void BadTween() { Tween t = CreateTween(); t.TweenProperty(this, "position", Vector2.One, 0.01); t.Kill(); } // text
        public void BadField() { _current = null; _current ??= "later"; _current = Kept; } // text
        public void BadTranslate() { Tr("text"); } // text
        public void BadSwitchWhen() { switch (_current) { case var n when n == Kept: _count++; break; } } // text

        // ---- a member of Godot's gives one
        public void BadName() { GD.Print(Name); } // gives
        public void BadNameOfOther() { if (GetParent().Name == Kept) _count++; } // gives
        public void BadGetPath() { _count += GetPath().GetNameCount(); } // gives
        public void BadAnimation() { AnimatedSprite2D s = new AnimatedSprite2D(); if (s.Animation == Kept) _count++; s.Free(); } // gives
        public void BadActions() { foreach (StringName a in InputMap.GetActions()) _count++; } // gives gives
        public void BadGroups() { _current = GetGroups()[0]; _current = Kept; } // gives gives
        public void BadVariant() { Variant v = Kept; _current = v.AsStringName(); _current = Kept; } // gives
        public void BadVariantCast() { Variant v = Below; NodePath p = (NodePath)v; } // gives
        public void BadVariantAs() { Variant v = Kept; v.As<StringName>(); } // gives
        public void BadVariantObj() { Variant v = Kept; if (v.Obj is StringName n && n == Kept) _count++; } // gives

        // ---- containers of Godot's
        public void GoodGodotArray()
        {
            Godot.Collections.Array<int> a = new Godot.Collections.Array<int> { 1, 2 };
            foreach (int n in a) _count += n + a[0];
        }
        public void GoodGodotDictionary()
        {
            Godot.Collections.Dictionary d = new Godot.Collections.Dictionary { { Kept, 1 } };
            _count += d[Kept].AsInt32();
            foreach (Variant key in d.Keys) _count += key.AsString().Length;
        }
        public void BadGodotArray()
        {
            Godot.Collections.Array<StringName> a = new Godot.Collections.Array<StringName> { Kept }; // container
            _count += a[0] == Kept ? 1 : 0; // gives
        }
        public void BadGodotArrayAsList()
        {
            IList<StringName> a = new Godot.Collections.Array<StringName> { Kept }; // container
            _count += a.Count(n => n == Kept);
        }
        public void BadGodotDictionary()
        {
            Godot.Collections.Dictionary<StringName, int> d = new() { { Kept, 1 } }; // container
            foreach (StringName key in d.Keys) _count += d[key]; // gives
        }

        // ---- Godot hands one in
        public void BadEvent()
        {
            AnimationMixer.AnimationFinishedEventHandler h = name => _count++;
            Player.AnimationFinished += h; // event
            Player.EmitSignal(AnimationMixer.SignalName.AnimationFinished, Look);
            Player.AnimationFinished -= h;
        }
        public void BadEventOfTheGame()
        {
            Named += OnName; // event
            EmitSignal(SignalName.Named, Kept);
            Named -= OnName;
        }
        public void BadConnect()
        {
            Callable c = Callable.From<StringName>(OnName); // event
            Connect(SignalName.Named, c);
            EmitSignal(SignalName.Named, Kept);
            Disconnect(SignalName.Named, c);
        }
        public void BadConnectByName()
        {
            Callable c = new Callable(this, MethodName.OnName); // called
            Connect(SignalName.Named, c);
            EmitSignalNamed(Kept);
            Disconnect(SignalName.Named, c);
        }
        public void BadCallByName() { Call(MethodName.OnName, Kept); } // called
        public void BadCallOfUnused() { Call(MethodName.OnlyForGodot, Kept); } // called
        public void BadSetByName() { Set(PropertyName.GoodProperty, Kept); } // called

        // ---- the shapes that the compiler gives to code
        public void GoodLambda() { Func<StringName> f = () => Kept; Func<StringName, bool> g = n => n == f(); if (g(Kept)) _count++; }
        public void BadLambda() { Func<StringName> f = () => "lambda"; f(); } // text
        public void BadLambdaThatHolds() { int n = _count; Func<int, NodePath> f = i => new NodePath("a" + (i + n)); f(1); } // text
        public void GoodMethodGroup() { Func<bool, StringName> f = Pick; f(true); Action<StringName> g = OnName; g(Kept); }
        public void BadMethodGroup() { Func<NodePath> f = GetPath; f(); } // gives
        public async Task GoodAsync() { await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame); _current = Kept; }
        public async Task BadAsync()
        {
            await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
            GetNode("Below"); // text
        }
        public async Task BadAsyncLambda()
        {
            Func<Task> f = async () =>
            {
                await Task.Yield();
                _current = "yield"; // text
            };
            await f();
            _current = Kept;
        }
        public IEnumerable<StringName> GoodIterator() { yield return Kept; foreach (StringName n in Many) yield return n; }
        public IEnumerable<StringName> BadIterator() { yield return Kept; yield return "iterated"; } // text
        public void GoodLocal() { StringName Local(StringName n) => n; Local(Kept); static StringName Still() => Other; Still(); }
        public void BadLocal()
        {
            Local("local");
            StringName Local(string n) => n; // text
        }
        public StringName GoodProperty { get => _current; set => _current = value ?? Kept; }
        public StringName BadProperty { get => "got"; } // text
        public StringName BadSetter { get => _current; set => _current = value == "set" ? Kept : value; } // text
        public void GoodSwitchText()  // the compiler makes a search in a tree of this one
        {
            switch ((string)Kept) { case "a": case "b": case "c": case "d": case "e": case "f": case "g": case "h": _count++; break; }
        }
        public void BadSwitch()
        {
            switch (_count)
            {
                case 1: _count++; break;
                case 2: _count--; break;
                case 3: _count = 0; break;
                default: _current = "default"; break; // text
            }
            _current = Kept;
        }
        public void BadInterpolation() { GetNodeOrNull($"Below{_count}"); } // text
        public void BadCatch()
        {
            try { throw new InvalidOperationException(); }
            catch (InvalidOperationException) when (_count >= 0) { _current = "caught"; } // text
            finally { _current = Kept; }
        }

        // ---- structs, generic classes, partial classes
        public void GoodStruct() { Pair p = new Pair { A = Kept }; if (p.Same(Kept)) _count++; }
        public void BadElsewhereStruct() { new Pair().Fill(); }
        public void GoodGeneric() { new Box<int>().Get(Held); Read<int>(1); new Box<StringName>().Keep(Kept); }
        public async Task GoodGenericAsync()
        {
            await Later<int>(1);
            foreach (string s in Each<string>("a")) _count += Wrap<int>(1).Count;
        }
        private static T Read<[MustBeVariant] T>(Variant v) => v.As<T>();
        private static async Task<T> Later<[MustBeVariant] T>(Variant v) { await Task.Yield(); return v.As<T>(); }
        private static IEnumerable<T> Each<[MustBeVariant] T>(Variant v) { yield return v.As<T>(); }
        private static Godot.Collections.Array<T> Wrap<[MustBeVariant] T>(T one) => new Godot.Collections.Array<T> { one };

        // ---- what a static constructor makes is kept, but not everything is safe there
        public void GoodStatic()
        {
            _current = Kinds.First;
            _current = Kinds.Second;
            _current = Kinds.ByText["third"];
            _count += Kinds.Actions.Count + Kinds.ByText.Count;
        }
        public void BadElsewhereHandler()
        {
            Connect(SignalName.Named, Kinds.Handler);
            EmitSignalNamed(Kept);
            Disconnect(SignalName.Named, Kinds.Handler);
        }
        public void BadElsewhereArray() { _count += Kinds.All.Count(n => n == Kept); }
    }

    public struct Pair
    {
        public StringName A;
        public bool Same(StringName other) => A == other;
        public void Fill() { A = "filled"; } // text
    }

    public class Box<[MustBeVariant] T>
    {
        private static readonly StringName Inside = "inside";
        private T _value;
        public StringName Keep(T value) { _value = value; return Inside; }
        public T Get(Variant from) => from.As<T>();
    }


    public static class Kinds
    {
        public static readonly StringName First = "first", Second = Known("second", 2);
        public static StringName Loose = "loose"; // loose
        public static StringName Property { get; set; } = "property"; // loose
        public static StringName Same = First;
        public static readonly Callable Handler = Callable.From<StringName>(n => { }); // event
        public static readonly Godot.Collections.Array<StringName> All = new Godot.Collections.Array<StringName> { First }; // container
        public static readonly List<StringName> Actions = InputMap.GetActions().ToList();
        public static readonly IReadOnlyList<StringName> Listed = InputMap.GetActions(); // container
        public static readonly StringName[] Slots = Enumerable.Range(1, 3).Select(i => new StringName($"slot_{i}")).ToArray(); // later
        public static readonly StringName[] Looped = new StringName[3];
        public static readonly Dictionary<string, StringName> ByText = new() { { "first", First }, { "third", "third" } };
        static Kinds() { ByText["fourth"] = "fourth"; for (int i = 0; i < Looped.Length; i++) Looped[i] = $"loop_{i}"; }
        private static StringName Known(StringName name, int number)
        {
            if (!InputMap.HasAction(name)) InputMap.AddAction(name, number);
            return name;
        }
    }

    public partial class Asked : Node
    {
        private static readonly StringName Kept = "kept";
        public override Variant _Get(StringName property) => property == Kept ? 1 : default; // override
        public override void _Ready() { }
    }

    public partial class Wired : Node  // CountNames.cs lets a scene connect a signal to it
    {
        private static readonly StringName Jump = Action("jump");
        public int Count;
        private static StringName Action(StringName name)
        {
            if (!InputMap.HasAction(name)) InputMap.AddAction(name);
            return name;
        }
        public bool Jumps() => Input.IsActionPressed(Jump);
        public void OnFinished(StringName name) { Count++; } // called
        public void OnText(string name) { Count++; }
        public void OnGroup(StringName name) { if (Count++ < 0) OnGroup(name); } // called
        public async void OnLater(StringName name) { Count++; await Task.Yield(); } // called
        public void OnList(List<StringName> names) { Count += names.Count; }  // these two Godot does not know
        public void OnEach(Action<StringName> then) { Count++; }
        public void Used(StringName name) { Count++; }
    }

    public partial class Exported : Node
    {
        [Export] public NodePath Path; // export
        [Export] public Godot.Collections.Array<StringName> Names { get; set; } // export
        [Export] public Node Other;
    }
}
'''

MORE = r'''
using Godot;

namespace Game.Tests
{
    public partial class Marks
    {
        public void GoodInOtherFile() { _current = Kept; }
        public void BadInOtherFile() { HasNode("Below"); } // text
#line 1 "x/.godot/mono/temp/obj/a.cs"
        public void BadElsewhereByLine() { HasNode("Below"); }
#line default
    }
}
'''
BY_LINE = ("Assets/Tests/x/.godot/mono/temp/obj/a.cs", 1, "text")  # a file of the generator's, says that #line. It is none

COUNT = r'''
// Runs every Good... and Bad... method of Marks in the real engine, and counts the names that GodotSharp makes meanwhile.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Threading.Tasks;
using Godot;

namespace Game.Tests
{
    public sealed partial class CountNames : SceneTree
    {
        private static readonly StringName MarksName = "Marks";
        private static readonly StringName BelowName = "Below";
        private static readonly StringName LookName = "look";
        private static readonly StringName NoLibrary = "";
        private static readonly StringName OnFinishedName = "OnFinished";
        private static readonly NodePath BelowPath = "Below";
        private readonly HashSet<object> _seen = new HashSet<object>(ReferenceEqualityComparer.Instance);
        private IDictionary _made;

        public override void _Initialize() { _ = Count(); }

        // GodotSharp keeps a list of what it has to free at the end. Each name is in it from when it is made.
        private int News()
        {
            int news = 0;
            foreach (object weak in _made.Keys)
            {
                object[] target = { null };
                if (!(bool)weak.GetType().GetMethod("TryGetTarget").Invoke(weak, target)) continue;
                if (target[0] is StringName or NodePath && _seen.Add(target[0])) news++;
            }
            return news;
        }

        // Between these two .NET clears nothing away. A name that is let go at once could be gone before it is counted: on a Mac one was.
        private void Begin()
        {
            News();
            if (!GC.TryStartNoGCRegion(64000000)) throw new InvalidOperationException("there is no room to count in");
        }

        private int End()
        {
            int news = News();
            GC.EndNoGCRegion();  // it throws when something was cleared away all the same
            return news;
        }

        private async Task Count()
        {
            try
            {
                Type tracker = typeof(GodotObject).Assembly.GetType("Godot.DisposablesTracker");
                _made = (IDictionary)tracker.GetProperty("OtherInstances", BindingFlags.Static | BindingFlags.NonPublic | BindingFlags.Public).GetValue(null);
                Marks marks = new Marks();
                marks.Name = MarksName;
                Root.AddChild(marks);
                Node below = new Node();
                below.Name = BelowName;
                marks.AddChild(below);
                marks.Player = new AnimationPlayer();
                marks.AddChild(marks.Player);
                marks.Partner = new Wired();
                marks.AddChild(marks.Partner);
                AnimationLibrary library = new AnimationLibrary();
                library.AddAnimation(LookName, new Animation());
                marks.Player.AddAnimationLibrary(NoLibrary, library);
                await ToSignal(this, SignalName.ProcessFrame);
                foreach (MethodInfo m in typeof(Marks).GetMethods(BindingFlags.Instance | BindingFlags.Public | BindingFlags.DeclaredOnly))
                {
                    string name = m.Name.Replace("get_", "").Replace("set_", "");
                    if (!name.StartsWith("Good") && !name.StartsWith("Bad")) continue;
                    object[] given = m.GetParameters().Select(p => (object)LookName).ToArray();
                    m.Invoke(marks, given);  // once before, for the classes and static fields that are made at the first use
                    await ToSignal(this, SignalName.ProcessFrame);
                    Begin();
                    object result = m.Invoke(marks, given);
                    if (result is Task task) await task;
                    else if (result is IEnumerable many and not string) foreach (object _ in many) { }
                    GD.Print("MARK ", m.Name, " ", End());
                }
                Asked asked = new Asked();
                Exported exported = new Exported();
                exported.Path = BelowPath;
                PackedScene scene = new PackedScene();
                scene.Pack(exported);
                Begin();
                asked.Get(LookName);
                GD.Print("MARK Asked._Get ", End());
                Begin();
                Node copy = scene.Instantiate();
                GD.Print("MARK Exported.Path ", End());
                Wired wired = new Wired();
                AnimationPlayer player = new AnimationPlayer();
                wired.AddChild(player);
                player.Owner = wired;
                player.Connect(AnimationMixer.SignalName.AnimationFinished, new Callable(wired, OnFinishedName), (uint)GodotObject.ConnectFlags.Persist);
                PackedScene connected = new PackedScene();
                connected.Pack(wired);
                Wired inScene = connected.Instantiate<Wired>();
                inScene.GetChild(0).EmitSignal(AnimationMixer.SignalName.AnimationFinished, LookName);
                Begin();
                inScene.GetChild(0).EmitSignal(AnimationMixer.SignalName.AnimationFinished, LookName);
                GD.Print("MARK Wired.OnFinished ", End());
                if (inScene.Count != 2) throw new InvalidOperationException("the scene did not connect the signal");
                foreach (Node node in new Node[] { marks, asked, exported, copy, wired, inScene }) node.Free();
                // What no game can help: Godot's generated code makes names each time a class is loaded.
                new Known().Free();
                Begin();
                new Known().Free();
                int alone = End();
                Known stays = new Known();
                Begin();
                new Known().Free();
                GD.Print("LOADED ", alone, " ", End());
                stays.Free();
                GD.Print("DONE");
                Quit(0);
            }
            catch (Exception e)
            {
                GD.PushError(e.ToString());
                Quit(1);
            }
        }
    }

    public partial class Known : Node
    {
        public int Number;
        public Node Other;
        public void Take(int one, string two) { }
    }
}
'''

FILES = {"Assets/Tests/Marks.cs": MARKS.lstrip("\n"), "Assets/Tests/MarksMore.cs": MORE.lstrip("\n"), "Assets/Tests/CountNames.cs": COUNT.lstrip("\n")}


def marks():
    """[(file, line, sort)]: what must be found in FILES, from the words that stand behind the lines."""
    found = []
    for file, text in FILES.items():
        for number, line in enumerate(text.split("\n"), 1):
            behind = line.rpartition("// ")[2].split() if "// " in line else []
            if behind and set(behind) <= set(godot_names.WORDS):
                found += [(file, number, sort) for sort in behind]
    return sorted(found)


def read(lines):
    """[(file, line, sort)] of what `found` says. Which sort it is shows in the words."""
    sorts = {sort: re.escape(words).replace(r"\{what\}", ".+").replace(r"\{where\}", ".+") for sort, words in godot_names.WORDS.items()}
    found = []
    for line in lines:
        file, number, words = re.fullmatch(r"(.+?):(\d+): (.+)", line).groups()
        sort, = (sort for sort, pattern in sorts.items() if re.fullmatch(pattern, words))
        found.append((file, int(number), sort))
    return sorted(found)


def keep_names(game):
    """Put the names that Boot.cs of the template gives its nodes into fields, where they are not in fields yet."""
    boot = game / "Assets" / "Game" / "Boot.cs"
    text = boot.read_text(encoding="utf-8")
    loose = re.findall(r'(\w+)\.Name = ("\w+");', text)
    for node, name in loose:
        text = text.replace(f"{node}.Name = {name};", f"{node}.Name = Name_{node};")
    fields = "".join(f"private static readonly StringName Name_{node} = {name};\n        " for node, name in loose)
    boot.write_text(text.replace("public override void _Ready()", fields + "public override void _Ready()", 1), encoding="utf-8", newline="\n")


class MarksTests(unittest.TestCase):
    def test_the_names_of_the_methods_and_the_marks_in_them_agree(self):
        # What the engine counts is held against the names, and what is found against the marks.
        marked, has_marks = {mark[:2] for mark in marks()}, {None: False}
        for file, text in FILES.items():
            member = None
            for number, line in enumerate(text.split("\n"), 1):
                if re.match(r" {8}[^ {}]", line):  # a member of a class begins here
                    named = re.search(r"\b(?:Good|Bad)\w+", line.partition("(")[0])
                    member = named[0] if named else None
                    has_marks.setdefault(member, False)
                has_marks[member] |= (file, number) in marked
        del has_marks[None]
        self.assertGreater(len(has_marks), 80)
        for member, found in has_marks.items():
            self.assertEqual(found, member.startswith("Bad") and "Elsewhere" not in member, member)


@unittest.skipUnless(DOTNET, "dotnet is not installed")
class BuiltTests(TempFolder):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        work = Path(tempfile.mkdtemp(prefix="marked game "))  # with a blank in its name
        cls.addClassCleanup(shutil.rmtree, work, True)
        cls.game = work / "game"
        godot_run.copy(TEMPLATE, cls.game)
        keep_names(cls.game)
        for name, text in FILES.items():
            (cls.game / name).write_text(text, encoding="utf-8", newline="\n")
        problem = godot_run.build(cls.game)
        if problem:
            raise AssertionError(problem)
        cls.dll = cls.game / godot_names.BUILT

    def test_what_is_found_is_what_is_marked(self):
        # Also that nothing is found in the template itself, and in the code that Godot's generator writes for it.
        lines = godot_names.found(self.dll)
        self.assertEqual(read(lines), sorted([*marks(), BY_LINE]), "\n".join(lines))

    def test_the_words_name_the_member_and_the_method(self):
        said = "\n".join(godot_names.found(self.dll))
        for words in ('makes a name each time it runs (Marks.BadGetNode). Keep it in a "static readonly NodePath" field.',
                      f"makes a name each time it runs (Marks.BadAsyncLambda). {KEPT}", f"makes a name each time it runs (Pair.Fill). {KEPT}",
                      "Node.Name can give a new name each time (Marks.BadNameOfOther).", "InputMap.GetActions can give",
                      "foreach over Array<StringName> can give",
                      "Variant.As<StringName> can give", "a Variant turned into a NodePath can give", "Dictionary<StringName, Int32>.Keys can give",
                      "AnimationMixer.AnimationFinished hands in a new name at each call (Marks.BadEvent).", "Marks.Named hands in",
                      "Godot hands Marks.OnName a new name at each call (Marks.BadCallByName).", "Godot hands Asked._Get a new name",
                      "Godot hands Wired.OnFinished a new name at each call (no code of the game calls it).",
                      "Kinds.Listed: Godot's own containers give a new name",
                      "Godot makes a new name for Exported.Path in each node.", "Kinds.Loose can be given another name"):
            self.assertIn(words, said)

    @unittest.skipUnless(GODOT, "there is no Godot here")
    def test_the_marks_are_true_in_the_real_engine(self):
        ran = godot_run.windowless(GODOT, self.game, "--script", "res://Assets/Tests/CountNames.cs", timeout=120, log=self.tmp / "godot.log")
        self.assertIsNone(godot_run.verdict(ran, "counting"), ran.out[-2000:])
        made = {}
        for name, count in re.findall(r"^MARK (?:[gs]et_)?(\S+) (\d+)$", ran.out, re.M):
            made[name] = made.get(name, 0) + int(count)
        named = set(re.findall(r"public [^={(]*\b((?:Good|Bad)\w+)", MARKS + MORE)) | {"Asked._Get", "Exported.Path", "Wired.OnFinished"}
        self.assertEqual(set(made), named, "a method was not run")
        self.assertEqual({name for name in made if made[name]}, {name for name in named if not name.startswith("Good")})
        # The limit that the head of godot_names.py tells of: for the class Known two parameters and a field with a node, and
        # nothing while another node of that class is there.
        self.assertRegex(ran.out, r"(?m)^LOADED 3 0$")

    def test_the_command_on_a_small_game(self):
        game = self.tmp / "my game"
        (game / "Assets" / "Game").mkdir(parents=True)
        shutil.copy(TEMPLATE / "Game.csproj", game)
        (game / "Assets" / "Game" / "Boot.cs").write_text(
            "using Godot;\nnamespace Game.Runtime\n{\n    public partial class Boot : Node\n    {\n"
            '        public override void _Ready()\n        {\n            Name = "Boot";\n        }\n    }\n}\n', encoding="utf-8")
        before = sorted(game.rglob("*"))
        p = subprocess.run([sys.executable, str(ROOT / "tools" / "godot_names.py"), str(game)], capture_output=True,
                           encoding="utf-8", errors="replace", timeout=300)
        self.assertEqual((p.stdout, p.stderr, p.returncode), (f"Assets/Game/Boot.cs:8: makes a name each time it runs (Boot._Ready). {KEPT}\n1 found.\n", "", 1))
        self.assertEqual(sorted(game.rglob("*")), before, "it left something in the game")

    def test_files_around_it_do_not_change_it_and_two_at_once_do_not_disturb_each_other(self):
        tools, temp, person = self.tmp / "my tools", self.tmp / "my temp", self.tmp / "my data"
        shutil.copytree(ROOT / "tools", tools)
        temp.mkdir()
        person.mkdir()  # .NET takes no other when it is not there
        stop = '<Project><Target Name="Stop" BeforeTargets="BeforeBuild"><Error Text="this file was read" /></Target></Project>'
        for file in (self.tmp / "Directory.Build.targets", tools / "godot_names.csproj.user", tools / "Directory.Build.props"):
            file.write_text(stop, encoding="utf-8")
        ask = "import sys; sys.path.insert(0, sys.argv[1]); import godot_names; print('\\n'.join(godot_names.found(sys.argv[2])))"
        env = dict(os.environ, Configuration="Release", TMPDIR=str(temp), TEMP=str(temp), TMP=str(temp), XDG_DATA_HOME=str(person))
        both = [subprocess.Popen([sys.executable, "-c", ask, str(tools), str(self.dll)], env=env, encoding="utf-8", errors="replace",
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(2)]
        for p in both:
            self.addCleanup(p.kill)
        for out, err in [p.communicate(timeout=300) for p in both]:
            self.assertEqual(err, "")
            self.assertEqual(read(out.splitlines()), sorted([*marks(), BY_LINE]))
        if os.name != "nt":  # there, whatever looks at new files can hold one for a moment, and its folder then stays
            self.assertEqual([p.name for p in temp.iterdir() if p.name.startswith("studio-")], [], "a temporary folder was left behind")
        # There `dotnet run <file>` and `dotnet build <file>` keep a folder for each path. On Windows it is the temporary one.
        self.assertEqual(list(self.tmp.rglob("runfile")), [], "it left something in the person's own folder")

    def test_a_build_that_cannot_be_read_is_a_problem(self):
        built = self.dll.parent

        def without(name):
            (self.at / name).unlink()

        def other(name, by):
            shutil.copy(by, self.at / name)

        def half(name):
            (self.at / name).write_bytes((self.at / name).read_bytes()[:20000])
        for n, (break_it, words) in enumerate((
                (lambda: without("Game.pdb"), "Game.dll cannot be read"), (lambda: without("GodotSharp.dll"), "Game.dll cannot be read"),
                (lambda: other("GodotSharp.dll", built / "GodotSharpEditor.dll"), "Game.dll cannot be read"),
                (lambda: half("Game.dll"), "Game.dll cannot be read"), (lambda: half("Game.pdb"), "Game.dll cannot be read"),
                (lambda: half("GodotSharp.dll"), "Game.dll cannot be read"), (lambda: (self.at / "Game.dll").write_text("no"), "Game.dll cannot be read"))):
            self.at = self.tmp / str(n)
            self.at.mkdir()
            for name in ("Game.dll", "Game.pdb", "GodotSharp.dll"):
                shutil.copy(built / name, self.at)
            if n == 0:
                self.assertTrue(godot_names.found(self.at / "Game.dll"), "these three files are not enough")
            break_it()
            with self.subTest(words), self.assertRaisesRegex(godot_run.Problem, words):
                godot_names.found(self.at / "Game.dll")


if __name__ == "__main__":
    unittest.main()
