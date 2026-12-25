// Controls: C8 (boot smoke), C24 (scene safety).
// Rule: the game builds itself in code at startup. The boot scene holds this one node and nothing
// else, so there is no hand-made scene to corrupt or merge-conflict (principle P3: scenes change
// only through Godot, see tools/godot_setup.gd).

using Godot;

namespace Game.Runtime
{
    public sealed partial class Boot : Node
    {
        public override void _Ready()
        {
            RenderingServer.SetDefaultClearColor(Colors.Black);

            SimRunner runner = new SimRunner();
            runner.Name = "SimRunner";
            AddChild(runner);

            PongView view = new PongView();
            view.Name = "PongView";
            view.Runner = runner;
            AddChild(view); // after the runner, so a frame draws the state that same frame reached
        }
    }
}
