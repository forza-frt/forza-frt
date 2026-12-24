extends Control
## Root scene: background, current screen, transition veil and toasts.

@onready var _background: TextureRect = $Background
@onready var _host: Control = $Host
@onready var _veil: ColorRect = $Veil
@onready var _toasts: Control = $Toasts

var _busy := false
var _pending: Array = []


func _ready() -> void:
	theme = AppTheme.theme()
	_veil.color = AppTheme.BG
	GameManager.main = self
	_swap("Splash", {})


func show_screen(screen: String, args: Dictionary = {}) -> void:
	if _busy:
		_pending = [screen, args]
		return
	_busy = true
	_veil.mouse_filter = MOUSE_FILTER_STOP
	var t := create_tween()
	t.tween_property(_veil, "modulate:a", 1.0, 0.12)
	t.tween_callback(_swap.bind(screen, args))
	t.tween_property(_veil, "modulate:a", 0.0, 0.18)
	await t.finished
	_veil.mouse_filter = MOUSE_FILTER_IGNORE
	_busy = false
	if not _pending.is_empty():
		var next := _pending
		_pending = []
		show_screen(next[0], next[1])


func _swap(screen: String, args: Dictionary) -> void:
	for popup in get_tree().get_nodes_in_group("popups"): popup.close()
	UI.clear(_host)
	var node: Screen = load("res://scenes/%s.tscn" % screen).instantiate()
	node.setup(args)
	GameManager.current = node
	_host.add_child(node)
	_background.texture = load("res://assets/backgrounds/%s.png" % node.background())
	AudioManager.play_music(node.music())


func toast(text: String) -> void:
	UI.clear(_toasts)
	var p := UI.panel(UI.label(text, 26, AppTheme.WHITE), Color(AppTheme.INK, 0.92), 22)
	p.mouse_filter = MOUSE_FILTER_IGNORE
	_toasts.add_child(p)
	p.set_anchors_and_offsets_preset(PRESET_CENTER_BOTTOM, PRESET_MODE_MINSIZE)
	p.position.y -= 190
	p.modulate.a = 0.0
	var t := p.create_tween()
	t.tween_property(p, "modulate:a", 1.0, 0.15)
	t.tween_interval(2.2)
	t.tween_property(p, "modulate:a", 0.0, 0.3)
	t.tween_callback(p.queue_free)
