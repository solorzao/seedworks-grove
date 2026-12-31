# Plays a game for a while with nobody at the keys, and saves a picture of its window.
#
# Controls: C8 (boot smoke). Principle: P5.
# Run by `tools/godot_run.py picture`, only ever in a copy of a game. With --fixed-fps 60 each frame is one tick of the game,
# however long it takes. It says once a second how far it has come.
#
#   godot --path <copy> --fixed-fps 60 --script <this file> -- --picture=<file.png> --ticks=<number>
extends SceneTree

const DRAWN := 5  # so many frames are drawn, the last ones. Without a graphics card it is the drawing that takes the time

var _file := ""
var _ticks := 0
var _played := 0
var _said := 0
var _all := false  # does something in the game live off being drawn? Then every frame is
var _draws := true  # as Godot begins


func _initialize() -> void:
	for word in OS.get_cmdline_user_args():
		if word.begins_with("--picture="):
			_file = word.trim_prefix("--picture=")
		elif word.begins_with("--ticks="):
			_ticks = word.trim_prefix("--ticks=").to_int()
	var first := load(ProjectSettings.get_setting("application/run/main_scene")) as PackedScene
	if first == null:
		quit(1)  # Godot has said why
		return
	node_added.connect(_look)
	for node in root.find_children("*", "", true, false):  # what project.godot loads before
		_look(node)
	var scene := first.instantiate()
	root.add_child(scene)
	current_scene = scene  # else a game that goes on to another scene would keep this one, too


# These stand still while the window is not drawn: particles do not fly, nothing is seen to come into view, and a picture
# inside the picture stays as it was.
func _look(node: Node) -> void:
	if (node is GPUParticles2D or node is GPUParticles3D or node is VisibleOnScreenNotifier2D or node is VisibleOnScreenNotifier3D
			or node is SubViewport):
		_all = true
		_draw(true)


# Not render_loop_enabled: without it the clock of the shaders stands still, and Godot draws all the same whenever a
# game has made a polygon.
func _draw(on: bool) -> void:
	if on != _draws:
		_draws = on
		RenderingServer.viewport_set_active(root.get_viewport_rid(), on)


# Comes before the nodes of the game have their turn, and the frame is drawn after them. So when it is
# called for the first time after n frames, the window shows tick n.
func _process(_delta: float) -> bool:
	_draw(_all or _played + DRAWN >= _ticks)
	if Time.get_ticks_msec() >= _said + 1000:
		_said = Time.get_ticks_msec()
		print("@ tick ", _played)
	if _played < _ticks:
		_played += 1
		return false
	var error := root.get_texture().get_image().save_png(_file)
	if error != OK:
		printerr("ERROR: the picture cannot be saved: ", error_string(error))
	return true
