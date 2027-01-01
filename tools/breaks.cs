// What tools/breaks.py builds the rules with: `Break` stands at each place that can be broken, and this program plays the game's own tests with one of them broken at a time.
// It says "0 <test that fails as it is>", then "<place> seen" or "<place> passed", or "<place> endless" when the tests
// did not come to their end. Then it stops, for nobody can end them. What counts is the time that they have worked, and not how long a busy computer let them wait.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Threading;

public static class Break
{
    public static int At; // 0: nothing is broken
    public static int Number(int place, int value) { return At == place ? value + Math.Max(1, Math.Abs(value) / 4) : value; }
    public static bool Turn(int place, bool value) { return At == place ? !value : value; }

    public static int Main(string[] args)
    {
        int first = int.Parse(args[0]), last = int.Parse(args[1]);
        double usual = double.Parse(args[2], System.Globalization.CultureInfo.InvariantCulture); // seconds of work, for the rules as they are
        for (At = first; At <= last; At++)
        {
            string red = null;
            Thread playing = new Thread(() =>
            {
                foreach (KeyValuePair<string, Action> test in SimTests.Tests.All)
                {
                    try { test.Value(); }
                    catch (Exception) { red = test.Key; if (At > 0) break; }
                }
            }, 16 << 20);
            playing.IsBackground = true;
            double before = Worked();
            playing.Start();
            bool ended = playing.Join(100);
            while (!ended && Worked() - before < 5 + usual * 10) ended = playing.Join(100);
            if (At == 0) Console.Out.WriteLine("0 " + Worked().ToString("0.0", System.Globalization.CultureInfo.InvariantCulture) + " " + red);
            else Console.Out.WriteLine(At + (!ended ? " endless" : red == null ? " passed" : " seen"));
            Console.Out.Flush();
            if (!ended) return 2;
        }
        return 0;
    }

    private static double Worked()
    {
        using Process me = Process.GetCurrentProcess();
        return me.TotalProcessorTime.TotalSeconds;
    }
}
