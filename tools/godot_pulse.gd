# Lets a recorded game play in real time, in its window as large as it is, so that Assets/Game/Pulse.cs can measure it there. Before that it goes
# through the whole recording once, quickly, and says how much is drawn at each moment: so one knows where the game has most to do.
#
# Controls: none of its own. Principle: P5.
# Run by tools/pulse.py, only ever in a copy of a game that tools/godot_tape.cs plays. It says "@ draws <tick> <draws> <triangles>" for each moment, and
# "@ measures <tick>" and "@ measured <tick>" where the seconds begin and end that count. They begin when the game runs as quickly as it will, and until then
# its rules stand still: a slow picture before that is no fault of the game (godot_settled.gd).
#
# It can also play the recording over and over, as somebody does who begins a new round each time, so that one sees what a game takes more and more of.
# Then it says "@ holds <round> <tick> <ticks of all rounds> <nodes> <lost> <objects> <resources> <card> <program> <fresh> <kept>" at the same moments of each
# (tools/growth.py). The last four are KB: what lies on the graphics card, where there is one, and what the program took when that round began, how much of it C# had made
# since it cleared away last, and what C# holds when it has just cleared away. That one is 0 but for two rounds: the last one before those that count, and the very last.
# Each round has its share of the time, and where that is too short for the whole recording it goes only as far as it comes. The shares are not equal, so that one can
# tell what each new round leaves behind from what comes with the time.
# At the end it says "@ made <number> <what> under <what>" for the nodes of which there are more than after the first third.
#
#   godot --path <copy> --fixed-fps 60 --script <this file> -- --every=<ticks> --until=<tick> --seconds=<at most>
#   godot --path <copy> --disable-vsync --script <this file> -- --from=<tick> --seconds=<number>
#   godot --path <copy> --fixed-fps 60 --script <this file> -- --rounds=<number> --until=<tick> --seconds=<at most>
extends SceneTree

const STRIDE := 300  # ticks at most in one frame on the way. Between two of them Godot takes away what the game has let go
const AWAY := Vector2i(-20000, -20000)  # nobody has to see this window while they work
const OLDER := "res://Assets/Game/StudioPulse.cs"  # godot_pulse.cs, in the copy of a game that has no Pulse.cs of its own
const PATIENCE := 600  # frames without a step of the recorded game
const MOMENTS := 12  # of the whole recording, at which one looks what the game holds
const NO_CARD := ["llvmpipe", "softpipe", "swiftshader", "basic render"]  # programs that draw in place of one: then its memory is the program's own. As in Pulse.cs
const HELD: Array[Performance.Monitor] = [Performance.OBJECT_NODE_COUNT, Performance.OBJECT_ORPHAN_NODE_COUNT, Performance.OBJECT_COUNT, Performance.OBJECT_RESOURCE_COUNT]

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
var _settled: RefCounted = null  # says when they may begin that count
var _began := 0  # when they did, by the clock
var _rounds := 0
var _round := 0
var _before := 0  # the ticks of the rounds before this one
var _ends := 0  # when this one is over by the clock, also when the recording is not
var _were := {}  # the nodes there were after the first third: so many of each kind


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
		elif word.begins_with("--rounds="):
			_rounds = word.trim_prefix("--rounds=").to_int()
	if OS.get_name() != "Linux":  # there it has a screen of its own
		root.unfocusable = true
		DisplayServer.window_set_position(AWAY)
	if _rounds > 0:
		Engine.set_meta(&"studio_rounds", Vector3i.ZERO)  # godot_tape.cs writes it there whenever a world is made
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
	if not DisplayServer.window_can_draw():  # as in tools/godot_picture.gd
		RenderingServer.force_draw(false, 1.0 / 60.0)
	_waited = 0 if _drawn != _last else _waited + 1
	if _waited > PATIENCE and _every + _rounds > 0:
		printerr("ERROR: the recorded game stands still after tick %d. The game waits for something that no recording holds, such as a key in a menu" % _drawn)
		quit(1)
		return true
	if _rounds > 0:
		_last = _drawn
		return _again_and_again()
	_leaps = _leaps and (_last < 2 or _waited > 0 or _drawn > _last + 1 or _drawn >= _until)
	_last = _drawn
	if _every > 0:
		Engine.set_meta(&"studio_far", mini(_next, _drawn + STRIDE))
		var draws := _leaps or _drawn + 1 >= _next
		if draws != _draws:
			_draws = draws
			RenderingServer.viewport_set_active(root.get_viewport_rid(), draws)
		return _drawn >= _until or Time.get_ticks_msec() > 1000 * _seconds
	if _drawn < maxi(_from, 1) and _settled == null:  # before the first tick a view draws nothing, so nothing would be made ready either
		Engine.set_meta(&"studio_far", mini(_from, _drawn + STRIDE))
		return false
	if _settled == null:
		DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)  # the settings of the game may have asked for it
		Engine.max_fps = 0
		_settled = (load((get_script() as Script).resource_path.get_base_dir().path_join("godot_settled.gd")) as Script).new()
		_settled.holds(root, true)
	if _began == 0:
		if not _settled.drawn(Time.get_ticks_usec()):
			return false
		_settled.holds(root, false)
		_began = Time.get_ticks_msec()
		if ResourceLoader.exists(OLDER):
			root.add_child((load(OLDER) as Script).new())
		print("@ measures ", _drawn)
	if Time.get_ticks_msec() < _began + 1000 * _seconds + 1500:
		return false
	print("@ measured ", _drawn)
	return true


## Each tick has a frame of its own here, as when somebody plays: what goes by Godot's own clock clears away by the frame. Only nothing is drawn, so it goes quicker.
func _again_and_again() -> bool:
	var now := Time.get_ticks_msec()
	if _began == 0:
		_began = now
		_ends = now + 250 * _seconds  # the first one may take a quarter of it: nobody knows yet how long all of it takes, and everything is loaded there
		RenderingServer.viewport_set_active(root.get_viewport_rid(), false)
	if _drawn >= _next:
		var holds := HELD.map(func(what: Performance.Monitor) -> int: return int(Performance.get_monitor(what)))
		var program: Vector3i = Engine.get_meta(&"studio_rounds")
		var drawn_by := RenderingServer.get_video_adapter_name().to_lower()
		var card := 0 if NO_CARD.any(func(one: String) -> bool: return one in drawn_by) else int(Performance.get_monitor(Performance.RENDER_VIDEO_MEM_USED) / 1024)
		print("@ holds %d %d %d %s %d %d %d %d" % [_round, _drawn, _before + _drawn, " ".join(holds), card, program.x, program.y, program.z])
		_next = _drawn + _until / MOMENTS + 1
	if _drawn < _until and now < _ends:
		return false
	_before += _drawn
	_round += 1
	if _round == maxi(1, _rounds / 3):
		_were = _nodes()
	if _round >= _rounds:
		var are := _nodes()
		for kind: String in are:
			if are[kind] - _were.get(kind, 0) >= _round / 2:
				print("@ made %d %s" % [are[kind] - _were.get(kind, 0), kind])
		return true
	_ends = now + int((_began + 1000 * _seconds - now) / float(_rounds - _round) * (.5 if (_rounds - _round) % 2 == 1 else 1.5))
	Engine.set_meta(&"studio_rounds", Vector3i(0, 0, int(_round == _rounds / 3 - 1 or _round == _rounds - 1)))
	for node in root.find_children("*", "", true, false):
		if node.has_method(&"Restart") and &"Seed" in node:
			node.call(&"Restart", node.get(&"Seed"))  # as the pause does it
			_next = 1
			return false
	printerr("ERROR: nobody here can begin the round anew")
	quit(1)
	return true


## {"Sprite2D under World": 12} of all nodes there are, also of those that are in no picture any more.
func _nodes() -> Dictionary:
	var out := {}
	for node: Node in root.find_children("*", "", true, false) + Node.get_orphan_node_ids().map(instance_from_id):
		var kind := _name_of(node) + " under " + _name_of(node.get_parent())
		out[kind] = out.get(kind, 0) + 1
	return out


func _name_of(node: Node) -> String:
	if node == null:
		return "nothing"
	var script := node.get_script() as Script
	return node.get_class() if script == null else script.resource_path.get_file().get_basename()
