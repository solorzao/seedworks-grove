// Plays a recorded game in place of whatever the keys, the clock and the game itself would do.
//
// Controls: C21 (a tape is what happened), C9 (determinism). Principle: P5.
// `tools/godot_run.py picture` puts this file into its own copy of a game and calls it there from two places: where a world is
// made (GameFactory.CreateWorld) and where it takes a step (World.Step). It is in no game, and in no finished program.
// STUDIO_TAPE names the recording. Without it everything goes on as if this were not here.
//
// Where nobody looks, which godot_picture.gd says, one step is many: between them everything that the game has written itself gets its turn as in a
// frame of its own, so the view sees each tick and knows afterwards what it would know. Only nothing is drawn, and what Godot itself moves by the
// frame stands still: that has the last ticks before a picture for it. While the game rests or goes slowly, when it begins anew, and where its way
// depends on each frame of Godot's (_PhysicsProcess, a camera with a margin), each frame is one of its own.

using System;
using System.Collections.Generic;
using System.Linq;
using GD = Godot.GD;

namespace Game.Sim
{
    public static class StudioTape
    {
        private static readonly string Path = System.Environment.GetEnvironmentVariable("STUDIO_TAPE");
        private static readonly Godot.StringName Shown = "studio_tick"; // godot_picture.gd reads there how far the game is
        private static readonly Dictionary<int, List<Command>> Commands = new Dictionary<int, List<Command>>();
        private static readonly Godot.StringName Far = "studio_far"; // and says there up to which tick nobody looks
        private static readonly Godot.StringName Paused = "Paused", TimeScale = "TimeScale";
        private static readonly Godot.StringName Rounds = "studio_rounds"; // godot_pulse.gd asks there what the program takes when a round begins, and what of it is fresh, in KB. With Z = 1 also what C# holds once it has cleared away
        private static readonly System.Reflection.FieldInfo Silent = Type.GetType("Game.Runtime.Sounds")?.GetField("Silent"); // an older game has none
        private static Tape _tape;
        private static List<Godot.Node> _all; // what has a turn in each frame. null: somebody has come or gone
        private static Godot.Node _runner;
        private static bool _broken, _listens;

        /// <summary>Before a world is made: the seed and the values of the recording.</summary>
        public static void Begin(ref int seed, ref Tuning tuning)
        {
            if (string.IsNullOrEmpty(Path)) return;
            if (_tape == null)
            {
                Tape tape = Tape.Load(Path);
                foreach (Tape.Entry entry in tape.Entries)
                {
                    if (!Commands.TryGetValue(entry.Tick, out List<Command> now)) Commands[entry.Tick] = now = new List<Command>();
                    now.Add(entry.Command);
                }
                _tape = tape;
                GD.Print("tape: seed " + tape.Seed + ", " + tape.Ticks + " ticks");
            }
            _broken |= _listens; // else the world that is given up would go on in the same frame, and nobody would hear of the new one
            seed = _tape.Seed;
            tuning = _tape.Tuning;
            Godot.Engine.Singleton.SetMeta(Shown, 0); // a new round, also when it begins in the very frame that ends the last one
            if (!Godot.Engine.Singleton.HasMeta(Rounds)) return;
            int program = (int)(Environment.WorkingSet / 1024), fresh = (int)(Fresh() / 1024);
            bool clears = Godot.Engine.Singleton.GetMeta(Rounds).AsVector3I().Z == 1;
            Godot.Engine.Singleton.SetMeta(Rounds, new Godot.Vector3I(program, fresh, clears ? (int)(GC.GetTotalMemory(true) / 1024) : 0));
        }

        /// <summary>What a world gets for its next step: what the recording has for that tick, and not <paramref name="commands"/>.</summary>
        public static IReadOnlyList<Command> Next(int tick, IReadOnlyList<Command> commands)
        {
            if (_tape == null) return commands;
            return Commands.TryGetValue(tick, out List<Command> now) ? now : new List<Command>();
        }

        /// <summary>After the step. True: take the next one at once.</summary>
        public static bool Done(World world)
        {
            if (_tape == null) return false;
            bool on = world.Tick < Godot.Engine.Singleton.GetMeta(Far, 0).AsInt32() && world.Tick < _tape.Ticks && !_broken && OthersSee();
            Silent?.SetValue(null, on);
            Godot.Engine.Singleton.SetMeta(Shown, world.Tick); // in every tick, for the next step may throw
            if (on) return true;
            if (world.Tick == _tape.Ticks) GD.Print("tape: ended with STATE_HASH=" + world.StateHash());
            return false;
        }

        /// <summary>The turn of all but the one that makes the steps, in the order in which Godot gives it to them. Without that one nobody knows who
        /// else steps, and each tick gets its own frame.</summary>
        private static bool OthersSee()
        {
            if (_all == null)
            {
                Godot.SceneTree tree = (Godot.SceneTree)Godot.Engine.GetMainLoop();
                if (!_listens) { tree.NodeAdded += _ => _all = null; tree.NodeRemoved += _ => _all = null; }
                _listens = true;
                List<Godot.Node> there = Under(tree.Root).ToList(), runners = there.FindAll(node => node.GetType().Name == "SimRunner" && Has(node, "_Process"));
                _runner = runners.FirstOrDefault();
                _all = there.Where(node => node != _runner && Has(node, "_Process")).OrderBy(node => node.ProcessPriority).ToList();
                _broken = runners.Count != 1 || there.Exists(node => node != _runner && Has(node, "_PhysicsProcess")
                    || node is Godot.Camera2D eye && (eye.DragHorizontalEnabled || eye.DragVerticalEnabled));
                if (_broken) return false;
            }
            try
            {
                foreach (Godot.Node node in _all)
                    if (Godot.GodotObject.IsInstanceValid(node) && !node.IsQueuedForDeletion() && node.IsInsideTree() && node.IsProcessing() && node.CanProcess())
                        node._Process(1.0 / 60.0);
            }
            catch (Exception e) // Godot says it of every other frame
            {
                GD.PushError(e.ToString());
                _broken = true;
            }
            return !_broken && !_runner.Get(Paused).AsBool() && _runner.Get(TimeScale).AsSingle() >= 1f;
        }

        /// <summary>What the code has made since C# cleared away last: nobody knows yet what of it is rubbish.</summary>
        private static long Fresh() { return Math.Max(0L, GC.GetTotalMemory(false) - GC.GetGCMemoryInfo(GCKind.Any).HeapSizeBytes); }

        private static bool Has(Godot.Node node, string turn)
        {
            return node.GetType().GetMethod(turn, new[] { typeof(double) })?.DeclaringType.Assembly == typeof(StudioTape).Assembly;
        }

        private static IEnumerable<Godot.Node> Under(Godot.Node node)
        {
            return node.GetChildren().SelectMany(child => Under(child).Prepend(child));
        }
    }
}
