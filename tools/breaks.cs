// What tools/breaks.py builds the rules with: `Break` stands at each place that can be broken, and this program plays the game's own tests with one of them broken at a time.
//   Break <seconds of work that the tests take, or 0> <seconds until it has to end> <place> <place> ...
// With 0 it plays them as the game is first, and says "0 <those seconds> <test that fails as it is>". Then "<place> seen" or "<place> passed", or "<place>
// endless" when the tests did not come to their end, or the rules take no other number there. Then it stops, for nobody can end them. What counts is the time that they have worked, and not
// how long a busy computer let them wait. When its own time is over it ends without a word about the place that it was at.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Linq;
using System.Reflection;
using System.Threading;
using Game.Sim;

public static class Break
{
    private static readonly Dictionary<int, string> Names = new Dictionary<int, string> { /* each place of a number, and its name */ };
    private static readonly List<KeyValuePair<string, Action>> Tests = typeof(SimTests.Tests).Assembly.GetTypes().OrderBy(one => one.FullName, StringComparer.Ordinal)
        .Select(one => one.GetField("All", BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic)).Where(all => all != null && all.FieldType == typeof(KeyValuePair<string, Action>[]))
        .SelectMany(all => (KeyValuePair<string, Action>[])all.GetValue(null)).ToList(); // in Tests.cs and ForestTests.cs, and not those of every game
    private static int _at, _other; // the place that is broken, 0: none. What its number is then
    private static bool _asks;

    private static int Larger(int value) { return value + Math.Max(1, Math.Abs(value) / 4); }
    public static int Number(int place, int value) { return _at == place ? Larger(value) : value; }
    public static bool Turn(int place, bool value) { return _at == place ? !value : value; }
    public static bool Goes(int place) { return _at != place; }

    /// <summary>A number that was not set (Tuning.cs): its own value, or the other one while it is broken.</summary>
    public static int Feel(string name, int value) { return !_asks && Names.TryGetValue(_at, out string one) && one == name ? _other : value; }

    /// <summary>A quarter larger, or smaller when the rules go no further. False when they take neither.</summary>
    private static bool Bent(string name)
    {
        int own = GameFactory.TuningDefaults().Where(one => one.Key == name).Select(one => one.Value).FirstOrDefault();
        _asks = true;
        try
        {
            foreach (int value in new[] { Larger(own), own - (Larger(own) - own) })
            {
                _other = value;
                try { GameFactory.CreateWorld(1, Tuning.Of(name, value)); return true; }
                catch (Exception) { } // the next one
            }
            return false;
        }
        finally { _asks = false; }
    }

    public static int Main(string[] args)
    {
        double usual = double.Parse(args[0], CultureInfo.InvariantCulture), late = double.Parse(args[1], CultureInfo.InvariantCulture);
        Stopwatch since = Stopwatch.StartNew();
        List<int> places = args.Skip(2).Select(int.Parse).ToList();
        Dictionary<string, long> took = new Dictionary<string, long>();
        if (usual == 0) places.Insert(0, 0);
        foreach (int place in places)
        {
            if (since.Elapsed.TotalSeconds > late) return 0;
            _at = 0;
            if (Names.TryGetValue(place, out string name) && !Bent(name)) { Say(place + " endless"); return 2; }
            _at = place;
            int red = -1;
            Thread playing = new Thread(() =>
            {
                for (int i = 0; i < Tests.Count && red < 0; i++)
                {
                    Stopwatch its = Stopwatch.StartNew();
                    try { Tests[i].Value(); }
                    catch (Exception) { red = i; }
                    if (place == 0) took[Tests[i].Key] = its.ElapsedTicks;
                }
            }, 16 << 20);
            playing.IsBackground = true;
            double before = Worked();
            playing.Start();
            bool ended = playing.Join(20);
            while (!ended && (place == 0 || Worked() - before < 5 + usual * 10))
            {
                if (since.Elapsed.TotalSeconds > late) return 0;
                ended = playing.Join(20);
            }
            if (place == 0)
            {
                usual = Math.Max(0.1, Worked() - before);
                Say("0 " + usual.ToString("0.0", CultureInfo.InvariantCulture) + " " + (red < 0 ? "" : Tests[red].Key));
                if (red >= 0) return 1;
                Tests.Sort((one, other) => took[one.Key].CompareTo(took[other.Key])); // the quick ones see much of it, too
                continue;
            }
            Say(place + (!ended ? " endless" : red < 0 ? " passed" : " seen"));
            if (!ended) return 2;
            if (red > 0) { Tests.Insert(0, Tests[red]); Tests.RemoveAt(red + 1); } // it sees much, so it is asked first the next time
        }
        return 0;
    }

    private static void Say(string what) { Console.Out.WriteLine(what); Console.Out.Flush(); }

    private static double Worked()
    {
        using Process me = Process.GetCurrentProcess();
        return me.TotalProcessorTime.TotalSeconds;
    }
}
