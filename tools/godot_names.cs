#:property PublishAot=false
#:property Nullable=disable
// Controls: C8 (boot smoke, with --godot).
// Reads a built game and finds every place in it that makes one of Godot's names, a StringName or a NodePath, while the
// game runs. tools/godot_names.py builds this, starts it and puts what it says into words. There it also says why that
// matters and what this cannot see.
//
//   dotnet godot_names.dll <Game.dll>
//
// Beside Game.dll must lie the Game.pdb of the same build, which knows files and lines, and the GodotSharp.dll it was
// built with. It answers with one JSON object: {"methods": <how many it read>, "places": [{...}]}. When it cannot know,
// it says why on the error stream and exits 1.
//
// What makes a name is read from GodotSharp.dll itself and not from a list: a method makes one when it calls something
// that does, down to the constructors of the two types. A method with a type in place of T, such as Variant.As<T>, makes
// one when T is a name.

using System;
using System.Collections.Generic;
using System.Collections.Immutable;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Reflection.Emit;
using System.Reflection.Metadata;
using System.Reflection.Metadata.Ecma335;
using System.Reflection.PortableExecutable;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

using StreamWriter err = new StreamWriter(Console.OpenStandardError(), new UTF8Encoding(false));
if (args.Length != 1)
{
    err.WriteLine("give me the path of a built Game.dll");
    return 2;
}
try
{
    Search search = new Search(Path.GetFullPath(args[0]));
    search.Run();
    using Stream to = Console.OpenStandardOutput();
    using Utf8JsonWriter json = new Utf8JsonWriter(to);
    json.WriteStartObject();
    json.WriteNumber("methods", search.MethodsRead);
    json.WriteStartArray("places");
    foreach (Place place in search.Places.Distinct().OrderBy(p => p.File, StringComparer.Ordinal).ThenBy(p => p.Line))
    {
        json.WriteStartObject();
        json.WriteString("file", place.File);
        json.WriteNumber("line", place.Line);
        json.WriteString("sort", place.Sort);
        json.WriteString("what", place.What);
        json.WriteString("where", place.Where);
        json.WriteEndObject();
    }
    json.WriteEndArray();
    json.WriteEndObject();
    return 0;
}
catch (Exception e)
{
    err.WriteLine(e is Unreadable ? e.Message : e.GetType().Name + ": " + e.Message);
    return 1;
}

/// <summary>Something that keeps this program from knowing the answer.</summary>
sealed class Unreadable(string message) : Exception(message);

/// <summary>One finding. Line is 0 when it is not known. Sort is one of the words that godot_names.py knows.</summary>
sealed record Place(string File, int Line, string Sort, string What, string Where);

/// <summary>
/// A type as compiled code writes it: its name, the dll it is from, and the types it is made of (what stands between its
/// angle brackets, or what it is an array of). "!0" is the first T of a class, "!!0" the first T of a method.
/// </summary>
sealed class Kind(string name, string home, params Kind[] of)
{
    public readonly string Name = name, Home = home;
    public readonly Kind[] Of = of;

    /// <summary>A StringName, a NodePath, or something that holds one.</summary>
    public bool HoldsName => Name is "Godot.StringName" or "Godot.NodePath" || Of.Any(k => k.HoldsName);

    /// <summary>What GodotSharp makes a name for when it turns a value of Godot's into this type. A Callable and a Signal
    /// carry the name of a method or a signal.</summary>
    public bool NeedsName => Name is "Godot.StringName" or "Godot.NodePath" or "Godot.Callable" or "Godot.Signal"
                             || Of.Any(k => k.NeedsName);

    /// <summary>An Array or Dictionary of Godot's that holds names. It has no objects in it, and makes one for each that is read.</summary>
    public bool IsGodotsContainer => Name.StartsWith("Godot.Collections.") && HoldsName || Of.Any(k => k.IsGodotsContainer);

    /// <summary>The T's of this type, such as "!0".</summary>
    public IEnumerable<string> Open => Name[0] == '!' ? [Name] : Of.SelectMany(k => k.Open);

    /// <summary>This type with real types in place of its T's.</summary>
    public Kind Fill(Kind[] ofClass, Kind[] ofMethod)
    {
        if (Name[0] == '!') return Pick(Name, ofClass, ofMethod) ?? this;
        return Of.Length == 0 ? this : new Kind(Name, Home, [.. Of.Select(k => k.Fill(ofClass, ofMethod))]);
    }

    public static Kind Pick(string open, Kind[] ofClass, Kind[] ofMethod)
    {
        Kind[] from = open.StartsWith("!!") ? ofMethod : ofClass;
        int n = int.Parse(open.TrimStart('!'));
        return n < from.Length ? from[n] : null;
    }

    public override string ToString() => Of.Length == 0 ? Name : Name + "<" + string.Join(",", Of.Select(k => k.ToString())) + ">";

    /// <summary>The type as a person writes it: Array&lt;StringName&gt;.</summary>
    public string Shown
    {
        get
        {
            if (Name == "[]") return Of[0].Shown + "[]";
            string shown = Regex.Replace(Name[(Name.LastIndexOf('.') + 1)..].Replace('/', '.'), "`[0-9]+", "");
            return Of.Length == 0 || Of[0].Name[0] == '!' ? shown : shown + "<" + string.Join(", ", Of.Select(k => k.Shown)) + ">";
        }
    }
}

/// <summary>A method that lies in one of the files that were read.</summary>
sealed class Method(Dll dll, string type, MethodDefinitionHandle handle)
{
    public readonly Dll In = dll;
    public readonly string Type = type;
    public readonly MethodDefinitionHandle Handle = handle;
    public readonly MethodDefinition Data = dll.Data.GetMethodDefinition(handle);
    public readonly string Name = dll.Data.GetString(dll.Data.GetMethodDefinition(handle).Name);
    public readonly MethodSignature<Kind> Signature = dll.Data.GetMethodDefinition(handle).DecodeSignature(dll, null);

    /// <summary>When it makes a name: "" for always, "!0" or "!!0" for when a name takes the place of that T.</summary>
    public readonly HashSet<string> Makes = [];
    public readonly List<(Method By, Use As, bool IsCall)> UsedBy = [];

    public bool IsStart => Name == ".cctor";  // the static constructor: it runs once, and fills the static fields

    /// <summary>The types that it hands out through its parameters.</summary>
    public IEnumerable<int> Outs()
    {
        foreach (ParameterHandle p in Data.GetParameters())
        {
            Parameter parameter = In.Data.GetParameter(p);
            if (parameter.SequenceNumber > 0 && (parameter.Attributes & ParameterAttributes.Out) != 0) yield return parameter.SequenceNumber - 1;
        }
    }
}

/// <summary>A method as some code calls it: with real types in place of T. Method is null when it is .NET's own.</summary>
sealed class Use(Kind owner, string name, MethodSignature<Kind> signature, Kind[] with, Method method)
{
    public readonly Kind Owner = owner;
    public readonly string Name = name;
    public readonly Kind[] With = with;
    public readonly Method Method = method;
    public readonly MethodSignature<Kind> Signature = signature;

    public Kind Returns => Signature.ReturnType.Fill(Owner.Of, With);
    public Kind Given(string open) => Kind.Pick(open, Owner.Of, With);

    /// <summary>The member as a person writes it: Node.Name, Callable.From&lt;StringName&gt;.</summary>
    public string Shown
    {
        get
        {
            if (Name == ".ctor") return "new " + Owner.Shown;
            if (Name == "GetEnumerator") return "foreach over " + Owner.Shown;
            if (Name == "get_Item") return Owner.Shown + "[...]";
            if (Name == "op_Explicit") return "a " + Owner.Shown + " turned into a " + Returns.Shown;
            string member = Regex.Replace(Name, "^(get|set|add|remove)_", "");
            return Owner.Shown + "." + member + (With.Length == 0 ? "" : "<" + string.Join(", ", With.Select(k => k.Shown)) + ">");
        }
    }
}

/// <summary>A built file: its types and methods, and the code in them.</summary>
sealed class Dll : ISignatureTypeProvider<Kind, object>
{
    private static readonly Dictionary<int, OperandType> Operands = typeof(OpCodes).GetFields(BindingFlags.Public | BindingFlags.Static)
        .Select(f => (OpCode)f.GetValue(null)).ToDictionary(c => (int)(ushort)c.Value, c => c.OperandType);

    public readonly string Name;
    public readonly PEReader File;
    public readonly MetadataReader Data;
    public readonly Dictionary<string, TypeDefinitionHandle> Types = [];
    public readonly Dictionary<string, List<Method>> Methods = [];
    private readonly Dictionary<MethodDefinitionHandle, Method> _methods = [];
    private readonly Dictionary<EntityHandle, Use> _uses = [];
    private readonly Dictionary<string, Dll> _all;

    public Dll(string path, Dictionary<string, Dll> all)
    {
        File = new PEReader(new MemoryStream(System.IO.File.ReadAllBytes(path)));
        if (!File.HasMetadata) throw new BadImageFormatException(Path.GetFileName(path) + " is not made by .NET");
        Data = File.GetMetadataReader();
        Name = Data.GetString(Data.GetAssemblyDefinition().Name);
        _all = all;
        foreach (TypeDefinitionHandle t in Data.TypeDefinitions)
        {
            string type = GetTypeFromDefinition(Data, t, 0).Name;
            Types[type] = t;
            Methods[type] = [.. Data.GetTypeDefinition(t).GetMethods().Select(m => _methods[m] = new Method(this, type, m))];
        }
    }

    public IEnumerable<Method> AllMethods => _methods.Values;

    public Kind Base(string type)
    {
        EntityHandle b = Data.GetTypeDefinition(Types[type]).BaseType;
        return b.IsNil ? null : KindOf(b);
    }

    public Kind KindOf(EntityHandle h) => h.Kind switch
    {
        HandleKind.TypeDefinition => GetTypeFromDefinition(Data, (TypeDefinitionHandle)h, 0),
        HandleKind.TypeReference => GetTypeFromReference(Data, (TypeReferenceHandle)h, 0),
        HandleKind.TypeSpecification => Data.GetTypeSpecification((TypeSpecificationHandle)h).DecodeSignature(this, null),
        _ => new Kind("?", ""),
    };

    /// <summary>What an instruction calls.</summary>
    public Use UseOf(EntityHandle h)
    {
        if (_uses.TryGetValue(h, out Use known)) return known;
        EntityHandle to = h;
        Kind[] with = [];
        if (h.Kind == HandleKind.MethodSpecification)
        {
            MethodSpecification s = Data.GetMethodSpecification((MethodSpecificationHandle)h);
            with = [.. s.DecodeSignature(this, null)];
            to = s.Method;
        }
        if (to.Kind == HandleKind.MethodDefinition)
        {
            Method own = _methods[(MethodDefinitionHandle)to];
            int open = Data.GetTypeDefinition(Types[own.Type]).GetGenericParameters().Count;
            Kind owner = new Kind(own.Type, Name, [.. Enumerable.Range(0, open).Select(i => new Kind("!" + i, ""))]);
            return _uses[h] = new Use(owner, own.Name, own.Signature, with, own);
        }
        MemberReference r = Data.GetMemberReference((MemberReferenceHandle)to);
        Kind of = KindOf(r.Parent);
        string name = Data.GetString(r.Name);
        MethodSignature<Kind> signature = r.DecodeMethodSignature(this, null);
        return _uses[h] = new Use(of, name, signature, with, Find(of, name, signature));
    }

    /// <summary>The method that is meant, or null when it lies in none of the files that were read: then it is .NET's own.</summary>
    private Method Find(Kind owner, string name, MethodSignature<Kind> wanted)
    {
        for (Kind at = owner; at != null && _all.TryGetValue(at.Home, out Dll dll);)
        {
            if (!dll.Types.ContainsKey(at.Name)) break;
            string text = Text(wanted);
            Method found = dll.Methods[at.Name].FirstOrDefault(m => m.Name == name && Text(m.Signature) == text);
            if (found != null) return found;
            at = dll.Base(at.Name);
        }
        if (_all.ContainsKey(owner.Home)) throw new Unreadable($"{Name}.dll uses {owner.Shown}.{name}, which {owner.Home}.dll does not have. They are not of the same build");
        return null;
    }

    private static string Text(MethodSignature<Kind> s) => s.GenericParameterCount + s.ReturnType.ToString() + "(" + string.Join(",", s.ParameterTypes) + ")";

    /// <summary>The field that an instruction reads or writes: whose it is and what it is called.</summary>
    public (Kind Owner, string Name) FieldOf(EntityHandle h)
    {
        if (h.Kind == HandleKind.FieldDefinition)
        {
            FieldDefinition f = Data.GetFieldDefinition((FieldDefinitionHandle)h);
            return (GetTypeFromDefinition(Data, f.GetDeclaringType(), 0), Data.GetString(f.Name));
        }
        MemberReference r = Data.GetMemberReference((MemberReferenceHandle)h);
        return (KindOf(r.Parent), Data.GetString(r.Name));
    }

    /// <summary>The instructions of a method that name a method or a field.</summary>
    public IEnumerable<(int At, ILOpCode Code, EntityHandle To)> Code(Method m)
    {
        if (m.Data.RelativeVirtualAddress == 0) yield break;
        BlobReader r = File.GetMethodBody(m.Data.RelativeVirtualAddress).GetILReader();
        while (r.RemainingBytes > 0)
        {
            int at = r.Offset, code = r.ReadByte();
            if (code == 0xFE) code = 0xFE00 | r.ReadByte();
            if (!Operands.TryGetValue(code, out OperandType operand)) throw new Unreadable($"{Name}.dll holds an instruction that .NET does not know, in {m.Type}.{m.Name}");
            switch (operand)
            {
                case OperandType.InlineMethod:
                case OperandType.InlineField:
                    yield return (at, (ILOpCode)code, (EntityHandle)MetadataTokens.Handle(r.ReadInt32()));
                    break;
                case OperandType.InlineNone: break;
                case OperandType.ShortInlineBrTarget:
                case OperandType.ShortInlineI:
                case OperandType.ShortInlineVar: r.Offset += 1; break;
                case OperandType.InlineVar: r.Offset += 2; break;
                case OperandType.InlineI8:
                case OperandType.InlineR: r.Offset += 8; break;
                case OperandType.InlineSwitch:
                    int ways = r.ReadInt32();
                    r.Offset += 4 * ways;
                    break;
                default: r.Offset += 4; break;
            }
        }
    }

    // How a signature is read: one method for each thing that can stand in it.
    public Kind GetTypeFromDefinition(MetadataReader data, TypeDefinitionHandle h, byte raw)
    {
        TypeDefinition t = data.GetTypeDefinition(h);
        string name = data.GetString(t.Name), space = data.GetString(t.Namespace);
        if (!t.GetDeclaringType().IsNil) return new Kind(GetTypeFromDefinition(data, t.GetDeclaringType(), 0).Name + "/" + name, Name);
        return new Kind(space == "" ? name : space + "." + name, Name);
    }

    public Kind GetTypeFromReference(MetadataReader data, TypeReferenceHandle h, byte raw)
    {
        TypeReference t = data.GetTypeReference(h);
        string name = data.GetString(t.Name), space = data.GetString(t.Namespace);
        if (t.ResolutionScope.Kind == HandleKind.TypeReference)
        {
            Kind outer = GetTypeFromReference(data, (TypeReferenceHandle)t.ResolutionScope, 0);
            return new Kind(outer.Name + "/" + name, outer.Home);
        }
        string home = t.ResolutionScope.Kind == HandleKind.AssemblyReference
            ? data.GetString(data.GetAssemblyReference((AssemblyReferenceHandle)t.ResolutionScope).Name) : Name;
        return new Kind(space == "" ? name : space + "." + name, home);
    }

    public Kind GetTypeFromSpecification(MetadataReader data, object _, TypeSpecificationHandle h, byte raw) => data.GetTypeSpecification(h).DecodeSignature(this, null);
    public Kind GetPrimitiveType(PrimitiveTypeCode code) => new Kind(code.ToString(), "");
    public Kind GetGenericInstantiation(Kind type, ImmutableArray<Kind> of) => new Kind(type.Name, type.Home, [.. of]);
    public Kind GetGenericTypeParameter(object _, int i) => new Kind("!" + i, "");
    public Kind GetGenericMethodParameter(object _, int i) => new Kind("!!" + i, "");
    public Kind GetSZArrayType(Kind of) => new Kind("[]", "", of);
    public Kind GetArrayType(Kind of, ArrayShape shape) => new Kind("[]", "", of);
    public Kind GetByReferenceType(Kind of) => new Kind("&", "", of);
    public Kind GetPointerType(Kind of) => new Kind("*", "", of);
    public Kind GetPinnedType(Kind of) => of;
    public Kind GetModifiedType(Kind modifier, Kind type, bool required) => type;
    public Kind GetFunctionPointerType(MethodSignature<Kind> s) => new Kind("fn", "", [s.ReturnType, .. s.ParameterTypes]);
}

/// <summary>The search itself.</summary>
sealed class Search
{
    private const string Made = "/.godot/mono/temp/obj/";  // where a build puts the code that Godot's generator writes

    public readonly List<Place> Places = [];
    public int MethodsRead;

    private readonly Dictionary<string, Dll> _all = [];
    private readonly Dll _game;
    private readonly MetadataReader _lines;
    private readonly string _root;  // the folder of the game as the build wrote it

    public Search(string path)
    {
        string folder = Path.GetDirectoryName(path);
        foreach (string needed in new[] { path, Path.ChangeExtension(path, ".pdb"), Path.Combine(folder, "GodotSharp.dll") })
        {
            if (!File.Exists(needed)) throw new Unreadable($"{Path.GetFileName(needed)} is missing in {folder}");
        }
        _game = new Dll(path, _all);
        _all[_game.Name] = _game;
        foreach (string other in Directory.GetFiles(folder, "*.dll").Where(f => f != path).Order())
        {
            try
            {
                Dll dll = new Dll(other, _all);
                _all.TryAdd(dll.Name, dll);
            }
            catch (BadImageFormatException) when (Path.GetFileName(other) != "GodotSharp.dll") { }  // not made by .NET
        }
        byte[] pdb = File.ReadAllBytes(Path.ChangeExtension(path, ".pdb"));
        _lines = MetadataReaderProvider.FromPortablePdbStream(new MemoryStream(pdb)).GetMetadataReader();
        BlobContentId id = new BlobContentId(_lines.DebugMetadataHeader.Id);
        if (!_game.File.ReadDebugDirectory().Any(e => e.Type == DebugDirectoryEntryType.CodeView
                && _game.File.ReadCodeViewDebugDirectoryData(e).Guid == id.Guid && e.Stamp == id.Stamp))
        {
            throw new Unreadable("Game.pdb is not of the same build as Game.dll");
        }
        string made = _lines.Documents.Select(PathOf).FirstOrDefault(d => d.Contains(Made));
        _root = made == null ? null : made[..(made.IndexOf(Made) + 1)];
    }

    public void Run()
    {
        LearnWhatMakesNames();
        foreach (Method m in _game.AllMethods.Where(m => m.Data.RelativeVirtualAddress != 0 && IsOwn(m)))
        {
            MethodsRead++;
            LookAt(m);
        }
        foreach (string type in _game.Types.Keys) LookAtType(type);
    }

    // ----------------------------------------------------------------- what makes a name
    private static bool IsCall(ILOpCode code) => code is ILOpCode.Call or ILOpCode.Callvirt or ILOpCode.Newobj or ILOpCode.Ldftn or ILOpCode.Ldvirtftn;

    /// <summary>
    /// The virtual methods of a class with T in it, its own and those it inherits. They can run without a call that shows what T
    /// is: the class of an async method has one that .NET calls, and a node has some that Godot calls.
    /// </summary>
    private IEnumerable<Use> Virtuals(Kind type)
    {
        for (Kind at = type; at != null && at.Of.Length > 0 && _all.TryGetValue(at.Home, out Dll dll); at = dll.Base(at.Name)?.Fill(at.Of, []))
        {
            foreach (Method m in dll.Methods[at.Name].Where(m => (m.Data.Attributes & MethodAttributes.Virtual) != 0 && (dll != _game || IsOwn(m))))
            {
                yield return new Use(at, m.Name, m.Signature, [], m);
            }
        }
    }

    /// <summary>Whether such a method makes a T, and this class has a name in place of T.</summary>
    private bool MakesThrough(Kind type) => Virtuals(type).Any(MakesT);

    private static bool MakesT(Use use) => use.Method.Makes.Any(when => when != "" && use.Given(when) is { NeedsName: true });

    /// <summary>Fills Method.Makes for every method of every file, from the makers upwards to whoever calls them.</summary>
    private void LearnWhatMakesNames()
    {
        Queue<(Method, string)> news = new();
        void Learn(Method m, string when)
        {
            if (m.Makes.Add(when)) news.Enqueue((m, when));
        }
        List<Method> InSharp(string type, string name) => _all.TryGetValue("GodotSharp", out Dll sharp) && sharp.Methods.TryGetValue(type, out List<Method> methods)
            ? [.. methods.Where(m => m.Name == name && m.Signature.ParameterTypes.Length > 0)] : [];
        List<Method> names = InSharp("Godot.StringName", ".ctor"), paths = InSharp("Godot.NodePath", ".ctor");
        // This one decides by looking at what T is. All code that takes a value of an open type T from Godot goes through it.
        Method convert = InSharp("Godot.NativeInterop.VariantUtils", "ConvertTo").SingleOrDefault(m => m.Signature.GenericParameterCount == 1);
        if (names.Count == 0 || paths.Count == 0 || convert == null) throw new Unreadable("GodotSharp.dll is not as this check knows it. Look at what makes a name in it, and at tools/godot_names.cs");
        foreach (Dll dll in _all.Values)
        {
            foreach (Method m in dll.AllMethods.Where(m => !m.IsStart && m != convert))
            {
                foreach ((int _, ILOpCode code, EntityHandle to) in dll.Code(m))
                {
                    if (!IsCall(code) || dll.UseOf(to) is not { Method: not null } use) continue;
                    use.Method.UsedBy.Add((m, use, true));
                    if (dll == _game && code == ILOpCode.Newobj) foreach (Use through in Virtuals(use.Owner)) through.Method.UsedBy.Add((m, through, false));
                }
            }
        }
        foreach (Method m in names.Concat(paths)) Learn(m, "");
        Learn(convert, "!!0");
        while (news.TryDequeue(out (Method Of, string When) one))
        {
            foreach ((Method by, Use use, bool isCall) in one.Of.UsedBy)
            {
                if (one.When == "")
                {
                    if (isCall) Learn(by, "");
                }
                else if (use.Given(one.When) is { } given)
                {
                    if (given.NeedsName) Learn(by, "");
                    foreach (string open in given.Open) Learn(by, open);
                }
            }
        }
    }

    /// <summary>What a call of the game does: the sort of finding, and what to call it. Null when it makes no name.</summary>
    private (string Sort, string What)? Judge(ILOpCode code, Use use)
    {
        Method m = use.Method;
        if (m == null || use.Name.StartsWith("remove_")) return null;  // .NET's own hands back the very object it was given
        bool making = code == ILOpCode.Newobj;
        if (m.In != _game)
        {
            Kind gives = making ? use.Owner : use.Returns;
            if (use.Owner.Name is "Godot.StringName" or "Godot.NodePath" && gives.HoldsName && (making || use.Name == "op_Implicit")) return ("text", use.Owner.Shown);
            if (making && gives.HoldsName) return ("container", use.Shown);
            if (gives.HoldsName || m.Outs().Any(i => use.Signature.ParameterTypes[i].Fill(use.Owner.Of, use.With).HoldsName)) return ("gives", use.Shown);
            if (m.Makes.Contains("")) return (use.Name.StartsWith("add_") ? "event" : "gives", use.Shown);
        }
        else if (use.Name.StartsWith("add_") && !IsOwn(m) && TakesName(DelegateOf(m))) return ("event", use.Shown);  // a [Signal] of the game
        else if (making && MakesThrough(use.Owner)) return ("gives", use.Shown);
        if (!MakesT(use)) return null;
        return (use.Owner.Name == "Godot.Callable" ? "event" : "gives", use.Shown);
    }

    private Method DelegateOf(Method add)
    {
        Kind type = add.Signature.ParameterTypes[0];
        return _game.Methods.GetValueOrDefault(type.Name)?.FirstOrDefault(m => m.Name == "Invoke");
    }

    private static bool TakesName(Method m) => m != null && m.Signature.ParameterTypes.Any(p => p.NeedsName);

    // ----------------------------------------------------------------- the code of the game
    /// <summary>
    /// Each place in a method that makes names. A static constructor runs once and fills the static fields, so what it makes is
    /// kept. But a method that it gives to Godot gets a new name at each call all the same.
    /// </summary>
    private void LookAt(Method m)
    {
        bool made = false;
        foreach ((int at, ILOpCode code, EntityHandle to) in _game.Code(m))
        {
            if (IsCall(code) && Judge(code, _game.UseOf(to)) is { } found)
            {
                if (m.IsStart && found.Sort != "event") made = true;
                else Add(m, at, found.Sort, found.What);
            }
            else if (code == ILOpCode.Ldsfld && HandedIn(_game.FieldOf(to)) is { } what) Add(m, at, "called", what);
            else if (code == ILOpCode.Stsfld && m.IsStart)
            {
                LookAtField(m, at, _game.FieldOf(to), made);
                made = false;
            }
        }
        bool replaces = (m.Data.Attributes & (MethodAttributes.Virtual | MethodAttributes.NewSlot)) == MethodAttributes.Virtual;
        if (replaces && TakesName(m) && IsGodots(m)) Add(m, 0, "override", Shown(m));
    }

    /// <summary>MethodName.OnHit stands where Godot is to call OnHit, and PropertyName.Title where it is to set Title. When that
    /// takes a name, Godot makes a new one each time.</summary>
    private string HandedIn((Kind Owner, string Name) field)
    {
        string list = field.Owner.Name;
        if (field.Owner.Home != _game.Name || !Regex.IsMatch(list, "/(Method|Property)Name$")) return null;
        string type = list[..list.LastIndexOf('/')];
        bool takes = _game.Methods[type].Any(m => m.Name == field.Name && TakesName(m)) || Members(type).Any(m => m.Name == field.Name && m.Kind.NeedsName);
        return takes ? Shown(type) + "." + field.Name : null;
    }

    /// <summary>A static field that a static constructor fills. Whether a name in it stays, and is not made anew at each reading.</summary>
    private void LookAtField(Method m, int at, (Kind Owner, string Name) filled, bool made)
    {
        if (filled.Owner.Home != _game.Name) return;
        FieldDefinition field = _game.Data.GetTypeDefinition(_game.Types[filled.Owner.Name]).GetFields().Select(_game.Data.GetFieldDefinition)
            .First(f => _game.Data.GetString(f.Name) == filled.Name);
        Kind kind = field.DecodeSignature(_game, null);
        string what = Shown(filled.Owner.Name) + "." + Regex.Replace(filled.Name, "^<(.+)>k__BackingField$", "$1");
        if (kind.IsGodotsContainer) Add(m, at, "container", what);
        else if (made && kind.HoldsName && (field.Attributes & FieldAttributes.InitOnly) == 0) Add(m, at, "loose", what);
    }

    /// <summary>The fields and properties of a class.</summary>
    private IEnumerable<(string Name, Kind Kind, CustomAttributeHandleCollection Marks)> Members(string type)
    {
        TypeDefinition data = _game.Data.GetTypeDefinition(_game.Types[type]);
        foreach (FieldDefinition f in data.GetFields().Select(_game.Data.GetFieldDefinition))
        {
            yield return (_game.Data.GetString(f.Name), f.DecodeSignature(_game, null), f.GetCustomAttributes());
        }
        foreach (PropertyDefinition p in data.GetProperties().Select(_game.Data.GetPropertyDefinition))
        {
            yield return (_game.Data.GetString(p.Name), p.DecodeSignature(_game, null).ReturnType, p.GetCustomAttributes());
        }
    }

    /// <summary>What no code of the game shows: what Godot puts into a node, and what a class inherits.</summary>
    private void LookAtType(string type)
    {
        foreach ((string name, Kind kind, CustomAttributeHandleCollection marks) in Members(type))
        {
            if (kind.HoldsName && marks.Any(IsExport)) AddDeclared(type, @"\b(StringName|NodePath)\b.*\b" + Regex.Escape(name) + @"\b", "export", Shown(type) + "." + name);
        }
        if (_game.Base(type) is { } from && MakesThrough(from)) AddDeclared(type, @"\bclass\s+" + Regex.Escape(Shown(type).Split('.')[^1]) + @"\b", "gives", from.Shown);
    }

    private bool IsExport(CustomAttributeHandle h)
    {
        EntityHandle made = _game.Data.GetCustomAttribute(h).Constructor;
        return made.Kind == HandleKind.MemberReference && _game.KindOf(_game.Data.GetMemberReference((MemberReferenceHandle)made).Parent).Name == "Godot.ExportAttribute";
    }

    /// <summary>Whether a method takes the place of one of Godot's, so that Godot calls it.</summary>
    private bool IsGodots(Method m)
    {
        string wanted = string.Join(",", m.Signature.ParameterTypes);
        for (Kind at = _game.Base(m.Type); at != null && _all.TryGetValue(at.Home, out Dll dll); at = dll.Base(at.Name))
        {
            if (dll != _game && dll.Methods[at.Name].Any(o => o.Name == m.Name && string.Join(",", o.Signature.ParameterTypes) == wanted)) return true;
        }
        return false;
    }

    // ----------------------------------------------------------------- files, lines and names for people
    private string PathOf(DocumentHandle h) => h.IsNil ? "" : _lines.GetString(_lines.GetDocument(h).Name).Replace('\\', '/');

    private IEnumerable<SequencePoint> Points(Method m) => _lines.GetMethodDebugInformation(m.Handle.ToDebugInformationHandle()).GetSequencePoints().Where(p => !p.IsHidden);

    /// <summary>Whether a person or an agent wrote it. What has no line is counted as theirs.</summary>
    private bool IsOwn(Method m) => !Points(m).Take(1).Any(p => IsMade(p.Document));

    /// <summary>Whether the build made this file. A name that a #line gives to a part of another file has no checksum.</summary>
    private bool IsMade(DocumentHandle h) => PathOf(h).Contains(Made) && !_lines.GetDocument(h).Hash.IsNil;

    private string Relative(string file) => _root != null && file.StartsWith(_root, StringComparison.OrdinalIgnoreCase) ? file[_root.Length..] : file;

    private void Add(Method m, int at, string sort, string what)
    {
        List<SequencePoint> points = [.. Points(m)];
        if (points.Count == 0) { AddDeclared(m.Type, null, sort, what, Shown(m)); return; }
        SequencePoint point = points.LastOrDefault(p => p.Offset <= at, points[0]);
        Places.Add(new Place(Relative(PathOf(point.Document)), point.StartLine, sort, what, Shown(m)));
    }

    /// <summary>For what has no line of its own: look for it in the files of its class.</summary>
    private void AddDeclared(string type, string pattern, string sort, string what, string where = null)
    {
        string outer = type.Split('/')[0];
        List<string> files = [.. _game.AllMethods.Where(m => m.Type.Split('/')[0] == outer).SelectMany(Points).Select(p => p.Document)
            .Concat(FilesOf(_game.Types[outer])).Where(d => !IsMade(d)).Select(PathOf).Distinct()];
        foreach (string file in files.Where(f => pattern != null && File.Exists(f)))
        {
            int line = Array.FindIndex(File.ReadAllLines(file), text => Regex.IsMatch(text, pattern)) + 1;
            if (line == 0) continue;
            Places.Add(new Place(Relative(file), line, sort, what, where ?? Shown(type)));
            return;
        }
        Places.Add(new Place(files.Count == 0 ? "" : Relative(files[0]), 0, sort, what, where ?? Shown(type)));
    }

    /// <summary>The files of a class in which no method of it lies. Its entry in the pdb lists them.</summary>
    private IEnumerable<DocumentHandle> FilesOf(TypeDefinitionHandle type)
    {
        Guid files = new Guid("932E74BC-DBA9-4478-8D46-0F32A7BAB3D3");
        foreach (CustomDebugInformationHandle h in _lines.GetCustomDebugInformation(type))
        {
            CustomDebugInformation info = _lines.GetCustomDebugInformation(h);
            if (_lines.GetGuid(info.Kind) != files) continue;
            BlobReader r = _lines.GetBlobReader(info.Value);
            while (r.RemainingBytes > 0) yield return MetadataTokens.DocumentHandle(r.ReadCompressedInteger());
        }
    }

    /// <summary>A class as a person writes it. What the compiler makes of a lambda or an async method lies in classes of
    /// its own, whose names begin with a "<".</summary>
    private static string Shown(string type)
    {
        string[] parts = type.Split('/');
        string shown = new Kind(string.Join("/", parts.Take(1).Concat(parts.Skip(1).TakeWhile(p => p[0] != '<'))), "").Shown;
        return Regex.Replace(shown, "^<.*>F[0-9A-F]+__", "");  // a class that only its own file can see
    }

    private string Shown(Method m)
    {
        MethodDefinitionHandle asked = _lines.GetMethodDebugInformation(m.Handle.ToDebugInformationHandle()).GetStateMachineKickoffMethod();
        if (!asked.IsNil) return Shown(_game.AllMethods.First(o => o.Handle == asked));
        Match inside = Regex.Match(m.Name, "^<+([^<>]+)>");  // <_Ready>b__20_0 is a lambda in _Ready
        string name = Regex.Replace(inside.Success ? inside.Groups[1].Value : m.Name, "^(get|set|init|add|remove)_", "");
        string type = Shown(m.Type);
        return name is ".ctor" or ".cctor" ? type : type + "." + name[(name.LastIndexOf('.') + 1)..];
    }
}
