// Plays the rules of a sketch with its three stand-ins, 20 rounds each, without Godot. tools/sketch.py builds and starts it, and reads
// the lines it prints: "round <hand> <ticks, or -1 when it had no end> <won> <points>", "stopped ...", "again no" and
// "replay no": the recording, played again, goes another way. What the rules print themselves is heard by nobody.
// The one argument is the file for the recording: the first round of the fair one that ended, the moments after it, and what begins the next.

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;
using Game.Sim;

static class Runner
{
    const int Rounds = 20, Most = 18000; // five minutes of the game
    const int After = 150, Next = 90; // ticks: the end is looked at, and the next round has begun

    static readonly List<Command> Doing = new List<Command>();
    static readonly TextWriter Said = new StreamWriter(Console.OpenStandardOutput(), new UTF8Encoding(false)) { AutoFlush = true };
    static World world;
    static Tape tape;
    static Rng chance;
    static int hand;

    static void Step(bool plays, string more = null)
    {
        Doing.Clear();
        if (plays) StandIn.Play(world.Sim, world.Tick, hand, chance, Doing);
        if (more != null) Doing.Add(new Command(1, more, 1));
        foreach (Command command in Doing) tape.Add(world.Tick, command);
        world.Step(Doing);
        string wrong = world.Sim.Validate();
        if (wrong != null) throw new InvalidOperationException("Validate says: " + wrong);
    }

    static bool Over { get { return StandIn.Over(world.Sim); } }

    /// <summary>The end is looked at, and the next round begins: by the stand-in's own key, or else by the command `again`.</summary>
    static void PlayOn()
    {
        for (int i = 0; i < After; i++) Step(false);
        for (int i = 0; i < 60 && Over; i++) Step(true);
        if (Over) Step(false, "again");
        for (int i = 0; i < 10 && Over; i++) Step(false);
        if (Over) Said.WriteLine("again no");
        for (int i = 0; i < Next; i++) Step(true);
    }

    /// <summary>What the game is after so many ticks of the recording.</summary>
    static string Again(string file, int ticks)
    {
        Tape recorded = Tape.Load(file);
        recorded.Ticks = ticks;
        return recorded.Replay().StateHash();
    }

    static int Main(string[] args)
    {
        bool saved = false;
        Console.SetOut(TextWriter.Null);
        Console.SetError(TextWriter.Null);
        for (hand = 0; hand < 3; hand++)
        {
            for (int round = 1; round <= Rounds; round++)
            {
                try
                {
                    world = null;
                    tape = new Tape { Seed = round };
                    chance = new Rng(1000 * (hand + 1) + round);
                    world = GameFactory.CreateWorld(round);
                    do Step(true); while (!Over && world.Tick < Most);
                    bool ended = Over;
                    Said.WriteLine("round {0} {1} {2} {3}", hand, ended ? world.Tick : -1, StandIn.Won(world.Sim) ? 1 : 0, StandIn.Points(world.Sim));
                    if (hand != 1 || !ended || saved) continue;
                    int over = world.Tick;
                    string end = world.StateHash();
                    PlayOn();
                    tape.Ticks = world.Tick;
                    tape.Save(args[0]);
                    if (Again(args[0], over) != end || Again(args[0], world.Tick) != world.StateHash()) Said.WriteLine("replay no");
                    saved = true;
                }
                catch (Exception e)
                {
                    string where = "";
                    foreach (StackFrame frame in new StackTrace(e, true).GetFrames())
                    {
                        if (where == "" && frame.GetFileName() != null) where = frame.GetFileName() + "(" + frame.GetFileLineNumber() + ")";
                    }
                    Said.WriteLine("stopped {0} {1} {2} {3}: {4}\t{5}", hand, round, world == null ? 0 : world.Tick, e.GetType().Name,
                        e.Message.Replace('\n', ' ').Replace('\r', ' ').Replace('\t', ' '), where);
                    return 1;
                }
            }
        }
        return 0;
    }
}
