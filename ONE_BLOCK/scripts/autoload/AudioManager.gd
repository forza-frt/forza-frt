extends Node
## Sound effects (small voice pool), looping music with cross-fade, haptics.

const MUSIC_DB := -4.0

var _voices: Array[AudioStreamPlayer] = []
var _next_voice := 0
var _streams := {}
var _music: AudioStreamPlayer
var _track := ""


func _ready() -> void:
	for i in 8:
		var p := AudioStreamPlayer.new()
		add_child(p)
		_voices.append(p)
	SaveManager.settings_changed.connect(_on_setting)


func play(sound: String, pitch: float = 1.0) -> void:
	if not SaveManager.setting("sound"): return
	if not _streams.has(sound):
		_streams[sound] = load("res://assets/sounds/%s.wav" % sound)
	var p := _voices[_next_voice]
	_next_voice = (_next_voice + 1) % _voices.size()
	p.stream = _streams[sound]
	p.pitch_scale = pitch
	p.play()


func play_music(track: String) -> void:
	if track == _track and _music: return
	_track = track
	_fade_out()
	if not SaveManager.setting("music") or track.is_empty(): return
	var stream: AudioStreamOggVorbis = load("res://assets/sounds/music_%s.ogg" % track)
	stream.loop = true
	_music = AudioStreamPlayer.new()
	_music.stream = stream
	_music.volume_db = -40.0
	add_child(_music)
	_music.play()
	create_tween().tween_property(_music, "volume_db", MUSIC_DB, 1.0)


func haptic(msec: int = 18) -> void:
	if SaveManager.setting("haptics"): Input.vibrate_handheld(msec, 0.4)


func _fade_out() -> void:
	if _music == null: return
	var old := _music
	_music = null
	var t := create_tween()
	t.tween_property(old, "volume_db", -40.0, 0.6)
	t.tween_callback(old.queue_free)


func _on_setting(key: String) -> void:
	if key != "music": return
	var track := _track
	_track = ""
	_fade_out()
	play_music(track)
