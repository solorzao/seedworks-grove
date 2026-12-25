# Engine seams

Where Seedworks Grove (Godot) and Seedworks Studio (Unity) meet and part.
Update this file whenever something is copied over or made different.

Copied from Seedworks Studio `main`, commit `a06a65b37d41c066fded8ea4a228e30cf46711e8` (2026-12-24).

## Copied without a change

- `PRINCIPLES.md`
- `tools/`: `catalog_schema.py`, `experiment_schema.py`, `factory_common.py`, `map_schema.py`,
  `records.py`, `request_schema.py`, `studio_events.py`, `ticket.py`. `checks.py` imports them.
- `tests/`: `test_b_events.py`, `test_d_fallback_append.py`, `test_k_experiment_schema.py`
- The sample tape and its expected result. The same final state is the proof that the rules did not change.

`ticket.py` and `catalog_schema.py` still know a kind of check called `unity-test`. It gets its
Godot name when tickets are brought over.

## Copied and changed

| File | What differs |
|------|--------------|
| `templates/godot-game/Assets/Sim`, `SimTests` | Comments that named Unity; `SimTests` targets .NET 10, not 8. No rule of the game changed. The Unity `.meta` and `.asmdef` files stayed behind. |
| `tools/checks.py` | C7 forbids `Godot` in the simulation instead of `UnityEngine`. The Unity run of C8, the comparison with the Unity project and the lint for the names of Unity's test types are gone. C25, C27 and C28 run only when named, until their tools are here. |
| `tools/game_schema.py` | The engine is `godot`, and `godot_version` must be exact, such as `4.8.0`. The Unity version and render pipeline are gone. |
| `tests/test_c_checks.py` | Follows those changes. |

The simulation is held to C# 9, as in Seedworks Studio. Godot allows newer C#, but the lint in C7
was written and tested for C# 9.

## Not here yet

- `project.godot`, the boot scene, the game's `.csproj` and the Godot layer (`Assets/Game`)
- `checks.py --godot`, which starts the engine
- A check that `game.json` and the Godot project name the same version
- The hook that keeps everyone but Godot from writing Godot's own files. Until it is here, that is
  a written rule and nothing enforces it.
- The approved one-page design. It is on Oliver's PC and has to be added from there.
