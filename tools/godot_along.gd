# Goes along a place of a game that is wider than the window, and lays what the camera sees side by side.
#
# Controls: C8 (boot smoke). Principle: P5.
# Run by `tools/godot_run.py picture <game> --along`, only ever in a copy of a game, with a recorded game (tools/godot_tape.cs) that begins there.
#
#   godot --path <copy> --resolution 960x540 --fixed-fps 60 --script <this file> -- --picture=<file.png> --ticks=<number>
#
# The view says how wide the place is (Wide in Kit/Stage.cs) and stands still where it is told (Along). Hills far away move by less than the path,
# so two pictures never fit in all layers: they are cut where they differ least, along a line that winds from the top to the bottom.
extends SceneTree

const STEP := 560  # so far the camera goes each time. Of its 960 units the rest lies over the next picture, and there the cut is looked for
const SHEET := Vector2(1920, 1080)
const GAP := 6
const COARSE := 2  # the cut is looked for in a picture so many times smaller

var _file := ""
var _ticks := 90
var _view: Node
var _places: Array[int] = []
var _shots: Array[Image] = []
var _frames := 0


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
	var scene := first.instantiate()
	root.add_child(scene)
	current_scene = scene


func _process(_delta: float) -> bool:
	if _view == null:
		if Engine.get_meta(&"studio_tick", 0) < _ticks:
			return false
		for node in root.find_children("*", "", true, false):
			if node is Node2D and node.get(&"Along") != null and node.get(&"Wide") != null:
				_view = node
			if node.get(&"Paused") != null:
				node.set(&"Paused", true)  # the game stands still meanwhile, and no page of a pause lies over it
			var script := node.get_script() as Script
			if script != null and script.resource_path.ends_with("/DebugOverlay.cs"):
				node.set(&"_visible", false)
		var wide: float = _view.get(&"Wide") if _view != null else 0.0
		print("@ wide ", roundi(wide))
		if wide <= 960.0:
			return true
		var many := ceili((wide - 960.0) / STEP)
		for n in many + 1:
			_places.append(roundi(480.0 + (wide - 960.0) * n / many))
		_view.set(&"Along", float(_places[0]))
		return false
	_frames += 1
	if _frames < 4:  # a light needs a frame or two
		return false
	_frames = 0
	var shot := root.get_texture().get_image()
	shot.convert(Image.FORMAT_RGB8)
	_shots.append(shot)
	if _shots.size() < _places.size():
		_view.set(&"Along", float(_places[_shots.size()]))
		return false
	var error := _rows(_strip()).save_png(_file)
	if error != OK:
		printerr("ERROR: the picture cannot be saved: ", error_string(error))
	return true


func _strip() -> Image:
	var size := _shots[0].get_size()
	var strip := Image.create_empty(_places[-1] - _places[0] + size.x, size.y, false, Image.FORMAT_RGB8)
	strip.blit_rect(_shots[0], Rect2i(Vector2i.ZERO, size), Vector2i.ZERO)
	for n in range(1, _shots.size()):
		var left := _places[n] - _places[0]
		var cut := _cut(_shots[n - 1], _shots[n], _places[n] - _places[n - 1])
		for y in size.y:
			var from := cut[mini(y / COARSE, cut.size() - 1)]
			strip.blit_rect(_shots[n], Rect2i(from, y, size.x - from, 1), Vector2i(left + from, y))
	return strip


# For each row of the coarse picture, from which place on the next picture counts: where the two differ least, and never far from the row above.
func _cut(one: Image, other: Image, step: int) -> Array[int]:
	var size := one.get_size()
	var wide := (size.x - step) / COARSE
	var high := size.y / COARSE
	var a := one.get_region(Rect2i(step, 0, size.x - step, size.y))
	var b := other.get_region(Rect2i(0, 0, size.x - step, size.y))
	a.resize(wide, high, Image.INTERPOLATE_BILINEAR)
	b.resize(wide, high, Image.INTERPOLATE_BILINEAR)
	var left := a.get_data()
	var right := b.get_data()
	var costs: Array[PackedInt32Array] = []
	for y in high:
		var row := PackedInt32Array()
		row.resize(wide)
		for x in wide:
			var at := (y * wide + x) * 3
			var cost := absi(left[at] - right[at]) + absi(left[at + 1] - right[at + 1]) + absi(left[at + 2] - right[at + 2]) + 1
			if y > 0:
				var above := costs[y - 1]
				cost += mini(above[x], mini(above[maxi(x - 1, 0)], above[mini(x + 1, wide - 1)]))
			row[x] = cost
		costs.append(row)
	var found: Array[int] = []
	found.resize(high)
	var best := 0
	for y in range(high - 1, -1, -1):
		var row := costs[y]
		var from := 0 if y == high - 1 else maxi(best - 1, 0)
		var to := wide - 1 if y == high - 1 else mini(best + 1, wide - 1)
		best = from
		for x in range(from, to + 1):
			if row[x] < row[best]:
				best = x
		found[y] = best * COARSE
	return found


# A very long strip would be a thin line: then it goes on below, as writing does. As many rows as make it largest.
func _rows(strip: Image) -> Image:
	var rows := 1
	var scale := 0.0
	for many in range(1, 5):
		var fits := minf(1.0, minf(SHEET.x * many / strip.get_width(), (SHEET.y - GAP * (many - 1)) / many / strip.get_height()))
		if fits > scale * 1.01:
			rows = many
			scale = fits
	print("@ rows ", rows)
	strip.resize(roundi(strip.get_width() * scale), roundi(strip.get_height() * scale), Image.INTERPOLATE_LANCZOS)
	if rows == 1:
		return strip
	var wide := strip.get_width() / rows
	var high := strip.get_height()
	var sheet := Image.create_empty(wide, rows * (high + GAP) - GAP, false, Image.FORMAT_RGB8)
	sheet.fill(Color.MAGENTA)
	for n in rows:
		sheet.blit_rect(strip, Rect2i(n * wide, 0, wide, high), Vector2i(0, n * (high + GAP)))
	return sheet
