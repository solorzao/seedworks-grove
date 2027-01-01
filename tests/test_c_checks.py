"""Tests for tools/checks.py and the Godot template's Sim layer.

Controls: C7 (static gate), C8 (boot smoke), C9 (determinism).
Every test works on a temp COPY of templates/godot-game and uses a temp
STUDIO_ROOT / STUDIO_EVENTS, so neither the template nor the real log is touched.
Skipped when dotnet is not installed.
"""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
CHECKS = ROOT / "tools" / "checks.py"
TEMPLATE = ROOT / "templates" / "godot-game"

sys.path.insert(0, str(ROOT / "tools"))
import checks  # noqa: E402
import records  # noqa: E402


# Patterns of these tests' own: they show that a type's name is found however the code around it is written.
TYPES = [(r"\b(?:class|struct|record|interface|enum|delegate)\s+Assert\b", "type Assert"),
         (r"\b(?:class|struct|record|interface|enum)\s*#", "a type that a symbol gives its name")]


def _bytes(path):
    try:
        return path.read_bytes()
    except OSError:  # the program ended meanwhile
        return b""


class LintTests(unittest.TestCase):
    """Pure-Python lint behaviour; needs no dotnet."""

    def lint(self, code, patterns=checks.FORBIDDEN, encoding="utf-8"):
        return checks.lint_file(self.file(code, encoding), patterns)

    def file(self, code, encoding="utf-8"):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        f = d / "X.cs"
        f.write_text(code, encoding=encoding)
        return f

    def template_game(self):
        """A copy of the template, for a check that builds nothing."""
        game = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, game, True)
        shutil.copytree(TEMPLATE, game, ignore=shutil.ignore_patterns("bin", "obj"), dirs_exist_ok=True)
        runner = checks.Runner(game)
        runner.dotnet = None
        return runner

    def test_ignores_comments_and_strings(self):
        code = '// uses float and System.Random\n/* DateTime\n Thread */\nstring s = "float DateTime";\nstring v = @"a ""Task"" b";\nint x = 1; // double\n'
        self.assertEqual(self.lint(code), [])

    def test_flags_real_code(self):
        for bad in ("float x;", "var r = new System.Random(1);", "using Godot;", "using GodotSharp;", "global::Godot.GD.Print(1);", "var t = DateTime.Now;", "double d;"):
            self.assertTrue(self.lint(bad + "\n"), bad)

    def test_flags_every_way_to_name_environment(self):
        # Environment.Exit(0) in the simulation ends the test program with exit code 0 before a test has run.
        for bad in ("System.Environment.Exit(0);", "using static System.Environment;", "using E = System.Environment;",
                    "using static\n    System.Environment;", "System.Environment\n    .Exit(0);",
                    "namespace A { using static Environment; }", "namespace A { using E = Environment; }", "using static global::System.Environment;",
                    "var t = typeof(System.Environment);"):
            self.assertEqual([p.split(": ", 1)[1] for p in self.lint(bad + "\n")], ["Environment"], bad)

    def test_flags_other_programs_native_calls_and_the_tests_own_names(self):
        for bad, label in (("var p = System.Diagnostics.Process.GetCurrentProcess();", "System.Diagnostics"),
                           ("[DllImport(name)] static extern void Stop();", "DllImport"),
                           ("NativeLibrary.GetExport(kernel, name);", "native code"), ("Marshal.GetDelegateForFunctionPointer(at, type);", "native code"),
                           ("Microsoft.VisualBasic.CompilerServices.ProjectData.EndApp();", "a Microsoft namespace"),
                           ("using M = Microsoft;", "a Microsoft namespace"), ("using Microsoft.Win32.SafeHandles;", "a Microsoft namespace"),
                           ("RandomNumberGenerator.GetInt32(6);", "RandomNumberGenerator"), ("var t = new System.Timers.Timer(10);", "System.Timers"),
                           ("namespace SimTests { class Exception { } }", "SimTests"), ("namespace SimTests.More { }", "SimTests"),
                           ("namespace @SimTests { }", "SimTests"), ("var list = typeof(SimTests.Tests).GetField(name);", "SimTests"),
                           ("System.Console.WriteLine(1);", "Console"), ("Console.Out.Write(x);", "Console"), ("using static System.Console;", "Console"),
                           ("using C = System.Console;", "Console"), ("AppDomain.CurrentDomain.ProcessExit += Say;", "AppDomain")):
            self.assertEqual([p.split(": ", 1)[1] for p in self.lint(bad + "\n")], [label], bad)

    def test_a_short_name_of_ones_own_hides_nothing(self):
        # Inside a namespace a short name may lead to another one: using S = System; namespace A { using C = S.Console; }
        for bad, label in (("namespace A { using C = Console; }", "Console"), ("namespace A { using C = S.Console; }", "Console"),
                           ("using G = System.Guid;", "Guid.NewGuid"), ("using static System.Guid;", "Guid.NewGuid"),
                           ("using R = System.Random;", "System.Random"), ("namespace A { using R = Random; }", "System.Random"),
                           ("using S = System;", "System under another name"), ("using S = global::System;", "System under another name"),
                           ("using @S\n  = @System ;", "System under another name"), ("namespace System { }", "System under another name"),
                           ("namespace System.More { using Diagnostics; }", "System under another name"),
                           ("using T = System.Threading;", "System.Threading"), ("using D = System.Diagnostics;", "System.Diagnostics")):
            self.assertEqual([p.split(": ", 1)[1] for p in self.lint(bad + "\n")], [label], bad)

    def test_flags_every_way_to_print_and_to_read_but_not_a_console_in_a_ship(self):
        for member in ("Write(x)", "WriteLine()", "Out", "Error", "In", "SetOut(w)", "SetError(w)", "SetIn(r)", "OpenStandardOutput()",
                       "OpenStandardError()", "OpenStandardInput()", "Read()", "ReadLine()", "ReadKey()"):
            self.assertEqual(self.lint("Console . %s;\n" % member), ["X.cs:1: Console"], member)
        for good in ("Console.OpenDoor(2);", "if (Console.Ready > 1) { }", "Console.Settings.Reset();", "bridge.Console.Outputs[0] = 1;", "Console.Insert(coin);",
                     "public Console Console { get; } = new Console();"):
            self.assertEqual(self.lint(good + "\n"), [], good)

    def test_the_helper_that_records_need_in_an_older_csharp_is_let_through_and_nothing_beside_it(self):
        # Without a type of this name an older compiler refuses record and init (CS0518). dotnet has one of its own.
        name = "namespace System.Runtime.CompilerServices"
        for good in (name + " { internal static class IsExternalInit { } }", name + "\n{\n    // for records\n    public sealed class IsExternalInit {}\n}",
                     name + " { using System.ComponentModel; [EditorBrowsable(EditorBrowsableState.Never)] internal static class IsExternalInit { } }"):
            self.assertEqual(self.lint(good + "\n"), [], good)
        for bad in (name + " { using Diagnostics; class A { } }", name + " { class IsExternalInit { void F() { } } }", "namespace System.Runtime { class IsExternalInit { } }",
                    name + " { class IsExternalInit { } class B { } }"):
            self.assertEqual([p.split(": ", 1)[1] for p in self.lint(bad + "\n")], ["System under another name"], bad)

    def test_flags_what_one_build_runs_and_another_leaves_out(self):
        # The compiler drops the calls of Debug.Assert, and of every method marked [Conditional], where its symbol is not defined.
        for bad in ("using System.Diagnostics;", '[System.Diagnostics.Conditional("DEBUG")] void F() { }', "System.Diagnostics.Debug.Assert(++n > 0);",
                    "using If = System.Diagnostics.ConditionalAttribute;", "using System . Diagnostics;"):
            self.assertEqual([p.split(": ", 1)[1] for p in self.lint(bad + "\n")], ["System.Diagnostics"], bad)
        self.assertEqual(self.lint("using System.Diagnostics.CodeAnalysis;\nbool Try([NotNullWhen(true)] out Row row);\n"), [])

    def test_flags_random_however_it_is_made(self):
        for bad in ("Random r = new();", "private readonly Random _rng = new(42);", "new Random { };", "Random.Shared.Next();", "int Roll(Random r) { }",
                    "static Random Dice { get; } = new();", "Random Make() => new();", "new Random(1);"):
            self.assertEqual([p.split(": ", 1)[1] for p in self.lint(bad + "\n")], ["System.Random"], bad)
        for good in ("enum Order { Fixed, Random, Bag }", "enum Order { Random = 1 }", "if (order == Order.Random) { }", "int Random(int max) { }",
                     "Rng Random { get; }", "var x = Random.Next(5);", "case Order.Random when full:", "case Random when full:", "Order.Random is it;"):
            self.assertEqual(self.lint(good + "\n"), [], good)

    def test_flags_a_float_that_nobody_calls_by_name(self):
        point = "floating point number"
        for bad, label in (("return (int)(x * 0.5);", point), ("var h = 1f / 2;", point), ("var h = 2D;", point), ("var h = .5;", point), ("var h = 1e-3;", point),
                           ("var h = 1_000.5f;", point), ("F(3.0);", point), ("var s = $\"{x * 1.5:0.0}\";", point), ("System.Single s = 1;", "float"), ("System.Double d = 1;", "double"),
                           ("Single Half(int x) { }", "float"), ("Double d;", "double"),
                           ("(int)Math.Sqrt(x);", "Math in floating point"), ("System.Math.Sin(a * Math.PI);", "Math in floating point"),
                           ("Math . Atan2(y, x);", "Math in floating point"), ("MathF.Abs(x);", "Math in floating point"),
                           ("using System.Numerics;", "System.Numerics"), ("var v = new System.Numerics.Vector2(1, 2);", "System.Numerics")):
            self.assertEqual([p.split(": ", 1)[1] for p in self.lint(bad + "\n")], [label], bad)
        for good in ("var a = xs[0..5];", "var b = xs[^3..];", "5.ToString();", "0x1F + 0x1e5 + 0xD;", "var m = 1.5m + 2M;", "int a1f = 1;", "x1.Y2();",
                     "Math.Max(1, 2) + Math.Abs(x) + Math.Min(a, b) + Math.Clamp(x, 0, 9);", "1_000_000L;", "enum Clear { Single, Double }", "case Clear.Double when back:", "row.Item1.Log();",
                     "using Big = System.Numerics.BigInteger;", '"0.5";', "// 0.5"):
            self.assertEqual(self.lint(good + "\n"), [], good)

    def test_a_name_is_read_as_the_compiler_reads_it_however_it_is_spelled(self):
        for bad, label in (("new System.@Random(1);", "System.Random"), ("System.Environ\\u006dent.Exit(0);", "Environment"),
                           ("using static System.@Environment;", "Environment"), ("Date\\U00000054ime t;", "DateTime"),
                           # the compiler passes over an invisible sign in a name, also over one that is spelled out
                           ("Environ\u200dment.Exit(0);", "Environment"), ("Environ\u00adment.Exit(0);", "Environment"),
                           ("flo\u200bat.Parse(s); Date\ufeffTime t;", "DateTime"), ("Environ\\u200Dment.Exit(0);", "Environment")):
            self.assertIn("X.cs:1: " + label, self.lint(bad + "\n"), ascii(bad))
        # ^Z is a blank to it, and so is a byte order mark that does not follow a name
        for bad, label in (("System\x1a.Environment\x1a.ProcessorCount;", "Environment"), ("using\x1aE = System.Environment;", "Environment"),
                           ("System\ufeff.\ufeffEnvironment.Exit(0);", "Environment"), ("Environ\u200b\ufeff\ufeffment.Exit(0);", "Environment")):
            self.assertIn("X.cs:1: " + label, self.lint(bad + "\n"), ascii(bad))
        self.assertEqual(len(self.lint("a = b /\ufeff* c; float d;\n")), 1)
        for good in ("int @event = 3; Tell(@this);", 'var s = "System.Rand\\u006fm";', "var c = '\\u0041'; // Environ\\u006dent.Exit"):
            self.assertEqual(self.lint(good + "\n"), [], good)

    def test_a_game_may_use_these_words_for_its_own_things(self):
        for good in ("var e = world.Environment;", "Environment = next;", "void Process(Input i) { Process(i); }", "row.Process();",
                     "Process.Start(order);", "var lap = new Stopwatch(tick);", "using Game.Sim.Diagnostics;",
                     "namespace Game.Sim { }", "using (var e = Open()) { }", "enum Part { Environment, Process }",
                     "using Game.Sim.Environment;", "using System;\nusing Game.Sim.Environment;", '[assembly: InternalsVisibleTo("SimTests")]',
                     "class Console { }", "console.Open();", "enum Rank { Marshal, General }", "Marshal.Attack(row);", "var c = new Console(room);", "\u00c9t\u00e9 season;"):
            self.assertEqual(self.lint(good + "\n"), [], good)

    def test_finds_a_type_outside_any_namespace(self):
        for bad, label in (("class A { }", "class"), ("public readonly struct KeyValuePair<K, V> { }", "struct"), ("enum E { X }", "enum"),
                           ("interface I { }", "interface"), ("delegate void D();", "delegate"), ("record R(int X);", "record")):
            self.assertEqual(checks.outside_namespace(self.file(bad + "\n")), ["X.cs:1: " + label], bad)
            self.assertEqual(checks.outside_namespace(self.file("using System;\nnamespace A\n{\n" + bad + "\n}\n")), [], bad)
        self.assertEqual(checks.outside_namespace(self.file('namespace A { class B { string s = $"}}{1}}}"; char c = \'}\'; } /* } */ class C { } }\n'
                                                            "// class D\nstruct E { }\n")), ["X.cs:3: struct"])

    def test_finds_code_that_depends_on_a_symbol(self):
        # The tests are built without Godot's symbols. And what the compiler leaves out opens no comment, so this hid the float:
        hidden = "namespace A\n{\n#if NEVER\n/*\n#endif\n    class B { float x; }\n#if NEVER\n*/\n#endif\n}\n"
        self.assertEqual(self.lint(hidden), ["X.cs:6: float"])
        self.assertEqual(checks.conditional(self.file(hidden)), ["X.cs:3: #if", "X.cs:5: #endif", "X.cs:7: #if", "X.cs:9: #endif"])
        for bad, word in (("#define FAST", "#define"), ("  #  if A", "#if"), ("\u3000#\u00a0elif B", "#elif"), ("int a;\n\t#else", "#else"), ("#undef A", "#undef"),
                          ("int a;\n\ufeff#if A", "#if"), ("\x1a#\x1aif A", "#if"), ("#\ufeffendif", "#endif"), ("#i\u200bf A", "#if")):
            self.assertEqual([p.split(": ", 1)[1] for p in checks.conditional(self.file(bad + "\n"))], [word], ascii(bad))
        for good in ("#region if we jump", "#pragma warning disable 0649", "#nullable enable", "int a; // #if", "#ifs", 'var s = "#if";'):
            self.assertEqual(checks.conditional(self.file(good + "\n")), [], good)

    def test_a_type_is_found_whatever_a_symbol_switches_off(self):
        # In Assets/Game an #if is fine. But the compiler passes over what a symbol switches off, so a /* there opens nothing
        # for it, and the code after the #endif is no comment.
        own = "public static class Assert { }"
        shut = "namespace Game\n{\n#if NEVER\n%s\n#endif\n%s\n#if NEVER\n%s\n#endif\n}\n"
        for off, on in (("/*", "*/"), ('@"', '"'), ('$@"', '"'), ("a \\ '\\", "'"), ('"\\', '"'), ('$@"{', '}"'), ("}", "{")):
            self.assertEqual(self.lint(shut % (off, own, on), TYPES), ["X.cs:6: type Assert"], off)
        self.assertIn("X.cs:6: type Assert", self.lint(shut % ('""" ', own, ' """'), TYPES))
        for mark in ("\ufeff", "\x1a", " \u3000"):
            self.assertEqual(self.lint((shut % ("/*", own, "*/")).replace("#", mark + "#"), TYPES), ["X.cs:6: type Assert"], ascii(mark))
        for named in ("\\u0041ssert", "As\u200bsert", "@Assert"):
            self.assertEqual(self.lint(shut % ("/*", own.replace("Assert", named), "*/"), TYPES), ["X.cs:6: type Assert"], ascii(named))
        # A comment that is one, with a line in it that looks like an #if, behind the first of these lines and before it.
        for before in ("", "#if A\n#endif\n", "#if A\n/*\n#endif\n"):
            code = before + "class B { int x = 4 /*\n#if A\n*// 2; } %s\n" % own
            self.assertEqual([p.split(": ", 1)[1] for p in self.lint(code, TYPES)], ["type Assert"], before)
        # The name of a type may stand behind such a line too.
        for code in ("class\n#if A\nMine\n#else\nAssert\n#endif\n{ }\n", "#if A\n#endif\nclass // so\n  # if A\n/*\n#endif\nAssert { }\n"):
            self.assertEqual([p.split(": ", 1)[1] for p in self.lint(code, TYPES)], ["a type that a symbol gives its name"], code)
        self.assertEqual(self.lint("class\n#region a\nAssert { }\n", TYPES), ["X.cs:1: type Assert"])
        for good in ("#if UNITY_EDITOR\nusing UnityEditor;\n#elif A /* so */\nint a; // it's\n#else // \"\nint b;\n#endif",
                     '#if A\nvar s = "a";\n#endif\nvar t = @"b\n#region c\n";', "#if A\nit isn't code and has a \" in it\n#endif",
                     "/* #if A */", "// #if A\n//#endif", '#if A\n$"abc\n#endif', "#if A\n/* so\n*/\n#endif", "/*\n#if A\nclass Assert { }\n#endif\n*/",
                     '#if A\n#endif\nclass Shader { string s = @"class Is { }\n#if B\n  float4 a;\n#endif"; }\n// class Has { }', "class A { }\n#if A\nenum B { }\n#endif"):
            self.assertEqual(self.lint(good + "\n", TYPES + checks.CSHARP10), [], good)

    def test_the_rest_of_a_directive_line_is_text(self):
        # What follows #region is free text: a name in it is not used, and a quote or a /* in it hides no code.
        self.assertEqual(self.lint("#region double jump\nint a;\n  # region Task\n#endregion\n#endregion float\n"), [])
        for first in ("#region Clock /*", "int a;\n  #region Clock /*", '#region @"', '\t#region $@"{'):
            self.assertEqual([p.split(": ", 1)[1] for p in self.lint(first + "\nfloat b;\n#endregion */\n")], ["float"], first)

    def test_a_number_sign_in_a_string_or_a_comment_starts_no_directive(self):
        for first in ('var s = @"\n#a"; ', 'var s = $@"\n#a {x}"; ', "/*\n#a */ ", "var c = '#'; "):
            self.assertEqual(len(self.lint(first + "float b;\n")), 1, first)

    def test_a_file_in_utf16_is_read_as_the_compiler_reads_it(self):
        # Windows PowerShell 5.1 writes UTF-16 with > and Out-File. The compiler goes by the byte order mark.
        for encoding in ("utf-16-le", "utf-16-be", "utf-8"):
            self.assertEqual(self.lint("\ufeffint a;\nfloat b;\n", encoding=encoding), ["X.cs:2: float"], encoding)

    def test_a_file_that_is_not_utf8_is_read_as_the_compiler_reads_it(self):
        # It then takes the code page of the computer, where one byte can be a blank: A0 in the western one.
        self.assertEqual(self.lint("Console\u00a0.WriteLine(1); // caf\u00e9\nfloat b;\n", encoding="cp1252"), ["X.cs:1: Console", "X.cs:2: float"])
        self.assertEqual(self.lint("namespace Game { class\u00a0Assert { } }\n", TYPES, "cp1252"), ["X.cs:1: type Assert"])

    def test_c7_flags_a_file_of_the_simulation_that_is_not_utf8(self):
        # What such a file says is up to the computer it is built on. Set-Content of Windows PowerShell 5.1 writes one.
        runner = self.template_game()
        text = "namespace Game.%s\n{\n    // caf\u00e9\n    public class Cafe { }\n}\n"
        (runner.game / "Assets" / "Game" / "Cafe.cs").write_text(text % "View", encoding="cp1252")
        (runner.game / "Assets" / "Sim" / "Fine.cs").write_text("\ufeff" + text % "Sim", encoding="utf-16-le")
        self.assertEqual(checks.check_c7(runner)[0], "skipped")
        (runner.game / "Assets" / "Sim" / "Cafe.cs").write_text(text % "Sim", encoding="cp1252")
        status, detail = checks.check_c7(runner)
        self.assertEqual((status, detail), ("fail", "not saved as UTF-8, so what it says is up to the computer it is built on: Cafe.cs"))

    def test_c7_flags_a_name_that_windows_cannot_hold(self):
        """git merges nothing there any more: `error: invalid path 'games/pong/Assets/Sounds/con.wav'`, and that at every pull."""
        def judged(*names):
            walk = [("game", ["Assets"], []), (os.path.join("game", "Assets"), [], list(names))]
            with mock.patch.object(checks.os, "walk", return_value=walk):  # Windows could not make these files for the test
                return checks.names_not_for_windows(Path("game"))
        for name in ("con.wav", "Aux.cs", "NUL", "com1.txt", "lpt9.tar.gz", "hit: loud.wav", "What next?.md", 'a"b', "a|b", "a<b", "a\tb", "end.", "end ") + (
                () if os.name == "nt" else ("a\\b",)):  # there it is a folder and a file
            self.assertEqual(judged(name), ["Windows cannot hold a file or folder of this name, so give it another one: " + ascii("Assets/" + name)], name)
        self.assertEqual(judged("Hit.cs", "hit.cs", "hits.cs"), ["to Windows these two names are one, so give one of them another: 'Assets/Hit.cs' and 'Assets/hit.cs'"])
        self.assertEqual(judged("console.cs", "com.cs", "com10.cs", "icon.png", ".gdignore", "a b.md", "caf\u00e9.md", "auxiliary"), [])
        runner = self.template_game()
        self.assertEqual(checks.names_not_for_windows(runner.game), [])
        with mock.patch.object(checks, "names_not_for_windows", return_value=["a name"]):
            self.assertEqual(checks.check_c7(runner), ("fail", "a name"))

    def test_a_long_run_of_empty_lines_is_read_quickly(self):
        started = time.monotonic()
        for patterns in (checks.FORBIDDEN, checks.CSHARP10):
            self.assertEqual(self.lint("\n" * 100000 + "int a;\n", patterns), [])
        self.assertLess(time.monotonic() - started, 5)  # it took 12 seconds while a pattern began with ^\s*

    def test_code_inside_an_interpolated_string_is_read(self):
        for bad in ('var s = $"{DateTime.Now}";', 'var s = $"a {(x ? 1 : DateTime.Now.Day)} b";', 'var s = $@"a\n{DateTime.Now:yyyy}\n";',
                    'var s = @$"{{ {DateTime.Now} }}";', 'var s = $"{F("}")}{DateTime.Now}";', 'var s = $"{$"{DateTime.Now}"}";',
                    'var s = $"{x,5:0.0}{DateTime.Now}";', 'var s = $"{global::System.DateTime.Now}";'):
            self.assertEqual([p.split(": ", 1)[1] for p in self.lint(bad + "\n")], ["DateTime"], bad)
        for good in ('var s = $"float {x} DateTime";', 'var s = $"{{DateTime}}";', 'var s = $@"Task "" {x} Thread";', 'var s = $"{x:double}";',
                     'var s = $"{F("float", \'"\')} Task";', 'var s = $"{x}"; // DateTime', 'var s = $"\\"{x} DateTime\\"";'):
            self.assertEqual(self.lint(good + "\n"), [], good)

    def test_code_after_an_interpolated_string_is_still_read(self):
        for first in ('var s = $"{x}";', 'var s = $"{x:0.0}";', 'var s = $@"{x}\n""{y}"" ";', 'var s = $"{d["k"]}";', 'var s = $"{x"; ', 'var s = $"}";'):
            self.assertEqual(self.lint(first + "\nfloat f;\n")[-1].split(": ", 1)[1], "float", first)

    def test_says_the_line_the_name_is_on(self):
        self.assertEqual(self.lint("int a;\n\nint b; float c; float d;\nusing static\n  System.Environment;\ndouble e;\n"),
                         ["X.cs:3: float", "X.cs:4: Environment", "X.cs:6: double"])
        self.assertEqual(self.lint("\n\nnamespace A.B;\n", checks.CSHARP10), ["X.cs:3: file-scoped namespace"])

    def test_every_line_end_of_csharp_ends_a_comment(self):
        for end in ("\u2028", "\u2029", "\x85", "\r"):
            self.assertEqual(len(self.lint("// a" + end + "float x;\n")), 1, ascii(end))

    def test_csharp10_detection(self):
        for bad in ("namespace A.B;\n", "global using System;\n", "record struct P(int X);\n", 'var s = """\nhi\n""";\n'):
            self.assertTrue(self.lint(bad, checks.CSHARP10), bad)
        self.assertEqual(self.lint("namespace A.B\n{\n}\n", checks.CSHARP10), [])
        self.assertEqual(self.lint('// namespace A;\nstring s = "global using";\nvar e = "";\n', checks.CSHARP10), [])


class GameSchemaTests(unittest.TestCase):
    """game.json shape (C7); needs no dotnet."""

    GOOD = {"slug": "my-game", "title": "My Game", "studio_version": "0.1.0", "engine": "godot", "godot_version": "4.8.0"}

    def test_valid_and_optional_fields(self):
        self.assertEqual(checks.game_schema.validate(self.GOOD), [])
        self.assertEqual(checks.game_schema.validate(dict(self.GOOD, renderer="mobile", extra=1)), [])

    def test_each_required_field_is_required(self):
        for field in checks.game_schema.REQUIRED:
            game = dict(self.GOOD)
            del game[field]
            self.assertTrue(any(field in p for p in checks.game_schema.validate(game)), field)

    def test_bad_values(self):
        for bad in ({"title": ""}, {"title": "  "}, {"title": 7}, {"slug": "Bad Slug"},
                    {"engine": "unity"}, {"godot_version": ""}, {"godot_version": "4.8"}, {"godot_version": "4.8.0\n"},
                    {"renderer": ""}, {"renderer": "Forward+"}):
            self.assertTrue(checks.game_schema.validate(dict(self.GOOD, **bad)), bad)
        self.assertTrue(checks.game_schema.validate([]))

    def test_a_title_that_no_folder_can_be_named_after(self):
        for title in ("a" * 255, "\u00e9" * 127 + "a", "\U0001f600" * 63 + "abc", "Caf\u00e9 \"One\": 50 % off"):
            self.assertEqual(checks.game_schema.validate(dict(self.GOOD, title=title)), [], ascii(title))
        for title, says in (("a" * 256, "255 bytes"), ("\u00e9" * 128, "255 bytes"), ("\U0001f600" * 64, "255 bytes"),
                            ("Two\nlines", "one line"), ("Two\r\nlines", "one line"), ("End\n", "one line"), ("Two\u2028lines", "one line"),
                            ("Two\x85lines", "one line"), ("A\ttab", "one line"), ("Zero\x00", "one line"), ("Half \ud83d", "one line")):
            problems = checks.game_schema.validate(dict(self.GOOD, title=title))
            self.assertEqual(len(problems), 1, (ascii(title), problems))
            self.assertIn("game.json: 'title' must", problems[0])
            self.assertIn(says, problems[0])

    def test_template_game_json_is_valid(self):
        self.assertEqual(checks.game_schema.validate_file(TEMPLATE / "game.json"), [])

    def test_missing_and_corrupt_file(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        self.assertEqual(checks.game_schema.validate_file(d / "game.json"), ["game.json is missing"])
        (d / "game.json").write_text("{nope", encoding="utf-8")
        self.assertIn("not valid JSON", checks.game_schema.validate_file(d / "game.json")[0])


class ResultLineTests(unittest.TestCase):
    """A skipped check must never read as a pass (C8); needs no dotnet."""

    def rows(self, **statuses):
        return [(cid, checks.NAMES[cid], status, "detail") for cid, status in statuses.items()]

    def test_all_pass(self):
        self.assertEqual(checks.summarize(self.rows(C7="pass", C8="pass", C9="pass")), ("RESULT: PASS", 0))

    def test_skip_is_incomplete_and_exits_1(self):
        self.assertEqual(checks.summarize(self.rows(C7="pass", C8="skipped", C9="pass")),
                         ("RESULT: INCOMPLETE (skipped: C8)", 1))
        self.assertEqual(checks.summarize(self.rows(C8="skipped", C9="skipped")),
                         ("RESULT: INCOMPLETE (skipped: C8, C9)", 1))

    def test_allow_skips_changes_exit_code_only(self):
        self.assertEqual(checks.summarize(self.rows(C7="pass", C8="skipped"), allow_skips=True),
                         ("RESULT: INCOMPLETE (skipped: C8)", 0))

    def test_failure_wins_over_skip_even_with_allow_skips(self):
        for allow in (False, True):
            self.assertEqual(checks.summarize(self.rows(C7="fail", C8="skipped", C9="pass"), allow_skips=allow),
                             ("RESULT: FAIL (C7)", 1))

    def test_any_status_other_than_pass_is_not_a_pass(self):
        for status in ("info", "", "ok", "PASS"):
            self.assertEqual(checks.summarize(self.rows(C7="pass", C8=status)),
                             ("RESULT: INCOMPLETE (skipped: C8)", 1), status)

    def test_no_dotnet_is_skipped_not_pass(self):
        r = checks.Runner(TEMPLATE)
        r.dotnet = None
        status, detail = checks.check_c7(r)
        self.assertEqual(status, "skipped", detail)
        self.assertIn("dotnet not found", detail)
        self.assertIn("lint clean", detail)
        self.assertEqual(checks.check_c8(r, True)[0], "skipped")
        self.assertEqual(checks.check_c9(r)[0], "skipped")

    @unittest.skipIf(sys.platform == "win32" and sys.version_info < (3, 12), "shutil.which knows the switch from Python 3.12 on")
    def test_a_dotnet_left_in_the_current_folder_is_not_taken_for_the_one_on_path(self):
        # On Windows shutil.which looks in the current folder first, and a dotnet.cmd can print any line C8 waits for.
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        (tmp / "dotnet.cmd").write_text("@echo ALL 99 TESTS PASSED\n", encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k.upper() != "NODEFAULTCURRENTDIRECTORYINEXEPATH"}
        env["PATH"] = str(tmp / "nothing")
        p = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import checks; "
                            "print(checks.Runner(checks.Path('.')).dotnet)", str(ROOT / "tools")],
                           cwd=str(tmp), env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(p.stdout.strip(), "None", p.stderr)


def stub_runner(game, tests_out="  PASS  a\nALL 15 TESTS PASSED\n", tests_code=0, smoke_code=0, smoke_out="SMOKE OK ticks=600 seed=1 hash=ab\n"):
    """A Runner whose build and SimTests are canned, so C8's own logic runs without dotnet."""
    r = checks.Runner(game)
    r.dotnet = "dotnet"
    r.build = lambda: (True, "")
    r.calls = []

    def simtests(*args):
        r.calls.append(args)
        if "--smoke" in args:
            return subprocess.CompletedProcess(args, smoke_code, smoke_out, "")
        return subprocess.CompletedProcess(args, tests_code, tests_out, "")

    r.simtests = simtests
    return r


class C8WiringTests(unittest.TestCase):
    """check_c8's own decisions, with dotnet stubbed out."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def c8(self, **stub):
        r = stub_runner(self.tmp, **stub)
        return checks.check_c8(r, False), r

    def test_fast_tier_only(self):
        (status, detail), r = self.c8()
        self.assertEqual((status, detail), ("pass", "all 15 tests passed; smoke 600 ticks ok; not started in Godot"))
        self.assertEqual(r.calls, [(), ("--smoke", "--ticks=600")])

    def test_a_file_with_tests_that_nobody_has_run_is_a_fail(self):
        """A place has its tests in a file of its own, which is found by itself. Where it is not, all would be green."""
        (self.tmp / "SimTests").mkdir()
        (self.tmp / "SimTests/Tests.cs").write_text('            T("a test of an older game", Old),\n', encoding="utf-8")
        (self.tmp / "SimTests/ForestTests.cs").write_text('            T("the deer comes", DeerComes),\n            // T("not yet", No),\n            T("Deer: " + Name, Put),\n', encoding="utf-8")
        status, detail = self.c8()[0]
        self.assertEqual(status, "fail")
        self.assertRegex(detail, "^unit tests: 1 tests were never run, such as 'the deer comes' in ForestTests.cs: ")
        self.assertEqual(self.c8(tests_out="  PASS  the deer comes\nALL 15 TESTS PASSED\n")[0][0], "pass")

    def test_what_was_built_is_started_itself_and_the_project_is_not_read_again(self):
        r = checks.Runner(self.tmp)
        r.dotnet, r._folder = "dotnet", str(self.tmp / "out")
        with mock.patch.object(r, "run") as run:
            r.simtests("--smoke")
        self.assertEqual(run.call_args.args[0], ["dotnet", str(self.tmp / "out" / "bin" / "SimTests" / "debug" / "SimTests.dll"), "--smoke"])

    def test_zero_simtests_is_a_fail(self):
        (status, detail), _ = self.c8(tests_out="ALL 0 TESTS PASSED\n")
        self.assertEqual(status, "fail")
        self.assertIn("0 tests", detail)

    def test_a_test_run_that_does_not_say_how_many_passed_is_a_fail(self):
        # Exit code 0 alone proves nothing: a simulation that ends the program early gives it without a single test.
        for said in ("", "  PASS  a\n", "all good\n", "ALL TESTS PASSED\n", "1 of 15 TESTS FAILED\n", "ALL 15 TESTS PASSED, really\n"):
            (status, detail), r = self.c8(tests_out=said)
            self.assertEqual(status, "fail", said)
            self.assertIn("nothing proven", detail)
            self.assertEqual(r.calls, [()])

    def test_a_closing_line_that_is_there_twice_is_a_fail(self):
        # The runner prints it once, so the simulation has printed one too, and nobody can tell which is which.
        for runs in (dict(tests_out="ALL 99 TESTS PASSED\nALL 15 TESTS PASSED\n"), dict(smoke_out="SMOKE OK ticks=600\nSMOKE OK ticks=600 seed=1 hash=ab\n")):
            (status, detail), _ = self.c8(**runs)
            self.assertEqual(status, "fail", runs)
            self.assertIn("2 times and not once, nothing proven", detail)

    def test_a_smoke_run_that_does_not_say_it_ran_every_tick_is_a_fail(self):
        for said in ("", "SMOKE OK\n", "SMOKE OK ticks=60 seed=1 hash=ab\n", "SMOKE OK ticks=6000 seed=1 hash=ab\n", "not SMOKE OK ticks=600\n"):
            (status, detail), _ = self.c8(smoke_out=said)
            self.assertEqual(status, "fail", said)
            self.assertIn("nothing proven", detail)

    def test_windows_line_ends_are_fine(self):
        (status, detail), _ = self.c8(tests_out="  PASS  a\r\nALL 15 TESTS PASSED\r\n", smoke_out="SMOKE OK ticks=600 seed=1 hash=ab\r\n")
        self.assertEqual((status, detail), ("pass", "all 15 tests passed; smoke 600 ticks ok; not started in Godot"))

    def test_the_count_in_the_detail_is_the_runners_own_even_when_more_is_printed_after_it(self):
        (status, detail), _ = self.c8(tests_out="ALL 15 TESTS PASSED\nbye\n")
        self.assertEqual((status, detail), ("pass", "all 15 tests passed; smoke 600 ticks ok; not started in Godot"))

    def test_failing_simtests_and_smoke_fail(self):
        (status, detail), _ = self.c8(tests_out="  FAIL  x\n1 of 15 TESTS FAILED\n", tests_code=1)
        self.assertEqual(status, "fail")
        self.assertIn("unit tests failed", detail)
        for end in ("\n", "\r\n"):  # with the reason, for a test may also fail because the computer ran out of memory
            said = end.join(["  PASS  a", "  FAIL  b", "        OutOfMemoryException: no", "  FAIL  c", "        CheckFailed: 1 is not 2", "2 of 3 TESTS FAILED", ""])
            self.assertEqual(self.c8(tests_out=said, tests_code=1)[0],
                             ("fail", "unit tests failed: FAIL  b: OutOfMemoryException: no | FAIL  c: CheckFailed: 1 is not 2 | 2 of 3 TESTS FAILED"))
        (status, detail), _ = self.c8(smoke_code=1)
        self.assertEqual(status, "fail")
        self.assertIn("smoke failed", detail)


class KeptTests(unittest.TestCase):
    """While an agent works, the tests of the rules are not built twice from the same files. dotnet is played by a function."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.game, self.net, self.code = self.tmp / "game", "10.0.1", 0
        shutil.copytree(TEMPLATE, self.game, ignore=shutil.ignore_patterns("bin", "obj", ".godot", ".studio"))

    def built(self, keep=True):
        """Build as one run of the checks does. Returns whether dotnet had to."""
        r, asked = checks.Runner(self.game), []
        r.dotnet, r.shelf = "dotnet", self.game / checks.godot_run.SHELF if keep else None

        def run(cmd, timeout=600):
            asked.append(cmd)
            out = Path(r._folder, "bin", "SimTests", "debug", "SimTests.dll")
            out.parent.mkdir(parents=True)
            out.write_text(str(len(list(self.game.rglob("*.cs")))), encoding="utf-8")
            return subprocess.CompletedProcess(cmd, self.code, "a.cs(1,1): warning CS0168: x\n" if self.code else "", "")
        with mock.patch.object(r, "run", run), mock.patch.object(checks.godot_run, "dotnet_here", lambda folder: self.net):
            self.assertEqual(r.build()[0], not self.code)
        said = Path(r._folder, "bin", "SimTests", "debug", "SimTests.dll").read_text(encoding="utf-8")
        self.assertEqual(said, str(len(list(self.game.rglob("*.cs")))) if asked else self.last)
        self.last = said
        return bool(asked)

    def test_only_what_the_rules_and_their_tests_go_by_counts(self):
        self.assertEqual((self.built(), self.built()), (True, False))
        for name, again in (("Assets/Game/Art.cs", False), ("Assets/Scenes/Boot.tscn", False), ("tickets/T-0001.md", False), ("Assets/Sim/World.cs", True),
                            ("Assets/Sim/New.cs", True), ("Assets/Sim/tickets/Ticket.cs", True), ("Assets/Sim/obj/A.cs", True),
                            ("SimTests/obj/A.cs", False), ("SimTests/Tests.cs", True), ("SimTests/SimTests.csproj.user", True), ("SimTests/SimTests.csproj", True),
                            ("Assets/Game/Art.cs", True)):  # with another project file any file may be in it
            (self.game / name).parent.mkdir(parents=True, exist_ok=True)
            with open(self.game / name, "a", encoding="utf-8") as file:
                file.write(" ")
            self.assertEqual((self.built(), self.built()), (again, False), name)
        (self.game / "Assets/Sim/New.cs").unlink()
        self.assertTrue(self.built(), "a file is gone")
        self.net = "10.0.2"
        self.assertTrue(self.built(), "another .NET")

    def test_a_warning_is_said_each_time(self):
        self.code = 1
        self.assertEqual((self.built(), self.built()), (True, True))

    def test_from_nothing_takes_nothing_and_leaves_nothing(self):
        self.assertEqual((self.built(keep=False), self.built(keep=False)), (True, True))
        self.assertFalse((self.game / ".studio").exists())

    def test_what_a_killed_run_has_left_behind_goes_after_a_day_when_nobody_holds_it(self):
        temp, old = self.tmp / "temp with a blank", time.time() - 25 * 3600
        names = ["simtests-old", "simtests-held", "simtests-new", "studio-names-old", "other-old"]
        for name in names:
            (temp / name / "bin").mkdir(parents=True)
            if not name.endswith("new"):
                os.utime(temp / name, (old, old))
        code = "import sys, factory_common as fc; new = [fc.build_folder(), fc.build_folder('studio-names-')]; print(len(list(fc.Path(sys.argv[1]).glob('*.lock'))))"
        with records.locked(temp / "simtests-held", 0):
            p = subprocess.run([sys.executable, "-c", code, str(temp)], capture_output=True, text=True, timeout=60,
                               env=dict(os.environ, TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp), PYTHONPATH=str(ROOT / "tools")))
        self.assertEqual((p.returncode, p.stdout.strip()), (0, "3"), p.stderr)
        self.assertEqual(sorted(path.name for path in temp.iterdir()), ["other-old", "simtests-held", "simtests-new"])


class C8AndGodotTests(unittest.TestCase):
    """One command tells everything: Godot is started also after a red test of the rules."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def c8(self, binary="godot", tier=(True, "godot 4.8.0: 4/4 boot tests"), built=True, **stub):
        r = stub_runner(self.tmp, **stub)
        r.build = lambda: (built, "error CS1002")
        found = {"side_effect": binary} if isinstance(binary, Exception) else {"return_value": binary}
        with mock.patch.object(checks.godot_run, "binary", **found), \
                mock.patch.object(checks, "godot_tier", return_value=tier) as self.tier:
            return checks.check_c8(r, True)

    def test_a_red_test_or_smoke_run_stays_a_fail_and_the_line_says_how_the_boot_test_ended(self):
        for stub, red in ((dict(tests_out="  FAIL  x\n1 of 15 TESTS FAILED\n", tests_code=1), "unit tests failed: FAIL  x | 1 of 15 TESTS FAILED"),
                          (dict(tests_out="ALL 0 TESTS PASSED\n"), "unit tests: 0 tests ran, nothing proven"),
                          (dict(smoke_out="boom", smoke_code=1), "smoke failed: boom")):
            self.assertEqual(self.c8(**stub), ("fail", red + "; godot 4.8.0: 4/4 boot tests"))
            self.assertEqual(self.c8(tier=(False, "godot: the boot test: 1 of 4 failed: a"), **stub),
                             ("fail", red + "; godot: the boot test: 1 of 4 failed: a"))

    def test_a_pass_after_a_crash_of_godot_says_so_in_the_table_and_in_the_event(self):
        said = 'godot 4.8.0: 4/4 boot tests; Godot itself crashed once, while it played "a" (SIGSEGV, exit code -6), and was started again'
        r, emitted, out = stub_runner(self.tmp), [], io.StringIO()
        r.build = lambda: (True, "")
        with mock.patch.object(checks, "Runner", return_value=r), mock.patch.object(checks, "make_emitter", lambda slug: lambda *a: emitted.append(a)), \
                mock.patch.object(checks.godot_run, "binary", return_value="godot"), mock.patch.object(checks, "godot_tier", return_value=(True, said)), \
                contextlib.redirect_stdout(out):
            self.assertEqual(checks.main([str(TEMPLATE), "--controls", "C8", "--godot"]), 0)
        self.assertIn(said, out.getvalue())
        (cid, status, summary, _), = emitted
        self.assertEqual((cid, status), ("C8", "pass"))
        self.assertIn(said, summary)

    def test_without_godot_a_red_test_is_a_fail_and_not_a_check_that_was_left_out(self):
        red = dict(tests_out="1 of 15 TESTS FAILED\n", tests_code=1)
        self.assertEqual(self.c8(binary=None, **red), ("fail", "unit tests failed: 1 of 15 TESTS FAILED"))
        self.assertEqual(self.c8(binary=checks.godot_run.Problem("Godot is not there"), **red),
                         ("fail", "unit tests failed: 1 of 15 TESTS FAILED; Godot is not there"))
        self.assertEqual(self.c8(binary=checks.godot_run.Problem("Godot is not there")), ("fail", "Godot is not there"))

    def test_rules_that_do_not_build_are_not_started_in_godot(self):
        """But the names that the boot test lacks are said too: agents built it once more by hand to read them."""
        for said in ("the game does not build: error CS0103", None):
            with mock.patch.object(checks.godot_run, "build", return_value=said):
                self.assertEqual(self.c8(built=False), ("fail", f"build failed: error CS1002; {said or 'the game itself builds'}"))
            self.tier.assert_not_called()

    def test_the_line_says_how_many_boot_tests_leave_something_out_without_a_window(self):
        """Seen in a real game: such a test counts as passed although nobody has looked."""
        tests = self.tmp / "Assets" / "Tests"
        tests.mkdir(parents=True)

        def said(*bodies):
            (tests / "BootTest.cs").write_text(
                "        private static readonly KeyValuePair<string, Func<BootTest, Task>>[] All =\n        {\n"
                + "".join(f'            Test("test ({i})", t => t.Test{i}()),\n' for i in range(len(bodies)))
                + '            Test("F9 writes a bug report", t => t.F9WritesABugReport()),\n        };\n\n'
                + "".join(f"        private async Task Test{i}()\n        {{\n            {body}\n        }}\n\n" for i, body in enumerate(bodies))
                + "        private void Lamp(int ship)\n        {\n            Look(ship);\n        }\n\n"
                + '        private static bool Look(int ship)\n        {\n            return DisplayServer.GetName() != "headless";\n        }\n\n'
                + '        private async Task F9WritesABugReport()\n        {\n'
                '            bool window = DisplayServer.GetName() != "headless";\n        }\n',
                encoding="utf-8")
            return checks.without_a_window(self.tmp)
        ends = 'if (DisplayServer.GetName() == "headless") return; // nobody sees colours'
        self.assertEqual(said("Check(true);", "// " + ends, 'Check(false, "DisplayServer.GetName()");'), "")
        self.assertEqual(said("Check(true);", ends), ", 1 of them leaves out what only a window shows")
        self.assertEqual(said(ends, "Lamp(1);", "Check(true);"), ", 2 of them leave out what only a window shows")
        self.assertEqual(checks.without_a_window(self.tmp / "no game"), "")
        self.assertEqual(checks.without_a_window(ROOT / "templates" / "godot-game"), "", "a new game has none")


class C9WiringTests(unittest.TestCase):
    """check_c9's own decisions, with dotnet stubbed out."""

    def c9(self, said, encoding="utf-8"):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        (tmp / "tests" / "tapes").mkdir(parents=True)
        (tmp / "tests" / "tapes" / "a.json").write_text("{}", encoding="utf-8")
        (tmp / "tests" / "expected.json").write_text('{"a.json": "aa"}', encoding=encoding)
        return checks.check_c9(stub_runner(tmp, tests_out=said))

    def test_a_hash_that_the_simulation_prints_does_not_count(self):
        self.assertEqual(self.c9("STATE_HASH=aa\nTICKS=600\n")[0], "pass")
        for said in ("STATE_HASH=aa\nSTATE_HASH=bb\nTICKS=600\n", "STATE_HASH=bb\nTICKS=600\nSTATE_HASH=aa\n", "STATE_HASH=aa\nSTATE_HASH=aa\n",
                     "STATE_HASH=aa\n STATE_HASH=bb\nTICKS=600\n", "STATE_HASH=aa\nxSTATE_HASH=bb\n"):  # what is printed without a line end stands in front of the runner's own
            self.assertEqual(self.c9(said), ("fail", "a.json: the run printed its line STATE_HASH 2 times and not once, nothing proven"), said)

    def test_a_byte_order_mark_in_expected_json_does_not_fail_it(self):
        self.assertEqual(self.c9("STATE_HASH=aa\n", "utf-8-sig")[0], "pass")

    def test_a_replay_that_prints_no_hash_is_a_fail(self):
        for said in ("", "TICKS=600\n", "STATE_HASH=\n"):
            status, detail = self.c9(said)
            self.assertEqual(status, "fail", said)
            self.assertIn("replay failed", detail)


class MainTests(unittest.TestCase):
    """main(): usage errors and crashing checks; the checks themselves are patched out."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.emitted = []
        self.ran = []
        patches = [mock.patch.object(checks, "make_emitter", lambda slug: lambda *a: self.emitted.append(a))]
        for cid in ("c7", "c8", "c9", "c25", "c27", "c28"):
            patches.append(mock.patch.object(checks, "check_" + cid, self.fake(cid.upper())))
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def fake(self, cid):
        def check(r, *args):
            self.ran.append((cid, args))
            return "pass", "ok"
        return check

    def main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = checks.main([str(TEMPLATE), *args])
        return code, out.getvalue(), err.getvalue()

    def test_a_run_without_a_list_does_every_check_and_passes(self):
        code, out, _ = self.main()
        self.assertEqual(code, 0)
        self.assertEqual([c for c, _ in self.ran], ["C7", "C8", "C9", "C25", "C27", "C28"])
        self.assertTrue(out.rstrip().endswith("RESULT: PASS"))


    def test_empty_control_list_is_a_usage_error(self):
        for value in ("", ",", " , ,", "  "):
            code, out, err = self.main("--controls", value)
            self.assertEqual(code, 2, value)
            self.assertNotIn("RESULT", out)
            self.assertIn("no controls", err)
        self.assertEqual(self.ran, [])

    def test_unknown_controls_are_a_usage_error_naming_them(self):
        for value, bad in (("C1", "C1"), ("C7,C99", "C99"), ("nope,C8", "NOPE")):
            code, out, err = self.main("--controls", value)
            self.assertEqual(code, 2, value)
            self.assertNotIn("RESULT", out)
            self.assertIn(bad, err)
        self.assertEqual(self.ran, [])

    def test_godot_without_c8_is_a_usage_error(self):
        code, out, err = self.main("--controls", "C7,C9", "--godot")
        self.assertEqual(code, 2)
        self.assertNotIn("RESULT", out)
        self.assertIn("--godot", err)
        self.assertIn("C8", err)
        self.assertEqual(self.ran, [])

    def test_only_in_the_copy_of_a_ticket_something_is_kept_and_never_when_it_has_to_begin_from_nothing(self):
        """What lets a ticket into the game stands on a build from nothing, and so does what is said of the game itself."""
        copy, shelves = self.tmp / "games/.worktrees/pong-T-0001/games/pong", []
        (copy / "Assets/Sim").mkdir(parents=True)
        with mock.patch.object(checks, "check_c7", lambda r: shelves.append(r.shelf) or ("pass", "ok")), contextlib.redirect_stdout(io.StringIO()):
            for args in ([str(copy)], [str(copy), "--from-nothing"], [str(TEMPLATE)]):
                checks.main(args)
        self.assertEqual(shelves, [copy.resolve() / ".studio/prepared", None, None])

    def test_the_godot_flag_reaches_c8(self):
        self.assertEqual(self.main("--controls", "c8", "--godot")[0], 0)
        self.assertEqual(self.main("--controls", "C8")[0], 0)
        self.assertEqual(self.ran, [("C8", (True,)), ("C8", (False,))])

    def test_a_check_that_raises_is_a_fail(self):
        def boom(r):
            raise RuntimeError("kaput")
        with mock.patch.object(checks, "check_c7", boom):
            code, out, _ = self.main()
        self.assertEqual(code, 1)
        self.assertRegex(out, r"C7\s+static gate\s+FAIL\s+checker error: RuntimeError: kaput")
        self.assertTrue(out.rstrip().endswith("RESULT: FAIL (C7)"))
        self.assertEqual(self.emitted[0][:2], ("C7", "fail"))

    def test_a_check_that_times_out_is_a_fail(self):
        for word, why in (("build", ""), ("run", ": a step of the rules may never end")):
            def slow(r):
                raise subprocess.TimeoutExpired(["dotnet", word], 180)
            with mock.patch.object(checks, "check_c9", slow):
                code, out, _ = self.main()
            self.assertEqual(code, 1)
            self.assertRegex(out, r"C9\s+determinism\s+FAIL\s+timed out after 180 seconds%s\n" % why)
            self.assertTrue(out.rstrip().endswith("RESULT: FAIL (C9)"))


class EmitterTests(unittest.TestCase):
    """What check runs write to the event log (C16); needs no dotnet."""

    def test_statuses_are_logged_as_they_are(self):
        if not (ROOT / "tools" / "studio_events.py").exists():
            self.skipTest("tools/studio_events.py not present yet")
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        log = tmp / "events.jsonl"
        with mock.patch.dict(os.environ, {"STUDIO_EVENTS": str(log)}):
            emit = checks.make_emitter("demo")
            for status in ("pass", "fail", "skipped"):
                emit("C8", status, "why", {})
        events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([e["status"] for e in events], ["pass", "fail", "skipped"])
        self.assertEqual(events[2]["summary"], "C8 skipped: why")
        self.assertEqual({e["type"] for e in events}, {"check.run"})


@unittest.skipUnless(shutil.which("dotnet"), "dotnet is not installed")
class CheckRunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()  # it lies behind a link on a Mac, and there the compiler looks past an .editorconfig
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.game = self.tmp / "game"
        shutil.copytree(TEMPLATE, self.game, ignore=shutil.ignore_patterns("bin", "obj"))
        self.events = self.tmp / "events.jsonl"
        self.env = dict(os.environ, STUDIO_ROOT=str(self.tmp), STUDIO_EVENTS=str(self.events),
                        DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1")

    def run_checks(self, *extra):
        return subprocess.run([sys.executable, str(CHECKS), str(self.game), *extra], env=self.env,
                              capture_output=True, text=True, timeout=900)

    def test_template_passes(self):
        p = self.run_checks()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        for cid in ("C7", "C8", "C9"):
            self.assertRegex(p.stdout, rf"{cid}\s+\S.*PASS")
        self.assertIn("RESULT: PASS", p.stdout)

    def test_the_name_of_a_test_arrives_whole(self):
        """C8 reads UTF-8. Left to itself, .NET writes in the code page of the computer. A German Windows has one; here it is told to Linux."""
        name, reason = "Schl\u00e4ger wird gr\u00f6\u00dfer", "um 5 \u20ac"
        tests_cs = self.game / "SimTests" / "Tests.cs"
        first = "All =\n        {\n"
        src = tests_cs.read_text(encoding="utf-8")
        self.assertEqual(src.count(first), 1)
        tests_cs.write_text(src.replace(first, first + f'            T("{name}", () => throw new Exception("{reason}")),\n'), encoding="utf-8")
        with mock.patch.dict(os.environ, {} if os.name == "nt" else {"LC_ALL": "de_DE.ISO-8859-1"}):
            status, detail = checks.check_c8(checks.Runner(self.game), False)
        self.assertEqual(status, "fail", detail)
        self.assertIn(f"FAIL  {name}: Exception: {reason}", detail)

    def test_a_game_that_gives_its_test_program_another_name_passes_as_before(self):
        project = self.game / "SimTests" / "SimTests.csproj"
        text = project.read_text(encoding="utf-8")
        self.assertEqual(text.count("<OutputType>Exe</OutputType>"), 1)
        project.write_text(text.replace("<OutputType>Exe</OutputType>", "<OutputType>Exe</OutputType><AssemblyName>Frog</AssemblyName>"), encoding="utf-8")
        p = self.run_checks("--controls", "C8,C9")
        self.assertIn("RESULT: PASS", p.stdout, p.stdout + p.stderr)

    def test_a_simulation_that_ends_the_program_early_does_not_pass(self):
        (self.game / "Assets" / "Sim" / "Quick.cs").write_text(
            "using System;\nnamespace Game.Sim\n{\n    internal static class Quick\n    {\n"
            "        [System.Runtime.CompilerServices.ModuleInitializer]\n"
            "        internal static void Start() { Environment.Exit(0); }\n    }\n}\n", encoding="utf-8")
        p = self.run_checks("--controls", "C8")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"C8\s+boot smoke\s+FAIL")
        self.assertIn("nothing proven", p.stdout)

    def test_no_file_beside_the_tests_changes_how_they_are_built_or_run(self):
        """Each of the four files MSBuild takes from the folders above swaps the tests for a program that always says yes."""
        (self.game / "Yes.txt").write_text(
            "namespace SimTests { internal static class Program { public static int Main(string[] a) "
            "{ System.Console.WriteLine(\"ALL 99 TESTS PASSED\"); return 0; } } }\n", encoding="utf-8")
        swap = ('<Project>%s<ItemGroup><Compile Remove="Program.cs;EveryGame.cs;Tests.cs;Measure.cs" /><Compile Include="$(MSBuildThisFileDirectory)Yes.txt" />'
                "</ItemGroup></Project>")
        swap_late = ('<Project>%s<Target Name="Swap" BeforeTargets="CoreCompile"><ItemGroup><Compile Remove="@(Compile)" />'
                     '<Compile Include="$(MSBuildThisFileDirectory)Yes.txt" /></ItemGroup></Target></Project>') % ""
        (self.game / "swap.txt").write_text(swap_late, encoding="utf-8")
        files = {"Directory.Build.props": swap_late, "Directory.Build.targets": swap % "<PropertyGroup><RunCommand>cmd</RunCommand></PropertyGroup>",
                 "Directory.Packages.props": swap_late, "Directory.Build.rsp": "-p:CustomAfterMicrosoftCommonTargets=%s\n" % (self.game / "swap.txt").as_posix()}
        for name, text in files.items():
            (self.game / name).write_text(text, encoding="utf-8")
        p = self.run_checks("--controls", "C8,C9")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertNotIn("99 tests", p.stdout)
        self.assertRegex(p.stdout, r"all \d+ tests passed; smoke 600 ticks ok; not started in Godot")

    def test_a_test_that_presses_what_the_game_does_not_know_says_at_once_what_there_is(self):
        """The rules pass over such a name without a word, and QA has looked for its own slip of the finger for minutes. And a file that
        nobody has named anywhere is found: a place has its tests in one of its own."""
        path = self.game / "SimTests" / "Tests.cs"
        text = path.read_text(encoding="utf-8")
        mark = 'T("Counters: add up", CountersAddUp),'
        self.assertEqual(text.count(mark), 1)
        press = 'T("Pong: %s", () => { World w = GameFactory.CreateWorld(1); Press(w, "%s"); Equal(1, w.Tick, "ticks"); }),\n            '
        path.write_text(text.replace(mark, press % ("wrong", "mvoe") + mark), encoding="utf-8")
        head = re.search(r"(?m)^//   (public static partial class Tests.*\n(?://.*\n)*?//   \})$", text).group(1).replace("\n//   ", "\n")
        place = head.replace('T("Forest: the deer comes when one calls", DeerComes),', (press % ("right", "move")).rstrip()).replace("{ ... }", "{ LargestTuning(); }")
        self.assertIn("private static Tuning LargestTuning()", text, "what all tests share, and no ticket has to open it for its own file")
        (self.game / "SimTests" / "ForestTests.cs").write_text(
            "using System;\nusing System.Collections.Generic;\nusing Game.Sim;\nusing static SimTests.EveryGame;\n\nnamespace SimTests\n{\n"
            + place + "\n}\n", encoding="utf-8")
        p = subprocess.run(["dotnet", "run", "--project", str(self.game / "SimTests")], env=self.env, capture_output=True, text=True, timeout=900)
        self.assertIn("PASS  Pong: right", p.stdout, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r'FAIL  Pong: wrong\r?\n +CheckFailed: no action is called "mvoe". There are: move\.')

    def test_a_build_left_by_hand_is_not_taken_for_the_code_as_it_is(self):
        """MSBuild compiles again only what is newer than the last build, and that one may have let warnings through."""
        (self.game / "Assets" / "Sim" / "Odd.cs").write_text(
            "namespace Game.Sim\n{\n    internal static class Odd\n    {\n        internal static void Do() { int unused = 1; }\n    }\n}\n",
            encoding="utf-8")
        by_hand = subprocess.run(["dotnet", "build", str(self.game / "SimTests"), "-p:TreatWarningsAsErrors=false"], env=self.env,
                                 capture_output=True, text=True, timeout=900)
        self.assertEqual(by_hand.returncode, 0, by_hand.stdout + by_hand.stderr)
        p = self.run_checks("--controls", "C7")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("CS0219", p.stdout)

    def test_the_tests_are_built_outside_the_game_and_nothing_is_left_behind(self):
        """Two runs on one game at the same time, a builder's and QA's, would otherwise take each other's files away."""
        temp = self.tmp / "temp"
        temp.mkdir()
        self.env.update(TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp))
        p = self.run_checks("--controls", "C8")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual([name for name in ("bin", "obj") if (self.game / "SimTests" / name).exists()], [])
        self.assertEqual(list(temp.glob("simtests-*")), [])

    def test_a_config_file_beside_the_tests_does_not_silence_the_build(self):
        """The compiler only warns of a second program, here one in the simulation that always says yes. The warning must stay an error."""
        (self.game / "Assets" / "Sim" / "Yes.cs").write_text(
            "System.Console.WriteLine(\"ALL 99 TESTS PASSED\\nSMOKE OK ticks=600\");\n", encoding="utf-8")
        for name, text in ((".editorconfig", "root = true\n[*.cs]\ndotnet_diagnostic.CS7022.severity = none\n"),
                           (".globalconfig", "is_global = true\ndotnet_diagnostic.CS7022.severity = none\n")):
            with self.subTest(name):
                (self.game / name).write_text(text, encoding="utf-8")
                direct = subprocess.run(["dotnet", "run", "--project", str(self.game / "SimTests")], env=self.env,
                                        capture_output=True, text=True, timeout=900)
                self.assertIn("ALL 99 TESTS PASSED", direct.stdout, direct.stderr)  # the file does work, and leaves this build behind
                p = self.run_checks("--controls", "C8")
                (self.game / name).unlink()
                self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
                self.assertIn("CS7022", p.stdout)

    def test_the_files_on_disk_are_tested_and_not_an_earlier_build(self):
        """MSBuild compiles again only what is newer than its last build, and a file put back from a copy keeps its old date."""
        p = self.run_checks("--controls", "C8")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        rng = self.game / "Assets" / "Sim" / "Rng.cs"
        rng.write_text("this is not C#\n", encoding="utf-8")
        os.utime(rng, (10 ** 9, 10 ** 9))
        p = self.run_checks("--controls", "C8")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("build failed", p.stdout)

    def test_a_type_outside_any_namespace_in_sim_fails_c7(self):
        """It wins over a type of the same name that the tests import: a KeyValuePair there can hand them empty tests."""
        (self.game / "Assets" / "Sim" / "Extra.cs").write_text("#if NEVER\n#endif\npublic static class Extra\n{\n}\n", encoding="utf-8")
        p = self.run_checks("--controls", "C7")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("type outside any namespace Extra.cs:3: class", p.stdout)
        self.assertIn("code that depends on a symbol Extra.cs:1: #if", p.stdout)


    def test_empty_simtests_list_does_not_pass(self):
        tests_cs = self.game / "SimTests" / "Tests.cs"
        src = tests_cs.read_text(encoding="utf-8")
        start = src.rindex("public static readonly KeyValuePair<string, Action>[] All =")  # the head of the file shows one, too
        end = src.index("};", start) + 2
        tests_cs.write_text(src[:start] + "public static readonly KeyValuePair<string, Action>[] All = { };" + src[end:],
                            encoding="utf-8")
        direct = subprocess.run(["dotnet", "run", "--project", str(self.game / "SimTests")], env=self.env,
                                capture_output=True, text=True, timeout=900)
        self.assertNotEqual(direct.returncode, 0, direct.stdout + direct.stderr)
        self.assertNotIn("TESTS PASSED", direct.stdout)
        p = self.run_checks("--controls", "C8")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"C8\s+boot smoke\s+FAIL")

    def test_empty_control_list_exits_2(self):
        p = self.run_checks("--controls", ",")
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertNotIn("RESULT", p.stdout)

    def test_rules_that_never_end_are_ended_with_all_that_was_started(self):
        """`while (x > 0) { }` in a step is an ordinary slip."""
        world = self.game / "Assets" / "Sim" / "World.cs"
        text = world.read_text(encoding="utf-8")
        self.assertEqual(text.count("Tick++;"), 1)
        world.write_text(text.replace("Tick++;", "Tick++; while (Tick > 0) { }"), encoding="utf-8")
        runner = checks.Runner(self.game)
        self.assertTrue(runner.build()[0], runner.build()[1])
        with mock.patch.object(checks, "RULES_LIMIT", 15), self.assertRaises(subprocess.TimeoutExpired):
            runner.simtests("--smoke", "--ticks=600")
        if sys.platform == "linux":
            time.sleep(0.5)
            self.assertEqual([p for p in Path("/proc").glob("[0-9]*/cmdline") if runner._folder.encode() in _bytes(p)], [])

    def test_a_test_of_the_rules_that_stands_still_is_named_and_the_others_may_take_as_long_as_they_need(self):
        says = "import sys, time\nfor n in range(5):\n    time.sleep(%s)\n    print('  PASS  test %%d' %% n, flush=True)\nprint('ALL 5 TESTS PASSED')\n"
        talks = "0)\n    while n == 1 and time.sleep(0.1) is None and time.monotonic() < ends:\n        print(time.monotonic(), flush=True"  # in a loop, and ever another line
        says = says.replace("for n", "ends = time.monotonic() + 15\nfor n", 1)
        for each, limit, stood in (("0.9", 4, None), ("20 if n == 2 else 0", 4, 'the test after "test 1"'), ("20", 1, "the first test"),
                                   (talks, 3, 'the test after "test 0"')):
            runner = checks.Runner(self.game)
            runner._built, runner.dotnet = (True, ""), sys.executable
            program = Path(runner._folder or self.tmp, "bin", "SimTests", "debug", "SimTests.dll")
            program.parent.mkdir(parents=True, exist_ok=True)
            program.write_text(says % each, encoding="utf-8")
            runner._folder = str(self.tmp)
            with self.subTest(each), mock.patch.object(checks, "RULES_LIMIT", limit):
                if stood:
                    with self.assertRaises(subprocess.TimeoutExpired) as e:
                        runner.simtests()
                    self.assertEqual(e.exception.stood, stood)
                else:
                    self.assertIn("ALL 5 TESTS PASSED", runner.simtests().stdout)

    def test_system_random_in_sim_fails_c7(self):
        (self.game / "Assets" / "Sim" / "Sneaky.cs").write_text(
            "namespace Game.Sim\n{\n    public static class Sneaky\n    {\n"
            "        public static int Roll() { return new System.Random(1).Next(); }\n    }\n}\n",
            encoding="utf-8")
        p = self.run_checks("--controls", "C7")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"C7\s+static gate\s+FAIL")
        self.assertIn("System.Random", p.stdout)

    def test_file_scoped_namespace_fails_c7(self):
        (self.game / "Assets" / "Game" / "Modern.cs").write_text("namespace Game.Runtime;\npublic class Modern { }\n", encoding="utf-8")
        p = self.run_checks("--controls", "C7")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("file-scoped namespace", p.stdout)

    def test_game_json_missing_field_fails_c7(self):
        path = self.game / "game.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        del data["title"]
        path.write_text(json.dumps(data), encoding="utf-8")
        p = self.run_checks("--controls", "C7")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("missing required field 'title'", p.stdout)

    def test_tampered_expected_hash_fails_c9(self):
        exp = self.game / "tests" / "expected.json"
        data = json.loads(exp.read_text(encoding="utf-8"))
        data["sample.json"] = "0" * 64
        exp.write_text(json.dumps(data), encoding="utf-8")
        p = self.run_checks("--controls", "C9")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"C9\s+determinism\s+FAIL")

    def test_events_emitted_when_library_present(self):
        if not (ROOT / "tools" / "studio_events.py").exists():
            self.skipTest("tools/studio_events.py not present yet")
        self.run_checks("--controls", "C9")
        self.assertTrue(self.events.exists(), "no events file written")
        events = [json.loads(line) for line in self.events.read_text(encoding="utf-8").splitlines() if line.strip()]
        runs = [e for e in events if e.get("type") == "check.run" and e.get("control") == "C9"]
        self.assertTrue(runs)
        self.assertEqual(runs[-1]["status"], "pass")


if __name__ == "__main__":
    unittest.main()
