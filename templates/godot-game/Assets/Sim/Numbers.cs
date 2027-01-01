// The numbers that decide how a game feels, one line for each: its name, its value, the lowest and the highest that the rules can run with, and
// what it does, in words for the person who plays. What changes the feel most comes first.
//
//   public static readonly Numbers All = new Numbers(
//       new Number("climb", 320, 100, 800, "How strongly a beat lifts the owl"),
//       new Number("fall", 210, 80, 600, "How fast it sinks"));
//   private readonly IReadOnlyDictionary<string, int> N;        in the constructor of the rules:  N = All.With(tuning);      then:  N["climb"]
//
// GameFactory.TuningDefaults() returns this very list. From it come the defaults, the check of names and ranges, the value for the rules, and the
// slider with which the person tries others while they play (Assets/Game/Trying.cs). What no single range can say, such as two numbers that have
// to fit together, the constructor refuses with an ArgumentException that names them: then no slider reaches it either.

using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;

namespace Game.Sim
{
    public sealed class Number
    {
        public readonly string Name, Words;
        public readonly int Value, Low, High;

        public Number(string name, int value, int low, int high, string words)
        {
            Name = name; Value = value; Low = low; High = high; Words = words;
        }
    }

    /// <summary>Never changes. As a list it holds the names with their defaults, sorted by name.</summary>
    public sealed class Numbers : IReadOnlyList<KeyValuePair<string, int>>
    {
        private readonly Number[] _all;
        private readonly KeyValuePair<string, int>[] _sorted;

        public Numbers(params Number[] all)
        {
            _all = (Number[])all.Clone();
            _sorted = _all.OrderBy(one => one.Name, StringComparer.Ordinal).Select(one => new KeyValuePair<string, int>(one.Name, one.Value)).ToArray();
        }

        /// <summary>In the order in which they are written down.</summary>
        public IEnumerable<Number> InOrder { get { foreach (Number one in _all) yield return one; } }

        /// <summary>Every number by its name: what was set, else its default. Throws ArgumentException for a name or a value that is not in the list.</summary>
        public IReadOnlyDictionary<string, int> With(Tuning tuning)
        {
            tuning = tuning ?? Tuning.Default;
            Dictionary<string, int> values = _all.ToDictionary(one => one.Name, one => tuning.Get(one.Name, one.Value), StringComparer.Ordinal);
            foreach (KeyValuePair<string, int> set in tuning.Values)
                if (!values.ContainsKey(set.Key)) throw new ArgumentException("tuning: unknown value '" + set.Key + "'");
            foreach (Number one in _all)
                if (values[one.Name] < one.Low || values[one.Name] > one.High)
                    throw new ArgumentException("tuning: " + one.Name + " must be from " + one.Low + " to " + one.High);
            return values;
        }

        public int Count { get { return _sorted.Length; } }
        public KeyValuePair<string, int> this[int index] { get { return _sorted[index]; } }
        public IEnumerator<KeyValuePair<string, int>> GetEnumerator() { return ((IEnumerable<KeyValuePair<string, int>>)_sorted).GetEnumerator(); }
        IEnumerator IEnumerable.GetEnumerator() { return GetEnumerator(); }
    }
}
