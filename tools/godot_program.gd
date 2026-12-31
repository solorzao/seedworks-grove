# Lets Godot write how a game is made into a program to give away, and the licences of Godot itself.
#
# Controls: C24 (scene safety). Principle: P3.
# Run by `tools/program.py`, only ever in a copy of a game. Its one argument is a file with
#   {"platform", "options", "settings", "licences": the file to write}
extends SceneTree


func _initialize() -> void:
	var given: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(OS.get_cmdline_user_args()[0]))
	var error := _write_licences(given["licences"])
	if error == OK:
		error = _write_preset(given["platform"], given["options"])
	if error == OK and not given["settings"].is_empty():
		for key: String in given["settings"]:
			ProjectSettings.set_setting(key, given["settings"][key])
		error = ProjectSettings.save()
	if error != OK:
		printerr("ERROR: how the program is made could not be written: ", error_string(error))
	quit(0 if error == OK else 1)


# Everything in Assets/ goes along, also what Godot has no kind of its own for, such as a text file that the game reads.
func _write_preset(platform: String, options: Dictionary) -> Error:
	var presets := ConfigFile.new()
	for pair: Array in [["name", "program"], ["platform", platform], ["runnable", true], ["export_filter", "all_resources"],
			["include_filter", "Assets/*"], ["exclude_filter", ""], ["export_path", ""]]:
		presets.set_value("preset.0", pair[0], pair[1])
	for key: String in options:
		presets.set_value("preset.0.options", key, options[key])
	return presets.save("res://export_presets.cfg")


func _write_licences(path: String) -> Error:
	var file := FileAccess.open(path, FileAccess.WRITE)
	if file == null:
		return FileAccess.get_open_error()
	file.store_string(Engine.get_license_text() + "\n\nGodot has parts of others in it:\n")
	for part: Dictionary in Engine.get_copyright_info():
		file.store_string("\n" + part["name"] + "\n")
		for piece: Dictionary in part["parts"]:
			for whose: String in piece["copyright"]:
				file.store_string("  (c) " + whose + "\n")
			file.store_string("  Licence: " + piece["license"] + "\n")
	var texts := Engine.get_license_info()
	for which: String in texts:
		file.store_string("\n\n" + which + "\n\n" + texts[which] + "\n")
	return file.get_error()
