// Controls: C8 (boot smoke, Godot tier).
// This game's own tests in the window, and what EveryGame.cs asks of it. What holds for every game is tested there, with the
// helpers that the tests here use; no ticket has to touch or read it. Add a test = one line in All, and one method.
// What a place or a part of the game brings is tested in a file of its own, such as ForestTest.cs, which nobody lists. It is a part
// of this class, so it has all that stands here, and the name of each thing in it says where it belongs (ForestDeerComes):
//   public sealed partial class BootTest
//   {
//       private static readonly KeyValuePair<string, Func<BootTest, Task>>[] ForestTests =
//       {
//           Test("the deer comes", t => t.ForestDeerComes()),
//       };
//       private async Task ForestDeerComes() { ... }
//   }
// Run by checks.py --godot, which also fails on any error Godot prints:
//   godot --headless --path . --script res://Assets/Tests/BootTest.cs -- --results=<file> --run=<id>

using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using Game.Runtime;
using Game.Sim;
using Godot;

namespace Game.Tests
{
    public sealed partial class BootTest : EveryGame
    {
        public static readonly KeyValuePair<string, Func<BootTest, Task>>[] All =
        {
            Test("a recorded game is shown from its beginning to its end", t => t.IsShown()),
        };

        /// <summary>The arrow to the right, which InputSource.cs tells the rules of every game.</summary>
        protected override void Play(bool on)
        {
            Press(Key.Right, on);
        }

        private async Task IsShown()
        {
            await Replay(Recorded("sample.json"));
            SketchView view = Only<SketchView>(CurrentScene);
            await Step(600);
            Check(view.IsVisibleInTree() && _runner.World.Sim is Sketch, "the view is not there any more");
        }
    }
}
