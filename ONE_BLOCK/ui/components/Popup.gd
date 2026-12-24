class_name GamePopup
extends Control
## Modal card over a dimmed screen. Closed by its buttons or the back button.

signal closed

var body: VBoxContainer
var dismissable := true
var _card: PanelContainer


static func open(parent: Node, title: String, message := "") -> GamePopup:
	var p := GamePopup.new()
	parent.add_child(p)
	if title: p.body.add_child(UI.label(title, 40, AppTheme.INK, 600))
	if message: p.body.add_child(UI.paragraph(message))
	AudioManager.play("button", 0.9)
	return p


func _init() -> void:
	set_anchors_preset(PRESET_FULL_RECT)
	theme = AppTheme.theme()
	add_to_group("popups")
	z_index = 100
	var dim := ColorRect.new()
	dim.color = Color(0.16, 0.13, 0.17, 0.38)
	dim.set_anchors_preset(PRESET_FULL_RECT)
	add_child(dim)
	var center := CenterContainer.new()
	center.set_anchors_preset(PRESET_FULL_RECT)
	add_child(center)
	body = UI.vbox(18)
	body.custom_minimum_size.x = 480
	_card = UI.panel(body, AppTheme.BG, 36, 40)
	center.add_child(_card)


func _ready() -> void:
	modulate.a = 0.0
	create_tween().tween_property(self, "modulate:a", 1.0, 0.14)


func button(text: String, color: Color, action: Callable, icon := "") -> GamePopup:
	body.add_child(TactileButton.make(text, color, func() -> void:
		close()
		action.call(), icon))
	return self


func close() -> void:
	if is_queued_for_deletion(): return
	remove_from_group("popups")
	closed.emit()
	queue_free()
