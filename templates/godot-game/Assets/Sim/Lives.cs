// People with a day of their own, who remember. A page to read and to change, for each of them from which hour on they are where, and what they do there:
//
//   public Lives Lives { get; } = new Lives(Isle.Island, Isle.Village, Isle.Wood)   // the land, and what stands on it. A flat game: new Lives(40000, ...), so wide is somebody
//       .Place("the steps", -4000, 21000, 180)                 // what has no name there gets one: where, and which way one looks (none: to the middle)
//       .Has("Hanne", "6 in the bakery", "12 the fountain: sits", "15 the steps: looks at the sea", "21 home")
//       .Has("Jory", "9 behind the stall: serves", "18 in the tavern", "23 home")
//       .Knows("Hanne got the letter", "you rang the bell")    // all that can happen and is talked of later. The game refuses what does not stand here
//       .Rooms(Isle.Bakery, Isle.Attic)                        // houses that one goes into (Chamber.cs): who is in there is met there. "6 in the bakery, at the oven: bakes" (Rooms.cs)
//       .Late("Greta", 360)                                    // her clock is so many minutes behind the town's: what stands at 6 she does at noon. .Early("Nils", 60)
//       .Then("Nils", "his clock is right", "6 the quay: fishes", "20 home");   // another day for him from when that is so, or anything else that Knows has
// "the fountain" is before it, "behind the stall" behind it, "in the bakery" goes in at the door, and is seen no more when that house has no room, "home" is in the house with their name.
// A town on the land (Streets.cs) is known with its houses and squares: new Lives(Isle.Island), and "12 the market" is around its fountain.
// An hour of their day is half a minute of ours, and in that somebody walks 45 metres: with places further apart than 100 metres they are always on the way.
// What they do is any word; Kit/Lives.cs shows sits, sweeps, fishes, serves, reads, talks, works, and "looks at the sea" as standing there.
//
//   class MyGame : ISimulation, ILives                       so that the tests of every game look after their day, too
//   Lives.Start(8);                                          in Start: it is eight, and everybody is where they belong
//   bool busy = Lives.Step(X, Z, again, Talk);               in Step, in each tick, before  if (Talk.Step(act)) return;
//                                                            They go their ways, greet, and who is asked answers. True: the key was for somebody. With rooms: Lives.Step(In, X, Z, again, Talk)
//   Lives.Happened("Hanne got the letter");                  from now on it is so. Lives.Did("...") asks
//   Lives.Sleep(7);                                          goes on at seven, and everybody is where they are at seven
//   Lives.Sets("Greta");                                     her clock is right from now on, and she goes and does what belongs to this hour. Lives.Sets("Greta", 30): half an hour late
//   Lives["Greta"].Late, .Hour                               so many minutes late, and what her clock shows, counted as Lives.Hour is
//   Lives.Calls("the market");                               everybody comes there, out of their houses too. Lives.Gathered: they are there. Lives.Calls(null): each goes on with their day
//   Lives.Write(w);                                          in Write
// The view: _space.Hour(g.Lives.Hour / 1000f), and _space.People(g.Lives, 24) draws them all (Kit/Lives.cs). Lives.Day, Lives.Rain = true, Lives.Near: who would answer.
//
// What they say stands in Assets/Talk.txt. The heading says whose it is and when it is meant; each is said once, the one that fits best first:
//   ## Hanne, the first time                                 ## Hanne, in the evening                 in the morning, at noon, in the afternoon, at night
//   ## Hanne, after she got the letter                       ## Hanne, the day after she got the letter       ## Jory, before Hanne got the letter
//   ## Hanne, at the fountain, in the rain                   ## Hanne, in the evening, 2              one more of the same
//   ## Greta, before her clock is right                      ## Greta, after her clock is right       ## Nils, after Greta's clock is right
//   ## Hanne, again                                          short, for when all is said: this one may come again. Lives.Faults() names every mistake

using System;
using System.Collections.Generic;
using System.Linq;

namespace Game.Sim
{
    /// <summary>A game with people who have a day, beside an ISimulation.</summary>
    public interface ILives { Lives Lives { get; } }

    public sealed partial class Lives
    {
        private const int Whole = 24 * 60, Greeting = 80;
        private enum By { Front, Behind, In }

        /// <summary>An hour of a day. Thing, Word and Inside: at, behind or on which thing of the room (Rooms.cs).</summary>
        private sealed class Time { public int From; public string Place, Does = "", Thing, Word; public By Side, Inside; }
        /// <summary>Somebody. Days: that of the page, and each other one from when something has happened; Day: the one that holds. Now: where they are or go to. Called: all are
        /// called there. First: so many minutes late at the beginning. Pace: as fast as they are by nature. Way: in a room, where that leads to which they go, or null: to their place. Leaves:
        /// they are on their way out of the house.</summary>
        private sealed class Life { public Person Who; public readonly List<(string What, List<Time> Hours)> Days = new List<(string, List<Time>)>(); public List<Time> Day; public Time Now, Called; public int First, Pace; public string Way; public bool Leaves; }
        private sealed class Named { public int X, Z, Thick; public int? Turn; public Spot? Built; }

        /// <summary>A heading of Talk.txt that is meant for one of them.</summary>
        private sealed class Word { public string Name, Who; public int Weight; public bool Again, First, In; public string At; public readonly List<Func<bool>> When = new List<Func<bool>>(); public readonly List<string> After = new List<string>(), Before = new List<string>(); public readonly List<(int From, int To)> Times = new List<(int, int)>(); }

        /// <summary>So many ticks are a minute of their day: with 30 an hour is half a minute of ours, and a day twelve.</summary>
        public int Pace = 30;
        /// <summary>It rains: some have something to say to that, and fewer are in the streets.</summary>
        public bool Rain;
        public IReadOnlyList<Person> All { get { return _all; } }
        /// <summary>1 is the first day.</summary>
        public int Day { get; private set; } = 1;
        /// <summary>The time of day in thousandths of an hour: 17500 is half past five in the afternoon.</summary>
        public int Hour { get { return (int)((long)_clock * 1000 / (60 * Pace)); } }
        /// <summary>Who would answer the key just now, or null.</summary>
        public string Near { get; private set; }
        /// <summary>The talk that was handed to Step, for the view.</summary>
        public Talk Talk { get; private set; }

        private readonly Land _land;
        private readonly int _wide;
        private readonly Spots[] _standing;
        private readonly List<Life> _lives = new List<Life>();
        private readonly List<Person> _all = new List<Person>();
        private readonly SortedDictionary<string, Named> _places = new SortedDictionary<string, Named>(StringComparer.Ordinal);
        private readonly SortedDictionary<string, int> _did = new SortedDictionary<string, int>(StringComparer.Ordinal); // and on which day
        private readonly SortedSet<string> _known = new SortedSet<string>(StringComparer.Ordinal);
        private readonly SortedDictionary<string, int> _said = new SortedDictionary<string, int>(StringComparer.Ordinal);
        private readonly List<string> _faults = new List<string>();
        private List<Word> _words;
        private bool _row; // a flat game from the side: who is at one place stands side by side
        private int _clock; // ticks since midnight
        private int _called; // ticks since somebody was called, or 0
        internal Ways Ways { get; private set; }
        internal readonly Person Plays = new Person("", -1, 0);
        internal int Jumps { get; private set; }

        public Lives(Land land, params Spots[] standing) : this(land, 600, standing) { }
        /// <summary>In a flat game: as much room as somebody takes, in thousandths.</summary>
        public Lives(int wide, params Spots[] standing) : this(null, wide, standing) { }

        private Lives(Land land, int wide, Spots[] standing)
        {
            _land = land; _wide = wide; _standing = standing;
            void Names(Spots all) { foreach (Spot one in all.All) if (one.Name != null) _places[one.Name] = new Named { X = one.X, Z = one.Z, Built = one }; }
            foreach (Spots all in standing) if (all.All.Length < 1000) Names(all);
            foreach (Streets town in land?.Towns ?? new List<Streets>()) // its houses, and its squares: one meets around the fountain, if there is one
            {
                Names(town.Houses); Names(town.Things);
                foreach (Streets.Way one in town.Ways)
                    if (one.Square && one.Name != null && !_places.ContainsKey(one.Name))
                        _places[one.Name] = _places.TryGetValue(one.Name + ", the fountain", out Named fountain) ? fountain : new Named { X = one.X[0], Z = one.Z[0] };
            }
        }

        // ---- the page ----

        /// <summary>A place with a name. turn: which way they look there, 0 away from the one who looks, 90 to the right; without it those who meet there look at each other.</summary>
        public Lives Place(string name, int x, int z = 0, int? turn = null) { _places[name] = new Named { X = x, Z = z, Turn = turn }; return this; }

        /// <summary>Somebody and their day: "7 the bakery: sweeps", "21 home".</summary>
        public Lives Has(string name, params string[] day)
        {
            int number = _lives.Count;
            if (Guests != null) { number = 7; foreach (char letter in name) number = (number * 31 + letter) % 997; number += 100; } // by the name: who comes into the game with another house changes nobody
            Life life = new Life { Pace = _wide * (40 + number * 5 % 9) / 1000 };
            life.Who = new Person(name, number, life.Pace) { Lives = this, Home = Guests };
            life.Days.Add((null, life.Day = Hours(name, day)));
            if (_lives.Exists(one => one.Who.Name == name)) throw new ArgumentException("two people are called " + name);
            _lives.Add(life);
            _all.Add(life.Who);
            return this;
        }

        private static List<Time> Hours(string name, string[] day)
        {
            List<Time> all = new List<Time>();
            foreach (string each in day)
            {
                int blank = each.IndexOf(' '), colon = each.IndexOf(':'), from;
                if (blank < 1 || !int.TryParse(each.Substring(0, blank), out from) || from < 0 || from > 23) throw new ArgumentException(name + ": \"" + each + "\" has to begin with an hour from 0 to 23: \"7 the bakery\", or \"7 the bakery: sweeps\"");
                Time hour = There(name, colon < 0 ? each.Substring(blank) : each.Substring(blank, colon - blank));
                (hour.From, hour.Does) = (from * 60, colon < 0 ? "" : each.Substring(colon + 1).Trim());
                all.Add(hour);
            }
            if (day.Length == 0) throw new ArgumentException(name + " has no day: say at least \"0 the gate\"");
            for (int i = 1; i < all.Count; i++) if (all[i].From <= all[i - 1].From) throw new ArgumentException(name + ": the hours have to come one after the other, and " + all[i].From / 60 + " comes behind " + all[i - 1].From / 60);
            return all;
        }

        /// <summary>"in the bakery", "behind the stall", "the fountain", "home".</summary>
        private static Time There(string name, string place)
        {
            place = place.Trim();
            int comma = place.IndexOf(", ", StringComparison.Ordinal);
            if (comma > 0 && (place.StartsWith("in ", StringComparison.Ordinal) || place.StartsWith("home", StringComparison.Ordinal))) // at one of the things in there
                foreach ((string word, By side) in new[] { ("at ", By.Front), ("before ", By.Front), ("on ", By.Front), ("by ", By.Front), ("behind ", By.Behind) })
                    if (place.Substring(comma + 2).StartsWith(word, StringComparison.Ordinal))
                    {
                        Time house = There(name, place.Substring(0, comma));
                        (house.Thing, house.Word, house.Inside) = (place.Substring(comma + 2 + word.Length).Trim(), word.Trim(), side);
                        return house;
                    }
            if (place == "home") return new Time { Place = name, Side = By.In };
            foreach ((string word, By side) in new[] { ("in ", By.In), ("behind ", By.Behind), ("before ", By.Front) })
                if (place.StartsWith(word, StringComparison.Ordinal)) return new Time { Place = place.Substring(word.Length), Side = side };
            return new Time { Place = place };
        }

        /// <summary>Their clock is so many minutes behind that of the town, and their whole day with it, until Sets says something else.</summary>
        public Lives Late(string name, int minutes)
        {
            Life life = Of(name);
            (life.First, life.Who.Late, life.Who.Own) = (minutes, minutes, true);
            _known.Add(name + Right);
            return this;
        }

        /// <summary>Their clock is so many minutes ahead of that of the town.</summary>
        public Lives Early(string name, int minutes) { return Late(name, -minutes); }

        /// <summary>Another day for somebody from when this has happened: "his clock is right", or what Knows has. Of several the last one on the page that is so holds.</summary>
        public Lives Then(string name, string what, params string[] day) { Of(name).Days.Add((what, Hours(name, day))); return this; }

        private const string Right = "'s clock is right";
        private Life Of(string name) { return _lives.Find(one => one.Who.Name == name) ?? throw new ArgumentException("nobody is called " + name + (_all.Count == 0 ? "" : ", only " + string.Join(", ", _all.Select(one => one.Name))) + ". First .Has(\"" + name + "\", ...)"); }

        /// <summary>What a heading or a day says of its own: "she got the letter", "her clock is right", with the name.</summary>
        private string Whose(string who, string what)
        {
            if (_known.Contains(what)) return what;
            foreach ((string they, string name) in new[] { ("she ", who + " "), ("he ", who + " "), ("they ", who + " "), ("her ", who + "'s "), ("his ", who + "'s "), ("their ", who + "'s ") })
                if (what.StartsWith(they, StringComparison.Ordinal)) return name + what.Substring(they.Length);
            return what;
        }

        /// <summary>All that can happen and is talked of later, each a short sentence: "Hanne got the letter".</summary>
        public Lives Knows(params string[] what) { foreach (string one in what) _known.Add(one); return this; }

        public Person this[string name] { get { return Of(name).Who; } }

        // ---- the day ----

        /// <summary>It is so late on the first day, and everybody is where they belong.</summary>
        public void Start(int hour = 8)
        {
            if (Ways == null) Prepare();
            (_clock, Day, Near, Rain) = (hour * 60 * Pace, 1, null, false);
            _did.Clear(); _said.Clear();
            foreach (Person one in _all) { one.Greets = one.Seen = 0; one.News = one.Met = false; }
            foreach (Life life in _lives) life.Who.Late = life.First;
            Settle();
        }

        /// <summary>The next time that it is so late: everybody is where they are then. Before it, so early on the same day.</summary>
        public void Sleep(int hour)
        {
            if (hour * 60 * Pace <= _clock) Day++;
            _clock = hour * 60 * Pace;
            Settle();
        }

        private void Prepare()
        {
            foreach (Life life in _lives) for (int i = 1; i < life.Days.Count; i++)
            {
                life.Days[i] = (Whose(life.Who.Name, life.Days[i].What), life.Days[i].Hours);
                if (!_known.Contains(life.Days[i].What)) throw new ArgumentException(life.Who.Name + " has another day from when \"" + life.Days[i].What + "\", and nothing ever says so. " + (life.Days[i].What.EndsWith(Right, StringComparison.Ordinal) ? "Say how wrong the clock is: .Late(...)" : "Add it to .Knows(...)" + (_known.Count == 0 ? "" : ", which has: " + string.Join("; ", _known))));
            }
            Above();
            foreach (Life life in _lives) foreach ((string _, List<Time> day) in life.Days) foreach (Time hour in day)
            {
                if (_places.ContainsKey(hour.Place)) continue;
                throw new ArgumentException(hour.Place == life.Who.Name ? life.Who.Name + " goes home, and no house is called " + life.Who.Name + ": build one with that name, or say \"" + hour.From / 60 + " in the mill\""
                    : life.Who.Name + " goes to \"" + hour.Place + "\", and there is no such place" + (_places.Count == 0 ? "" : ", only " + string.Join(", ", _places.Keys)) + ". Add one: .Place(\"" + hour.Place + "\", x, z)");
            }
            IEnumerable<Named> all = _places.Values.DefaultIfEmpty(new Named());
            foreach (Named one in all) // is there something solid in the middle of it, such as a fountain?
                foreach (Spots each in _standing) if (each.Thick > 0 && each.Nearest(one.X, one.Z, _wide, out _) is int i && i >= 0) one.Thick = Math.Max(one.Thick, each.Thick * Math.Min(100, each.All[i].Size) / 100);
            _row = _land == null && all.All(one => one.Z == all.First().Z);
            int room = 40 * _wide; // around what has a name
            Ways = Ways.Of(_land, _wide, all.Min(one => one.X) - room, all.Min(one => one.Z) - room, all.Max(one => one.X) + room, all.Max(one => one.Z) + room, _standing);
            _words = Words();
        }

        /// <summary>The minutes since midnight.</summary>
        public int Minute { get { return _clock / Pace; } }
        /// <summary>The minute on a clock that is so late.</summary>
        private static int On(int minute, int late) { return ((minute - late) % Whole + Whole) % Whole; }
        internal int MinuteOf(Person one) { return On(Minute, one.Late); }
        internal int HourOf(Person one) { return (int)(((long)(_clock - one.Late * Pace) % (Whole * Pace) + Whole * Pace) % (Whole * Pace) * 1000 / (60 * Pace)); }

        private static int Entry(List<Time> day, int minute)
        {
            int at = day.Count - 1; // before the first hour it is still the last one
            for (int i = 0; i < day.Count; i++) if (day[i].From <= minute) at = i;
            return at;
        }

        /// <summary>The day that holds since what has happened until now.</summary>
        private List<Time> Today(Life life)
        {
            for (int i = life.Days.Count - 1; i > 0; i--) if (_did.ContainsKey(life.Days[i].What)) return life.Days[i].Hours;
            return life.Days[0].Hours;
        }

        private void Settle()
        {
            _called = 0;
            foreach (Life life in _lives) { life.Who.At = null; Enters(life, null); }
            foreach (Life life in _lives)
            {
                Person one = life.Who;
                life.Day = Today(life);
                life.Called = null;
                int entry = Entry(life.Day, On(Minute, one.Late));
                Time hour = life.Now = life.Day[entry];
                Ways.Puts(one, Seat(one, hour));
                (one.Entry, one.Takes, one.Does, one.Place, one.Pace) = (entry, -1, hour.Does, hour.Place, life.Pace);
                Rests(life);
            }
            Jumps++;
        }

        /// <summary>Their clock is set: right, or so many minutes late. They go where they belong at this hour, and "after her clock is right" in Talk.txt is meant from now on.</summary>
        public void Sets(string name, int minutes = 0)
        {
            Life life = Of(name);
            if (!life.Who.Own) throw new ArgumentException(name + " has no hour of their own: say .Late(\"" + name + "\", 60) or .Early(\"" + name + "\", 60) on the page");
            if (Ways == null) Start();
            life.Who.Late = minutes % Whole;
            if (life.Who.Late != 0) _did.Remove(name + Right);
            else if (!_did.ContainsKey(name + Right)) _did[name + Right] = Day;
            Anew(name);
        }

        /// <summary>Where they belong is asked again: now, for the one whose clock was set, and for whoever has another day since.</summary>
        private void Anew(string name = null)
        {
            if (Ways == null) return;
            foreach (Life life in _lives)
            {
                List<Time> day = Today(life);
                if (day == life.Day && life.Who.Name != name) continue;
                (life.Day, life.Who.Entry, life.Who.Takes) = (day, -1, -1);
            }
        }

        /// <summary>Everybody comes there, or those who are named, from wherever they are, a little faster than they walk else, and stays. null: each goes on with their own day.</summary>
        public void Calls(string place, params string[] names)
        {
            if (Ways == null) Start();
            Time there = place == null ? null : There("", place);
            if (there != null && !_places.ContainsKey(there.Place)) throw new ArgumentException("nobody can be called to \"" + place + "\": there is no such place, only " + string.Join(", ", _places.Keys) + ". Add one: .Place(\"" + place + "\", x, z)");
            foreach (string name in names) Of(name);
            foreach (Life life in _lives)
                if (names.Length == 0 || Array.IndexOf(names, life.Who.Name) >= 0) (life.Called, life.Who.Entry, life.Who.Takes, life.Who.Pace) = (there, -1, -1, there == null ? life.Pace : life.Pace * 3 / 2);
            _called = _lives.Exists(life => life.Called != null) ? 1 : 0;
        }

        /// <summary>Whoever was called is there, or a minute and a half has gone by: nobody waits for the last one for ever.</summary>
        public bool Gathered { get { return _called > 5400 || _called > 0 && _lives.TrueForAll(life => life.Called == null || life.Now == life.Called && life.Who.Is == Leg.There); } }

        /// <summary>One tick: the clock goes, and everybody with it. x, z: where who plays is. again: the key, once for each press. True: it was for somebody, who answers.
        /// While somebody talks the clock stands, who talks stands still, and the others go on.</summary>
        public bool Step(int x, int z, bool again = false, Talk talk = null)
        {
            if (_rooms.Count > 0 && _here != null) throw new InvalidOperationException("in a game with rooms where one meets people it is Lives.Step(In, X, Z, again, Talk): X and Z are those of the room while she is in one");
            return Ticks(x, z, again, talk);
        }

        private bool Ticks(int x, int z, bool again, Talk talk)
        {
            if (Ways == null) Start();
            Talk = talk;
            bool talks = talk != null && talk.On;
            (Plays.DX, Plays.DZ) = Jumps == Plays.Seen && Math.Abs(x - Plays.X) < 2 * _wide && Math.Abs(z - Plays.Z) < 2 * _wide ? (x - Plays.X, z - Plays.Z) : (0, 0);
            (Plays.X, Plays.Z, Plays.Seen, Plays.In) = (x, z, Jumps, _here != null);
            if (!talks && ++_clock == Whole * Pace) { _clock = 0; Day++; }
            if (!talks && _called > 0 && _called <= 5400) _called++;
            foreach (Life life in _lives) Live(life, talks && Speaks(talk, life.Who.Name) && Far(life.Who) < Ways.Of(8000));
            string near = null;
            int least = Ways.Of(1900);
            if (talk != null && !talks)
                foreach (Person one in _all) if (Meets(one) && Far(one) < least && Fits(one) != null) { least = Far(one); near = one.Name; }
            Near = near;
            return near != null && again && Speak(near);
        }

        /// <summary>Are they where who plays is, in the same room or both outside?</summary>
        private bool Meets(Person one) { return _here == null ? !one.In : one.Room == _here; }
        private int Far(Person one) { return !Meets(one) ? int.MaxValue : _here == null ? Ways.Far(one.X, one.Z, Plays.X, Plays.Z) : Ways.Far(one.Inside.X, one.Inside.Z, Visits.X, Visits.Z); }

        private static bool Speaks(Talk talk, string name)
        {
            foreach (Talk.Moment one in Talk.Moments) if (one.Name == talk.Now) foreach (Talk.Line line in one.Lines) if (line.Who == name) return true;
            return false;
        }

        private void Live(Life life, bool talks)
        {
            Person one = life.Who, body = one.Inside ?? one;
            if (one.Greets > 0) one.Greets--;
            if (one.Seen > 0) one.Seen--;
            if (_clock % Pace == one.Number % Pace) { Turns(life); one.News = Fits(one) is Word word && word.After.Count > 0; }
            body = one.Inside ?? one; // some have just gone out of their room
            if (talks) { body.Still(); one.Greets = 0; one.Seen = 90 * Pace; body.Turn = Ways.Turn(Her.X - body.X, Her.Z - body.Z); Tells(one); return; }
            if (one.Inside != null)
            {
                if (body.Is != Leg.There) { if (one.Room.Ways.Goes(body, _guests[one.Room], null, one.Room == _here ? Visits : null)) Reaches(life); }
                else if (body.At is Stand its) body.Turn = one.Greets > 0 && its.High == 0 ? Ways.Turn(Visits.X - body.X, Visits.Z - body.Z) : its.Turn;
            }
            else if (one.Is != Leg.There) { if (Ways.Goes(one, _all, null, Plays)) { one.Does = life.Now.Does; one.Takes = -1; if (one.In) Comes(life, false); } }
            else if (one.At is Stand there) one.Turn = one.Greets > 0 && one.Does != "sits" ? Ways.Turn(Plays.X - one.X, Plays.Z - one.Z) : there.Turn;
            one.Met |= Far(one) < Ways.Of(8000);
            if (one.Seen == 0 && Far(one) < Ways.Of(3200) && Sees(one.Inside ?? one)) { one.Greets = Greeting; one.Seen = 120 * Pace; } // not again for two hours
            Tells(one);
        }

        /// <summary>In a room it is the same person.</summary>
        private static void Tells(Person one) { if (one.Inside != null) (one.Inside.Greets, one.Inside.News) = (one.Greets, one.News); }

        private bool Sees(Person one)
        {
            if (_here != null) return true; // in a room one hears who comes in
            long ahead = (long)(Her.X - one.X) * Land.Sin(one.Turn) - (long)(Her.Z - one.Z) * Land.Sin(one.Turn + 90);
            return ahead > 0;
        }

        /// <summary>Is it time to go? They set out so that they are there at the hour, and not before they have come to where they go now.</summary>
        private void Turns(Life life)
        {
            Person one = life.Who;
            if (life.Called != null) { if (life.Now != life.Called) Sets(life, life.Called, -1); return; }
            int own = On(Minute, one.Late), now = Entry(life.Day, own), next = (now + 1) % life.Day.Count;
            if (one.Entry != now && one.Entry != next) Sets(life, life.Day[now], now);
            else if (one.Entry == now && next != now && one.Is == Leg.There)
            {
                if (one.Takes < 0)
                {
                    Time to = life.Day[next];
                    Stand there = Seat(one, to);
                    int[] route = Ways.Route(one.At.Value.X, one.At.Value.Z, there.X, there.Z);
                    one.Takes = route == null ? 0 : Ways.Long(one.X, one.Z, route) / one.Pace * 11 / 10 / Pace + 1;
                }
                if ((life.Day[next].From - own + Whole) % Whole <= one.Takes + (one.Room == null ? 0 : Inner(life))) Sets(life, life.Day[next], next);
            }
        }

        private void Sets(Life life, Time hour, int entry)
        {
            Person one = life.Who;
            if (life.Now.Side == hour.Side && (hour.Side == By.In ? one.Place == hour.Place || One(one.Place, hour.Place) : one.Place == hour.Place && Sits(life.Now.Does) == Sits(hour.Does))) // the same house, or the same place at it: who sits down there or gets up takes a few steps
            {
                bool moves = life.Now != hour || life.Leaves;
                (one.Entry, one.Place, one.Takes, life.Now, life.Leaves) = (entry, hour.Place, -1, hour, false);
                if (one.Is != Leg.There) return;
                one.Does = hour.Does;
                if (one.Inside == null) { if (one.In) Comes(life, true); } else if (moves) Heads(life);
                return;
            }
            if (one.Inside != null) { if (!life.Leaves) { life.Leaves = true; Heads(life); } return; } // through the room and its door first; a minute later this is asked again
            if (one.In && one.At is Stand door && _all.Exists(other => other != one && !other.In && Ways.Far(other.X, other.Z, door.EndX, door.EndZ) < 2 * _wide)) return; // one after the other
            Stand to = Seat(one, hour);
            if (!Ways.Sets(one, to)) return; // nobody can get there: Faults says so
            (one.Entry, one.Place, one.In, life.Now) = (entry, hour.Place, false, hour);
        }

        // ---- where one stands ----

        private static bool Sits(string does) { return does.StartsWith("sits", StringComparison.Ordinal); }

        private Stand Seat(Person one, Time hour)
        {
            return Seat(one, hour.Place, hour.Side == By.In ? 2 : hour.Side == By.Behind ? 1 : 0, hour.Does, _all);
        }

        /// <summary>The first place there that nobody has taken. side: 0 before it, 1 behind it, 2 in it.</summary>
        internal Stand Seat(Person one, string place, int side, string does, IReadOnlyList<Person> others, IReadOnlyList<Person> more = null, int most = 60)
        {
            Stand first = default;
            for (int k = 0; k < most; k++)
            {
                Stand there = Seats(_places[place], side, Sits(does), k);
                if (k == 0) first = there;
                if (side == 2) return there;
                if (!Ways.Stands(there.X, there.Z) || Taken(one, there, others) || more != null && Taken(one, there, more)) continue;
                return there;
            }
            return first;
        }

        private bool Taken(Person one, Stand there, IReadOnlyList<Person> others)
        {
            for (int i = 0; i < others.Count; i++)
                if (others[i] != one && others[i].At is Stand its && !its.In && (Close(its.EndX, its.EndZ, there.EndX, there.EndZ) || Close(its.X, its.Z, there.X, there.Z)
                    || Close(its.X, its.Z, there.EndX, there.EndZ) || Close(its.EndX, its.EndZ, there.X, there.Z))) return true; // where they are, and where they step to it from
            return false;
        }

        private bool Close(int x, int z, int toX, int toZ) { return Ways.Far(x, z, toX, toZ) < _wide * 5 / 4; }

        private Stand Seats(Named place, int side, bool sits, int k)
        {
            int next = (k + 1) / 2 * (k % 2 == 1 ? 1 : -1), apart = Ways.Of(950), px, pz, ex, ez;
            if (_row)
            {
                if (side == 2) return new Stand(place.X, place.Z, place.X, place.Z, 0, true);
                int x = place.X + next * apart;
                return new Stand(x, place.Z, place.Turn ?? (k == 0 ? 90 : next > 0 ? 270 : 90));
            }
            bool round = side == 0 && place.Built is Spot its && its.Is != Built.House && its.Wide < its.Deep * 5 / 4; // a fountain, a lamp: one stands around it
            if (!(place.Built is Spot spot) || spot.Is == Built.Any || round)
            {
                int thick = round ? place.Built.Value.Wide / 2 : place.Thick;
                if (place.Turn is int looks) // side by side, and then a second row
                {
                    int row = k / 5, aside = (k % 5 + 1) / 2 * (k % 2 == 1 ? 1 : -1) * apart + row % 2 * apart / 2, cos = Land.Sin(looks + 90), sin = Land.Sin(looks);
                    return new Stand(place.X + (int)((long)aside * cos / 1000 - (long)row * apart * sin / 1000), place.Z + (int)((long)aside * sin / 1000 + (long)row * apart * cos / 1000), looks, sits ? Ways.Ground : 0);
                }
                int far = thick > 0 ? thick + Ways.Of(750) : Ways.Of(800), many, all = k; // around it, and in a second ring when the first is full
                for (; (many = Math.Clamp(far * 6 / Ways.Of(1000), 5, 16)) <= k; far += Ways.Of(900)) k -= many;
                int angle = (540 + (k + 1) / 2 * (k % 2 == 1 ? 1 : -1) * 360 / many) % 360;
                Land.Ahead(angle, far, out int dx, out int dz);
                if (!sits || thick == 0 || k != all) return Loose(place.X + dx, place.Z + dz, (angle + 180) % 360, k, sits ? Ways.Ground : 0);
                Land.Ahead(angle, thick, out ex, out ez); // on its edge, and the back to it
                return new Stand(place.X + dx, place.Z + dz, place.X + ex, place.Z + ez, angle, false, Ways.Bench);
            }
            int front = (540 - spot.Turn) % 360;
            if (side == 2)
            {
                spot.Beside(spot.Door, spot.Deep / 2 + Ways.Of(1100), out px, out pz);
                spot.Beside(spot.Door, spot.Deep / 2 + Ways.Of(100), out ex, out ez);
                return new Stand(px, pz, ex, ez, front, true);
            }
            if (side == 1)
            {
                spot.Beside(next * apart, -spot.Deep / 2 - Ways.Of(450), out px, out pz);
                return new Stand(px, pz, front);
            }
            if (spot.Is == Built.Bench && sits && k < 2)
            {
                spot.Beside((k * 2 - 1) * Ways.Of(420), spot.Deep / 2 + Ways.Of(480), out px, out pz);
                spot.Beside((k * 2 - 1) * Ways.Of(420), Ways.Of(60), out ex, out ez);
                return new Stand(px, pz, ex, ez, front, false, Ways.Bench);
            }
            bool house = spot.Is == Built.House; // its door stays free, and who stands beside it looks out from it
            int off = house ? spot.Door + (next <= 0 ? -1 : 1) * Ways.Of(1150) + (next <= 0 ? next : next - 1) * apart : next * apart;
            spot.Beside(off, spot.Deep / 2 + Ways.Of(house ? 750 : 900), out px, out pz);
            return Loose(px, pz, house ? front : (front + 180) % 360, k, sits ? Ways.Ground : 0);
        }

        /// <summary>Nobody stands as in a row of soldiers.</summary>
        private Stand Loose(int x, int z, int turn, int k, int high)
        {
            int by = k * 7919 % 97, off = k == 0 ? 0 : Ways.Of(260);
            return new Stand(x + (by % 11 - 5) * off / 10, z + (by % 7 - 3) * off / 6, (turn + by % 29 - 14 + 360) % 360, high);
        }

        internal IEnumerable<(string Name, bool House)> Places() { foreach (KeyValuePair<string, Named> one in _places) yield return (one.Key, one.Value.Built is Spot spot && spot.Is == Built.House); }
        internal IReadOnlyList<Spots> Standing { get { return _standing; } }

        // ---- what they remember ----

        /// <summary>It is so from now on. It has to stand in Knows.</summary>
        public void Happened(string what)
        {
            if (!_known.Contains(what)) throw new ArgumentException("nobody knows that \"" + what + "\" can happen. Add it to .Knows(...), which has: " + string.Join("; ", _known));
            if (what.EndsWith(Right, StringComparison.Ordinal)) { Sets(what.Substring(0, what.Length - Right.Length)); return; }
            if (!_did.ContainsKey(what)) _did[what] = Day;
            Anew();
        }

        /// <summary>Is it so?</summary>
        public bool Did(string what)
        {
            if (!_known.Contains(what)) throw new ArgumentException("\"" + what + "\" does not stand in .Knows(...), which has: " + string.Join("; ", _known));
            return _did.ContainsKey(what);
        }

        /// <summary>Somebody says what fits best now, and was not said yet. False: there is nothing.</summary>
        public bool Speak(string name)
        {
            Word word = Fits(this[name]);
            if (word == null || Talk == null) return false;
            _said.TryGetValue(word.Name, out int often);
            _said[word.Name] = often + 1;
            Talk.Begin(word.Name);
            this[name].News = false;
            return true;
        }

        /// <summary>Is this moment of Talk.txt said by somebody by itself, when it fits?</summary>
        public bool Means(string moment) { if (Ways == null) Prepare(); return _words.Exists(one => one.Name == moment); }

        private Word Fits(Person one)
        {
            Word best = null; int least = 0;
            foreach (Word word in _words)
            {
                if (word.Who != one.Name) continue;
                _said.TryGetValue(word.Name, out int often);
                if (often > 0 && !word.Again || word.First && _said.Keys.Any(said => _words.Exists(each => each.Name == said && each.Who == one.Name))) continue;
                if (best != null && (best.Again ? word.Again && (often > least || often == least && word.Weight <= best.Weight) : word.Again || word.Weight <= best.Weight)) continue;
                if (!word.When.TrueForAll(fits => fits())) continue;
                best = word; least = often;
            }
            return best;
        }

        private static bool Between(int from, int to, int now) { return from < to ? now >= from && now < to : now >= from || now < to; }

        private static readonly (string Words, int From, int To)[] Times = { ("in the morning", 5, 11), ("at noon", 11, 14), ("in the afternoon", 14, 18), ("in the evening", 18, 22), ("at night", 22, 5) };
        private const string Forms = "the first time, in the morning, at noon, in the afternoon, in the evening, at night, in the rain, at (a place of their day), in (a house with a room), at home, after (something happened), before (something happened), the day after (something happened), again";

        /// <summary>The headings of Assets/Talk.txt that are meant for one of them, and what is wrong with them.</summary>
        private List<Word> Words()
        {
            List<Word> found = new List<Word>();
            foreach (Talk.Moment moment in Talk.Moments)
            {
                string[] parts = Array.ConvertAll(moment.Name.Split(','), part => part.Trim());
                Life life = _lives.Find(one => one.Who.Name == parts[0]);
                if (life == null)
                {
                    if (parts.Length > 1 && (_all.Exists(one => Alike(one.Name, parts[0])) || !parts[0].Contains(' ') && parts.Skip(1).All(part => part == "again" || part == "the first time" || part == "in the rain" || Times.Any(time => time.Words == part)
                        || part.StartsWith("after ", StringComparison.Ordinal) || part.StartsWith("before ", StringComparison.Ordinal) || part.StartsWith("the day after ", StringComparison.Ordinal))))
                        _faults.Add("nobody is called \"" + parts[0] + "\" in \"## " + moment.Name + "\". There are " + string.Join(", ", _all.Select(one => one.Name)));
                    continue;
                }
                if (!moment.Yet) continue;
                Word word = new Word { Name = moment.Name, Who = parts[0] };
                foreach (string part in parts.Skip(1)) if (Means(word, life, part) is string wrong) _faults.Add(wrong + ", in \"## " + moment.Name + "\"");
                if (moment.Lines.Count > 0 && !moment.Lines.Exists(line => line.Who == word.Who)) _faults.Add(word.Who + " says nothing in \"## " + moment.Name + "\", only " + string.Join(", ", moment.Lines.Select(line => line.Who).Distinct()));
                else if (Never(word, life) is string why) _faults.Add("nobody can ever hear \"## " + moment.Name + "\": " + why);
                found.Add(word);
            }
            return found;
        }

        /// <summary>Is it the same name but for a letter or two, or but for large and small ones?</summary>
        private static bool Alike(string name, string written)
        {
            (string a, string b) = (name.ToLowerInvariant(), written.ToLowerInvariant());
            if (a == b) return true;
            if (Math.Abs(a.Length - b.Length) > 1 || Math.Min(a.Length, b.Length) < 3) return false;
            int from = 0, end = 0, least = Math.Min(a.Length, b.Length);
            while (from < least && a[from] == b[from]) from++;
            while (end < least - from && a[a.Length - 1 - end] == b[b.Length - 1 - end]) end++;
            return Math.Max(a.Length, b.Length) - from - end <= 1 // one letter more, less or another, or two that changed places
                || a.Length == b.Length && a.Length - from - end == 2 && a[from] == b[from + 1] && a[from + 1] == b[from];
        }

        /// <summary>Why what its heading asks for never comes together, or null.</summary>
        private string Never(Word word, Life life)
        {
            foreach (string what in word.Before) if (word.After.Contains(what)) return "it cannot be before and after \"" + what + "\"";
            bool time = word.Times.Count == 0, outside = word.Times.Count == 0 && word.At == null;
            int first = word.After.Count == 0 ? 0 : life.Days.FindLastIndex(one => one.What != null && word.After.Contains(one.What)); // a later day than this one, or this
            for (int i = Math.Max(0, first); i < life.Days.Count; i++)
            {
                (string from, List<Time> day) = life.Days[i];
                if (from != null && word.Before.Contains(from)) continue;
                foreach (int late in new[] { life.First, 0 }) // with the clock that they begin with, and with the right one
                {
                    if (word.After.Contains(word.Who + Right) ? late != 0 : life.Who.Own && late == 0 && word.Before.Contains(word.Who + Right)) continue;
                    for (int minute = 0; minute < Whole; minute += 60)
                    {
                        if (!word.Times.TrueForAll(each => Between(each.From, each.To, minute / 60))) continue;
                        time = true;
                        Time hour = day[Entry(day, On(minute, late))];
                        bool met = hour.Side != By.In || Room(life.Who, hour) != null;
                        outside |= met ? word.At == null || word.At == hour.Place && word.In == (hour.Side == By.In) : word.At == null && day[Entry(day, On(minute + 60, late))].Place != hour.Place; // or on the way to the next house
                    }
                }
            }
            return !time ? "it cannot be both times of the day" : outside ? null : word.Who + (word.At == null ? " is in a house the whole time then" : " is not " + (word.In ? "in" : "at") + " \"" + word.At + "\" at that time");
        }

        private string Means(Word word, Life life, string part)
        {
            string who = word.Who;
            if (int.TryParse(part, out _)) return null; // one more of the same
            if (part == "again") { word.Again = true; return null; }
            if (part == "the first time") { word.First = true; word.Weight += 1000; return null; }
            if (part == "in the rain") { word.Weight += 3; word.When.Add(() => Rain); return null; }
            foreach ((string words, int from, int to) in Times)
                if (part == words) { word.Weight += 2; word.Times.Add((from, to)); word.When.Add(() => Between(from, to, Minute / 60)); return null; }
            if (part == "at home" || part.StartsWith("in ", StringComparison.Ordinal)) // in a room
            {
                string house = part == "at home" ? who : part.Substring(3);
                if (!life.Days.Exists(day => day.Hours.Exists(hour => hour.Place == house && Room(life.Who, hour) != null)))
                    return who + " is never " + part + ", where one could talk to them" + (Called(house) == null ? ": no room of this name is in .Rooms(...)" : part == "at home" ? ": who is only \"home\" sleeps. Say what they do there, \"18 home, at the table: sits\"" : "");
                word.Weight += 4; word.At = house; word.In = true; word.When.Add(() => life.Who.Inside != null && life.Who.Place == house);
                return null;
            }
            if (part.StartsWith("at ", StringComparison.Ordinal))
            {
                string place = part.Substring(3);
                if (!life.Days.Exists(day => day.Hours.Exists(hour => hour.Place == place && hour.Side != By.In))) return who + " is never at \"" + place + "\", where one could talk to them";
                word.Weight += 4; word.At = place; word.When.Add(() => life.Who.Place == place && life.Who.Is == Leg.There);
                return null;
            }
            foreach ((string begins, int weight) in new[] { ("the day after ", 12), ("after ", 10), ("before ", 1) })
            {
                if (!part.StartsWith(begins, StringComparison.Ordinal)) continue;
                string what = Whose(who, part.Substring(begins.Length));
                if (!_known.Contains(what)) return "nothing in the game ever says that \"" + what + "\"" + (_known.Count == 0 ? "" : ". It knows: " + string.Join("; ", _known));
                word.Weight += weight;
                (weight > 1 ? word.After : word.Before).Add(what);
                if (weight == 1) word.When.Add(() => !_did.ContainsKey(what));
                else word.When.Add(() => _did.TryGetValue(what, out int day) && (weight == 10 || Day > day));
                return null;
            }
            return "nobody understands \"" + part + "\". It can be: " + Forms;
        }

        /// <summary>What is wrong with the page and with the headings in Talk.txt, in sentences: what nobody can reach, what nothing ever sets.</summary>
        public IReadOnlyList<string> Faults()
        {
            if (Ways == null) Prepare();
            List<string> all = new List<string>(_faults);
            foreach (Life life in _lives) foreach ((string _, List<Time> day) in life.Days)
                for (int i = 0; i < day.Count; i++)
                {
                    Time hour = day[i], next = day[(i + 1) % day.Count];
                    if (Amiss(life.Who, hour) is string wrong) all.Add(wrong);
                    Stand from = Seat(life.Who, hour), to = Seat(life.Who, next);
                    if (!Ways.Stands(from.X, from.Z)) all.Add(life.Who.Name + " cannot stand at \"" + hour.Place + "\": something is in the way, or it is in the water or too steep");
                    else if (Ways.Route(from.X, from.Z, to.X, to.Z) == null) all.Add(life.Who.Name + " finds no way from " + Where(hour) + " to " + Where(next));
                }
            return all;
        }

        private static string Where(Time hour) { return "\"" + (hour.Side == By.In ? "in " : hour.Side == By.Behind ? "behind " : "") + hour.Place + "\""; }

        public void Write(StateWriter w)
        {
            w.Int("lives.day", Day); w.Int("lives.hour", Hour); w.Int("lives.clock", _clock); w.Bool("lives.rain", Rain); w.Str("lives.near", Near ?? "");
            w.Str("lives.did", string.Join("; ", _did.Select(one => one.Key + " (" + one.Value + ")")));
            w.Str("lives.said", string.Join("; ", _said.Select(one => one.Key + " (" + one.Value + ")")));
            if (_called > 0) w.Str("lives.called", _called + string.Concat(_lives.Where(one => one.Called != null).Select(one => " " + one.Who.Name + ": " + Where(one.Called))));
            for (int i = 0; i < _all.Count; i++)
            {
                Person one = _all[i];
                if (one.Home != null && !one.Met) continue; // of a house that is a file of its own (House.cs)
                string name = one.Name.ToLowerInvariant().Replace(' ', '_');
                if (one.Own) w.Int(name + ".late", one.Late);
                w.Int(name + ".x", one.X); w.Int(name + ".z", one.Z); w.Str(name + ".place", one.Is == Leg.There ? one.Place : ""); w.Bool(name + ".in", one.In);
                w.Str(name + ".way", one.Entry + " " + one.Turn + " " + (int)one.Is + " " + one.Along + " " + one.AimX + " " + one.AimZ + " " + one.Least + " " + one.Waits + " " + one.Side + " " + one.Ease
                    + " " + one.Takes + " " + one.Seen + " " + one.Greets + " " + one.DX + " " + one.DZ + (one.At is Stand at ? " " + at.EndX + " " + at.EndZ : "") + (one.Route == null ? "" : " " + one.Route.Length));
                if (!(one.Inside is Person body)) continue;
                w.Str(name + ".room", one.Room.Name); w.Int(name + ".room_x", body.X); w.Int(name + ".room_z", body.Z);
                w.Str(name + ".room_way", body.Turn + " " + (int)body.Is + " " + body.Along + " " + body.AimX + " " + body.AimZ + " " + body.Least + " " + body.Waits + " " + body.Side + " " + body.Ease + " " + (_lives[i].Way ?? "-"));
            }
        }

        public string Validate()
        {
            for (int i = 0; i < _all.Count; i++)
            {
                Person one = _all[i];
                if (one.Inside is Person body)
                {
                    if (body.Is == Leg.Way && !one.Room.Ways.Stands(body.X, body.Z)) return one.Name + " is in the furniture of " + one.Room.Name + " at " + body.X + ", " + body.Z;
                    foreach (Person other in _guests[one.Room]) if (other != body && body.Is == Leg.There && other.Is == Leg.There && Ways.Far(body.X, body.Z, other.X, other.Z) < _wide / 3) return one.Name + " and " + other.Name + " stand inside each other in " + one.Room.Name;
                }
                if (one.In) continue;
                if (one.Is == Leg.Way && !Ways.Stands(one.X, one.Z)) return one.Name + " is in a wall at " + one.X + ", " + one.Z;
                for (int k = 0; k < i; k++) if (!_all[k].In && Ways.Far(one.X, one.Z, _all[k].X, _all[k].Z) < _wide / 3) return one.Name + " and " + _all[k].Name + " stand inside each other at " + one.X + ", " + one.Z;
            }
            return null;
        }
    }
}
