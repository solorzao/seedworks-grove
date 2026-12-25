# Lets Godot write its own files of a game: the project settings and the boot scene.
#
# Controls: C24 (scene safety). Principle: P3.
# Rule: these files are written by Godot, never edited as text. Run by `tools/godot_run.py setup`,
# which also looks at what came out: Godot exits 0 after saving a scene that lost its script.
#
#   godot --headless --path <game> --script <this file> -- settings
#   godot --headless --path <game> --script <this file> -- scene       (needs the game to be built)
extends SceneTree

const SCENE := "res://Assets/Scenes/Boot.tscn"
const BOOT := "res://Assets/Game/Boot.cs"


func _initialize() -> void:
	var problem := "say settings or scene"
	match Array(OS.get_cmdline_user_args()):
		["settings"]:
			problem = _write_settings()
		["scene"]:
			problem = _write_scene()
	if problem != "":
		printerr("godot_setup: ", problem)
	quit(0 if problem == "" else 1)


# The title comes from game.json (shape in tools/game_schema.py). The assembly name is the name of
# Game.csproj, the same in every game. The first scene is only named here for a new game: one that
# has another keeps it.
func _write_settings() -> String:
	var game: Variant = JSON.parse_string(FileAccess.get_file_as_string("res://game.json"))
	if not game is Dictionary or not game.get("title") is String:
		return "game.json gives no title"
	ProjectSettings.set_setting("application/config/name", game["title"])
	if ProjectSettings.get_setting("application/run/main_scene", "") == "":
		ProjectSettings.set_setting("application/run/main_scene", SCENE)
	ProjectSettings.set_setting("dotnet/project/assembly_name", "Game")
	var error := ProjectSettings.save()
	return "" if error == OK else "could not write project.godot: " + error_string(error)


# One node with Boot.cs on it. Everything else is built when the game starts. Only for a new game,
# whose project.godot named no scene. A boot scene that is there already is left as it is: Godot
# would give it new ids every time.
func _write_scene() -> String:
	if FileAccess.file_exists(SCENE):
		var there := load(SCENE) as PackedScene
		if there != null and _script_of_root(there) == BOOT:
			return ""
		return SCENE + " is there but does not start Boot.cs. Look at it, then delete it to have it made anew"
	var boot := Node.new()
	boot.name = "Boot"
	boot.set_script(load(BOOT))
	if boot.get_script() == null:
		boot.free()
		return "Boot.cs could not be put on the node; is the game built?"
	var scene := PackedScene.new()
	var error := scene.pack(boot)
	boot.free()
	if error == OK:
		error = DirAccess.make_dir_recursive_absolute(SCENE.get_base_dir())
	if error == OK:
		error = ResourceSaver.save(scene, SCENE)
	return "" if error == OK else "could not write " + SCENE + ": " + error_string(error)


func _script_of_root(scene: PackedScene) -> String:
	var state := scene.get_state()
	for i in state.get_node_property_count(0):
		if state.get_node_property_name(0, i) == &"script":
			var script := state.get_node_property_value(0, i) as Script
			return script.resource_path if script != null else ""
	return ""
