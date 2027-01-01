# Draws the pictures of how a game may look beside each other into one, so that whoever has made them sees them as Godot does.
#
# Controls: C7 (what an agent has made is looked at). Principle: P5.
# Run by `tools/drafts.py show`, in an empty folder and without a window.
#
#   godot --headless --path <folder> --script <this file> -- <picture.png> <a.svg> <b.svg> <c.svg>
#
# words.json in that folder has, for each of them, its font ("" is Godot's own) and its lines of words (tools/letters.py, `drawn`). Godot draws no <text>:
# the shape of each piece takes the place of @number@ in the file.
# It says "@ cannot <file>" of one that Godot cannot read, and leaves its place grey.
extends SceneTree

const VIEW := Vector2i(960, 540)  # what every such file is as large as
const WIDE := 640
const GAP := 8
const ACROSS := 3
const FINE := 64  # the size in which Godot gives the shape of a letter


func _init() -> void:
	var files := OS.get_cmdline_user_args()
	var to := files[0]
	files.remove_at(0)
	var size := Vector2i(WIDE, WIDE * VIEW.y / VIEW.x)
	var rows := ceili(float(files.size()) / ACROSS)
	var sheet := Image.create_empty(mini(files.size(), ACROSS) * (size.x + GAP) - GAP, rows * (size.y + GAP) - GAP, false, Image.FORMAT_RGBA8)
	sheet.fill(Color.GRAY)
	var words: Array = JSON.parse_string(FileAccess.get_file_as_string("res://words.json"))
	for n in files.size():
		var one := Image.new()
		var svg := _with_words(FileAccess.get_file_as_string(files[n]), words[n])
		if one.load_svg_from_string(svg, float(WIDE) / VIEW.x) != OK or one.is_empty() or one.is_invisible():
			print("@ cannot ", files[n])
			continue
		one.resize(size.x, size.y)  # it has its own width and height, and they may be others
		sheet.blend_rect(one, Rect2i(Vector2i.ZERO, size), Vector2i(n % ACROSS, n / ACROSS) * (size + Vector2i(GAP, GAP)))
	quit(0 if sheet.save_png(to) == OK else 1)


func _with_words(svg: String, its: Dictionary) -> String:
	var font: Font = ThemeDB.fallback_font
	if its.font:
		var file := FontFile.new()
		file.data = FileAccess.get_file_as_bytes(its.font)
		if not file.has_char(65):
			return ""  # Godot cannot open it
		file.fallbacks = [ThemeDB.fallback_font]
		file.hinting = TextServer.HINTING_NONE
		font = FontVariation.new()  # as Assets/Game/Art.cs has it
		font.base_font = file
		font.opentype_features = {"tnum": 1}
	for line: Dictionary in its.lines:
		var wide := 0.0
		for run: Dictionary in line.runs:
			run.text = TextLine.new()
			run.text.add_string(run.words, font, FINE)
			run.wide = run.text.get_line_width() * run.size / FINE if run.words != " " else run.size * 0.25
			wide += run.dx + run.wide
		var at := Vector2(line.x - wide * {"middle": 0.5, "end": 1.0}.get(line.anchor, 0.0), line.y)
		for run: Dictionary in line.runs:
			at += Vector2(run.dx, run.dy)
			svg = svg.replace("@%d@" % run.at, _shape(run.text, at, run.size / FINE))
			at.x += run.wide
	return svg


# The outlines of a line of words, as the d of a <path>.
func _shape(text: TextLine, at: Vector2, by: float) -> String:
	var server := TextServerManager.get_primary_interface()
	var d := PackedStringArray(["M0 0"])
	for glyph: Dictionary in server.shaped_text_get_glyphs(text.get_rid()):
		if glyph.font_rid.is_valid():
			var its: Dictionary = server.font_get_glyph_contours(glyph.font_rid, FINE, glyph.index)
			var first := 0
			for last: int in its.get("contours", []):
				_contour(d, its.points.slice(first, last + 1), at + glyph.offset * by, by)
				first = last + 1
		at.x += glyph.advance * by
	return " ".join(d)


# x and y of a point, and as z whether the line goes through it (1), or is drawn towards it (0), or by two of them (2).
func _contour(d: PackedStringArray, points: PackedVector3Array, at: Vector2, by: float) -> void:
	var count := points.size()
	if count < 3:
		return
	var place := func(n: int) -> Vector2: return at + Vector2(points[n % count].x, points[n % count].y) * by
	var on := func(n: int) -> bool: return points[n % count].z == 1
	var start := 0
	while start < count and not on.call(start):
		start += 1
	var from: Vector2 = place.call(start) if start < count else (place.call(0) + place.call(count - 1)) / 2
	start = start + 1 if start < count else 0
	d.append("M%.2f %.2f" % [from.x, from.y])
	var n := start
	while n < start + count:
		var a: Vector2 = place.call(n)
		if on.call(n):
			d.append("L%.2f %.2f" % [a.x, a.y])
		elif points[n % count].z == 2:
			var b: Vector2 = place.call(n + 1)
			var c: Vector2 = place.call(n + 2)
			d.append("C%.2f %.2f %.2f %.2f %.2f %.2f" % [a.x, a.y, b.x, b.y, c.x, c.y])
			n += 2
		else:
			var c: Vector2 = place.call(n + 1) if on.call(n + 1) else (a + place.call(n + 1)) / 2
			d.append("Q%.2f %.2f %.2f %.2f" % [a.x, a.y, c.x, c.y])
			n += 1 if on.call(n + 1) else 0
		n += 1
	d.append("Z")
