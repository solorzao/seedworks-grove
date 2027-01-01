// Others in the streets, without a name and without a day: they walk about, stop, look at things, stand together for a while and go on, so that a square is not
// empty. Fewer at night and in the rain. They make way for everybody who has a name, and for who plays.
// They are not in the state: the view has them (_space.People(g.Lives, 24) does it by itself), so a round of the tests pays nothing for them and another number of
// them changes no recorded game. No rule may ask for them. In a flat game: _crowd = new Crowd(g.Lives, 20); in Begin, _crowd.Step(); in Live, and draw all of _crowd.All that are not In.

using System;
using System.Collections.Generic;
using System.Linq;

namespace Game.Sim
{
    public sealed class Crowd
    {
        private static readonly int[] Share = { 4, 4, 4, 4, 4, 10, 25, 50, 75, 100, 100, 100, 100, 100, 90, 90, 100, 100, 85, 65, 50, 35, 20, 10 }; // of a hundred, for each hour

        public IReadOnlyList<Person> All { get { return _all; } }
        private readonly Lives _lives;
        private readonly Rng _rng;
        private readonly List<Person> _all = new List<Person>();
        private readonly string[] _places;
        private readonly Spot[] _doors;
        private int _tick, _jumps = -1;

        public Crowd(Lives lives, int many, int number = 1)
        {
            _lives = lives;
            _rng = new Rng(number);
            _places = lives.Places().Where(one => lives.All.All(who => who.Name != one.Name)).Select(one => one.Name).ToArray(); // nobody stands about before somebody's home
            _doors = lives.Standing.SelectMany(all => all.All).Where(one => one.Is == Built.House).ToArray();
            for (int i = 0; i < many; i++) _all.Add(new Person("", 100 + i, lives.Ways.Wide * (35 + i * 7 % 12) / 1000) { In = true });
        }

        /// <summary>How many of them are out at this hour.</summary>
        public int Wanted { get { return (_all.Count * Share[_lives.Hour / 1000] * (_lives.Rain ? 35 : 100) + 5000) / 10000; } }

        /// <summary>One tick, after that of the game.</summary>
        public void Step()
        {
            bool anew = _jumps != _lives.Jumps; // somebody slept, or it just begins: they are all over the place at once
            _jumps = _lives.Jumps;
            int wanted = Wanted, home = -1, outside = 0;
            if (anew) foreach (Person one in _all) { one.In = true; one.At = null; one.Is = Leg.There; }
            for (int i = 0; i < _all.Count; i++) if (!_all[i].In) outside++; else if (home < 0) home = i;
            if (anew) for (; outside < wanted; outside++) { Person one = _all[outside]; if (Somewhere(one) is Stand there) { Ways.Puts(one, there); one.Rests = 30 + _rng.NextInt(1500); one.Does = Does(one); } }
            else if (++_tick % 25 == 0 && outside < wanted && home >= 0) ComesOut(_all[home]);
            foreach (Person one in _all) if (!one.In) Live(one, outside > wanted);
        }

        private void Live(Person one, bool tooMany)
        {
            if (one.Is != Leg.There)
            {
                if (_lives.Ways.Goes(one, _all, _lives.All, _lives.Plays)) { one.Rests = 400 + _rng.NextInt(1600); one.Does = one.In ? "" : Does(one); if (one.In) one.At = null; }
                return;
            }
            if (MakesWay(one)) return;
            one.Still();
            if (one.At is Stand at) one.Turn = at.Turn;
            if (--one.Rests > 0) return;
            one.Does = "";
            Stand? to = (tooMany || _rng.NextInt(12) == 0 ? Door() : null) ?? Somewhere(one);
            if (to == null || !_lives.Ways.Sets(one, to.Value)) one.Rests = 60;
        }

        /// <summary>Who stands about steps aside when somebody comes straight at them.</summary>
        private bool MakesWay(Person one)
        {
            for (int i = -1; i < _lives.All.Count; i++)
            {
                Person other = i < 0 ? _lives.Plays : _lives.All[i];
                long x = one.X - other.X, z = one.Z - other.Z, vx = other.DX, vz = other.DZ, wide = _lives.Ways.Wide, ahead = x * vx + z * vz;
                if (other.In || Math.Abs(x) > 4 * wide || Math.Abs(z) > 4 * wide) continue;
                if (x * x + z * z < wide * wide * 5 / 4) { vx = -z; vz = x; ahead = 1; } // somebody came to stand just here
                if (ahead <= 0) continue;
                long speed = Math.Max(1, Land.Root(vx * vx + vz * vz)), aside = (z * vx - x * vz) / speed; // so far beside their line, and on which side
                if (Math.Abs(aside) > wide * 5 / 4 && (other.DX, other.DZ) != (0, 0)) continue;
                int side = aside < 0 ? -1 : 1, tx = one.X - (int)(vz * side * 2 * wide / speed), tz = one.Z + (int)(vx * side * 2 * wide / speed);
                if (!_lives.Ways.Steps(one, tx, tz, (int)(2 * wide), true, _all, _lives.All, _lives.Plays)) return false;
                one.At = new Stand(one.X, one.Z, one.At?.Turn ?? one.Turn);
                return true;
            }
            return false;
        }

        private string Does(Person one)
        {
            foreach (Person other in _all) if (other != one && !other.In && other.Is == Leg.There && Ways.Far(one.X, one.Z, other.X, other.Z) < _lives.Ways.Wide * 9 / 4) { other.Rests = Math.Max(other.Rests, one.Rests); return other.Does = "talks"; }
            return "";
        }

        private Stand? Door()
        {
            if (_doors.Length == 0) return null;
            Spot door = _doors[_rng.NextInt(_doors.Length)];
            Ways ways = _lives.Ways;
            door.Beside(door.Door, door.Deep / 2 + ways.Of(1100), out int x, out int z);
            door.Beside(door.Door, door.Deep / 2 + ways.Of(100), out int ex, out int ez);
            return ways.Stands(x, z) ? new Stand(x, z, ex, ez, (540 - door.Turn) % 360, true) : (Stand?)null;
        }

        private void ComesOut(Person one)
        {
            if (Door() is Stand door) // a house, and out of it
            {
                if (Free(door.X, door.Z, one)) { Ways.Puts(one, door); one.In = false; if (!(Somewhere(one) is Stand to) || !_lives.Ways.Sets(one, to)) one.In = true; }
            }
            else if (_doors.Length == 0 && Somewhere(one) is Stand there && Ways.Far(there.X, there.Z, _lives.Plays.X, _lives.Plays.Z) > 24 * _lives.Ways.Wide) Ways.Puts(one, there);
        }

        private bool Free(int x, int z, Person one)
        {
            int room = _lives.Ways.Wide * 3 / 2;
            bool Far(Person other) { return other == one || other.In || Ways.Far(x, z, other.X, other.Z) > room; }
            return _all.TrueForAll(Far) && _lives.All.All(Far) && Far(_lives.Plays);
        }

        /// <summary>Of two such places the nearer one: most ways are short.</summary>
        private Stand? Somewhere(Person one)
        {
            Stand? a = Some(one), b = Some(one);
            return a is Stand x && b is Stand y ? Ways.Far(one.X, one.Z, x.X, x.Z) <= Ways.Far(one.X, one.Z, y.X, y.Z) ? a : b : a ?? b;
        }

        /// <summary>A place with a name, beside somebody who stands alone, or anywhere on a path between them.</summary>
        private Stand? Some(Person one)
        {
            Ways ways = _lives.Ways;
            int dice = _rng.NextInt(10);
            if (dice < 3)
            {
                Person other = _all[_rng.NextInt(_all.Count)];
                if (other != one && !other.In && other.Is == Leg.There && other.At != null && other.Does == "")
                {
                    Land.Ahead(other.Turn, ways.Of(1050), out int dx, out int dz);
                    if (ways.Stands(other.X + dx, other.Z + dz) && Free(other.X + dx, other.Z + dz, one)) { other.Rests += 900; return new Stand(other.X + dx, other.Z + dz, (other.Turn + 180) % 360); }
                }
            }
            if (dice < 7 && _places.Length > 0) // not more than a few at each, and not all of them look the same way
            {
                Stand there = _lives.Seat(one, _places[_rng.NextInt(_places.Length)], 0, "", _lives.All, _all, 5);
                if (Free(there.X, there.Z, one) && !_all.Exists(other => other != one && other.At is Stand its && Ways.Far(its.X, its.Z, there.X, there.Z) < ways.Wide))
                    return new Stand(there.X, there.Z, (there.Turn + (_rng.NextInt(3) == 0 ? 180 : 0) + _rng.NextInt(70) + 325) % 360);
            }
            for (int tries = 0; tries < 12; tries++)
                if (ways.Any(_rng.NextInt(int.MaxValue), tries < 10) is (int x, int z) && Free(x, z, one)) return new Stand(x, z, _rng.NextInt(360));
            return null;
        }
    }
}
