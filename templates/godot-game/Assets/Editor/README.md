# Scripts that let Godot change its own files

`project.godot`, scenes (`*.tscn`), resources (`*.tres`) and the like are written by Godot and by nobody else
(controls C24 / P3). To change one, put a small GDScript here that does it with Godot's own calls, and let Godot run it:

```powershell
python tools/godot_run.py edit <this game dir> Assets/Editor/window_size.gd
```

That runs the script in a copy of the game, and brings back what Godot wrote when every step went well. This is
`window_size.gd`, which makes the window 1600 x 900 at the start:

```gdscript
extends SceneTree


func _initialize() -> void:
	ProjectSettings.set_setting("display/window/size/viewport_width", 1600)
	ProjectSettings.set_setting("display/window/size/viewport_height", 900)
	var error := ProjectSettings.save()
	if error != OK:
		printerr("could not write project.godot: ", error_string(error))
	quit(0 if error == OK else 1)
```

It is GDScript because Godot can run that before the C# of the game is built. Print an error when a step fails: Godot's
exit code alone proves little. Nothing in this folder runs while the game is played.
