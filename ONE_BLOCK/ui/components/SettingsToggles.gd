class_name SettingsToggles
extends RefCounted
## Rows of on/off switches bound to SaveManager settings (Settings screen and pause popup).

const INFO := {"sound": ["Sound effects", "sound"], "music": ["Music", "music"], "haptics": ["Vibration", "haptics"], "dpad": ["Direction buttons", "dpad"]}


static func build(keys: Array) -> Control:
	var v := UI.vbox(0)
	for key: String in keys: v.add_child(_row(key))
	return v


static func _row(key: String) -> Control:
	var knob := Toggle.new()
	knob.on = SaveManager.setting(key)
	knob.accessibility_name = INFO[key][0]
	knob.toggled_by_user.connect(func(on: bool) -> void:
		SaveManager.set_setting(key, on)
		AudioManager.play("button")
		AudioManager.haptic(10))
	var text: Label = UI.label(INFO[key][0], 29, AppTheme.INK, 500, HORIZONTAL_ALIGNMENT_LEFT)
	var row := UI.hbox(16, [UI.image(AppTheme.icon(INFO[key][1]), Vector2(40, 40), AppTheme.INK), UI.expand(text), knob])
	row.custom_minimum_size.y = 96
	return row


class Toggle extends BaseButton:
	signal toggled_by_user(on: bool)
	var on := true
	var _t := 0.0

	func _ready() -> void:
		custom_minimum_size = Vector2(104, 96)
		_t = 1.0 if on else 0.0
		pressed.connect(func() -> void:
			on = not on
			create_tween().tween_method(func(v: float) -> void:
				_t = v
				queue_redraw(), _t, 1.0 if on else 0.0, 0.14)
			toggled_by_user.emit(on))

	func _draw() -> void:
		var s := StyleBoxFlat.new()
		s.set_corner_radius_all(26)
		s.bg_color = Color("CFC4B4").lerp(Color("6FB07A"), _t)
		draw_style_box(s, Rect2(8, size.y / 2.0 - 25, 88, 50))
		draw_circle(Vector2(lerpf(33, 71, _t), size.y / 2.0), 20, Color.WHITE, true, -1, true)
