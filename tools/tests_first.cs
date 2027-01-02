// Controls: none of its own. What it finds C8 (boot smoke) would say too, but only once the builder is done.
// Reads the tests of a game and the code they are about with the compiler's own library, as text: nothing is built, nothing of the
// game runs and nothing is written. tools/tests_first.py builds this, starts it and puts what it says into words.
//
//   dotnet tests_first.dll <game_dir> [<GodotSharp.dll>]
//
// It answers with one JSON object: {"asks": [{of, form, like, gives, at}], "wrong": [{sort, file, line, what}]}. When it cannot know, it says
// why on the error stream and exits 1.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text.Json;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

string game = Path.GetFullPath(args[0]);
// Of: the type. What: the name in it that is missing. Form: how the tests use it. Gives: what they take it for. Like: one use of a name that is there in another form.
List<(string Of, string What, string Form, string Gives, string Like, string At, bool Called, bool Read)> asks = [];
HashSet<(string Sort, string File, int Line, string What)> wrong = [];
try
{
    List<MetadataReference> net = [.. ((string)AppContext.GetData("TRUSTED_PLATFORM_ASSEMBLIES")).Split(Path.PathSeparator)
        .Where(p => !Path.GetFileName(p).StartsWith("Microsoft.CodeAnalysis")).Select(p => MetadataReference.CreateFromFile(p))];
    Look([.. Files("SimTests", false), .. Files("Assets/Sim", true)], net, LanguageVersion.CSharp9, file => file.StartsWith("SimTests/"));
    if (args.Length > 1) Look([.. Files("Assets", true)], [.. net, MetadataReference.CreateFromFile(args[1])], LanguageVersion.Latest, file => file.StartsWith("Assets/Tests/"));
    foreach (var twice in asks.GroupBy(a => (a.Of, a.What)).Where(g => g.Any(a => a.Called) && g.Any(a => a.Read)))
    {
        string read = twice.First(a => a.Read).At, called = twice.First(a => a.Called).At;
        wrong.Add(("twofold", read.Split(':')[0], int.Parse(read.Split(':')[1]), $"{twice.Key.Of}.{twice.Key.What}|{called}"));
    }
    Console.Out.Write(JsonSerializer.Serialize(new
    {
        asks = asks.GroupBy(a => (a.Of, a.Form)).OrderBy(g => g.Key).Select(g => new
        {
            of = g.Key.Of, form = g.Key.Form, like = g.First().Like, gives = g.Select(a => a.Gives).Where(t => t != "").Distinct().Order(), at = g.Select(a => a.At).Distinct(),
        }),
        wrong = wrong.OrderBy(w => w.File, StringComparer.Ordinal).ThenBy(w => w.Line).Select(w => new { sort = w.Sort, file = w.File, line = w.Line, what = w.What }),
    }));
    return 0;
}
catch (Exception e)
{
    Console.Error.WriteLine($"{e.GetType().Name}: {e.Message}");
    return 1;
}

// The .cs files of a folder of the game, by their path in it.
IEnumerable<string> Files(string folder, bool deep)
{
    string at = Path.Combine(game, folder);
    return !Directory.Exists(at) ? [] : Directory.EnumerateFiles(at, "*.cs", deep ? SearchOption.AllDirectories : SearchOption.TopDirectoryOnly)
        .Select(f => Path.GetRelativePath(game, f).Replace('\\', '/')).Where(f => !f.Contains("/obj/") && !f.Contains("/bin/"));
}

void Look(List<string> files, List<MetadataReference> with, LanguageVersion version, Func<string, bool> isTest)
{
    CSharpParseOptions how = new(version, preprocessorSymbols: ["DEBUG", "TOOLS", "GODOT"]);
    List<SyntaxTree> trees = [.. files.Select(f => CSharpSyntaxTree.ParseText(File.ReadAllText(Path.Combine(game, f)), how, f))];
    CSharpCompilation all = CSharpCompilation.Create("Look", trees, with, new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary, allowUnsafe: true));
    foreach (SyntaxTree tree in trees.Where(t => isTest(t.FilePath)))
    {
        SemanticModel model = all.GetSemanticModel(tree);
        SyntaxNode root = tree.GetRoot();
        List<Diagnostic> faults = [.. model.GetDiagnostics().Where(d => d.Severity == DiagnosticSeverity.Error)];
        foreach (Diagnostic one in faults)
        {
            SyntaxNode at = root.FindNode(one.Location.SourceSpan, getInnermostNodeForTie: true);
            // That a value is not set yet follows from a call beside it that is not there
            if (one.Id is "CS0165" or "CS0161" or "CS0170" or "CS0177" or "CS0269" && at.FirstAncestorOrSelf<MemberDeclarationSyntax>() is { } whole
                && faults.Any(f => f.Id != one.Id && whole.Span.Contains(f.Location.SourceSpan))) continue;
            if (!Asked(one, at, model)) wrong.Add(("compiler", tree.FilePath, Line(at, one.Location), one.Id + ": " + one.GetMessage(CultureInfo.InvariantCulture)));  // else in the language of the computer
        }
        foreach (InvocationExpressionSyntax call in root.DescendantNodes().OfType<InvocationExpressionSyntax>()) ForEver(call, model);
        if (version != LanguageVersion.CSharp9) foreach (ExpressionSyntax said in root.DescendantNodes().OfType<ExpressionSyntax>()) Named(said, model);  // with Godot
    }

    bool OfTheGame(ISymbol s) => s != null && s.Locations.Any(l => l.IsInSource && !isTest(l.SourceTree.FilePath));

    // Whether the builder can still make this right: a name that the game's own code lacks, or has in another form.
    bool Asked(Diagnostic one, SyntaxNode at, SemanticModel model)
    {
        if (one.Location.SourceTree is null || one.Id is "CS1513" or "CS1514") return false;
        string here = at.SyntaxTree.FilePath + ":" + Line(at, one.Location);
        if (one.Id is "CS0246" or "CS0234" or "CS0426" or "CS0103")
        {
            SimpleNameSyntax name = at as SimpleNameSyntax ?? at.DescendantNodesAndSelf().OfType<SimpleNameSyntax>().LastOrDefault();
            if (name == null || !char.IsUpper(name.Identifier.ValueText[0])) return false;
            if (at.FirstAncestorOrSelf<UsingDirectiveSyntax>() is { } use) return use.Name?.ToString().StartsWith("Game") ?? false;
            if (one.Id != "CS0103") { asks.Add((name.Identifier.ValueText, "", "", "", "", here, false, false)); return true; }
            if (name.Parent is not MemberAccessExpressionSyntax dot || dot.Expression != name) return false;  // a name of the tests' own, and only qa writes those
            asks.Add(Use(name.Identifier.ValueText, dot.Name, dot, model, here));
            return true;
        }
        if (one.Id is "CS0117" or "CS1061" or "CS1501" or "CS1929")  // the last two when something of .NET's has the same name, such as Where
        {
            SimpleNameSyntax name = at as SimpleNameSyntax ?? (at as MemberAccessExpressionSyntax)?.Name ?? at.DescendantNodesAndSelf().OfType<SimpleNameSyntax>().LastOrDefault();
            ExpressionSyntax whole = name?.Parent as MemberAccessExpressionSyntax ?? name?.Parent as MemberBindingExpressionSyntax ?? name as ExpressionSyntax, of = (name?.Parent as MemberAccessExpressionSyntax)?.Expression
                ?? name?.FirstAncestorOrSelf<ConditionalAccessExpressionSyntax>()?.Expression ?? name?.FirstAncestorOrSelf<BaseObjectCreationExpressionSyntax>();
            ITypeSymbol type = of == null ? null : model.GetTypeInfo(of).Type ?? model.GetSymbolInfo(of).Symbol as ITypeSymbol;
            if (type != null && (type.TypeKind == TypeKind.Error || OfTheGame(type) && type.GetMembers(name.Identifier.ValueText).IsEmpty))
            {
                asks.Add(Use(type.Name, name, whole, model, here));
                return true;
            }
            if (type is { Name: "MethodName" or "PropertyName" or "SignalName" }) return true;  // Godot's generator writes these when the game is built
            if (one.Id is "CS0117" or "CS1061") return false;
        }
        if (one.Id.StartsWith("CS1") && one.Id.Length == 6 && at.SyntaxTree.GetDiagnostics().Any(d => d.Id == one.Id && d.Location == one.Location)) return false;  // no C# at all
        // The name is there, in another form: the wrong number of values, another type.
        foreach (SyntaxNode part in at.AncestorsAndSelf().TakeWhile(n => n is not StatementSyntax and not MemberDeclarationSyntax).SelectMany(n => n.ChildNodes().Prepend(n)).Concat(at.DescendantNodesAndSelf()))
        {
            SymbolInfo its = model.GetSymbolInfo(part);
            ISymbol found = its.Symbol ?? its.CandidateSymbols.FirstOrDefault();
            if (!OfTheGame(found) || found is INamespaceSymbol or ITypeSymbol && part is not BaseObjectCreationExpressionSyntax) continue;
            SyntaxNode shown = at.AncestorsAndSelf().FirstOrDefault(n => n is InvocationExpressionSyntax or BaseObjectCreationExpressionSyntax or BinaryExpressionSyntax) ?? part;
            asks.Add((found.ContainingType?.Name ?? found.Name, found.Name, found.Name, "", Short(shown), here, false, false));
            return true;
        }
        return false;
    }

    // How a name is used that is not there: what stands in the brackets, and what it has to give.
    (string, string, string, string, string, string, bool, bool) Use(string of, SimpleNameSyntax name, ExpressionSyntax whole, SemanticModel model, string here)
    {
        string form = name.Identifier.ValueText;
        bool called = whole.Parent is InvocationExpressionSyntax call && call.Expression == whole, read = false;
        for (; whole.Parent is MemberAccessExpressionSyntax on && on.Expression == whole; whole = on) form += "." + on.Name.Identifier.ValueText;
        ExpressionSyntax value = whole;
        if (whole.Parent is InvocationExpressionSyntax)
        {
            InvocationExpressionSyntax its = (InvocationExpressionSyntax)whole.Parent;
            form += "(" + string.Join(", ", its.ArgumentList.Arguments.Select(a => (a.RefKindKeyword.ValueText + " " + Type(model.GetTypeInfo(a.Expression).Type, a.Expression)).Trim())) + ")";
            value = its;
        }
        else if (whole.Parent is ElementAccessExpressionSyntax at && at.Expression == whole)
        {
            form += "[" + string.Join(", ", at.ArgumentList.Arguments.Select(a => Type(model.GetTypeInfo(a.Expression).Type, a.Expression))) + "]";
            value = at;
            read = !form.Contains('.');
        }
        // A function that is kept in a field can be called, compared and added: these are left out, for what is called wrong has to be wrong
        else read = whole.Parent is PrefixUnaryExpressionSyntax or IfStatementSyntax or BinaryExpressionSyntax { RawKind: not ((int)SyntaxKind.EqualsExpression or (int)SyntaxKind.NotEqualsExpression
            or (int)SyntaxKind.AddExpression or (int)SyntaxKind.SubtractExpression or (int)SyntaxKind.CoalesceExpression or (int)SyntaxKind.AsExpression or (int)SyntaxKind.IsExpression) } && !form.Contains('.');
        bool yes = value.Parent is IfStatementSyntax or WhileStatementSyntax or PrefixUnaryExpressionSyntax { RawKind: (int)SyntaxKind.LogicalNotExpression }
            or BinaryExpressionSyntax { RawKind: (int)SyntaxKind.LogicalAndExpression or (int)SyntaxKind.LogicalOrExpression };
        ITypeSymbol wanted = model.GetTypeInfo(value).ConvertedType;
        string gives = yes ? "bool" : wanted is null or { TypeKind: TypeKind.Error } or { SpecialType: SpecialType.System_Object } ? Beside(value, model) : Type(wanted, value);
        return (of, name.Identifier.ValueText, form, gives, "", here, called, read);
    }

    // What stands on the other side of == or < says what it is.
    string Beside(ExpressionSyntax value, SemanticModel model)
    {
        if (value.Parent is not BinaryExpressionSyntax two || two.IsKind(SyntaxKind.AddExpression)) return "";  // a text takes everything behind a +
        ITypeSymbol other = model.GetTypeInfo(two.Left == value ? two.Right : two.Left).Type;
        return other is null or { TypeKind: TypeKind.Error } ? "" : Type(other, value);
    }

    string Type(ITypeSymbol type, ExpressionSyntax value) => type is null or { TypeKind: TypeKind.Error } ? value is DeclarationExpressionSyntax { Designation: DiscardDesignationSyntax } ? "_" : "?"
        : type.ToDisplayString(SymbolDisplayFormat.MinimallyQualifiedFormat);

    // A name of Godot's that is made each time the line runs (tools/godot_names.py says why that can crash the game). What it makes once, in a static field, is kept.
    void Named(ExpressionSyntax said, SemanticModel model)
    {
        if (said is LiteralExpressionSyntax { RawKind: (int)SyntaxKind.NullLiteralExpression or (int)SyntaxKind.DefaultLiteralExpression }) return;
        TypeInfo its = model.GetTypeInfo(said);
        bool text = its.Type?.SpecialType == SpecialType.System_String && IsName(its.ConvertedType) || said is BaseObjectCreationExpressionSyntax && IsName(its.Type);
        ISymbol from = said is MemberAccessExpressionSyntax or IdentifierNameSyntax { Parent: not MemberAccessExpressionSyntax } or InvocationExpressionSyntax ? model.GetSymbolInfo(said).Symbol : null;
        bool gives = from is IPropertySymbol { IsIndexer: false } p && IsName(p.Type) && Writes(said) is false || from is IMethodSymbol { MethodKind: not MethodKind.Conversion } m && said is InvocationExpressionSyntax && IsName(m.ReturnType);
        if (!text && !(gives && from.ContainingAssembly?.Name == "GodotSharp")) return;
        bool function = said.Ancestors().Any(n => n is AnonymousFunctionExpressionSyntax);
        if (!function && (said.FirstAncestorOrSelf<FieldDeclarationSyntax>() is { } field && field.Modifiers.Any(SyntaxKind.StaticKeyword) && field.Modifiers.Any(SyntaxKind.ReadOnlyKeyword)
                          || said.FirstAncestorOrSelf<ConstructorDeclarationSyntax>() is { } made && made.Modifiers.Any(SyntaxKind.StaticKeyword))) return;
        if (said.FirstAncestorOrSelf<AttributeSyntax>() != null || said.FirstAncestorOrSelf<ParameterSyntax>() != null) return;
        wrong.Add(("name", said.SyntaxTree.FilePath, Line(said, said.GetLocation()), Short(said)));
    }

    static bool IsName(ITypeSymbol t) => t is { Name: "StringName" or "NodePath", ContainingNamespace.Name: "Godot" };
    static bool Writes(ExpressionSyntax said) => said.Parent is AssignmentExpressionSyntax { RawKind: (int)SyntaxKind.SimpleAssignmentExpression } to && to.Left == said;
}

static int Line(SyntaxNode at, Location where) => (where.IsInSource ? where : at.GetLocation()).GetLineSpan().StartLinePosition.Line + 1;
static string Short(SyntaxNode node) => string.Join(" ", node.ToString().Split((char[])null, StringSplitOptions.RemoveEmptyEntries)) is var t && t.Length > 90 ? t[..87] + "..." : t;

// A helper that calls itself for ever. It is certain when nothing happens before the call, and all that leads to it holds again inside of the next
// one: the same conditions come out when what the call hands over stands in the place of the parameters. So it does, whatever game is played.
void ForEver(InvocationExpressionSyntax call, SemanticModel model)
{
    if (call.Expression is not IdentifierNameSyntax and not MemberAccessExpressionSyntax { Expression: ThisExpressionSyntax }) return;
    SymbolInfo info = model.GetSymbolInfo(call);
    if ((info.Symbol ?? info.CandidateSymbols.FirstOrDefault()) is not IMethodSymbol { MethodKind: MethodKind.Ordinary } called) return;
    MethodDeclarationSyntax method = call.FirstAncestorOrSelf<MethodDeclarationSyntax>();
    if (method == null || !SymbolEqualityComparer.Default.Equals(model.GetDeclaredSymbol(method), called.OriginalDefinition)) return;
    Dictionary<string, ExpressionSyntax> given = [];
    for (int i = 0; i < call.ArgumentList.Arguments.Count; i++)
    {
        ArgumentSyntax a = call.ArgumentList.Arguments[i];
        if (!a.RefKindKeyword.IsKind(SyntaxKind.None) || i >= called.Parameters.Length || called.Parameters[i].IsParams) return;
        given[a.NameColon?.Name.Identifier.ValueText ?? called.Parameters[i].Name] = a.Expression;
    }
    foreach (ParameterSyntax p in method.ParameterList.Parameters) if (!given.ContainsKey(p.Identifier.ValueText) && p.Default != null) given[p.Identifier.ValueText] = p.Default.Value;

    List<(ExpressionSyntax If, bool Holds)> leads = [];
    for (SyntaxNode at = call; at != method; at = at.Parent)
    {
        SyntaxNode over = at.Parent;
        if (over is IfStatementSyntax fork && at != fork.Condition) leads.Add((fork.Condition, at == fork.Statement));
        else if (over is ConditionalExpressionSyntax either && at != either.Condition) leads.Add((either.Condition, at == either.WhenTrue));
        else if (over is BinaryExpressionSyntax { RawKind: (int)SyntaxKind.LogicalAndExpression or (int)SyntaxKind.LogicalOrExpression } both && at == both.Right)
            leads.Add((both.Left, both.IsKind(SyntaxKind.LogicalAndExpression)));
        else if (over is BlockSyntax block)
            foreach (StatementSyntax before in block.Statements.TakeWhile(s => s != at))
            {
                if (before is LocalFunctionStatementSyntax || before is LocalDeclarationStatementSyntax && Quiet(before)) continue;
                if (before is not IfStatementSyntax { Else: null } leaves || !Quiet(leaves.Condition)) return;
                StatementSyntax does = leaves.Statement is BlockSyntax { Statements.Count: 1 } only ? only.Statements[0] : leaves.Statement;
                if (does is not ReturnStatementSyntax { Expression: null or LiteralExpressionSyntax } and not ThrowStatementSyntax) return;
                leads.Add((leaves.Condition, false));
            }
        else if (over is not (MethodDeclarationSyntax or ArrowExpressionClauseSyntax or ExpressionStatementSyntax or ReturnStatementSyntax or ParenthesizedExpressionSyntax or ElseClauseSyntax or EqualsValueClauseSyntax
                 or VariableDeclaratorSyntax or VariableDeclarationSyntax or LocalDeclarationStatementSyntax or BinaryExpressionSyntax or IfStatementSyntax)) return;
    }
    List<string> now = [], then = [];
    foreach ((ExpressionSyntax condition, bool holds) in leads)
    {
        if (!Quiet(condition)) return;
        now.AddRange(Said(condition, holds, e => e.ToString()));
        then.AddRange(Said(condition, holds, e => e.ReplaceNodes(e.DescendantNodesAndSelf().OfType<IdentifierNameSyntax>().Where(IsParameter), (was, _) => With(was)).ToString()));
        if (condition.DescendantNodesAndSelf().OfType<IdentifierNameSyntax>().Any(n => model.GetSymbolInfo(n).Symbol is ILocalSymbol)) return;
    }
    if (then.All(t => t == "true" || now.Contains(t))) wrong.Add(("endless", call.SyntaxTree.FilePath, Line(call, call.GetLocation()), $"{called.ContainingType.Name}.{called.Name}|{Short(call)}"));

    bool IsParameter(IdentifierNameSyntax n) => given.ContainsKey(n.Identifier.ValueText) && (n.Parent is not MemberAccessExpressionSyntax dot || dot.Expression == n);
    ExpressionSyntax With(IdentifierNameSyntax was) => given[was.Identifier.ValueText] is var e && e is IdentifierNameSyntax or LiteralExpressionSyntax or MemberAccessExpressionSyntax ? e.WithoutTrivia() : SyntaxFactory.ParenthesizedExpression(e.WithoutTrivia());
    // Nothing in it does anything: it only looks.
    static bool Quiet(SyntaxNode n) => !n.DescendantNodesAndSelf().Any(d => d is InvocationExpressionSyntax or BaseObjectCreationExpressionSyntax or AssignmentExpressionSyntax or PostfixUnaryExpressionSyntax
                                                                           or PrefixUnaryExpressionSyntax { RawKind: (int)SyntaxKind.PreIncrementExpression or (int)SyntaxKind.PreDecrementExpression });
}

// The single things that a condition says, when it holds or does not: "a != b", and never "b != a" or "!(a == b)".
static IEnumerable<string> Said(ExpressionSyntax e, bool holds, Func<ExpressionSyntax, string> text)
{
    while (e is ParenthesizedExpressionSyntax inside) e = inside.Expression;
    if (e is PrefixUnaryExpressionSyntax { RawKind: (int)SyntaxKind.LogicalNotExpression } not) return Said(not.Operand, !holds, text);
    if (e is BinaryExpressionSyntax two)
    {
        if (two.IsKind(holds ? SyntaxKind.LogicalAndExpression : SyntaxKind.LogicalOrExpression)) return [.. Said(two.Left, holds, text), .. Said(two.Right, holds, text)];
        string left = Plain(text(two.Left)), right = Plain(text(two.Right)), how = two.OperatorToken.ValueText;
        if (!holds) how = how switch { "==" => "!=", "!=" => "==", "<" => ">=", ">=" => "<", ">" => "<=", "<=" => ">", _ => "" };
        if (how is "==" or "!=" && string.CompareOrdinal(left, right) > 0) (left, right) = (right, left);
        if (how is ">" or ">=") (left, how, right) = (right, how == ">" ? "<" : "<=", left);
        if (left == right && how is "==" or "<=") return ["true"];
        if (how is "==" or "!=" or "<" or "<=") return [$"{left} {how} {right}"];
    }
    return [(holds ? "" : "not ") + Plain(text(e))];
}

static string Plain(string text) => string.Concat(text.Where(c => !char.IsWhiteSpace(c)));
