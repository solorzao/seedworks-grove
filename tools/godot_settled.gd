# When does what is drawn run as quickly as it will from then on? Nobody may time it before.
#
# Controls: none of its own. Principle: P5.
# For whatever times a look or a game in a program of its own: tools/godot_styles.cs, godot_picture.gd and godot_pulse.gd ask `drawn` with each picture, and
# begin to count when it says yes. With the first picture the card makes ready what it needs, and that takes its time. But the next ones are slow as well, long
# after Godot has nothing more to make ready. GitHub's Mac, on 2027-01-01, with the studio's own scene at 1920 x 1080: the first picture came after 12 to 20
# seconds, or after 0.02 when an earlier start had made everything ready. Either way there were so many pictures in each second behind it, in two runs:
#
#   watercolour   1   2 163 177 177 176 177       1   1   0  15  63  65  63
#   pixel art     1   2 107 312 246 277 267       1   1   1  21 130 141 118
#   toy world     1   2 149 221 221 220 220       1   2  22  84  84  82  85
#
# It was the same without what a style lays over the finished picture, and with nothing shown in the window. Timed in these first seconds one or two looks of each
# run came out at one picture a second, others each time, and the page would have called them too much for a computer that draws them more quickly than a screen
# shows. So what is quick is believed as soon as two seconds are alike, for nothing is quicker at first than later. What is slow can still be the beginning.
extends RefCounted

const LEAST := 3.0  # seconds behind the first picture
const MOST := 12.0  # and so many where it is slow, or never even: then it is timed as it is, for there are such computers
const QUICK := 45.0  # pictures a second: fewer are called too much for this computer (catalog/pulse.json, "looks"), and that has to be true
const ENOUGH := 10  # pictures that it takes to say so. Behind a long pause there is only one
const ALIKE := 0.2  # two seconds in a row differ by less than this part of the larger one

var _first := -1  # when the first picture was there, in millionths of a second
var _began := 0  # and when the second began that is counted
var _all := 0  # pictures since the first
var _some := 0  # and in that second
var _before := 0.0  # so many a second in the one before


## One more picture is there, and the clock says `now`, in millionths of a second. Does it run as quickly as it will?
func drawn(now: int) -> bool:
	if _first < 0:
		_first = now
		_began = now
		return false
	_all += 1
	_some += 1
	if now < _began + 1000000:
		return false
	var since := (now - _first) / 1e6
	var many := _some * 1e6 / (now - _began)
	var alike := absf(many - _before) < ALIKE * maxf(many, _before)
	var enough := _some >= ENOUGH
	_before = many
	_began = now
	_some = 0
	if since < MOST:
		return since >= LEAST and many >= QUICK and alike
	return _all >= ENOUGH and (alike or enough)


## Meanwhile the rules of a game stand still: a recorded one makes a step with each picture, and could be over before anybody counts.
func holds(game: Node, still: bool) -> void:
	for node in game.find_children("*", "", true, false):
		if &"TimeScale" in node and node.has_method(&"Restart"):  # the kit's SimRunner.cs
			node.set(&"TimeScale", 0.0 if still else 1.0)
