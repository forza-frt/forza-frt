extends Node
## Offline progress storage. One JSON document wrapped in an envelope with a checksum.
## Writes go to a temp file first and the previous good file is kept as a backup, so a crash
## or a full disk can never destroy progress.

signal settings_changed(key: String)
signal recovered(from_backup: bool)

const VERSION := 2

var path := "user://save.json"
var data: Dictionary = {}
var last_error := ""


func _ready() -> void:
	load_game()


func _notification(what: int) -> void:
	if what in [NOTIFICATION_APPLICATION_PAUSED, NOTIFICATION_WM_CLOSE_REQUEST, NOTIFICATION_WM_GO_BACK_REQUEST, NOTIFICATION_APPLICATION_FOCUS_OUT]:
		save_game()


static func defaults() -> Dictionary:
	return {
		"version": VERSION,
		"levels": {},          # "12" -> {stars, best}
		"current_world": "garden",
		"daily": {},           # "2026-12-24" -> {best, stars}
		"best_streak": 0,
		"settings": {"sound": true, "music": true, "haptics": true, "dpad": false},
		"cosmetics": {"skin": "midnight", "accessory": "sprout", "seen": ["midnight", "sprout"]},
		"stats": {"moves": 0, "pushes": 0, "undos": 0, "restarts": 0, "hints": 0, "completions": 0},
		"hints": {"day": "", "used": 0},
		"session": {},         # unfinished puzzles: "level" / "daily" -> {key, path}
		"ads_removed": false,
	}


func load_game() -> void:
	data = {}
	var had_file := FileAccess.file_exists(path)
	for candidate: String in [path, path + ".bak"]:
		var loaded := _read(candidate)
		if loaded.is_empty(): continue
		data = migrate(loaded)
		if candidate != path and had_file:
			_quarantine()
			recovered.emit(true)
		break
	if data.is_empty():
		if had_file:
			_quarantine()
			recovered.emit(false)
		data = defaults()


func save_game() -> bool:
	if data.is_empty(): return false
	var payload := JSON.stringify(data)
	var envelope := JSON.stringify({"format": 1, "checksum": payload.sha256_text(), "payload": payload})
	var tmp := path + ".tmp"
	var file := FileAccess.open(tmp, FileAccess.WRITE)
	if file == null:
		last_error = error_string(FileAccess.get_open_error())
		return false
	file.store_string(envelope)
	file.flush()
	var write_error := file.get_error()
	file.close()
	if write_error != OK or _read(tmp).is_empty():
		last_error = "write verification failed"
		return false
	if FileAccess.file_exists(path):
		DirAccess.rename_absolute(path, path + ".bak")
	var err := DirAccess.rename_absolute(tmp, path)
	last_error = "" if err == OK else error_string(err)
	return err == OK


func reset_progress() -> void:
	var keep: Dictionary = data.settings
	var removed: bool = data.ads_removed
	data = defaults()
	data.settings = keep
	data.ads_removed = removed
	save_game()


## Upgrades any older document step by step, then fills in keys added since.
static func migrate(old: Dictionary) -> Dictionary:
	var d := old.duplicate(true)
	var version := int(d.get("version", 1))
	if version < 2:
		# v1 kept plain star counts and best moves in two separate maps.
		var levels := {}
		var stars: Dictionary = d.get("stars", {})
		var best: Dictionary = d.get("best", {})
		for id: String in stars:
			levels[id] = {"stars": int(stars[id]), "best": int(best.get(id, 0))}
		if not d.get("levels") is Dictionary: d["levels"] = levels
		d.erase("stars")
		d.erase("best")
	d["version"] = maxi(version, VERSION)
	return _merge(defaults(), d)


## Keeps values from `source` whose type matches the default; a damaged field falls back alone.
static func _merge(base: Dictionary, source: Dictionary) -> Dictionary:
	var out := base.duplicate(true)
	for key: Variant in source:
		if not out.has(key):
			out[key] = source[key]
		elif out[key] is Dictionary and source[key] is Dictionary:
			out[key] = _merge(out[key], source[key])
		elif typeof(out[key]) == typeof(source[key]):
			out[key] = source[key]
		elif out[key] is int and source[key] is float:
			out[key] = int(source[key])
	return out


static func _read(file_path: String) -> Dictionary:
	if not FileAccess.file_exists(file_path): return {}
	var json := JSON.new()
	if json.parse(FileAccess.get_file_as_string(file_path)) != OK or not json.data is Dictionary: return {}
	var envelope: Dictionary = json.data
	var payload: Variant = envelope.get("payload")
	if not payload is String or str(payload).sha256_text() != envelope.get("checksum"): return {}
	if json.parse(payload) != OK or not json.data is Dictionary: return {}
	return json.data


func _quarantine() -> void:
	if FileAccess.file_exists(path):
		DirAccess.rename_absolute(path, path + ".corrupt")


# --- typed accessors ---------------------------------------------------------

func setting(key: String) -> bool:
	return data.settings.get(key, false)


func set_setting(key: String, value: bool) -> void:
	data.settings[key] = value
	save_game()
	settings_changed.emit(key)


func add_stat(key: String, amount: int = 1) -> void:
	data.stats[key] = int(data.stats.get(key, 0)) + amount


func level_record(id: int) -> Dictionary:
	return data.levels.get(str(id), {})


## Stores a finished run, keeping the best stars and moves. Returns true for a new best.
func record_level(id: int, moves: int, stars: int) -> bool:
	return _record(data.levels, str(id), moves, stars)


func record_daily(date: String, moves: int, stars: int) -> bool:
	return _record(data.daily, date, moves, stars)


func _record(table: Dictionary, key: String, moves: int, stars: int) -> bool:
	var old: Dictionary = table.get(key, {})
	var previous := int(old.get("best", 0))
	var is_best := previous <= 0 or moves < previous
	table[key] = {"stars": maxi(stars, int(old.get("stars", 0))), "best": moves if is_best else previous}
	add_stat("completions")
	save_game()
	return is_best
