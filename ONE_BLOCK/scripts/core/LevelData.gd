class_name LevelData
extends RefCounted
## Immutable description of one puzzle, parsed from JSON (schema: docs/LEVEL_DESIGN.md).

const COLORS: Array[String] = ["blue", "green", "yellow", "red", "purple", "stone"]
const STONE := 5  ## Stone blocks have no target; they are only used as weights.

var id: int = 0
var world: String = "garden"
var title: String = ""
var tip: String = ""
var width: int = 0
var height: int = 0
var player: Vector2i
var walls: Array[Vector2i] = []
var ice: Array[Vector2i] = []
var blocks: Array[Dictionary] = []    ## {position: Vector2i, color: int}
var targets: Array[Dictionary] = []   ## {position: Vector2i, color: int}
var portals: Array[Dictionary] = []   ## {a: Vector2i, b: Vector2i}
var switches: Array[Dictionary] = []  ## {position: Vector2i, group: int, latch: bool}
var doors: Array[Dictionary] = []     ## {position: Vector2i, group: int}
var mechanics: Array[String] = []
var par_moves: int = 0
var three_star_moves: int = 0
var two_star_moves: int = 0
var solution: String = ""
var parse_error: String = ""


static func from_file(path: String) -> LevelData:
	var text := FileAccess.get_file_as_string(path)
	if text.is_empty():
		return _failed("cannot read " + path)
	var parsed: Variant = JSON.parse_string(text)
	if not parsed is Dictionary:
		return _failed("invalid JSON in " + path)
	return from_dict(parsed)


static func from_dict(d: Dictionary) -> LevelData:
	var l := LevelData.new()
	for key: String in ["level_id", "world", "width", "height", "player", "walls", "blocks", "targets"]:
		if not d.has(key):
			return _failed("missing key " + key)
	l.id = int(d.level_id)
	l.world = str(d.world)
	l.title = str(d.get("name", ""))
	l.tip = str(d.get("tip", ""))
	l.width = int(d.width)
	l.height = int(d.height)
	l.player = _v(d.player)
	for w: Variant in d.walls:
		l.walls.append(_v(w))
	for c: Variant in d.get("ice", []):
		l.ice.append(_v(c))
	for b: Dictionary in d.blocks:
		l.blocks.append({"position": _v(b.position), "color": COLORS.find(b.color)})
	for t: Dictionary in d.targets:
		l.targets.append({"position": _v(t.position), "color": COLORS.find(t.color)})
	for p: Dictionary in d.get("portals", []):
		l.portals.append({"a": _v(p.a), "b": _v(p.b)})
	for s: Dictionary in d.get("switches", []):
		l.switches.append({"position": _v(s.position), "group": int(s.group), "latch": s.get("type", "hold") == "latch"})
	for o: Dictionary in d.get("doors", []):
		l.doors.append({"position": _v(o.position), "group": int(o.group)})
	for m: Variant in d.get("mechanics", []):
		l.mechanics.append(str(m))
	l.par_moves = int(d.get("par_moves", 0))
	var stars: Dictionary = d.get("stars", {})
	l.three_star_moves = int(stars.get("three", l.par_moves))
	l.two_star_moves = int(stars.get("two", l.par_moves * 2))
	l.solution = str(d.get("solution", ""))
	return l


## One star for finishing, more for finishing within the move thresholds.
func stars_for(moves: int) -> int:
	if moves <= three_star_moves:
		return 3
	return 2 if moves <= two_star_moves else 1


static func _failed(message: String) -> LevelData:
	var l := LevelData.new()
	l.parse_error = message
	return l


static func _v(a: Variant) -> Vector2i:
	return Vector2i(int(a[0]), int(a[1]))
