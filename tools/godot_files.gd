# Loads files of a game one after the other, and saves each where it lies when asked to. Or gives files their uid back.
#
# Controls: C8 (boot smoke), C24 (scene safety). Principles: P3, P5.
# Run by `_load` and `_keep_uids` in tools/godot_run.py, only ever in a copy of a game. What Godot saves shows which files
# something else has written, and what is said while it loads them shows which are broken.
#
#   godot --headless --path <copy> --script <this file> -- load|save <list>
#   godot --headless --path <copy> --script <this file> -- uids <list>
#
# <list> is a file with a JSON list of names, such as "Assets/Scenes/Boot.tscn", and for `uids` with one of pairs, a name and
# the uid that its file is to have. On the error stream the line "@ <name>" comes before what there is to say about that file,
# and "@ " alone after the last one. A line that begins with "@! " is a fault that this script has found, any other is Godot's.
extends SceneTree

var _properties := {}  # kind of node -> {name of a property that it has: true}
var _scenes := {}  # scene -> its nodes, see `_nodes`


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	var given: Array = JSON.parse_string(FileAccess.get_file_as_string(args[1]))
	if args[0] == "uids":
		for pair: Array in given:
			var error := ResourceSaver.set_uid("res://" + pair[0], ResourceUID.text_to_id(pair[1]))
			if error != OK:
				printerr("ERROR: ", pair[0], " cannot get its uid back: ", error_string(error))
	else:
		_go_through(given, args[0] == "save")
	print("@ done")
	quit()


func _go_through(names: Array, save: bool) -> void:
	var held := {}  # all of them are loaded before the first is saved
	for name in _what_others_need_first(names):
		if name == "project.godot":
			continue  # Godot loaded it when it started
		printerr("@ ", name)
		var gone := _gone("res://" + name)
		for path in gone:
			printerr("@! it needs ", path.trim_prefix("res://"), ", which is gone")
		held[name] = load("res://" + name)
		if held[name] == null:
			printerr("ERROR: Godot cannot load it")
		elif held[name] is PackedScene and gone.is_empty():
			_look_at(held[name])
	printerr("@ ")
	if save:
		for name: String in held:
			if held[name] != null:
				ResourceSaver.save(held[name], "res://" + name)
		if "project.godot" in names:
			ProjectSettings.save()


# In an order in which each file comes after those that it needs. Godot loads a file once, and says only then what is wrong
# with it: so that is said under its own name, and not under that of the first scene that has it in it.
func _what_others_need_first(names: Array) -> Array[String]:
	var left := {}
	for name: String in names:
		left[name] = true
	var found: Array[String] = []
	for name: String in names:
		_add(name, left, found)
	return found


func _add(name: String, left: Dictionary, found: Array[String]) -> void:
	if not left.erase(name):
		return
	if name != "project.godot":
		for path in _needs("res://" + name):
			_add(path.trim_prefix("res://"), left, found)
	found.append(name)


# The files that a scene or a resource names, each where Godot finds it: by its uid, or by its path when nothing has that uid.
func _needs(file: String) -> PackedStringArray:
	var found := PackedStringArray()
	for need in ResourceLoader.get_dependencies(file):
		var parts := need.split("::")  # "<path>", or "<uid>::::<path>"
		var id := ResourceUID.text_to_id(parts[0]) if parts[0].begins_with("uid://") else ResourceUID.INVALID_ID
		found.append(ResourceUID.get_id_path(id) if id != ResourceUID.INVALID_ID and ResourceUID.has_id(id) else parts[-1])
	return found


func _gone(file: String) -> PackedStringArray:
	var found := PackedStringArray()
	for path in _needs(file):
		if path.begins_with("res://") and not ResourceLoader.exists(path) and not path in found:
			found.append(path)
	return found


# What Godot says only when it builds a scene, as a warning or not at all: a kind of node that it does not have, a node below
# one that is not there, a property that such a node does not have. Nothing is built here, because that would run what the
# game's own scripts do when they are made. The values of a node with a script are not looked at: they can be the script's.
func _look_at(scene: PackedScene) -> void:
	var state := scene.get_state()
	for i in state.get_node_count():
		var name := state.get_node_name(i)
		var kind := state.get_node_type(i)
		var above := _at(state.get_node_path(i, true))
		if i > 0 and not _holds(state, above):
			printerr("@! its node ", name, " is below ", above, ", which is not in the scene")
		elif kind != &"" and not ClassDB.class_exists(kind):
			printerr("@! its node ", name, " is a ", kind, ", and Godot has no such kind")
		elif kind != &"":
			_look_at_values(state, i)
		elif not _nodes(state)[_at(state.get_node_path(i))] and not _holds(state, _at(state.get_node_path(i)), true):
			printerr("@! its node ", name, " is of no kind")  # and it does not change one of a scene inside this one
	for i in state.get_connection_count():
		for end: NodePath in [state.get_connection_source(i), state.get_connection_target(i)]:
			if not _holds(state, _at(end)):
				printerr("@! its signal ", state.get_connection_signal(i), " goes from or to ", _at(end), ", which is not in the scene")


func _look_at_values(state: SceneState, i: int) -> void:
	var kind := state.get_node_type(i)
	var values := {}
	for p in state.get_node_property_count(i):
		values[state.get_node_property_name(i, p)] = state.get_node_property_value(i, p)
	if &"script" in values:
		return
	if not kind in _properties:
		_properties[kind] = {}
		for property in ClassDB.class_get_property_list(kind):
			_properties[kind][StringName(property["name"])] = true
	for property: StringName in values:
		if property in _properties[kind] or "/" in property or not ClassDB.can_instantiate(kind):
			continue
		var one: Object = ClassDB.instantiate(kind)  # some are only there when they are set, such as the data of a GridMap
		one.set(property, values[property])
		if not property in one:
			printerr("@! its node ", state.get_node_name(i), " is a ", kind, ", which has no ", property)
		one.free()


# The nodes of a scene: path -> the scene that stands there, true when that one is left open, else null.
func _nodes(state: SceneState) -> Dictionary:
	if not state in _scenes:
		_scenes[state] = {}
		for i in state.get_node_count():
			var other := state.get_node_instance(i)
			var there: Variant = true if state.is_node_instance_placeholder(i) else null
			_scenes[state][_at(state.get_node_path(i))] = there if other == null else other.get_state()
	return _scenes[state]


# Is there a node at this path, in this scene or in one that is inside it? With `inside` only the latter counts.
func _holds(state: SceneState, path: String, inside := false) -> bool:
	var nodes := _nodes(state)
	if path in nodes and not inside:
		return true
	var at := path
	while true:  # each node above it can be the beginning of another scene
		var other: Variant = nodes.get(at)
		if other is bool or other is SceneState and _holds(other, "." if at == path else path if at == "." else path.trim_prefix(at + "/")):
			return true
		if at == ".":
			return false
		at = at.get_base_dir() if "/" in at else "."
	return false


func _at(path: NodePath) -> String:
	return String(path).trim_prefix("./")
