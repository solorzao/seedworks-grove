// What stands in a room (Assets/Sim/Chamber.cs), each a recipe out of the shapes of Shapes.cs: read Table before you write a cradle or a loom. Indoors.cs gathers
// them all into one thing for each room. Outside the same are there, too, as a table before the tavern, and stop who walks when they are in the Spots of a village:
//   new Spots(0, Spot.House(...), Chamber.Table(4000, 21000), Chamber.Barrel(5200, 20500))   _space.Build(Isle.Village) draws them
// What lies on a table and on a shelf follows from the Trade, and its number says which of it. m.Things(Trade.Bakery, 3, -1f, 1f, 0.4f) puts some on anything of your own, in a row along x at m.Place, none higher than 0.4.
// at is the middle of its foot and the front looks towards +z. What belongs to a wall has the wall behind it.

using System;
using System.Collections.Generic;
using Game.Sim;
using Godot;

namespace Game.Runtime
{
    public sealed partial class Model
    {
        /// <summary>A row of small things from there to there along x, as they lie about in a home, a workshop, a bakery, a tavern. None is higher than room.</summary>
        public void Things(Trade trade, int number, float from, float to, float room = 0.38f) { Space.Things(this, trade, number, from, to, room); }
    }

    public sealed partial class Space
    {
        private static readonly Color Oak = new Color("9a6b45"), Pine = new Color("c39a68"), Walnut = new Color("6a452f"), Brass = new Color("e0b04e"), Steel = new Color("3a3f4a"),
            Linen = new Color("f4ead6"), Brick = new Color("b56a4c"), Crust = new Color("c98542"), Clay = new Color("b9694a");
        private static readonly Color[] Fabrics = { new Color("b5483f"), new Color("3f6f86"), new Color("6f8f52"), new Color("c98a35"), new Color("7a5a86") };
        private static readonly Color[] Books = { new Color("a8433c"), new Color("3f6a82"), new Color("d3a044"), new Color("5f7f4e"), new Color("7a5577"), new Color("e0cfae") };

        private MeshInstance3D Furniture(Spot one, Vector3 at) { Model m = new Model(); Furnish(m, one, Trade.Tavern); return Put(m, at, one.Turn); }

        private static Color Pick(Color[] all, int number) { return all[Mathf.PosMod(number, all.Length)]; }

        /// <summary>Gathers one piece of furniture into m, at m.Place. hands: where the hands of clocks belong, when somebody moves them.</summary>
        internal static void Furnish(Model m, Spot one, Trade trade, List<Transform3D> hands = null, bool low = false)
        {
            Transform3D stands = m.Place;
            float wide = one.Wide / 1000f, deep = one.Deep / 1000f, half = 0.5f * wide, back = -0.5f * deep;
            int n = one.Number;
            switch (one.Is)
            {
                case Built.Table: Table(m, trade, n, wide, deep); break;
                case Built.Chair: Chair(m, n); break;
                case Built.Bed: Bed(m, n, wide, deep); break;
                case Built.Stove: if (trade == Trade.Bakery || trade == Trade.Tavern) Hearth(m, wide, deep); else Oven(m, n, wide, deep); break;
                case Built.Shelf: Shelf(m, trade, n, wide, deep, low ? 2 : 4); break;
                case Built.Workbench: Workbench(m, trade, n, wide, deep); break;
                case Built.Counter: Counter(m, trade, n, wide, deep); break;
                case Built.Chest:
                    Color chest = n % 2 == 0 ? Pick(Fabrics, n).Lerp(Walnut, 0.3f) : Oak;
                    m.Block(chest, new Vector3(0f, 0.06f, 0f), new Vector3(wide, 0.36f, deep), 0.03f);
                    Transform3D lid = m.Place;
                    m.Place = lid * Model.Turn(new Vector3(0f, 0.42f, 0f), 90f);
                    m.Cut(chest.Lightened(0.08f), Vector3.Zero, wide + 0.04f, 0.02f, Vault(deep + 0.04f, 0.16f));
                    m.Place = lid;
                    foreach (float x in new[] { -0.32f, 0.32f }) m.Block(Steel, new Vector3(x * wide, 0.05f, 0f), new Vector3(0.05f, 0.38f, deep + 0.02f), 0.005f);
                    m.Block(Brass, new Vector3(0f, 0.3f, 0.5f * deep + 0.01f), new Vector3(0.1f, 0.14f, 0.03f), 0.01f);
                    break;
                case Built.Picture: Picture(m, n); break;
                case Built.Clock: Face(m, new Vector3(0f, 1.72f, 0.04f), new[] { 0.19f, 0.15f, 0.23f }[Mathf.PosMod(n, 3)], n, hands, true); break;
                case Built.TallClock: TallClock(m, n, wide, deep, hands); break;
                case Built.Stairs: Stairs(m, wide, deep); break;
                case Built.Hatch: Hatch(m, wide, deep); break;
                case Built.Barrel: Barrel(m, n); break;
                case Built.Sacks:
                    for (int i = 0; i < 3; i++) Sack(m, new Vector3(i == 2 ? 0.02f : -0.21f + 0.42f * i, 0f, i == 2 ? 0.14f : -0.06f), i == 2 ? 0.8f : 1f, n * 3 + i, i == 0);
                    break;
                case Built.Plant:
                    m.Turned(Clay, Vector3.Zero, 0.02f, new Vector2(0.12f, 0f), new Vector2(0.17f, 0.26f), new Vector2(0.19f, 0.26f), new Vector2(0.19f, 0.32f));
                    for (int i = 0; i < 9; i++)
                    {
                        float turn = i * 2.4f, far = 0.1f + 0.02f * i;
                        m.Tube(Green.Darkened(0.12f * (i % 3)), 0.03f, 0.008f, new Vector3(0f, 0.3f, 0f), new Vector3(Mathf.Sin(turn) * far * 0.6f, 0.62f + 0.03f * i, Mathf.Cos(turn) * far * 0.6f), new Vector3(Mathf.Sin(turn) * far * 1.7f, 0.66f + 0.02f * i, Mathf.Cos(turn) * far * 1.7f));
                    }
                    break;
                case Built.Carpet:
                    Color cloth = Pick(Fabrics, n);
                    m.Block(cloth, new Vector3(0f, 0f, 0f), new Vector3(wide, 0.022f, deep), 0.008f);
                    m.Block(Linen.Darkened(0.06f), new Vector3(0f, 0.003f, 0f), new Vector3(wide - 0.18f, 0.022f, deep - 0.18f), 0.004f);
                    m.Block(cloth, new Vector3(0f, 0.006f, 0f), new Vector3(wide - 0.26f, 0.022f, deep - 0.26f), 0.004f);
                    for (int i = 0; i < 3; i++) { m.Place = stands * Model.Turn(new Vector3((i - 1) * wide * 0.28f, 0.009f, 0f), 45f); m.Block(Pick(Fabrics, n + 3).Lerp(Linen, 0.35f), Vector3.Zero, new Vector3(0.3f, 0.022f, 0.3f), 0.004f); }
                    break;
                case Built.Lamp: Hanging(m, 2.5f); break;
                default: throw new ArgumentException(one.Is + " is no furniture");
            }
            m.Place = stands;
        }

        /// <summary>An outline like a lid: flat below and round above.</summary>
        private static Vector2[] Vault(float wide, float high)
        {
            Vector2[] all = new Vector2[9];
            for (int i = 0; i < 9; i++) all[i] = new Vector2(0.5f * wide * Mathf.Cos(Mathf.Pi * i / 8f), high * Mathf.Sin(Mathf.Pi * i / 8f));
            return all;
        }

        private static void Table(Model m, Trade trade, int n, float wide, float deep)
        {
            Color wood = trade == Trade.Tavern ? Walnut.Lightened(0.06f) : n % 2 == 0 ? Oak : Pine;
            int planks = Mathf.Max(2, Mathf.RoundToInt(deep / 0.24f));
            for (int i = 0; i < planks; i++) m.Block(wood.Lightened(0.07f * Model.Part(n, i)), new Vector3(0f, 0.69f, deep * ((i + 0.5f) / planks - 0.5f)), new Vector3(wide, 0.06f, deep / planks - 0.006f), 0.015f);
            m.Block(wood.Darkened(0.15f), new Vector3(0f, 0.6f, 0f), new Vector3(wide - 0.2f, 0.09f, deep - 0.2f), 0.01f);
            for (int i = 0; i < 4; i++) m.Turned(wood.Darkened(0.1f), new Vector3((i % 2 * 2 - 1) * (0.5f * wide - 0.12f), 0f, (i / 2 * 2 - 1) * (0.5f * deep - 0.12f)), 0.02f, new Vector2(0.035f, 0f), new Vector2(0.055f, 0.4f), new Vector2(0.04f, 0.46f), new Vector2(0.06f, 0.62f));
            if (trade == Trade.Home && n % 3 != 2) // a cloth over its middle
            {
                Color cloth = Pick(Fabrics, n + 1).Lerp(Linen, 0.25f);
                m.Block(cloth, new Vector3(0f, 0.735f, 0f), new Vector3(wide * 0.42f, 0.022f, deep + 0.02f), 0.006f);
                for (int side = -1; side <= 1; side += 2) m.Block(cloth, new Vector3(0f, 0.55f, side * (0.5f * deep + 0.005f)), new Vector3(wide * 0.42f, 0.2f, 0.016f), 0.005f);
            }
            Transform3D stands = m.Place;
            m.Place = stands * Model.Turn(new Vector3(0f, 0.755f, 0f), 0f);
            Laid(m, trade, n, wide - 0.3f, deep - 0.3f);
            m.Place = stands;
        }

        private static void Chair(Model m, int n)
        {
            Color wood = n % 2 == 0 ? Oak : Pine.Darkened(0.08f), cushion = Pick(Fabrics, n);
            for (int i = 0; i < 4; i++) m.Tube(wood.Darkened(0.12f), 0.024f, 0.028f, new Vector3((i % 2 * 2 - 1) * 0.19f, 0f, (i / 2 * 2 - 1) * 0.18f), new Vector3((i % 2 * 2 - 1) * 0.17f, 0.42f, (i / 2 * 2 - 1) * 0.16f));
            m.Block(wood, new Vector3(0f, 0.39f, 0f), new Vector3(0.44f, 0.045f, 0.42f), 0.02f);
            m.Raised(cushion, new Vector3(0f, 0.43f, 0.01f), 0.045f, 0.02f, Model.Rect(0.37f, 0.35f));
            for (int side = -1; side <= 1; side += 2) m.Tube(wood, 0.026f, 0.022f, new Vector3(side * 0.18f, 0.4f, -0.18f), new Vector3(side * 0.18f, 0.7f, -0.22f), new Vector3(side * 0.17f, 0.95f, -0.27f));
            for (int i = 0; i < 2; i++) m.Block(wood.Lightened(0.06f), new Vector3(0f, 0.62f + 0.2f * i, -0.215f - 0.035f * i), new Vector3(0.36f, 0.1f, 0.03f), 0.014f);
        }

        private static void Bed(Model m, int n, float wide, float deep)
        {
            float back = -0.5f * deep, half = 0.5f * wide;
            Color wood = Oak, quilt = Pick(Fabrics, n), patch = Pick(Fabrics, n + 2);
            m.Block(wood, new Vector3(0f, 0.16f, 0f), new Vector3(wide, 0.2f, deep - 0.05f), 0.03f);
            for (int i = 0; i < 2; i++)
            {
                float z = i == 0 ? back + 0.04f : -back - 0.04f, high = i == 0 ? 1.05f : 0.62f;
                m.Cut(wood.Lightened(0.05f), new Vector3(0f, 0.12f, z), 0.06f, 0.02f, new Vector2(-half, 0f), new Vector2(half, 0f), new Vector2(half, high - 0.22f), new Vector2(0.5f * half, high - 0.08f), new Vector2(0f, high - 0.04f), new Vector2(-0.5f * half, high - 0.08f), new Vector2(-half, high - 0.22f));
                for (int side = -1; side <= 1; side += 2) m.Turned(wood.Darkened(0.1f), new Vector3(side * half, 0f, z), 0.02f, new Vector2(0.045f, 0f), new Vector2(0.045f, high - 0.1f), new Vector2(0.06f, high - 0.05f), new Vector2(0.03f, high + 0.02f));
            }
            m.Block(Linen, new Vector3(0f, 0.34f, 0f), new Vector3(wide - 0.08f, 0.16f, deep - 0.14f), 0.06f);
            m.Pebble(Linen.Lightened(0.3f), new Vector3(0.02f, 0.56f, back + 0.36f), new Vector3(0.36f, 0.11f, 0.2f), 0.06f, n);
            m.Block(quilt, new Vector3(0f, 0.4f, 0.24f), new Vector3(wide + 0.04f, 0.17f, deep - 0.68f), 0.07f);
            m.Block(quilt.Lightened(0.12f), new Vector3(0f, 0.3f, 0.25f), new Vector3(wide + 0.06f, 0.16f, deep - 0.7f), 0.05f);
            for (int i = 0; i < 12; i++) // patches, as somebody has sewn them
                m.Block((i % 2 == 0 ? patch : Linen.Darkened(0.05f)).Lerp(quilt, 0.15f), new Vector3((i % 3 - 1) * 0.33f, 0.56f, -0.24f + i / 3 * 0.31f), new Vector3(0.27f, 0.022f, 0.25f), 0.01f);
            m.Block(Linen.Lightened(0.2f), new Vector3(0f, 0.48f, back + 0.68f), new Vector3(wide + 0.02f, 0.1f, 0.18f), 0.045f); // the sheet, turned over
        }

        /// <summary>A stove of tiles with a pipe, and its fire behind an arch.</summary>
        private static void Oven(Model m, int n, float wide, float deep)
        {
            Color tile = new Color("4f8583"), light = tile.Lightened(0.14f);
            m.Block(Stone, Vector3.Zero, new Vector3(wide, 0.14f, deep), 0.03f);
            m.Block(tile.Darkened(0.12f), new Vector3(0f, 0.13f, 0f), new Vector3(wide - 0.1f, 1.02f, deep - 0.1f), 0.05f);
            for (int row = 0; row < 3; row++)
                for (int k = 0; k < 4; k++)
                    for (int face = 0; face < 3; face++)
                    {
                        float x = (k - 1.5f) * (wide - 0.14f) / 4f, y = 0.2f + 0.31f * row, span = face == 0 ? wide : deep;
                        if (face == 0 && row < 2 && (k == 1 || k == 2)) continue; // there is the fire
                        Transform3D stands = m.Place;
                        m.Place = stands * Model.Turn(new Vector3(0f, 0f, 0f), face == 0 ? 0f : face == 1 ? 90f : -90f);
                        x = (k - 1.5f) * (span - 0.14f) / 4f;
                        m.Block(light.Darkened(0.14f * Model.Part(n + face, row * 4 + k)), new Vector3(x, y, 0.5f * ((face == 0 ? deep : wide) - 0.1f)), new Vector3((span - 0.14f) / 4f - 0.02f, 0.28f, 0.03f), 0.014f);
                        m.Place = stands;
                    }
            Fire(m, new Vector3(0f, 0.26f, 0.5f * deep - 0.03f), 0.42f, 0.42f, Steel);
            m.Block(tile.Darkened(0.05f), new Vector3(0f, 1.13f, 0f), new Vector3(wide + 0.02f, 0.09f, deep + 0.02f), 0.035f);
            m.Block(light, new Vector3(0f, 1.21f, -0.04f), new Vector3(wide - 0.3f, 0.32f, deep - 0.22f), 0.06f);
            m.Tube(Steel, 0.09f, 0.09f, new Vector3(0f, 1.45f, -0.06f), new Vector3(0f, 2.8f, -0.06f));
            Thing(m, 12, new Vector3(wide * 0.38f, 1.22f, 0.12f), n); // a kettle
        }

        /// <summary>Of bricks, with a hood up to the ceiling: an open fire, or in a bakery the oven.</summary>
        private static void Hearth(Model m, float wide, float deep)
        {
            Transform3D stands = m.Place;
            float front = 0.5f * deep, mouth = Mathf.Min(1.05f, wide * 0.55f);
            m.Block(Brick.Darkened(0.28f), Vector3.Zero, new Vector3(wide - 0.06f, 1.5f, deep - 0.06f), 0.03f);
            int rows = 9, across = Mathf.RoundToInt(wide / 0.3f);
            for (int face = 0; face < 3; face++)
            {
                m.Place = stands * Model.Turn(Vector3.Zero, face == 0 ? 0f : face == 1 ? 90f : -90f);
                float span = face == 0 ? wide : deep, out1 = 0.5f * (face == 0 ? deep : wide) - 0.02f;
                int many = face == 0 ? across : Mathf.RoundToInt(deep / 0.3f);
                for (int row = 0; row < rows; row++)
                    for (int k = 0; k <= many; k++)
                    {
                        float from = Mathf.Max(-0.5f * span, (k - 0.5f * (row % 2)) * span / many - 0.5f * span), to = Mathf.Min(0.5f * span, (k + 1 - 0.5f * (row % 2)) * span / many - 0.5f * span), y = 0.165f * row;
                        if (to - from < 0.04f || face == 0 && y > 0.2f && y < 1f && from < mouth * 0.5f + 0.06f && to > -mouth * 0.5f - 0.06f) continue;
                        m.Block(Brick.Lerp(new Color("d9a07a"), 0.5f * Model.Part(row * 31 + face, k)).Darkened(0.1f * Model.Part(k, row + 9)), new Vector3(0.5f * (from + to), y, out1), new Vector3(to - from - 0.018f, 0.15f, 0.05f), 0.012f);
                    }
            }
            m.Place = stands;
            Fire(m, new Vector3(0f, 0.3f, front - 0.02f), mouth, 0.72f, Stone.Lightened(0.1f));
            m.Block(Walnut, new Vector3(0f, 1.49f, 0.04f), new Vector3(wide + 0.14f, 0.11f, deep + 0.1f), 0.03f);
            m.Cut(Linen.Darkened(0.06f), new Vector3(0f, 1.6f, -0.08f), deep - 0.18f, 0.03f, new Vector2(-0.46f * wide, 0f), new Vector2(0.46f * wide, 0f), new Vector2(0.24f * wide, 1.3f), new Vector2(-0.24f * wide, 1.3f));
            m.Place = stands * Model.Turn(new Vector3(0f, 1.6f, front - 0.1f), 0f);
            Things(m, Trade.Tavern, 5, -0.5f * wide + 0.1f, 0.5f * wide - 0.1f, 0.3f);
            m.Place = stands;
        }

        /// <summary>A dark opening with an arch; the flames in it are drawn by Indoors.cs, and outside it glows.</summary>
        private static void Fire(Model m, Vector3 at, float wide, float high, Color rim)
        {
            m.Cut(rim, at, 0.1f, 0.02f, Model.Arch(wide + 0.14f, high + 0.08f));
            m.Glow = -0.25f; m.Cut(new Color("5a2416"), at + new Vector3(0f, 0.02f, 0.045f), 0.03f, 0.005f, Model.Arch(wide, high)); m.Glow = 0f;
            for (int i = 0; i < 3; i++) m.Tube(Walnut.Darkened(0.3f), 0.035f, 0.035f, at + new Vector3(-0.3f * wide + 0.1f * wide * i, 0.05f + 0.045f * (i % 2), 0.09f), at + new Vector3(0.3f * wide - 0.08f * wide * i, 0.06f + 0.03f * i, 0.09f));
        }

        private static void Shelf(Model m, Trade trade, int n, float wide, float deep, int boards)
        {
            Color wood = trade == Trade.Tavern ? Walnut.Lightened(0.05f) : trade == Trade.Bakery ? Pine : Oak;
            float half = 0.5f * wide, tall = boards < 4 ? 0.96f : 1.95f;
            Transform3D stands = m.Place;
            m.Block(wood.Darkened(0.3f), new Vector3(0f, 0.05f, -0.5f * deep + 0.02f), new Vector3(wide - 0.04f, tall - 0.1f, 0.03f), 0.005f);
            for (int side = -1; side <= 1; side += 2) m.Block(wood, new Vector3(side * (half - 0.025f), 0f, 0f), new Vector3(0.05f, tall, deep), 0.015f);
            m.Block(wood.Lightened(0.05f), new Vector3(0f, tall, 0.01f), new Vector3(wide + 0.1f, 0.06f, deep + 0.06f), 0.02f);
            float[] at = { 0.08f, 0.52f, 0.98f, 1.44f };
            for (int i = 0; i < boards; i++)
            {
                m.Place = stands;
                m.Block(wood.Lightened(0.04f * i), new Vector3(0f, at[i], 0.01f), new Vector3(wide - 0.1f, 0.04f, deep - 0.04f), 0.01f);
                m.Place = stands * Model.Turn(new Vector3(0f, at[i] + 0.04f, 0.02f), 0f);
                Things(m, trade, n * 7 + i, -half + 0.08f, half - 0.08f, 0.38f);
            }
            m.Place = stands;
            if (boards < 4) return;
            m.Place = stands * Model.Turn(new Vector3(0f, tall + 0.06f, 0f), 0f);
            Thing(m, 10, new Vector3((Model.Part(n, 1) - 0.5f) * 0.5f * wide, 0f, 0f), n + 1); // and a basket above
            m.Place = stands;
        }

        private static void Workbench(Model m, Trade trade, int n, float wide, float deep)
        {
            float half = 0.5f * wide;
            Transform3D stands = m.Place;
            for (int side = -1; side <= 1; side += 2)
            {
                m.Block(Oak.Darkened(0.12f), new Vector3(side * (half - 0.28f), 0.04f, 0f), new Vector3(0.46f, 0.74f, deep - 0.12f), 0.02f);
                for (int i = 0; i < 3; i++)
                {
                    m.Block(Oak.Lightened(0.08f), new Vector3(side * (half - 0.28f), 0.09f + 0.23f * i, 0.5f * deep - 0.06f), new Vector3(0.38f, 0.19f, 0.03f), 0.012f);
                    m.Pebble(Brass, new Vector3(side * (half - 0.28f), 0.19f + 0.23f * i, 0.5f * deep - 0.03f), Vector3.One * 0.022f, 0f, 0, 1);
                }
            }
            m.Block(Pine, new Vector3(0f, 0.78f, 0f), new Vector3(wide, 0.08f, deep), 0.02f);
            m.Block(Oak, new Vector3(0f, 0.86f, -0.5f * deep + 0.03f), new Vector3(wide, 0.62f, 0.04f), 0.015f); // the board on which the tools hang
            for (int i = 0; i < 7; i++)
            {
                float x = -half + 0.2f + i * (wide - 0.4f) / 6f, hang = 0.2f + 0.14f * Model.Part(n, i);
                m.Tube(i % 2 == 0 ? Walnut : Pick(Fabrics, i), 0.018f, 0.014f, new Vector3(x, 1.38f, -0.5f * deep + 0.07f), new Vector3(x, 1.38f - 0.5f * hang, -0.5f * deep + 0.07f));
                m.Tube(Stone.Lightened(0.2f), 0.01f, 0.006f, new Vector3(x, 1.38f - 0.5f * hang, -0.5f * deep + 0.07f), new Vector3(x, 1.38f - hang, -0.5f * deep + 0.07f));
            }
            m.Place = stands * Model.Turn(new Vector3(0f, 0.865f, -0.12f), 0f);
            Things(m, trade, n + 3, -half + 0.1f, half - 0.5f, 0.34f);
            m.Place = stands * Model.Turn(new Vector3(0f, 0.865f, 0.18f), 0f);
            Laid(m, trade, n + 1, wide - 0.9f, 0.15f);
            m.Place = stands * Model.Turn(new Vector3(half - 0.22f, 0.865f, -0.05f), 0f); // a lamp on a bent arm
            m.Turned(Steel, Vector3.Zero, 0.01f, new Vector2(0.09f, 0f), new Vector2(0.09f, 0.03f));
            m.Tube(Brass, 0.013f, 0.013f, new Vector3(0f, 0.02f, 0f), new Vector3(0.05f, 0.28f, -0.03f), new Vector3(-0.12f, 0.42f, 0.03f));
            m.Turned(Pick(Fabrics, 2), new Vector3(-0.15f, 0.32f, 0.04f), 0.02f, new Vector2(0.11f, 0f), new Vector2(0.04f, 0.12f));
            m.Glow = 1.1f; m.Pebble(new Color("f6e3b0"), new Vector3(-0.15f, 0.32f, 0.04f), Vector3.One * 0.05f, 0f, 0, 1); m.Glow = 0f;
            m.Place = stands;
        }

        private static void Counter(Model m, Trade trade, int n, float wide, float deep)
        {
            Color wood = trade == Trade.Tavern ? Walnut.Lightened(0.04f) : Oak;
            int panels = Mathf.Max(2, Mathf.RoundToInt(wide / 0.55f));
            m.Block(wood.Darkened(0.14f), Vector3.Zero, new Vector3(wide - 0.08f, 0.9f, deep - 0.08f), 0.03f);
            Transform3D stands = m.Place;
            for (int face = 0; face < 2; face++)
            {
                m.Place = stands * Model.Turn(Vector3.Zero, 180f * face);
                for (int i = 0; i < panels; i++) m.Block(wood.Lightened(0.06f * Model.Part(n, i)), new Vector3(-0.5f * wide + (i + 0.5f) * wide / panels, 0.12f, 0.5f * deep - 0.045f), new Vector3(wide / panels - 0.1f, 0.64f, 0.03f), 0.015f);
            }
            m.Place = stands;
            m.Block(wood.Lightened(0.14f), new Vector3(0f, 0.89f, 0f), new Vector3(wide + 0.06f, 0.07f, deep + 0.08f), 0.025f);
            m.Place = stands * Model.Turn(new Vector3(0f, 0.96f, 0f), 0f);
            Things(m, trade, n, -0.5f * wide + 0.15f, 0.5f * wide - 0.5f, 0.34f);
            m.Place = stands;
        }

        private static void Picture(Model m, int n)
        {
            float wide = n % 2 == 0 ? 0.62f : 0.44f, high = n % 2 == 0 ? 0.46f : 0.58f;
            Vector3 at = new Vector3(0f, 1.45f, 0.03f);
            Color sky = Pick(new[] { new Color("bcd6dc"), new Color("f0cfa4"), new Color("a9b6d6") }, n), land = Pick(new[] { new Color("7f9f63"), new Color("5d8796"), new Color("c08f57") }, n + n / 3);
            m.Block(n % 3 == 0 ? Brass.Darkened(0.1f) : Walnut, at, new Vector3(wide, high, 0.05f), 0.018f);
            m.Block(Linen, at + new Vector3(0f, 0.04f, 0.022f), new Vector3(wide - 0.08f, high - 0.08f, 0.012f), 0.003f);
            float w = wide - 0.14f, h = high - 0.14f; Vector3 on = at + new Vector3(0f, 0.07f, 0.03f);
            m.Block(sky, on, new Vector3(w, h, 0.008f), 0.002f);
            m.Cut(land, on + new Vector3(0f, 0f, 0.004f), 0.008f, 0.002f, new Vector2(-0.5f * w, 0f), new Vector2(0.5f * w, 0f), new Vector2(0.5f * w, h * 0.3f), new Vector2(0.2f * w, h * 0.5f), new Vector2(-0.15f * w, h * 0.32f), new Vector2(-0.5f * w, h * 0.44f));
            m.Cut(land.Darkened(0.25f), on + new Vector3(0f, 0f, 0.008f), 0.008f, 0.002f, new Vector2(-0.5f * w, 0f), new Vector2(0.5f * w, 0f), new Vector2(0.5f * w, h * 0.12f), new Vector2(-0.1f * w, h * 0.22f), new Vector2(-0.5f * w, h * 0.16f));
            m.Pebble(Linen.Lightened(0.3f), on + new Vector3(w * 0.22f, h * 0.76f, 0.006f), new Vector3(0.04f, 0.04f, 0.008f), 0f, 0, 1);
        }

        /// <summary>The face of a clock. Its hands come from whoever holds hands, else it stands still at ten past ten.</summary>
        private static void Face(Model m, Vector3 at, float r, int n, List<Transform3D> hands, bool box)
        {
            Transform3D stands = m.Place;
            Color wood = Pick(new[] { Walnut, Oak, Pick(Fabrics, n), Brass.Darkened(0.15f) }, n);
            if (box && n % 4 == 1) // a small house, and a cuckoo behind its door
            {
                m.Cut(wood, at + new Vector3(0f, -1.3f * r, 0.02f), 0.14f, 0.01f, new Vector2(-1.15f * r, 0f), new Vector2(1.15f * r, 0f), new Vector2(1.15f * r, 2.3f * r), new Vector2(0f, 3.4f * r), new Vector2(-1.15f * r, 2.3f * r));
                for (int side = -1; side <= 1; side += 2) { m.Place = stands * new Transform3D(new Basis(Vector3.Back, side * -0.77f), at + new Vector3(side * 0.68f * r, 1.62f * r, 0.04f)); m.Block(wood.Darkened(0.25f), Vector3.Zero, new Vector3(2.1f * r, 0.03f, 0.2f), 0.01f); }
                m.Place = stands;
                m.Block(Walnut.Darkened(0.3f), at + new Vector3(0f, 1.25f * r, 0.085f), new Vector3(0.5f * r, 0.5f * r, 0.02f), 0.005f);
            }
            else if (box && n % 4 == 2)
                m.Block(wood, at + new Vector3(0f, -2.6f * r, 0f), new Vector3(2.3f * r, 4f * r, 0.12f), 0.03f); // a long case for its pendulum
            m.Place = stands * Model.Turn(at + new Vector3(0f, 0f, box && n % 4 is 1 or 2 ? 0.08f : 0f), 0f, 90f);
            m.Turned(wood.Darkened(0.05f), Vector3.Zero, 0.015f, new Vector2(1.12f * r, -0.03f), new Vector2(1.12f * r, 0.03f), new Vector2(0.97f * r, 0.045f));
            m.Turned(Linen.Lightened(0.35f), Vector3.Zero, 0.002f, new Vector2(0.97f * r, 0.03f), new Vector2(0.97f * r, 0.04f));
            m.Place = stands * Model.Turn(at + new Vector3(0f, 0f, (box && n % 4 is 1 or 2 ? 0.08f : 0f) + 0.045f), 0f);
            for (int i = 0; i < 12; i += r > 0.12f ? 1 : 3)
                m.Block(Walnut.Darkened(0.3f), new Vector3(0.82f * r * Mathf.Sin(Mathf.Tau * i / 12f), 0.82f * r * Mathf.Cos(Mathf.Tau * i / 12f) - 0.05f * r, 0f), Vector3.One * (i % 3 == 0 ? 0.1f : 0.055f) * r, 0.001f);
            if (hands != null) hands.Add(m.Place * new Transform3D(Basis.Identity.Scaled(Vector3.One * r), new Vector3(0f, 0f, 0.008f)));
            else { m.Tube(Steel, 0.05f * r, 0.03f * r, Vector3.Zero, new Vector3(-0.42f, 0.26f, 0.05f) * r); m.Tube(Steel, 0.04f * r, 0.02f * r, Vector3.Zero, new Vector3(0.62f, 0.36f, 0.05f) * r); }
            m.Place = stands;
        }

        private static void TallClock(Model m, int n, float wide, float deep, List<Transform3D> hands)
        {
            Color wood = n % 2 == 0 ? Walnut : Oak.Darkened(0.08f);
            m.Block(wood, Vector3.Zero, new Vector3(wide, 0.42f, deep), 0.03f);
            m.Block(wood.Lightened(0.05f), new Vector3(0f, 0.4f, 0f), new Vector3(wide - 0.14f, 1.05f, deep - 0.08f), 0.02f);
            m.Block(Walnut.Darkened(0.45f), new Vector3(0f, 0.5f, 0.5f * deep - 0.045f), new Vector3(wide - 0.28f, 0.86f, 0.02f), 0.004f); // behind this glass the pendulum goes
            m.Block(wood, new Vector3(0f, 1.44f, 0f), new Vector3(wide, 0.54f, deep), 0.03f);
            m.Cut(wood.Lightened(0.08f), new Vector3(0f, 1.97f, 0f), deep + 0.04f, 0.02f, Vault(wide + 0.08f, 0.17f));
            Face(m, new Vector3(0f, 1.72f, 0.5f * deep - 0.01f), 0.18f, 0, hands, false);
            m.Tube(Brass, 0.01f, 0.01f, new Vector3(0f, 1.3f, 0.5f * deep - 0.02f), new Vector3(0f, 0.75f, 0.5f * deep - 0.02f));
            m.Pebble(Brass, new Vector3(0f, 0.72f, 0.5f * deep - 0.015f), new Vector3(0.07f, 0.07f, 0.02f), 0f, 0, 1);
        }

        private static void Stairs(Model m, float wide, float deep)
        {
            const int Steps = 9;
            for (int i = 0; i < Steps; i++)
            {
                float x = -0.5f * wide + (i + 0.5f) * wide / Steps, y = 0.27f * (i + 1);
                m.Block(Oak.Lightened(0.05f * (i % 2)), new Vector3(x, y - 0.05f, 0f), new Vector3(wide / Steps + 0.04f, 0.05f, deep), 0.015f);
                m.Block(Linen.Darkened(0.14f), new Vector3(x, 0f, -0.02f), new Vector3(wide / Steps - 0.002f, y - 0.05f, deep - 0.1f), 0.002f);
                if (i % 2 == 0) m.Tube(Walnut, 0.02f, 0.02f, new Vector3(x, y, 0.5f * deep - 0.06f), new Vector3(x, y + 0.8f, 0.5f * deep - 0.06f));
            }
            float from = -0.5f * wide + 0.5f * wide / Steps;
            m.Tube(Walnut, 0.035f, 0.035f, new Vector3(from, 1.07f, 0.5f * deep - 0.06f), new Vector3(0.5f * wide - 0.5f * wide / Steps, 3.23f, 0.5f * deep - 0.06f));
            m.Turned(Walnut, new Vector3(from - 0.02f, 0f, 0.5f * deep - 0.06f), 0.02f, new Vector2(0.055f, 0f), new Vector2(0.05f, 1.12f), new Vector2(0.07f, 1.16f), new Vector2(0.03f, 1.26f));
        }

        private static void Hatch(Model m, float wide, float deep)
        {
            m.Block(Walnut.Darkened(0.55f), new Vector3(0f, -0.01f, 0f), new Vector3(wide - 0.1f, 0.02f, deep - 0.1f), 0.002f);
            m.Glow = -0.12f; m.Block(new Color("4a2f22"), new Vector3(0f, 0.005f, 0.2f), new Vector3(wide - 0.16f, 0.012f, 0.3f), 0.002f); m.Glow = 0f; // the light from below
            for (int i = 0; i < 2; i++) m.Block(Oak.Darkened(0.1f * (1 - i)), new Vector3(0f, 0.005f + 0.012f * i, 0.36f - 0.2f * (1 - i)), new Vector3(wide - 0.16f, 0.02f, 0.13f), 0.005f);
            foreach ((float x, float z) in new[] { (-0.5f, -0.5f), (0.5f, -0.5f), (-0.5f, 0.5f), (0.5f, 0.5f) })
                m.Turned(Walnut, new Vector3(x * wide, 0f, z * deep), 0.02f, new Vector2(0.045f, 0f), new Vector2(0.04f, 0.88f), new Vector2(0.06f, 0.92f), new Vector2(0.02f, 1f));
            Vector3[] rail = { new Vector3(-0.5f * wide, 0.84f, 0.5f * deep), new Vector3(-0.5f * wide, 0.84f, -0.5f * deep), new Vector3(0.5f * wide, 0.84f, -0.5f * deep), new Vector3(0.5f * wide, 0.84f, 0.5f * deep) };
            for (int i = 0; i < 3; i++) { m.Tube(Oak, 0.03f, 0.03f, rail[i], rail[i + 1]); m.Tube(Oak, 0.018f, 0.018f, rail[i] - Vector3.Up * 0.42f, rail[i + 1] - Vector3.Up * 0.42f); }
        }

        private static void Barrel(Model m, int n)
        {
            m.Turned(Oak.Darkened(0.06f * (n % 3)), Vector3.Zero, 0.1f, new Vector2(0.22f, 0f), new Vector2(0.285f, 0.4f), new Vector2(0.22f, 0.8f));
            foreach (float y in new[] { 0.1f, 0.27f, 0.5f, 0.67f }) { float r = 0.235f + 0.044f * Mathf.Sin(Mathf.Pi * y / 0.8f); m.Turned(Steel, new Vector3(0f, y, 0f), 0.004f, new Vector2(r, 0f), new Vector2(r, 0.035f)); }
            m.Turned(Pine, new Vector3(0f, 0.79f, 0f), 0.005f, new Vector2(0.2f, 0f), new Vector2(0.2f, 0.02f));
            if (n % 2 == 0) Thing(m, 3, new Vector3(0.03f, 0.81f, 0f), n);
        }

        private static void Sack(Model m, Vector3 at, float size, int n, bool open)
        {
            Color cloth = new Color("d8c29a").Darkened(0.06f * (n % 3));
            m.Turned(cloth, at, 0.08f, new Vector2(0.15f, 0f) * size, new Vector2(0.22f, 0.12f) * size, new Vector2(0.2f, 0.4f) * size, new Vector2(open ? 0.17f : 0.05f, 0.52f) * size, new Vector2(open ? 0.19f : 0.1f, 0.6f) * size);
            if (open) m.Pebble(Linen.Lightened(0.5f), at + new Vector3(0f, 0.58f * size, 0f), new Vector3(0.16f, 0.06f, 0.16f) * size, 0.05f, n, 1);
            else m.Turned(Walnut, at + new Vector3(0f, 0.5f * size, 0f), 0.005f, new Vector2(0.066f, 0f), new Vector2(0.066f, 0.025f));
        }

        /// <summary>It hangs down from so high.</summary>
        private static void Hanging(Model m, float from)
        {
            const float Foot = 1.98f;
            m.Tube(Steel, 0.012f, 0.012f, new Vector3(0f, from, 0f), new Vector3(0f, Foot + 0.22f, 0f));
            m.Turned(new Color("2f5d5a"), new Vector3(0f, Foot, 0f), 0.02f, new Vector2(0.25f, 0.03f), new Vector2(0.24f, 0.05f), new Vector2(0.06f, 0.2f), new Vector2(0.03f, 0.25f));
            m.Glow = 1.2f; m.Pebble(new Color("f9e8ba"), new Vector3(0f, Foot + 0.02f, 0f), new Vector3(0.09f, 0.08f, 0.09f), 0f, 0, 1); m.Glow = 0f;
        }

        // ---- what lies about

        private static readonly int[][] About =
        {
            new[] { 0, 0, 1, 2, 4, 0, 11, 3, 8 },       // at home: books, jars, a candle, a bowl, a plant, a box
            new[] { 5, 6, 5, 9, 1, 5, 6, 8, 0 },        // clocks, wheels, tools in a jar, boxes
            new[] { 7, 13, 7, 10, 13, 1, 7, 13, 4 },    // loaves, buns, baskets, jars
            new[] { 14, 14, 3, 14, 15, 3, 14, 12, 2 },  // bottles, mugs, jugs
        };

        /// <summary>A row of small things along x, from there to there, none higher than room.</summary>
        internal static void Things(Model m, Trade trade, int number, float from, float to, float room)
        {
            int[] all = About[(int)trade];
            float x = from;
            for (int i = 0; i < 30; i++)
            {
                int kind = all[(int)(Model.Part(number, i * 3) * all.Length) % all.Length];
                float wide = Broad[kind];
                if (x + wide > to) { if (x + 0.14f > to) return; kind = trade == Trade.Tavern ? 3 : trade == Trade.Bakery ? 13 : 1; wide = Broad[kind]; }
                if (x + wide > to + 0.02f) return;
                Thing(m, kind, new Vector3(x + 0.5f * wide, 0f, 0.03f * (Model.Part(number, i * 3 + 1) - 0.5f)), number * 5 + i, Mathf.Min(1f, room / 0.38f));
                x += wide + 0.02f + 0.12f * Model.Part(number, i * 3 + 2);
            }
        }

        /// <summary>A few things on a table, a little in disorder, and never in its middle alone.</summary>
        private static void Laid(Model m, Trade trade, int n, float wide, float deep)
        {
            int[] on = trade switch { Trade.Clocks => new[] { 6, 5, 6, 16, 6 }, Trade.Bakery => new[] { 7, 17, 13, 4, 13 }, Trade.Tavern => new[] { 3, 2, 17, 3, 15 }, _ => new[] { 11, 2, 16, 3, 17 } };
            for (int i = 0; i < on.Length; i++)
                Thing(m, on[(i + n) % on.Length], new Vector3(wide * ((i + 0.5f) / on.Length - 0.5f), 0f, deep * 0.8f * (Model.Part(n, i) - 0.5f)), n * 3 + i);
        }

        // Books, jar, candle, mug, bowl, mantel clock, wheels, loaf, box, tools in a jar, basket, plant, kettle, buns, bottle, jug, open book, plate
        private static readonly float[] Broad = { 0.3f, 0.15f, 0.12f, 0.12f, 0.22f, 0.25f, 0.2f, 0.34f, 0.22f, 0.14f, 0.36f, 0.2f, 0.22f, 0.18f, 0.1f, 0.16f, 0.34f, 0.24f };

        private static void Thing(Model m, int kind, Vector3 at, int n, float size = 1f)
        {
            Transform3D stands = m.Place;
            m.Place = stands * new Transform3D(Basis.Identity.Scaled(Vector3.One * size), at);
            Color glaze = Pick(Fabrics, n).Lerp(Linen, 0.25f);
            switch (kind)
            {
                case 0: // books, and the last one leans
                    for (int i = 0; i < 6; i++)
                    {
                        float high = 0.2f + 0.1f * Model.Part(n, i);
                        m.Block(Pick(Books, n + i * 5 + (int)(Model.Part(n, i + 9) * 4f)), new Vector3(-0.13f + 0.048f * i, 0f, 0f), new Vector3(0.042f, high, 0.17f), 0.006f);
                    }
                    break;
                case 1:
                    m.Turned(glaze, Vector3.Zero, 0.02f, new Vector2(0.055f, 0f), new Vector2(0.075f, 0.06f), new Vector2(0.07f, 0.15f), new Vector2(0.045f, 0.18f));
                    m.Turned(Oak, new Vector3(0f, 0.175f, 0f), 0.01f, new Vector2(0.055f, 0f), new Vector2(0.05f, 0.03f));
                    break;
                case 2:
                    m.Turned(Brass, Vector3.Zero, 0.006f, new Vector2(0.065f, 0f), new Vector2(0.065f, 0.012f), new Vector2(0.022f, 0.02f), new Vector2(0.025f, 0.06f));
                    m.Turned(Linen.Lightened(0.4f), new Vector3(0f, 0.05f, 0f), 0.005f, new Vector2(0.018f, 0f), new Vector2(0.016f, 0.12f));
                    m.Glow = 1.6f; m.Pebble(new Color("ffd98a"), new Vector3(0f, 0.2f, 0f), new Vector3(0.011f, 0.03f, 0.011f), 0f, 0, 1); m.Glow = 0f;
                    break;
                case 3:
                    m.Turned(glaze, Vector3.Zero, 0.008f, new Vector2(0.042f, 0f), new Vector2(0.046f, 0.1f), new Vector2(0.038f, 0.1f), new Vector2(0.036f, 0.085f));
                    m.Tube(glaze, 0.01f, 0.01f, new Vector3(0.04f, 0.08f, 0f), new Vector3(0.08f, 0.055f, 0f), new Vector3(0.04f, 0.022f, 0f));
                    break;
                case 4:
                    m.Turned(glaze, Vector3.Zero, 0.02f, new Vector2(0.05f, 0f), new Vector2(0.1f, 0.05f), new Vector2(0.11f, 0.085f), new Vector2(0.095f, 0.075f));
                    for (int i = 0; i < 4; i++) m.Pebble(i % 2 == 0 ? new Color("cf4f3e") : new Color("d9a441"), new Vector3(0.045f * Mathf.Sin(i * 1.57f), 0.1f, 0.045f * Mathf.Cos(i * 1.57f)), Vector3.One * 0.042f, 0f, 0, 1);
                    break;
                case 5:
                    Color wood = Pick(new[] { Walnut, Oak, Pick(Fabrics, n) }, n);
                    if (n % 2 == 0) m.Cut(wood, Vector3.Zero, 0.11f, 0.01f, new Vector2(-0.12f, 0f), new Vector2(0.12f, 0f), new Vector2(0.1f, 0.05f), new Vector2(0.1f, 0.18f), new Vector2(0.05f, 0.27f), new Vector2(-0.05f, 0.27f), new Vector2(-0.1f, 0.18f), new Vector2(-0.1f, 0.05f));
                    else { m.Block(wood, Vector3.Zero, new Vector3(0.22f, 0.025f, 0.12f), 0.008f); m.Block(wood.Lightened(0.06f), new Vector3(0f, 0.02f, 0f), new Vector3(0.17f, 0.2f, 0.1f), 0.01f); m.Block(wood, new Vector3(0f, 0.215f, 0f), new Vector3(0.22f, 0.025f, 0.13f), 0.008f); }
                    Face(m, new Vector3(0f, n % 2 == 0 ? 0.16f : 0.125f, 0.05f), 0.066f, 3, null, false);
                    break;
                case 6:
                    for (int i = 0; i < 2; i++)
                    {
                        float r = i == 0 ? 0.075f : 0.045f; Vector3 lies = new Vector3(i * 0.1f - 0.03f, 0.014f * i, i * 0.03f);
                        m.Turned(i == 0 ? Brass : Brass.Darkened(0.2f), lies, 0.002f, new Vector2(r, 0f), new Vector2(r, 0.014f));
                        for (int k = 0; k < 10; k++) { float turn = Mathf.Tau * k / 10f; m.Block(Brass, lies + new Vector3(Mathf.Sin(turn), 0f, Mathf.Cos(turn)) * (r + 0.006f), new Vector3(0.018f, 0.014f, 0.018f), 0.001f); }
                        m.Turned(Steel, lies, 0.002f, new Vector2(0.014f, 0.01f), new Vector2(0.012f, 0.035f));
                    }
                    break;
                case 7:
                    m.Pebble(Crust.Lightened(0.06f * (n % 3)), new Vector3(0f, 0.065f, 0f), new Vector3(0.165f, 0.075f, 0.085f), 0.05f, n);
                    for (int i = -1; i <= 1; i++) m.Tube(Linen.Lerp(Crust, 0.25f), 0.009f, 0.009f, new Vector3(i * 0.075f - 0.02f, 0.126f, 0.04f), new Vector3(i * 0.075f + 0.02f, 0.138f, -0.03f));
                    break;
                case 8:
                    m.Block(glaze, Vector3.Zero, new Vector3(0.2f, 0.12f, 0.15f), 0.01f); m.Block(glaze.Darkened(0.12f), new Vector3(0f, 0.115f, 0f), new Vector3(0.215f, 0.035f, 0.165f), 0.01f);
                    break;
                case 9:
                    m.Turned(glaze, Vector3.Zero, 0.01f, new Vector2(0.05f, 0f), new Vector2(0.055f, 0.13f));
                    for (int i = 0; i < 5; i++) m.Tube(i % 2 == 0 ? Walnut : Brass, 0.008f, 0.008f, new Vector3(0.01f * (i - 2), 0.1f, 0f), new Vector3(0.028f * (i - 2), 0.24f + 0.03f * (i % 3), 0.02f * (i % 2)));
                    break;
                case 10:
                    Color straw = new Color("c79a55");
                    m.Turned(straw, Vector3.Zero, 0.03f, new Vector2(0.12f, 0f), new Vector2(0.17f, 0.13f), new Vector2(0.15f, 0.12f));
                    m.Turned(straw.Darkened(0.15f), new Vector3(0f, 0.11f, 0f), 0.01f, new Vector2(0.175f, 0f), new Vector2(0.175f, 0.03f));
                    for (int i = 0; i < 5; i++) m.Pebble(n % 2 == 0 ? Crust.Lightened(0.05f * i) : Linen.Darkened(0.04f * i), new Vector3(0.085f * Mathf.Sin(i * 1.26f), 0.145f, 0.085f * Mathf.Cos(i * 1.26f)), new Vector3(0.07f, 0.055f, 0.07f), 0f, 0, 1);
                    break;
                case 11:
                    m.Turned(Clay, Vector3.Zero, 0.01f, new Vector2(0.05f, 0f), new Vector2(0.07f, 0.1f), new Vector2(0.078f, 0.1f), new Vector2(0.078f, 0.125f));
                    for (int i = 0; i < 5; i++) m.Pebble(Green.Lightened(0.06f * i), new Vector3(0.055f * Mathf.Sin(i * 1.26f), 0.17f + 0.02f * (i % 2), 0.055f * Mathf.Cos(i * 1.26f)), Vector3.One * 0.055f, 0.12f, n + i, 1);
                    for (int i = 0; i < 4; i++) m.Pebble(Pick(new[] { new Color("e2574c"), new Color("f2c14e"), new Color("f3efe6") }, n), new Vector3(0.06f * Mathf.Sin(i * 1.9f), 0.225f, 0.06f * Mathf.Cos(i * 1.9f)), Vector3.One * 0.026f, 0f, 0, 1);
                    break;
                case 12:
                    m.Turned(Steel.Lightened(0.08f), Vector3.Zero, 0.03f, new Vector2(0.09f, 0f), new Vector2(0.11f, 0.06f), new Vector2(0.05f, 0.14f), new Vector2(0.015f, 0.17f));
                    m.Tube(Steel.Lightened(0.08f), 0.022f, 0.014f, new Vector3(0.09f, 0.06f, 0f), new Vector3(0.16f, 0.13f, 0f));
                    m.Tube(Brass, 0.008f, 0.008f, new Vector3(-0.08f, 0.1f, 0f), new Vector3(0f, 0.25f, 0f), new Vector3(0.08f, 0.1f, 0f));
                    break;
                case 13:
                    m.Turned(Linen, Vector3.Zero, 0.008f, new Vector2(0.06f, 0f), new Vector2(0.09f, 0.018f));
                    for (int i = 0; i < 4; i++) m.Pebble(Crust.Lightened(0.05f * i), i == 3 ? new Vector3(0f, 0.095f, 0f) : new Vector3(0.042f * Mathf.Sin(i * 2.1f), 0.045f, 0.042f * Mathf.Cos(i * 2.1f)), new Vector3(0.045f, 0.035f, 0.045f), 0f, 0, 1);
                    break;
                case 14:
                    Color glass = Pick(new[] { new Color("4f7a58"), new Color("7c4a34"), new Color("35596e"), new Color("8a3f45") }, n);
                    m.Turned(glass, Vector3.Zero, 0.015f, new Vector2(0.042f, 0f), new Vector2(0.042f, 0.17f), new Vector2(0.015f, 0.22f), new Vector2(0.015f, 0.28f));
                    m.Turned(Linen, new Vector3(0f, 0.05f, 0f), 0.002f, new Vector2(0.0435f, 0f), new Vector2(0.0435f, 0.07f));
                    m.Turned(Pine, new Vector3(0f, 0.27f, 0f), 0.004f, new Vector2(0.012f, 0f), new Vector2(0.012f, 0.035f));
                    break;
                case 15:
                    m.Turned(glaze, Vector3.Zero, 0.03f, new Vector2(0.05f, 0f), new Vector2(0.08f, 0.08f), new Vector2(0.04f, 0.19f), new Vector2(0.055f, 0.24f));
                    m.Tube(glaze, 0.011f, 0.011f, new Vector3(0.045f, 0.2f, 0f), new Vector3(0.11f, 0.15f, 0f), new Vector3(0.07f, 0.07f, 0f));
                    break;
                case 16:
                    m.Place *= Model.Turn(Vector3.Zero, 20f - 40f * Model.Part(n, 1));
                    for (int side = -1; side <= 1; side += 2) { m.Block(Pick(Books, n), new Vector3(side * 0.085f, 0f, 0f), new Vector3(0.17f, 0.012f, 0.23f), 0.003f); m.Block(Linen.Lightened(0.35f), new Vector3(side * 0.08f, 0.01f, 0f), new Vector3(0.155f, 0.018f, 0.21f), 0.008f); }
                    for (int i = 0; i < 8; i++) m.Block(Steel.Lightened(0.35f), new Vector3((i % 2 * 2 - 1) * 0.08f, 0.0285f, 0.07f - 0.045f * (i / 2)), new Vector3(0.11f, 0.001f, 0.008f), 0f);
                    break;
                case 17:
                    m.Turned(Linen.Lightened(0.25f), Vector3.Zero, 0.006f, new Vector2(0.06f, 0f), new Vector2(0.115f, 0.016f), new Vector2(0.1f, 0.012f));
                    m.Pebble(Brass.Lightened(0.15f), new Vector3(0f, 0.035f, 0f), new Vector3(0.06f, 0.03f, 0.045f), 0f, 0, 1);
                    break;
            }
            m.Place = stands;
        }
    }
}
