# Writes the words of a picture into it as shapes, for Godot draws no <text>. tools/letters.py (`drawn`) says what they are.
#
# Controls: C7. Principle: P5.
# Used by tools/godot_drafts.gd and tools/godot_styles.cs.
extends RefCounted

const FINE := 64  # the size in which Godot gives the shape of a letter


func with_words(svg: String, its: Dictionary) -> String:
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
