extends Node
## Looks for Pim. Purely visual; everything is earned by playing.

const SKINS: Array[Dictionary] = [
	{"id": "midnight", "name": "Midnight", "need": {}},
	{"id": "snow", "name": "Snow", "need": {"levels": 5}},
	{"id": "coral", "name": "Coral", "need": {"stars": 25}},
	{"id": "mint", "name": "Mint", "need": {"levels": 20}},
	{"id": "sky", "name": "Sky", "need": {"levels": 30}},
	{"id": "cocoa", "name": "Cocoa", "need": {"dailies": 3}},
	{"id": "lilac", "name": "Lilac", "need": {"levels": 50}},
	{"id": "sunny", "name": "Sunny", "need": {"stars": 120}},
]
const ACCESSORIES: Array[Dictionary] = [
	{"id": "sprout", "name": "Sprout", "need": {}},
	{"id": "none", "name": "Nothing", "need": {}},
	{"id": "bow", "name": "Bow", "need": {"levels": 10}},
	{"id": "party", "name": "Party hat", "need": {"dailies": 1}},
	{"id": "beanie", "name": "Beanie", "need": {"levels": 25}},
	{"id": "headphones", "name": "Headphones", "need": {"stars": 75}},
	{"id": "antenna", "name": "Antenna", "need": {"levels": 45}},
	{"id": "crown", "name": "Crown", "need": {"levels": 60}},
]


func progress(kind: String) -> int:
	match kind:
		"levels": return LevelManager.completed_count()
		"stars": return LevelManager.star_count()
		"dailies": return SaveManager.data.daily.size()
	return 0


func is_unlocked(item: Dictionary) -> bool:
	for kind: String in item.need:
		if progress(kind) < int(item.need[kind]): return false
	return true


func requirement_text(item: Dictionary) -> String:
	for kind: String in item.need:
		var n := int(item.need[kind])
		match kind:
			"levels": return "Finish %d levels" % n
			"stars": return "Collect %d stars" % n
			"dailies": return "Solve %d daily puzzle%s" % [n, "" if n == 1 else "s"]
	return ""


func skin() -> String:
	return _valid(SKINS, SaveManager.data.cosmetics.skin, "midnight")


func accessory() -> String:
	return _valid(ACCESSORIES, SaveManager.data.cosmetics.accessory, "sprout")


func equip(slot: String, id: String) -> void:
	SaveManager.data.cosmetics[slot] = id
	SaveManager.save_game()


## Items unlocked since the last call, for the "new look" message.
func take_new_unlocks() -> Array[Dictionary]:
	var fresh: Array[Dictionary] = []
	var seen: Array = SaveManager.data.cosmetics.seen
	for item: Dictionary in SKINS + ACCESSORIES:
		if not seen.has(item.id) and is_unlocked(item):
			seen.append(item.id)
			if not item.need.is_empty(): fresh.append(item)
	if not fresh.is_empty(): SaveManager.save_game()
	return fresh


func _valid(list: Array[Dictionary], id: String, fallback: String) -> String:
	for item in list:
		if item.id == id: return id
	return fallback
