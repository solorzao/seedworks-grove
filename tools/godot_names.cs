// Controls: C8 (boot smoke, with --godot).
// Reads a built game and finds the places in it that make one of Godot's names, a StringName or a NodePath, while the game
// runs. tools/godot_names.py builds this, starts it and puts what it says into words. There it also says why that matters
// and what this cannot see. No code of the game is run: .NET itself loads it and shows what each method calls.
//
//   dotnet godot_names.dll <Game.dll>
//
// Beside Game.dll must lie the Game.pdb of the same build, which knows files and lines, and the GodotSharp.dll it was
// built with. It answers with one JSON object: {"methods": <how many it read>, "places": [{...}]}. When it cannot know,
// it says why on the error stream and exits 1.

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Reflection.Emit;
using System.Reflection.Metadata;
using System.Reflection.Metadata.Ecma335;
using System.Runtime.CompilerServices;
using System.Text.Json;
using System.Text.RegularExpressions;

const BindingFlags All = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static | BindingFlags.DeclaredOnly;
const string Made = "/.godot/mono/temp/obj/";  // where a build puts the code that Godot's generator writes
Dictionary<short, OpCode> codes = typeof(OpCodes).GetFields().Select(f => (OpCode)f.GetValue(null)).ToDictionary(c => c.Value);
HashSet<(string File, int Line, string Sort, string What, string Where)> found = [];
HashSet<string> called = [];  // the methods that the game calls itself, by name: so one that is called through an interface counts too
try
{
    string path = Path.GetFullPath(args[0]), folder = Path.GetDirectoryName(path);
    Assembly game = Assembly.LoadFrom(path), sharp = Assembly.LoadFrom(Path.Combine(folder, "GodotSharp.dll"));
    Type stringName = sharp.GetType("Godot.StringName", true), nodePath = sharp.GetType("Godot.NodePath", true);
    MetadataReader lines = MetadataReaderProvider.FromPortablePdbStream(File.OpenRead(Path.ChangeExtension(path, ".pdb"))).GetMetadataReader();
    string root = lines.Documents.Select(PathOf).FirstOrDefault(d => d.Contains(Made))?.Split(Made)[0] + "/";
    List<MethodBase> own = [.. game.GetTypes().SelectMany(t => t.GetMethods(All).Concat<MethodBase>(t.GetConstructors(All)))
        .Where(m => m.GetMethodBody() != null && !IsMade(m))];
    foreach (MethodBase m in own) LookAt(m);
    foreach (MethodBase m in own.Where(m => TakesName(m) && IsNode(m.DeclaringType)))
    {
        if (m is MethodInfo { IsVirtual: true } over && over.GetBaseDefinition().Module.Assembly == sharp) Add(m, 0, "override", Where(m));
        // MethodName is the generator's own list of the methods that Godot can call.
        else if (m.DeclaringType.GetNestedType("MethodName", All)?.GetField(m.Name, All) != null && !called.Contains(m.Name) && !found.Any(p => p.Sort == "called" && p.What == Where(m))) Add(m, 0, "called", Where(m), "no code of the game calls it");
    }
    foreach (Type type in game.GetTypes()) LookAtExports(type);
    var places = found.OrderBy(p => p.File, StringComparer.Ordinal).ThenBy(p => p.Line)
        .Select(p => new { file = p.File, line = p.Line, sort = p.Sort, what = p.What, where = p.Where });
    Console.Out.Write(JsonSerializer.Serialize(new { methods = own.Count, places }));
    return 0;

    // Whether a type is a name or holds one: StringName, StringName[], Array<StringName>.
    bool IsName(Type t) => t == stringName || t == nodePath || t.HasElementType && IsName(t.GetElementType())
                           || t.IsGenericType && t.GetGenericArguments().Any(IsName);
    bool TakesName(MethodBase m) => m.GetParameters().Any(p => IsName(p.ParameterType));
    bool IsNode(Type t) => t != null && (t.FullName == "Godot.GodotObject" || IsNode(t.BaseType));

    // Each place in a method that makes a name. A static constructor runs once and fills the static fields, so what it makes
    // is kept. But a method that it gives to Godot gets a new name at each call all the same.
    void LookAt(MethodBase m)
    {
        bool made = false;
        Type given = null;  // what the last call gave
        foreach ((int at, OpCode code, MemberInfo to) in Instructions(m))
        {
            if (to is MethodBase use)
            {
                given = (use as MethodInfo)?.ReturnType;
                if (use.Module.Assembly == game && use != m) called.Add(use.Name);
                if (Judge(use) is not { } it) continue;
                if (m.Name == ".cctor" && it.Sort is "text" or "gives") made = true;
                else Add(m, at, it.Sort == "text" && m.Name.StartsWith("<.cctor>") ? "later" : it.Sort, it.What);
            }
            // MethodName.OnHit stands where Godot is to call OnHit, and PropertyName.Title where it is to set Title.
            else if (code == OpCodes.Ldsfld && to.DeclaringType is { Name: "MethodName" or "PropertyName", DeclaringType: { } node } && node.Assembly == game)
            {
                if (node.GetMethods(All).Any(o => o.Name == to.Name && TakesName(o)) || node.GetProperty(to.Name, All) is { } p && IsName(p.PropertyType)
                    || node.GetField(to.Name, All) is { } f && IsName(f.FieldType)) Add(m, at, "called", Shown(node) + "." + to.Name);
            }
            else if (code == OpCodes.Stsfld && to is FieldInfo field && m.Name == ".cctor")
            {
                string kept = Shown(field.DeclaringType) + "." + Plain(field.Name);
                if (made && !field.IsInitOnly && IsName(field.FieldType)) Add(m, at, "loose", kept);
                // A list of Godot's own, whatever the field calls it: IReadOnlyList<StringName> All = InputMap.GetActions().
                if (given?.Namespace == "Godot.Collections" && IsName(given)) Add(m, at, "container", kept);
                (made, given) = (false, null);
            }
        }
    }

    // What a call of the game does: the sort of finding, and what to call it. Null when it makes no name.
    (string Sort, string What)? Judge(MethodBase use)
    {
        Type of = use.DeclaringType;
        if (use.Name.StartsWith("add_") && (of.Assembly == sharp || of.Assembly == game && IsMade(use)))  // a signal
        {
            return TakesName(use.GetParameters()[0].ParameterType.GetMethod("Invoke")) ? ("event", Member(use)) : null;
        }
        if (of.Assembly != sharp) return null;
        if (use.Name is ".ctor" or "op_Implicit" && (of == stringName || of == nodePath) && use is not MethodInfo { ReturnType.Name: "String" }) return ("text", of.Name);
        if (use is ConstructorInfo) return IsName(of) ? ("container", "new " + Shown(of)) : null;
        if (of.Name == "Callable" && use.IsGenericMethod && use.GetGenericArguments().Any(IsName)) return ("event", Member(use));
        return IsName(((MethodInfo)use).ReturnType) || use.Name == "get_Obj" || use.GetParameters().Any(p => p.IsOut && IsName(p.ParameterType))
            ? ("gives", Member(use)) : null;
    }

    // What no code of the game shows: Godot puts a name of its own into each field with [Export]. A field has no line in the
    // pdb: it is the first one in the files of its class that names it.
    void LookAtExports(Type type)
    {
        foreach (MemberInfo one in type.GetFields(All).Concat<MemberInfo>(type.GetProperties(All)))
        {
            if (!IsName((one as FieldInfo)?.FieldType ?? ((PropertyInfo)one).PropertyType)) continue;
            if (!one.GetCustomAttributesData().Any(a => a.AttributeType.FullName == "Godot.ExportAttribute")) continue;
            (string File, int Line) at = type.GetMethods(All).Concat<MethodBase>(type.GetConstructors(All)).SelectMany(Points).Select(p => p.File).Distinct()
                .Where(f => !f.Contains(Made) && File.Exists(f)).Select(f => (f, 1 + Array.FindIndex(File.ReadAllLines(f),
                    text => Regex.IsMatch(text, $@"\b(StringName|NodePath)\b.*\b{one.Name}\b")))).FirstOrDefault(p => p.Item2 > 0, ("", 0));
            found.Add((at.File.Replace(root, ""), at.Line, "export", Shown(type) + "." + one.Name, Shown(type)));
        }
    }

    // The instructions of a method that name a method or a field.
    IEnumerable<(int At, OpCode Code, MemberInfo To)> Instructions(MethodBase m)
    {
        byte[] il = m.GetMethodBody().GetILAsByteArray();
        Type[] ofType = m.DeclaringType.IsGenericType ? m.DeclaringType.GetGenericArguments() : null, ofMethod = m.IsGenericMethod ? m.GetGenericArguments() : null;
        for (int at = 0; at < il.Length;)
        {
            int start = at;
            OpCode code = codes[il[at] == 0xFE ? (short)(0xFE00 | il[at + 1]) : il[at]];
            at += code.Size;
            if (code.OperandType is OperandType.InlineMethod or OperandType.InlineField)
            {
                yield return (start, code, m.Module.ResolveMember(BitConverter.ToInt32(il, at), ofType, ofMethod));
            }
            at += code.OperandType switch
            {
                OperandType.InlineNone => 0,
                OperandType.ShortInlineBrTarget or OperandType.ShortInlineI or OperandType.ShortInlineVar => 1,
                OperandType.InlineVar => 2,
                OperandType.InlineI8 or OperandType.InlineR => 8,
                OperandType.InlineSwitch => 4 + 4 * BitConverter.ToInt32(il, at),
                _ => 4,
            };
        }
    }

    // ----------------------------------------------------------------- files, lines and names for people
    string PathOf(DocumentHandle h) => lines.GetString(lines.GetDocument(h).Name).Replace('\\', '/');
    IEnumerable<SequencePoint> Told(MethodBase m) => lines.GetMethodDebugInformation(MetadataTokens.MethodDefinitionHandle(m.MetadataToken & 0xFFFFFF))
        .GetSequencePoints().Where(p => !p.IsHidden);
    // An async method and one with `yield` have no lines of their own: the compiler puts them into a class that it makes.
    List<(int At, string File, int Line)> Points(MethodBase m) => [.. Told(m.GetCustomAttribute<StateMachineAttribute>()?.StateMachineType.GetMethod("MoveNext", All) ?? m)
        .Select(p => (p.Offset, PathOf(p.Document), p.StartLine))];
    // A file of the generator's has a checksum. One that a #line in the game only claims has none.
    bool IsMade(MethodBase m) => Told(m).Take(1).Any(p => PathOf(p.Document).Contains(Made) && !lines.GetDocument(p.Document).Hash.IsNil);

    void Add(MethodBase m, int at, string sort, string what, string where = null)
    {
        List<(int At, string File, int Line)> points = Points(m);
        (int _, string file, int line) = points.LastOrDefault(p => p.At <= at, points.FirstOrDefault());
        found.Add((file == null ? "" : file.Replace(root, ""), line, sort, what, where ?? Where(m)));
    }

    // Names as a person writes them. What the compiler makes of a lambda or an async method has names that begin with a "<".
    string Plain(string name) => Regex.Replace(name, "^<+([^<>]+)>.*|^(?:get|set|init|add|remove)_|^.*[.](?=.)", "$1");
    string Shown(Type t) => t.Name.Split('`')[0] + (t.IsGenericType ? "<" + string.Join(", ", t.GetGenericArguments().Select(Shown)) + ">" : "");
    string Member(MethodBase m) => m.Name == "GetEnumerator" ? "foreach over " + Shown(m.DeclaringType)
        : m.Name == "op_Explicit" ? $"a {Shown(m.DeclaringType)} turned into a {Shown(((MethodInfo)m).ReturnType)}" : Shown(m.DeclaringType) + "." + Plain(m.Name)
        + (m.IsGenericMethod ? "<" + string.Join(", ", m.GetGenericArguments().Select(Shown)) + ">" : "");
    string Where(MethodBase m)
    {
        string name = Plain(m.Name);
        Type type = m.DeclaringType;
        for (; type.Name[0] == '<' && type.DeclaringType != null; type = type.DeclaringType) name = type.Name[1] == '>' ? name : Plain(type.Name);
        return name is ".ctor" or ".cctor" or "ctor" or "cctor" ? Shown(type) : Shown(type) + "." + name;
    }
}
catch (Exception e)
{
    Console.Error.WriteLine(e.GetType().Name + ": " + e.Message);
    return 1;
}
