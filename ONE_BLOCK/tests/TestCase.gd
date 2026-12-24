class_name TestCase
extends RefCounted
## Minimal assertion helper: every method starting with "test_" is one test.

var failures: Array[String] = []
var checks := 0
var tree: SceneTree


func check(condition: bool, message: String) -> void:
	checks += 1
	if not condition: failures.append(message)


func equal(actual: Variant, expected: Variant, message: String) -> void:
	check(actual == expected, "%s: expected %s, got %s" % [message, expected, actual])


## Builds a level from an ASCII map (same letters as tools/levels/*.txt).
static func level(rows: Array[String]) -> LevelData:
	var d := {"level_id": 1, "world": "garden", "width": rows[0].length(), "height": rows.size(), "player": [0, 0],
		"walls": [], "blocks": [], "targets": [], "ice": [], "portals": [], "switches": [], "doors": []}
	var pads := {}
	for y in rows.size():
		for x in rows[y].length():
			var c := rows[y][x]
			var p := [x, y]
			if c == "#": d.walls.append(p)
			elif c == "@": d.player = p
			elif c == "~": d.ice.append(p)
			elif c in "BGYRPS": d.blocks.append({"position": p, "color": LevelData.COLORS["BGYRPS".find(c)]})
			elif c in "bgyrp": d.targets.append({"position": p, "color": LevelData.COLORS["bgyrp".find(c)]})
			elif c in "12":
				if pads.has(c): d.portals.append({"a": pads[c], "b": p})
				else: pads[c] = p
			elif c in "qk": d.switches.append({"position": p, "group": 0, "type": "hold" if c == "q" else "latch"})
			elif c in "QK": d.doors.append({"position": p, "group": 0})
	return LevelData.from_dict(d)
