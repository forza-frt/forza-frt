extends Node
## One curated puzzle per UTC day, chosen only from the date: identical for everyone, offline.

const COUNT := 36
const EPOCH := "2026-01-01"  ## Daily #1

var _cache := {}
var now_override := 0  ## tests only: fixed unix time


func now() -> int:
	return now_override if now_override > 0 else int(Time.get_unix_time_from_system())


func today() -> String:
	return Time.get_date_string_from_unix_time(now())


static func day_number(date: String) -> int:
	return roundi((Time.get_unix_time_from_datetime_string(date) - Time.get_unix_time_from_datetime_string(EPOCH)) / 86400.0) + 1


static func puzzle_index(date: String) -> int:
	return posmod(day_number(date) - 1, COUNT) + 1


static func offset_date(date: String, days: int) -> String:
	return Time.get_date_string_from_unix_time(int(Time.get_unix_time_from_datetime_string(date)) + days * 86400)


func get_puzzle(date: String) -> LevelData:
	var index := puzzle_index(date)
	if not _cache.has(index):
		_cache[index] = LevelData.from_file("res://levels/daily/daily_%02d.json" % index)
	return _cache[index]


func record(date: String) -> Dictionary:
	return SaveManager.data.daily.get(date, {})


func is_completed(date: String) -> bool:
	return int(record(date).get("best", 0)) > 0


## Consecutive completed days ending today, or yesterday if today is still open.
func streak() -> int:
	var date := today()
	if not is_completed(date): date = offset_date(date, -1)
	var n := 0
	while is_completed(date):
		n += 1
		date = offset_date(date, -1)
	return n


func complete(date: String, moves: int, stars: int) -> bool:
	var is_best := SaveManager.record_daily(date, moves, stars)
	SaveManager.data.best_streak = maxi(int(SaveManager.data.best_streak), streak())
	SaveManager.save_game()
	return is_best


func seconds_until_next() -> int:
	return 86400 - now() % 86400


static func pretty_date(date: String) -> String:
	const MONTHS := ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
	var p := date.split("-")
	return "%s %d, %s" % [MONTHS[int(p[1]) - 1], int(p[2]), p[0]]
