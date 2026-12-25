# Loads files of a game one after the other, and saves each where it lies when asked to.
#
# Controls: C8 (boot smoke), C24 (scene safety). Principles: P3, P5.
# Run by `_load` in tools/godot_run.py, only ever in a copy of a game. What Godot saves shows which files something else has
# written, and what it says while it loads them shows which are broken.
#
#   godot --headless --path <copy> --script <this file> -- load|save <list>
#
# <list> is a file with a JSON list of names, such as "Assets/Scenes/Boot.tscn". On the error stream the line "@ <name>" comes
# before what Godot has to say while it loads that file, and "@ " alone after the last one.
extends SceneTree

const LOST := "ERROR: Godot cannot load it"  # the same in tools/godot_run.py


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	var names: Array = JSON.parse_string(FileAccess.get_file_as_string(args[1]))
	var held := {}  # all of them are loaded before the first is saved
	for name: String in names:
		if name == "project.godot":
			continue  # Godot loaded it when it started
		printerr("@ ", name)
		held[name] = load("res://" + name)
		if held[name] == null:
			printerr(LOST)
	printerr("@ ")
	if args[0] == "save":
		for name: String in held:
			if held[name] != null:
				ResourceSaver.save(held[name], "res://" + name)
		if "project.godot" in names:
			ProjectSettings.save()
	print("@ done")
	quit()
