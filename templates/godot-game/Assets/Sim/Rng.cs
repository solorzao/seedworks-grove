// Controls: C9 (determinism).
// Rule: all randomness in the simulation comes from this explicitly seeded
// generator. System.Random and Godot's own random numbers are forbidden in Sim code
// (the C7 lint enforces it) because their sequences are not part of our contract.
//
// Algorithm: xorshift64* with a splitmix64 seed scrambler. Integer maths only,
// so it gives identical results on every platform and .NET / Mono / IL2CPP.

namespace Game.Sim
{
    public sealed class Rng
    {
        private ulong _state;

        public Rng(int seed)
        {
            // splitmix64 spreads small seeds (1, 2, 3...) across the whole state space.
            unchecked
            {
                ulong z = (ulong)(long)seed + 0x9E3779B97F4A7C15UL;
                z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9UL;
                z = (z ^ (z >> 27)) * 0x94D049BB133111EBUL;
                z ^= z >> 31;
                _state = z == 0UL ? 0x9E3779B97F4A7C15UL : z; // xorshift must never be all zero
            }
        }

        /// <summary>Current internal state. Part of the world hash: a diverging RNG is a divergence.</summary>
        public ulong State
        {
            get { return _state; }
        }

        public uint NextUInt()
        {
            unchecked
            {
                ulong x = _state;
                x ^= x >> 12;
                x ^= x << 25;
                x ^= x >> 27;
                _state = x;
                return (uint)((x * 2685821657736338717UL) >> 32);
            }
        }

        /// <summary>Uniform-ish integer in [0, maxExclusive). Modulo bias is negligible for game-sized ranges.</summary>
        public int NextInt(int maxExclusive)
        {
            if (maxExclusive <= 0) return 0;
            return (int)(NextUInt() % (uint)maxExclusive);
        }

        /// <summary>Integer in [minInclusive, maxInclusive].</summary>
        public int NextRange(int minInclusive, int maxInclusive)
        {
            if (maxInclusive <= minInclusive) return minInclusive;
            return minInclusive + NextInt(maxInclusive - minInclusive + 1);
        }
    }
}
