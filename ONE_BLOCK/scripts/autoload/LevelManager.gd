extends Node
## Level catalogue, unlocking and progress queries.

const WORLDS: Array[Dictionary] = [
	{"id": "garden", "name": "Garden", "first": 1, "last": 20, "color": Color("7FB489"), "blurb": "Push, plan, match."},
	{"id": "ice", "name": "Ice", "first": 21, "last": 40, "color": Color("6AADE0"), "blurb": "Everything slides."},
	{"id": "space", "name": "Space", "first": 41, "last": 60, "color": Color("9A84CC"), "blurb": "Portals, plates and doors."},
]
const LEVEL_COUNT := 60

var _cache := {}


func world_of(id: int) -> Dictionary:
	return WORLDS[clampi((id - 1) / 20, 0, 2)]


func world(world_id: String) -> Dictionary:
	for w in WORLDS:
		if w.id == world_id: return w
	return WORLDS[0]


func get_level(id: int) -> LevelData:
	if not _cache.has(id):
		_cache[id] = LevelData.from_file("res://levels/%s/level_%02d.json" % [world_of(id).id, id])
	return _cache[id]


func is_completed(id: int) -> bool:
	return int(SaveManager.level_record(id).get("best", 0)) > 0


func is_unlocked(id: int) -> bool:
	return id == 1 or is_completed(id) or (id > 1 and id <= LEVEL_COUNT and is_completed(id - 1))


func is_world_unlocked(w: Dictionary) -> bool:
	return is_unlocked(w.first)


## First level that is unlocked but not finished; the last level when all are done.
func next_unfinished() -> int:
	for id in range(1, LEVEL_COUNT + 1):
		if not is_completed(id): return id if is_unlocked(id) else maxi(1, id - 1)
	return LEVEL_COUNT


func completed_count(from: int = 1, to: int = LEVEL_COUNT) -> int:
	var n := 0
	for id in range(from, to + 1):
		if is_completed(id): n += 1
	return n


func star_count(from: int = 1, to: int = LEVEL_COUNT) -> int:
	var n := 0
	for id in range(from, to + 1):
		n += int(SaveManager.level_record(id).get("stars", 0))
	return n
