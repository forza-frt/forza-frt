class_name DeepLinkService
extends RefCounted
## Builds and strictly parses oneblock:// links and reads the link that opened the app.

const SCHEME := "oneblock"
const MAX_MOVES := 9999
const MAX_LEVEL_ID := 99999
const IOS_SINGLETON := "OneBlockShare"
const ANDROID_SINGLETON := "AndroidRuntime"

static var _command_line_consumed: bool = false


static func build_challenge(date: String, moves: int) -> String:
	return "%s://daily?d=%s&m=%d" % [SCHEME, date, moves]


static func build_level(level_id: int, moves: int) -> String:
	return "%s://level?id=%d&m=%d" % [SCHEME, level_id, moves]


## Returns {} for anything but the two exact forms above. On success all four keys exist:
## {type: "daily", date: "YYYY-MM-DD", level_id: 0, moves: int} or
## {type: "level", date: "", level_id: int, moves: int}.
## The link comes from another player: treat "moves" as a claim, never as a verified score.
static func parse(url: String) -> Dictionary:
	if url.length() > 64:
		return {}
	var daily: RegExMatch = _match("^oneblock://daily/?\\?d=([0-9]{4}-[0-9]{2}-[0-9]{2})&m=([1-9][0-9]{0,3})\\z", url)
	if daily != null:
		var date: String = daily.get_string(1)
		if not is_valid_date(date):
			return {}
		return {"type": "daily", "date": date, "level_id": 0, "moves": daily.get_string(2).to_int()}
	var level: RegExMatch = _match("^oneblock://level/?\\?id=([1-9][0-9]{0,4})&m=([1-9][0-9]{0,3})\\z", url)
	if level != null:
		return {
			"type": "level",
			"date": "",
			"level_id": level.get_string(1).to_int(),
			"moves": level.get_string(2).to_int(),
		}
	return {}


## True for a real calendar day between 2020 and 2099.
static func is_valid_date(date: String) -> bool:
	if _match("^20[2-9][0-9]-[0-9]{2}-[0-9]{2}\\z", date) == null:
		return false
	var year: int = date.substr(0, 4).to_int()
	var month: int = date.substr(5, 2).to_int()
	var day: int = date.substr(8, 2).to_int()
	if month < 1 or month > 12:
		return false
	var days: Array[int] = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
	if month == 2 and year % 4 == 0 and (year % 100 != 0 or year % 400 == 0):
		days[1] = 29
	return day >= 1 and day <= days[month - 1]


## The raw URL that opened the app, or "". Call it at start and on
## NOTIFICATION_APPLICATION_RESUMED, then clear_launch_url() so it is handled once.
static func get_launch_url() -> String:
	if OS.get_name() == "Android":
		var intent: Variant = _android_intent()
		if intent == null:
			return ""
		var data: Variant = intent.getDataString()
		return data if data is String else ""
	if Engine.has_singleton(IOS_SINGLETON):
		return str(Engine.get_singleton(IOS_SINGLETON).call("get_launch_url"))
	if not _command_line_consumed:
		for argument: String in OS.get_cmdline_args() + OS.get_cmdline_user_args():
			if argument.begins_with(SCHEME + "://"):
				return argument
	return ""


static func clear_launch_url() -> void:
	if OS.get_name() == "Android":
		var intent: Variant = _android_intent()
		if intent != null:
			intent.setData(null)
	elif Engine.has_singleton(IOS_SINGLETON):
		Engine.get_singleton(IOS_SINGLETON).call("clear_launch_url")
	else:
		_command_line_consumed = true


static func _android_intent() -> Variant:
	if not Engine.has_singleton(ANDROID_SINGLETON):
		return null
	var activity: Variant = Engine.get_singleton(ANDROID_SINGLETON).call("getActivity")
	if activity == null:
		return null
	return activity.getIntent()


static func _match(pattern: String, subject: String) -> RegExMatch:
	return RegEx.create_from_string(pattern).search(subject)
