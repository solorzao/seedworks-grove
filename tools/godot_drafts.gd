# Draws the pictures of how a game may look beside each other into one, so that whoever has made them sees them as Godot does.
#
# Controls: C7 (what an agent has made is looked at). Principle: P5.
# Run by `tools/drafts.py show`, in an empty folder and without a window.
#
#   godot --headless --path <folder> --script <this file> -- <picture.png> <a.svg> <b.svg> <c.svg>
#
# It says "@ cannot <file>" of one that Godot cannot read, and leaves its place grey.
extends SceneTree

const VIEW := Vector2i(960, 540)  # what every such file is as large as
const WIDE := 640
const GAP := 8
const ACROSS := 3


func _init() -> void:
	var files := OS.get_cmdline_user_args()
	var to := files[0]
	files.remove_at(0)
	var size := Vector2i(WIDE, WIDE * VIEW.y / VIEW.x)
	var rows := ceili(float(files.size()) / ACROSS)
	var sheet := Image.create_empty(mini(files.size(), ACROSS) * (size.x + GAP) - GAP, rows * (size.y + GAP) - GAP, false, Image.FORMAT_RGBA8)
	sheet.fill(Color.GRAY)
	for n in files.size():
		var one := Image.new()
		if one.load_svg_from_buffer(FileAccess.get_file_as_bytes(files[n]), float(WIDE) / VIEW.x) != OK or one.is_empty() or one.is_invisible():
			print("@ cannot ", files[n])
			continue
		one.resize(size.x, size.y)  # it has its own width and height, and they may be others
		sheet.blend_rect(one, Rect2i(Vector2i.ZERO, size), Vector2i(n % ACROSS, n / ACROSS) * (size + Vector2i(GAP, GAP)))
	quit(0 if sheet.save_png(to) == OK else 1)
