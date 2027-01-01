# Plays a game for a while, with nobody at the keys or as it was recorded, and saves pictures of its window.
#
# Controls: C8 (boot smoke). Principle: P5.
# Run by `tools/godot_run.py picture`, only ever in a copy of a game. With --fixed-fps 60 each frame is one tick of the game,
# however long it takes. It says once a second how far it has come.
#
#   godot --path <copy> --fixed-fps 60 --script <this file> -- --picture=<file.png> --ticks=<number>[,<number>...] [--fullest=<file.png>] [--each=<folder>] [--stills=<folder>] [--ended=<number>,<number>...]
#         [--film=<file.webp> --film-ticks=<number>,<number>... --film-across=<number>] [--seconds=<number>] [--kept=<folder>] [--settles=<number>] [--times=<name>]
#
# Several moments come into one picture, in the order asked, and --fullest names a file for the one alone on which most is to be
# seen, and of --ended, moments at which a round was over, only when there is no other. When STUDIO_TAPE names a recorded game, tools/godot_tape.cs in the copy plays it and says how far it is, for a game may
# wait before it begins.
# --each names a folder for every one of them alone, as large as the window, called by its tick.
# --stills names a folder for every one of them alone as the story on the person's page shows it: small, and light enough for thirty of them, or --stills-wide points wide and --stills-most bytes. Then there is no --picture.
# --film names a file for many moments, so many beside each other, which the dashboard shows one after the other.
# Beside a picture of one moment lies the same once more, small, as .webp.
# After --seconds it saves the moments that it has, and says which are missing. --kept names a folder where they then lie for the next go, which
# takes only the others. From the second minute on each is laid there at once, for a very busy computer may not even come to the saving.
# A recorded game goes to --settles ticks before each moment in a few frames. From there on each tick has its own, and what Godot itself moves comes to
# rest in them, such as sparks: what the game moves tick by tick has missed nothing (godot_tape.cs).
# With --times a recorded game goes on when all is saved, until there was a second that counts, in a usual window, and nothing waits for the screen: how quickly it
# runs here, under that name, in the lines that tools/speed.py reads (see tools/godot_styles.cs). Only where a graphics card draws, or STUDIO_CARD pretends one.
extends SceneTree

const DRAWN := 5  # so many frames are drawn before each moment. Without a graphics card it is the drawing that takes the time
const SHEET := Vector2i(1920, 1080)  # as large several moments may be together
const GAP := 4  # between two of them
const FILMED := 640  # as wide or as high a moment of the film may be. A hundred of them fit into a WebP, which may be 16383 wide and high
const SMALL := 320  # and one of which only the size of its file counts
const GOOD := 0.7  # of a WebP, 1 is the best. With less a dark wood lost its trees
const PATIENCE := 600  # frames without a step of a recorded game
const STRIDE := 300  # ticks at most in one frame where nobody looks. Between two such frames Godot takes away what the game has let go
const STILL := 60000  # bytes at most of a picture in the story, and 640 points wide
const COARSE := 0.5  # of the window's width and height: so large the three dimensions of the film are drawn without a graphics card
const PROCESSORS := ["llvmpipe", "softpipe", "swiftshader", "basic render"]  # programs that draw in place of a card, as in the kit's Pulse.cs
const WARMS := 0  # the three parts of timing a game: until the window is at home in its size,
const COUNTS := 1  # the second that counts when the card is ready, else once more,
const RESTS := 2  # and until whoever listens has looked at the clock
const LASTS := [0.4, 1.0, 0.15]  # seconds of each
const FEW := [1, 4, 1]  # and frames at least
const LONGEST := 6  # seconds for all of it, as in tools/speed.py
const MADE := [RenderingServer.RENDERING_INFO_PIPELINE_COMPILATIONS_CANVAS, RenderingServer.RENDERING_INFO_PIPELINE_COMPILATIONS_MESH,
	RenderingServer.RENDERING_INFO_PIPELINE_COMPILATIONS_SURFACE, RenderingServer.RENDERING_INFO_PIPELINE_COMPILATIONS_DRAW,
	RenderingServer.RENDERING_INFO_PIPELINE_COMPILATIONS_SPECIALIZATION]  # how many times something was made ready with which the card draws

var _file := ""
var _fullest := ""
var _each := ""
var _stills := ""
var _stills_wide := FILMED
var _stills_most := STILL
var _ended: Array[int] = []
var _ticks: Array[int] = []
var _taken := {}  # tick: Image
var _film := ""
var _film_ticks: Array[int] = []
var _film_across := 1
var _shot: Array[Image] = []  # for the film, already as small as there
var _recorded := OS.get_environment("STUDIO_TAPE") != ""
var _drawn := 0  # the tick of a recorded game that the window shows
var _played := 0
var _waited := 0
var _said := 0
var _all := false  # does something in the game live off being drawn? Then every frame is
var _draws := true  # as Godot begins
var _seconds := 0
var _kept := ""
var _settles := 300
var _slow := false  # no graphics card: the processor draws
var _grows := false  # is there a light that takes several frames until it is right?
var _leap := 1  # so many ticks a recorded game went on in one frame, at most
var _far := 0  # up to this tick nobody looks, so a recorded game goes there in one frame (godot_tape.cs)
var _fine := []  # what the game has set, while its three dimensions are drawn coarser
var _times := ""  # the name under which it is said how quickly the game runs
var _card := ""  # the graphics card that draws, or nothing
var _began := 0  # microseconds: when the timing began
var _since := 0  # and the frame that is timed
var _part := WARMS
var _frames: Array[float] = []  # seconds that each of this part took
var _took := 0.0  # and all of them
var _after := 0.0  # when this part began: seconds from the beginning, what was made ready until then, and seconds that the game had used the processor
var _made := 0
var _worked := 0.0


func _initialize() -> void:
	for word in OS.get_cmdline_user_args():
		if word.begins_with("--picture="):
			_file = word.trim_prefix("--picture=")
		elif word.begins_with("--fullest="):
			_fullest = word.trim_prefix("--fullest=")
		elif word.begins_with("--each="):
			_each = word.trim_prefix("--each=")
		elif word.begins_with("--stills="):
			_stills = word.trim_prefix("--stills=")
		elif word.begins_with("--stills-wide="):
			_stills_wide = word.trim_prefix("--stills-wide=").to_int()
		elif word.begins_with("--stills-most="):
			_stills_most = word.trim_prefix("--stills-most=").to_int()
		elif word.begins_with("--ended="):
			for tick in word.trim_prefix("--ended=").split(",", false):
				_ended.append(tick.to_int())
		elif word.begins_with("--film="):
			_film = word.trim_prefix("--film=")
		elif word.begins_with("--film-across="):
			_film_across = word.trim_prefix("--film-across=").to_int()
		elif word.begins_with("--film-ticks="):
			for tick in word.trim_prefix("--film-ticks=").split(","):
				_film_ticks.append(tick.to_int())
		elif word.begins_with("--seconds="):
			_seconds = word.trim_prefix("--seconds=").to_int()
		elif word.begins_with("--kept="):
			_kept = word.trim_prefix("--kept=")
		elif word.begins_with("--settles="):
			_settles = word.trim_prefix("--settles=").to_int()
		elif word.begins_with("--times="):
			_times = word.trim_prefix("--times=")
		elif word.begins_with("--ticks="):
			for tick in word.trim_prefix("--ticks=").split(","):
				_ticks.append(tick.to_int())
	for tick in _ticks:
		if _kept != "" and FileAccess.file_exists(_its(tick)):
			_taken[tick] = Image.load_from_file(_its(tick))
	var name := RenderingServer.get_video_adapter_name()
	_slow = (RenderingServer.get_video_adapter_type() == RenderingDevice.DEVICE_TYPE_CPU
			or PROCESSORS.any(func(one: String) -> bool: return name.containsn(one)))  # OpenGL does not say what type it is, and Windows calls its own program a card
	_card = OS.get_environment("STUDIO_CARD")
	if _card == "" and not _slow:
		_card = name
	var first := load(ProjectSettings.get_setting("application/run/main_scene")) as PackedScene
	if first == null:
		quit(1)  # Godot has said why
		return
	# Asked for when a frame is done: a game that ticks in _physics_process is one tick further by the next _process.
	RenderingServer.frame_post_draw.connect(func() -> void: _drawn = Engine.get_meta(&"studio_tick", 0))
	node_added.connect(_look)
	for node in root.find_children("*", "", true, false):  # what project.godot loads before
		_look(node)
	var scene := first.instantiate()
	root.add_child(scene)
	current_scene = scene  # else a game that goes on to another scene would keep this one, too


# These stand still while the window is not drawn: particles do not fly, nothing is seen to come into view, and a picture
# inside the picture stays as it was.
func _look(node: Node) -> void:
	# The technical line would lie over the lives and points of a game that shows it from the start, as games of the studio once did.
	# Never the tag of a variant and never the page about values that cannot be used: those do not go by this.
	var script := node.get_script() as Script
	if script != null and script.resource_path.ends_with("/DebugOverlay.cs"):
		node.set(&"_visible", false)
	if (node is GPUParticles2D or node is GPUParticles3D or node is VisibleOnScreenNotifier2D or node is VisibleOnScreenNotifier3D
			or node is SubViewport):
		_all = true
		_draw(true)
	_grows = _grows or node is ReflectionProbe or node is VoxelGI


# So many frames before each moment that is to be seen as the person would. One of them took the processor 0.7 seconds in a game in three dimensions.
func _before() -> int:
	var world := root.find_world_3d()
	var air := world.environment
	var eye := root.get_camera_3d()
	if eye != null and eye.environment != null:
		air = eye.environment  # it counts in place of that of the world
	var grows := (_grows or root.use_taa or root.scaling_3d_mode > Viewport.SCALING_3D_MODE_FSR
			or air != null and (air.sdfgi_enabled or air.volumetric_fog_enabled or air.ssr_enabled or air.ssil_enabled)
			or [world.camera_attributes, eye.attributes if eye != null else null].any(
				func(lens: CameraAttributes) -> bool: return lens != null and lens.auto_exposure_enabled))
	return DRAWN if grows or not _slow else 1


# For the film, and for frames that nobody sees. The words and all that is flat stay as they are.
func _coarse(on: bool) -> void:
	if on == not _fine.is_empty() or on and root.scaling_3d_scale <= COARSE:  # the points of pixel art are large already
		return
	if on:
		_fine = [root.msaa_3d, root.scaling_3d_scale]
		root.msaa_3d = Viewport.MSAA_DISABLED
		root.scaling_3d_scale = COARSE * _fine[1]
	else:
		root.msaa_3d = _fine[0]
		root.scaling_3d_scale = _fine[1]
		_fine = []


# Not render_loop_enabled: without it the clock of the shaders stands still, and Godot draws all the same whenever a
# game has made a polygon.
func _draw(on: bool) -> void:
	if on != _draws:
		_draws = on
		RenderingServer.viewport_set_active(root.get_viewport_rid(), on)


# Comes before the nodes of the game have their turn, and the frame is drawn after them. So when it is
# called for the first time after n frames, the window shows tick n.
func _process(_delta: float) -> bool:
	if _since > 0:
		return _timed()
	if _recorded:
		var now := _drawn
		_waited = 0 if now != _played else _waited + 1
		var amiss := ""
		if now < _played:
			amiss = "the game began anew by itself after tick %d, and the recorded game goes on there" % _played
		elif _waited > PATIENCE:
			amiss = "the recorded game stands still after tick %d. The game waits for something that no recording holds, such as a key in a menu" % now
		elif now > maxi(_played, _far) + DRAWN or _ticks.any(func(tick: int) -> bool: return not _taken.has(tick) and _played < tick and (tick < now or tick == now and not _draws)):
			amiss = "the game went from tick %d to tick %d in one frame, so no picture shows the ticks between them" % [_played, now]
		if amiss:
			printerr("ERROR: ", amiss)
			quit(1)
			return true
		_leap = maxi(_leap, now - maxi(_played, _far))
		_played = now
	var soon := false
	var grown := _before()
	var before := maxi(grown, _leap)
	for tick in _ticks:
		if tick <= _played and not _taken.has(tick):
			_taken[tick] = root.get_texture().get_image()
			_read(tick)
			if Time.get_ticks_msec() > 60000:
				_keep()
		soon = soon or tick > _played and tick - _played <= before and not _taken.has(tick)
	while _shot.size() < _film_ticks.size() and _film_ticks[_shot.size()] <= _played:
		_shot.append(_small(root.get_texture().get_image(), FILMED))
	# One is enough here: the film came out the same as with DRAWN of them.
	var drawn := _all or soon or _shot.size() < _film_ticks.size() and _film_ticks[_shot.size()] - _played <= _leap
	if drawn:
		_coarse(_slow and not soon and grown < DRAWN and root.get_camera_3d() != null)  # another size would let such a light begin anew
	_draw(drawn)
	if _recorded and _played > 0:  # by then the view has begun
		var next: int = _ticks.filter(func(tick: int) -> bool: return not _taken.has(tick)).reduce(mini, 1 << 30)
		if _shot.size() < _film_ticks.size():
			next = mini(next, _film_ticks[_shot.size()])
		if next < 1 << 30:  # else the last frame, in which all is there, would play on for nobody
			_far = maxi(_far, mini(next - _settles, _played + STRIDE))
			Engine.set_meta(&"studio_far", _far)
	if Time.get_ticks_msec() >= _said + 1000:
		_said = Time.get_ticks_msec()
		print("@ tick ", _played)
	if not _taken.has_all(_ticks) or _shot.size() < _film_ticks.size():
		if _seconds == 0 or Time.get_ticks_msec() < 1000 * _seconds:
			if not _recorded:
				_played += 1
			return false
		var missing := _ticks.filter(func(tick: int) -> bool: return not _taken.has(tick))
		if missing:
			print("@ missing ", ",".join(missing.map(func(tick: int) -> String: return str(tick))))
			_keep()
		_ticks.assign(_ticks.filter(func(tick: int) -> bool: return _taken.has(tick)))
		if _ticks.is_empty():
			return true
	var error := _save()
	if error != OK:
		printerr("ERROR: the picture cannot be saved: ", error_string(error))
	return error != OK or _times == "" or _card == "" or not _recorded or _timed()


# The game goes on as it was recorded, with all that it does in a frame, and the clock says how long each frame takes. When a second counts, and why, stands at
# Times in tools/godot_styles.cs. Returns whether all of it is done.
func _timed() -> bool:
	var now := Time.get_ticks_usec()
	if _since == 0:
		_draw(true)
		_coarse(false)
		root.size = SHEET
		print("@ times ", LONGEST)
		_began = now
		_since = now
		return false
	_frames.append((now - _since) / 1e6)
	_took += _frames[-1]
	_since = now
	var all := (now - _began) / 1e6
	if all + _frames[-1] <= LONGEST and (_took + _took / _frames.size() <= LASTS[_part] or _frames.size() < FEW[_part]):
		return false  # one more belongs to it
	if _part == RESTS:
		return true
	var worked: float = (Engine.get_meta(&"studio_worked") as Callable).call() if Engine.has_meta(&"studio_worked") else 0.0  # godot_marks.cs
	var made: int = MADE.reduce(func(sum: int, one: int) -> int: return sum + RenderingServer.get_rendering_info(one), 0)
	var ready := _part == COUNTS and made == _made and _even()
	if ready or _part == COUNTS and all + LASTS[COUNTS] >= LONGEST:
		var its := {"to": _times, "fps": snappedf(_frames.size() / _took, 0.1), "frames": _frames.size(), "ready": ready, "after": snappedf(_after, 0.1),
			"window": [root.size.x, root.size.y], "card": _card, "computer": OS.get_processor_name()}
		if worked > 0.0:
			its["cpu"] = snappedf(100.0 * (worked - _worked) / _took / OS.get_processor_count(), 0.1)
		print("@ timed ", JSON.stringify(its))
		_part = RESTS
	else:
		print("@ begins")
		_part = COUNTS
		_after = all
		_made = made
		_worked = worked
	_frames.clear()
	_took = 0.0
	return false


# Did these frames stay about as quick as they were? One half of them says it of the other.
func _even() -> bool:
	var half := _frames.size() / 2
	var add := func(sum: float, one: float) -> float: return sum + one
	var first: float = _frames.slice(0, half).reduce(add, 0.0)
	var last: float = _frames.slice(_frames.size() - half).reduce(add, 0.0)
	return first > 0.0 and maxf(first, last) < 1.5 * minf(first, last)


# What of the words and bars on it cannot be read (godot_marks.cs, in a game with the kit).
func _read(tick: int) -> void:
	if Engine.has_meta(&"studio_marks"):
		for line: String in (Engine.get_meta(&"studio_marks") as Callable).call(_taken[tick]).split("\n", false):
			print("@ amiss ", tick, " ", line)


func _its(tick: int) -> String:
	return _kept.path_join("%d.png" % tick)


func _keep() -> void:
	for tick: int in _taken:
		if _kept != "" and not FileAccess.file_exists(_its(tick)):
			_taken[tick].save_png(_its(tick))


func _small(picture: Image, most: int) -> Image:
	picture.convert(Image.FORMAT_RGB8)
	var size := Vector2(picture.get_size())
	var cell := Vector2i(size * minf(1.0, most / maxf(size.x, size.y))).max(Vector2i.ONE)
	while picture.get_width() >= 2 * cell.x and picture.get_height() >= 2 * cell.y:
		picture.shrink_x2()  # much faster than one step, and as smooth
	picture.resize(cell.x, cell.y, Image.INTERPOLATE_BILINEAR)
	return picture


# More to see makes a larger file than an empty field does, or the panel at the end of a round. So small it takes no time.
func _save_fullest() -> Error:
	var found := 0
	var most := 0
	var goes_on := _ticks.filter(func(tick: int) -> bool: return not _ended.has(tick))
	for tick: int in (goes_on if goes_on else _ticks):
		var size := _small(_taken[tick].duplicate(), SMALL).save_png_to_buffer().size()
		if size >= most:
			most = size
			found = tick
	print("@ fullest ", found)
	return _save_both(_taken[found], _fullest)


func _save_film() -> Error:
	var cell := _shot[0].get_size()
	var sheet := Image.create_empty(_film_across * cell.x, ceili(float(_shot.size()) / _film_across) * cell.y, false, Image.FORMAT_RGB8)
	for n in _shot.size():
		sheet.blit_rect(_shot[n], Rect2i(Vector2i.ZERO, cell), Vector2i(n % _film_across, n / _film_across) * cell)
		_shot[n] = null
	return sheet.save_webp(_film, true, GOOD)


# Beside it lies a small copy for the album of the game (tools/album.py). When that cannot be made, there is none.
func _save_both(picture: Image, file: String) -> Error:
	picture.save_webp(file.get_basename() + ".webp", true, 0.8)
	return picture.save_png(file)


# The film last: for a few seconds Godot asks for more than half a gigabyte, and when the computer has none left, the pictures are there.
func _save() -> Error:
	var error := _save_pictures()
	if _shot.is_empty():
		return error
	_taken.clear()
	print("@ film ", _shot.size())
	var last := _save_film()
	return error if error != OK else last


func _save_stills() -> Error:
	for tick in _ticks:
		var picture := _small(_taken[tick], _stills_wide)
		var raw := PackedByteArray()
		for good: float in [0.85, 0.75, 0.6, 0.45, 0.3]:
			raw = picture.save_webp_to_buffer(true, good)
			if raw.size() < _stills_most:
				break
		var file := FileAccess.open(_stills.path_join("%d.webp" % tick), FileAccess.WRITE)
		if file == null or not file.store_buffer(raw):
			return ERR_FILE_CANT_WRITE
	return OK


func _save_pictures() -> Error:
	if _stills != "":
		return _save_stills()
	if _fullest != "":
		var error := _save_fullest()
		if error != OK:
			return error
	if _each != "":
		for tick in _ticks:
			var error: Error = _taken[tick].save_png(_each.path_join("%d.png" % tick))
			if error != OK:
				return error
	if _ticks.size() == 1:
		return _save_both(_taken[_ticks[0]], _file)
	var size: Vector2i = _taken[_ticks[0]].get_size()
	var across := 1
	var scale := 0.0
	for columns in range(_ticks.size(), 0, -1):  # as many beside each other as make them largest
		var room := SHEET - GAP * Vector2i(columns - 1, ceili(float(_ticks.size()) / columns) - 1)
		var fits := minf(1.0, minf(float(room.x) / columns / size.x, float(room.y) / ceili(float(_ticks.size()) / columns) / size.y))
		if fits > scale:
			across = columns
			scale = fits
	var cell := Vector2i(Vector2(size) * scale).max(Vector2i.ONE)
	var down := ceili(float(_ticks.size()) / across)
	var sheet := Image.create_empty(across * (cell.x + GAP) - GAP, down * (cell.y + GAP) - GAP, false, Image.FORMAT_RGBA8)
	sheet.fill(Color.MAGENTA)  # hardly a game has it, so nobody takes the gap for a part of the game
	for n in _ticks.size():
		var picture: Image = _taken[_ticks[n]]
		picture.convert(Image.FORMAT_RGBA8)
		picture.resize(cell.x, cell.y, Image.INTERPOLATE_LANCZOS)
		sheet.blit_rect(picture, Rect2i(Vector2i.ZERO, cell), Vector2i(n % across, n / across) * (cell + Vector2i(GAP, GAP)))
	print("@ across ", across)
	return sheet.save_png(_file)
