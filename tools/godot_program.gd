# Lets Godot write how a game is made into a program to give away, and the licences of Godot itself. It draws the game's icon too.
#
# Controls: C24 (scene safety). Principle: P3.
# Run by `tools/program.py`, only ever in a copy of a game. Its one argument is a file with
#   {"platform", "options", "settings", "licences": the file to write, "title", "draft": the picture that the game is to look like, or "", "star": its north star, or "",
#    "icon": the folder for the icon, as 16.png to 1024.png, "told": the file for {"home": where the game keeps what it keeps, "icon": from what}}
extends SceneTree

const OWN := "res://Assets/Art/icon.svg"
const SIZES: Array[int] = [16, 32, 48, 64, 128, 256, 512, 1024]
const SCENERY := Vector2i(640, 400)  # a picture as large as this is no figure
const FILLED := 0.84  # so much of the icon's width the figure takes
const ROUNDED := """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1">
<stop offset="0" stop-color="#%s"/><stop offset="1" stop-color="#%s"/></linearGradient></defs><rect width="64" height="64" rx="14" fill="url(#g)"/>%s</svg>"""
const PLAY := "<path d='M25 18 L47 32 L25 46 Z' fill='#fff' stroke='#fff' stroke-width='5' stroke-linejoin='round'/>"


func _initialize() -> void:
	var given: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(OS.get_cmdline_user_args()[0]))
	var error := _write_licences(given["licences"])
	if error == OK:
		var home := OS.get_user_data_dir().trim_prefix(OS.get_data_dir()).trim_prefix("/")
		var told := FileAccess.open(given["told"], FileAccess.WRITE)
		told.store_string(JSON.stringify({"home": home, "icon": _draw_icon(given["title"], given["draft"], given["icon"], given.get("star", ""))}))
		error = told.get_error()
	if error == OK:
		error = _write_preset(given["platform"], given["options"])
	if error == OK and not given["settings"].is_empty():
		for key: String in given["settings"]:
			ProjectSettings.set_setting(key, given["settings"][key])
		_first_picture(given["settings"]["application/config/icon"])
		error = ProjectSettings.save()
	if error != OK:
		printerr("ERROR: how the program is made could not be written: ", error_string(error))
	quit(0 if error == OK else 1)


# Until the game draws, its window shows the game's icon and not Godot's sign, unless the game has a picture of its own for that.
func _first_picture(icon: String) -> void:
	if ProjectSettings.get_setting("application/boot_splash/image", "") == "":
		ProjectSettings.set_setting("application/boot_splash/image", icon)
		ProjectSettings.set_setting("application/boot_splash/stretch_mode", 0)  # as large as it is, in the middle
		ProjectSettings.set_setting("application/boot_splash/bg_color", Color("#181c26"))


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


# Draws the icon in every size, each anew, so that the small ones are sharp too. Says from what: "own", "figure", "star" or "letter".
func _draw_icon(title: String, draft: String, folder: String, star: String) -> String:
	if FileAccess.file_exists(OWN):
		var own := FileAccess.get_file_as_string(OWN)
		var whole := _drawn(own, 1.0)
		if whole != null:
			for size in SIZES:
				_save(_in_the_middle(_empty(size), _drawn(own, float(size) / maxi(whole.get_width(), whole.get_height()))), folder)
			return "own"
	var set_already: String = ProjectSettings.get_setting("application/config/icon", "")
	var picture: Image = Image.load_from_file(set_already) if FileAccess.file_exists(set_already) else null
	if picture != null and not picture.is_empty():
		for size in SIZES:
			var part: Image = picture.duplicate()
			part.resize(size, size, Image.INTERPOLATE_LANCZOS)
			_save(part, folder)
		return "own"
	var figure := _figure(title)
	var seen: Image = Image.load_from_file(star) if star and figure.is_empty() else null
	if seen != null and not seen.is_empty():
		_out_of(seen, folder)
		return "star"
	var ground := _ground(title, draft, figure)
	var letter := "" if figure else _letter(title)
	for size in SIZES:
		var icon := _drawn(ROUNDED % [ground.lightened(0.18).to_html(false), ground.darkened(0.18).to_html(false),
				PLAY if figure.is_empty() and letter.is_empty() else ""], size / 64.0)
		if figure:
			var box: Rect2 = figure["box"]
			var by := size * FILLED / maxf(box.size.x, box.size.y)
			var part := _drawn(figure["svg"], by)
			part = part.get_region(Rect2i(Rect2(box.position * by, box.size * by).grow(by * figure["rough"])).intersection(Rect2i(Vector2i.ZERO, part.get_size())))
			_in_the_middle(icon, part)
		elif letter:
			_in_the_middle(icon, _written(letter, size))
		_save(icon, folder)
	return "figure" if figure else "letter"


# The middle of a picture, square and with round corners, as every drawn icon has them.
func _out_of(picture: Image, folder: String) -> void:
	var side := mini(picture.get_width(), picture.get_height())
	var middle := picture.get_region(Rect2i((picture.get_size() - Vector2i(side, side)) / 2, Vector2i(side, side)))
	middle.convert(Image.FORMAT_RGBA8)
	for size in SIZES:
		var part: Image = middle.duplicate()
		part.resize(size, size, Image.INTERPOLATE_LANCZOS)
		var round_one := _empty(size)
		round_one.blit_rect_mask(part, _drawn(ROUNDED % ["ffffff", "ffffff", ""], size / 64.0), Rect2i(0, 0, size, size), Vector2i.ZERO)
		_save(round_one, folder)


# The picture that shows what the game is about: one that is called like the game, or else the one with the most in it.
func _figure(title: String) -> Dictionary:
	var words := title.to_lower().split(" ", false)
	var best := {}
	for file in DirAccess.get_files_at("res://Assets/Art") if DirAccess.dir_exists_absolute("res://Assets/Art") else PackedStringArray():
		if file.get_extension().to_lower() != "svg":
			continue
		var svg := FileAccess.get_file_as_string("res://Assets/Art/" + file)
		var whole := _drawn(svg, 1.0)
		if whole == null or whole.get_width() >= SCENERY.x or whole.get_height() >= SCENERY.y:
			continue
		var by := 64.0 / maxi(whole.get_width(), whole.get_height())
		var small := _drawn(svg, by)
		var seen := Rect2i()
		var colours := {}
		var sum := Color(0, 0, 0, 0)
		var filled := 0
		for y in small.get_height():
			for x in small.get_width():
				var c := small.get_pixel(x, y)
				if c.a < 0.6:
					continue
				seen = seen.merge(Rect2i(x, y, 1, 1)) if filled else Rect2i(x, y, 1, 1)
				filled += 1
				sum += c
				colours[c.r8 >> 5 << 10 | c.g8 >> 5 << 5 | c.b8 >> 5] = true
		if filled < 0.4 * seen.get_area() or filled < 40:
			continue  # a glow, a shadow, a twig
		var score := colours.size() * float(mini(seen.size.x, seen.size.y)) / maxi(seen.size.x, seen.size.y)  # a flat one is a poor icon
		var its := file.get_basename().to_lower().split("-")
		for word in words:
			if word.length() > 2 and its[0].length() > 2 and (its[0].begins_with(word) or word in [its[0] + "s", its[0] + "es"]):
				score += 2000 - 100 * its.size()
		if score > best.get("score", 0):
			best = {"score": score, "svg": svg, "box": Rect2(Vector2(seen.position) / by, Vector2(seen.size) / by), "rough": 1.0 / by, "colour": sum / filled}
	return best


# A colour out of the picture that the game is to look like, so that the figure stands out from it.
func _ground(title: String, draft: String, figure: Dictionary) -> Color:
	var ground := Color.from_hsv(title.hash() % 360 / 360.0, 0.6, 0.6)
	var picture := _drawn(FileAccess.get_file_as_string(draft), 0.05) if draft else null
	if picture != null:
		var sum := Color(0, 0, 0, 0)
		for y in picture.get_height():
			for x in picture.get_width():
				sum += picture.get_pixel(x, y) * (0.05 + picture.get_pixel(x, y).s)  # the grey ones count little, or all would become grey
		ground = sum / maxf(sum.a, 0.01)
		ground = Color.from_hsv(ground.h, clampf(ground.s * 1.2, 0.5, 0.8), clampf(ground.v, 0.4, 0.9))
	if figure and (picture == null or absf(angle_difference(figure["colour"].h * TAU, ground.h * TAU)) < 0.9):
		ground.h = fposmod(figure["colour"].h + 0.5, 1.0)  # the opposite colour, where the two would run into one
	if figure and absf(figure["colour"].get_luminance() - ground.get_luminance()) < 0.25:
		ground.v = 0.35 if figure["colour"].get_luminance() > 0.45 else 0.95
		ground.s = minf(ground.s, 0.7 if ground.v < 0.5 else 0.35)
	return ground


# The first letter of the name that Godot's own font has.
func _letter(title: String) -> String:
	for letter in title.to_upper():
		if letter.strip_edges() and letter.to_lower() != letter and ThemeDB.fallback_font.has_char(letter.unicode_at(0)):
			return letter
	return ""


func _written(letter: String, size: int) -> Image:
	var server := TextServerManager.get_primary_interface()
	var font: RID = server.create_font()
	server.font_set_data(font, (ThemeDB.fallback_font as FontFile).data)
	server.font_set_embolden(font, 0.9)
	var at := Vector2i(roundi(size * 0.78), 0)
	var glyph := server.font_get_glyph_index(font, at.x, letter.unicode_at(0), 0)
	server.font_render_glyph(font, at, glyph)
	var sheet := server.font_get_texture_image(font, at, server.font_get_glyph_texture_idx(font, at, glyph))
	var part := sheet.get_region(Rect2i(server.font_get_glyph_uv_rect(font, at, glyph)))
	part.convert(Image.FORMAT_RGBA8)
	server.free_rid(font)
	return part


func _drawn(svg: String, by: float) -> Image:
	var image := Image.new()
	if svg.is_empty() or image.load_svg_from_string(svg, by) != OK or image.is_empty():
		return null
	image.convert(Image.FORMAT_RGBA8)
	return image


func _empty(size: int) -> Image:
	return Image.create_empty(size, size, false, Image.FORMAT_RGBA8)


func _in_the_middle(of: Image, part: Image) -> Image:
	of.blend_rect(part, Rect2i(Vector2i.ZERO, part.get_size()), (of.get_size() - part.get_size()) / 2)
	return of


func _save(icon: Image, folder: String) -> void:
	icon.save_png(folder.path_join("%d.png" % icon.get_width()))
