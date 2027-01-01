# Lets a recorded game play in real time, in its window as large as it is, so that Assets/Game/Pulse.cs can measure it there. Before that it goes
# through the whole recording once, quickly, and says how much is drawn at each moment: so one knows where the game has most to do.
#
# Controls: none of its own. Principle: P5.
# Run by tools/pulse.py, only ever in a copy of a game that tools/godot_tape.cs plays. It says "@ draws <tick> <draws> <triangles>" for each moment, and
# "@ measures <tick>" and "@ measured <tick>" where the seconds begin and end that count.
#
#   godot --path <copy> --fixed-fps 60 --script <this file> -- --every=<ticks> --until=<tick> --seconds=<at most>
#   godot --path <copy> --disable-vsync --script <this file> -- --from=<tick> --seconds=<number>
extends SceneTree

const STRIDE := 300  # ticks at most in one frame on the way. Between two of them Godot takes away what the game has let go
const AWAY := Vector2i(-20000, -20000)  # nobody has to see this window while they work
const OLDER := "res://Assets/Game/StudioPulse.cs"  # godot_pulse.cs, in the copy of a game that has no Pulse.cs of its own
const PATIENCE := 600  # frames without a step of the recorded game

var _every := 0
var _until := 0
var _from := 0
var _seconds := 0
var _drawn := 0  # the tick that the window shows
var _last := -1
var _waited := 0
var _next := 1
var _leaps := true  # does the recording go many ticks in one frame?
var _draws := true  # as Godot begins
var _began := 0  # when the seconds began that count, by the clock


func _initialize() -> void:
	for word in OS.get_cmdline_user_args():
		if word.begins_with("--every="):
			_every = word.trim_prefix("--every=").to_int()
		elif word.begins_with("--until="):
			_until = word.trim_prefix("--until=").to_int()
		elif word.begins_with("--from="):
			_from = word.trim_prefix("--from=").to_int()
		elif word.begins_with("--seconds="):
			_seconds = word.trim_prefix("--seconds=").to_int()
	if OS.get_name() != "Linux":  # there it has a screen of its own
		root.unfocusable = true
		DisplayServer.window_set_position(AWAY)
	var first := load(ProjectSettings.get_setting("application/run/main_scene")) as PackedScene
	if first == null:
		quit(1)  # Godot has said why
		return
	RenderingServer.frame_post_draw.connect(_after)
	var scene := first.instantiate()
	root.add_child(scene)
	current_scene = scene  # else a game that goes on to another scene would keep this one, too


func _after() -> void:
	_drawn = Engine.get_meta(&"studio_tick", 0)
	if _every > 0 and _drawn >= _next:
		print("@ draws %d %d %d" % [_drawn, RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME),
				RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_PRIMITIVES_IN_FRAME)])
		_next = mini(_drawn + _every, maxi(_until, _drawn + 1))


func _process(_delta: float) -> bool:
	_waited = 0 if _drawn != _last else _waited + 1
	if _waited > PATIENCE and _every > 0:
		printerr("ERROR: the recorded game stands still after tick %d. The game waits for something that no recording holds, such as a key in a menu" % _drawn)
		quit(1)
		return true
	_leaps = _leaps and (_last < 2 or _waited > 0 or _drawn > _last + 1 or _drawn >= _until)
	_last = _drawn
	if _every > 0:
		Engine.set_meta(&"studio_far", mini(_next, _drawn + STRIDE))
		var draws := _leaps or _drawn + 1 >= _next
		if draws != _draws:
			_draws = draws
			RenderingServer.viewport_set_active(root.get_viewport_rid(), draws)
		return _drawn >= _until or Time.get_ticks_msec() > 1000 * _seconds
	if _drawn < _from and _began == 0:
		Engine.set_meta(&"studio_far", mini(_from, _drawn + STRIDE))
		return false
	if _began == 0:
		_began = Time.get_ticks_msec()
		DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)  # the settings of the game may have asked for it
		Engine.max_fps = 0
		if ResourceLoader.exists(OLDER):
			root.add_child((load(OLDER) as Script).new())
		print("@ measures ", _drawn)
	if Time.get_ticks_msec() < _began + 1000 * _seconds + 1500:
		return false
	print("@ measured ", _drawn)
	return true
