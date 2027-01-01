// What makes one feel that it runs: the camera beside a train, the one out of its window, and its sounds. In Live, after the Go of its carriages:
//   _space.Along(Isle.Line, g.Train.At, 7f, 4f, 2.5f);        the camera goes along, 7 to the right of the front (-7: to the left), 4 ahead of it and 2.5 above the rail. In place of Follow.
//                                                             It sees the train lengthwise and the land behind it. In a tunnel it goes before the train by itself, and never into a hill
//                                                             A Halt stands on the right, and its shelter hides the train from 7: look from the left (-7), or give the Halt side -1
//   _space.Window(_coach, _coach.In(-300, 0, 1.25f), _coach.In(6000, 800, 1f));      from a place in a carriage to another one: out of its window. Beside the boiler of the engine: In(-1250, -1900, 1.5f) to In(-900, 9000, 0.6f)
//   _rolls.Live(Sounds, g.Train, g.Pull, g.Brake);            private readonly Rolls _rolls = new Rolls();     wheels over the joints of the rails, steam and brakes, hollow on a bridge, close in a tunnel
//   private static readonly float[] Whistle = Waves.Whistle();      Sounds.Play(Whistle);
// Near things make it fast: posts every 25 metres 3 beside the way (Row), a fence, bushes, and nothing between them and the camera.

using System;
using Game.Sim;
using Godot;

namespace Game.Runtime
{
    public sealed partial class Space
    {
        private object _rides; // what the camera goes along with. When that is another one it is there at once, as in a film
        private Vector3 _rideLook, _rideFrom;
        private int _rode = -9;
        private float _under;

        /// <summary>In Live: the camera goes along with the front of a train, so far to the right of it, ahead of it and above the rail. look: so far ahead it looks (less than 0: to the carriages).</summary>
        public void Along(Track line, int at, float right, float ahead, float up, float look = -7f)
        {
            Track.Place front = line.At(at);
            Transform3D frame = Lies(front);
            float close = 0f; // 1: where the camera is or soon will be there is a tunnel
            for (int s = -30; s <= 30; s += 3)
                if (line.Is(at + (int)(ahead * 1000f) + s * 1000) == Runs.Tunnel) close = Mathf.Max(close, 1f - Mathf.Clamp((Math.Abs(s) - 9f) / 21f, 0f, 1f));
            close = Mathf.SmoothStep(0f, 1f, close);
            float before = Mathf.Lerp(ahead, 8.5f, close);
            Vector3 On(float aside, float along, float above)
            {
                Track.Place there = line.At(at + (int)(along * 1000f));
                there.Beside((int)(aside * 1000f), 0, out int x, out int z);
                return new Vector3(x / 1000f, there.High / 1000f + above, z / 1000f);
            }
            float aside = Mathf.Lerp(right, 0.35f * Mathf.Sign(right), close), above = Mathf.Lerp(up, 2.9f, close);
            Vector3 to = On(0f, Mathf.Lerp(look, -3f, close), 1.7f), from = On(aside, before, above);
            if (close < 0.5f) // over a bank that is in its way
                for (int i = 1; i <= 8; i++)
                {
                    float part = i / 8f;
                    Vector3 there = to.Lerp(from, part);
                    from.Y = Mathf.Max(from.Y, to.Y + (Mathf.Max(0f, High(there.X, there.Z)) + 0.8f - to.Y) / part);
                }
            Ride(line, frame, to, from, 0.07f);
            Deep(line.Is(at + (int)(before * 1000f)) == Runs.Tunnel);
        }

        /// <summary>In Live: the camera is in a carriage, at the first place, and looks at the second one, which may be far outside.</summary>
        public void Window(Wagon of, Vector3 eye, Vector3 look)
        {
            Transform3D frame = of.GlobalTransform * of.Body.Transform;
            Ride(of, frame, frame * look, frame * eye, 0.12f);
            Deep(of.InTunnel);
        }

        /// <summary>It glides as seen from the train, and so it stays with it however fast that is.</summary>
        private void Ride(object with, Transform3D frame, Vector3 look, Vector3 from, float by)
        {
            Transform3D back = frame.AffineInverse();
            look = back * look; from = back * from;
            int tick = (GetParent() as Stage)?.Tick ?? 0;
            if (_rides != with || tick - _rode > 1) by = 1f;
            _rides = with; _rode = tick;
            _rideLook = _rideLook.Lerp(look, by); _rideFrom = _rideFrom.Lerp(from, by);
            Vector3 to = frame * _rideLook;
            Glide(to, frame * _rideFrom - to, 1f);
        }

        /// <summary>In a tunnel there is only the light of the lamps.</summary>
        private void Deep(bool there)
        {
            float was = _under;
            _under = Ease.Now ? (there ? 1f : 0f) : Mathf.Clamp(_under + (there ? 0.04f : -0.03f), 0f, 1f);
            if (_under == was) return;
            if (was == 0f) _airy = Air.AmbientLightEnergy;
            Shade();
        }
        /// <summary>After each Live: another camera is in its place, and it gets light again.</summary>
        private void Leaves(int tick) { if (_under > 0f && tick - _rode > 1) Deep(false); }

        private float _airy;
        private void Shade() { Air.AmbientLightEnergy = _airy * (1f - 0.6f * _under); Night = Mathf.Max(Dark, _under); }
    }

    /// <summary>The sounds of a train. One for each that is heard: private readonly Rolls _rolls = new Rolls();</summary>
    public sealed class Rolls
    {
        private const int Joint = 12500; // thousandths of a metre from one joint of the rails to the next
        private static readonly int[] Axles = { 0, 1900, 7300, 9200 }; // ta-tam, and the next carriage softer
        // Made with the first train and not before: what is made at once counts as a sound of every game, also of one without a train (Assets/Tests/Ear.cs).
        private static float[] Clack, Hollow, Close, Steam, Rolling, Squeal;
        private int? _at;
        private float _loud, _brakes;

        public Rolls()
        {
            if (Clack != null) return;
            Hollow = Waves.Clack(0.5f); Close = Waves.Clack(0f, 1f); Steam = Waves.Noise(0.16f, 0.16f);
            Rolling = Waves.Rush(50f, 380f); Squeal = Waves.Squeal(); Clack = Waves.Clack();
        }

        /// <summary>In Live. near: how loud it is, 0 to 1, less when the camera is far away.</summary>
        public void Live(Sounds sounds, Train train, int pull = 0, int brake = 0, float near = 1f)
        {
            int was = _at ?? train.At, at = train.At;
            _at = at;
            float fast = Mathf.Min(1f, Mathf.Abs(train.Speed) / 9000f);
            Runs under = train.Line.Is(at);
            float[] clip = under == Runs.Bridge ? Hollow : under == Runs.Tunnel ? Close : Clack;
            for (int i = 0; i < Axles.Length; i++)
                if (Over(was - Axles[i], at - Axles[i], Joint)) sounds.Play(clip, 0.94f + 0.1f * fast + 0.03f * (i % 2), near * (0.12f + 0.3f * fast) * (i < 2 ? 1f : 0.5f));
            if (pull > 0 && Over(was, at, 1380)) sounds.Play(Steam, 0.8f + 0.25f * fast, near * (0.1f + 0.25f * Mathf.Min(1f, pull / 600f)) * (1f - 0.5f * fast));
            _loud = Ease.To(_loud, fast * (under == Runs.Tunnel ? 0.34f : under == Runs.Bridge ? 0.26f : 0.18f), 0.06f);
            _brakes = Ease.To(_brakes, brake > 0 && train.Speed != 0 ? Mathf.Min(1f, brake / 900f) * (1f - 0.5f * fast) : 0f, 0.1f);
            sounds.Loop(Rolling, near * _loud, (under == Runs.Bridge ? 0.75f : 1f) * (0.7f + 0.5f * fast));
            sounds.Loop(Squeal, near * 0.1f * _brakes, 0.9f + 0.15f * fast);
        }

        private static bool Over(int was, int at, int every) { return Mathf.FloorToInt(was / (float)every) != Mathf.FloorToInt(at / (float)every); }
    }
}
