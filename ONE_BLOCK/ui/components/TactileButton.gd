class_name TactileButton
extends Button
## The one button of the game: colour, optional icon, press animation, sound and haptics.

var sound := "button"


static func make(label: String, color: Color, on_press: Callable, icon_name := "", height := 88, font_size := 32) -> TactileButton:
	var b := TactileButton.new()
	b.text = label
	b.custom_minimum_size = Vector2(height, height)
	b.add_theme_font_override("font", AppTheme.font(600))
	b.add_theme_font_size_override("font_size", font_size)
	b.expand_icon = true
	b.add_theme_constant_override("icon_max_width", int(height * (0.42 if label else 0.5)))
	b.add_theme_constant_override("h_separation", 14)
	b.icon_alignment = HORIZONTAL_ALIGNMENT_LEFT if label else HORIZONTAL_ALIGNMENT_CENTER
	if icon_name: b.icon = AppTheme.icon(icon_name)
	b.set_color(color, 26 if label else int(height * 0.34))
	b.pressed.connect(on_press)
	return b


## Square icon-only button; `description` is exposed to screen readers and as a tooltip.
static func make_icon(icon_name: String, description: String, on_press: Callable, color := Color.WHITE, size_px := 88) -> TactileButton:
	var b := make("", color, on_press, icon_name, size_px)
	b.tooltip_text = description
	b.accessibility_name = description
	return b


func _ready() -> void:
	button_down.connect(_animate.bind(0.95))
	button_up.connect(_animate.bind(1.0))
	pressed.connect(func() -> void:
		AudioManager.play(sound)
		AudioManager.haptic(10))


func set_color(color: Color, radius := AppTheme.RADIUS) -> void:
	add_theme_stylebox_override("normal", AppTheme.button(color, false, radius))
	add_theme_stylebox_override("hover", AppTheme.button(color, false, radius))
	add_theme_stylebox_override("pressed", AppTheme.button(color, true, radius))
	add_theme_stylebox_override("hover_pressed", AppTheme.button(color, true, radius))
	add_theme_stylebox_override("disabled", AppTheme.button(color.lerp(AppTheme.BG, 0.6), false, radius))
	if text.is_empty():
		for state: String in ["normal", "hover", "pressed", "hover_pressed", "disabled"]:
			var s: StyleBoxFlat = get_theme_stylebox(state)
			s.content_margin_left = 12
			s.content_margin_right = 12
	var ink := AppTheme.text_on(color)
	for c: String in ["font_color", "font_hover_color", "font_pressed_color", "font_focus_color", "font_hover_pressed_color",
			"icon_normal_color", "icon_hover_color", "icon_pressed_color", "icon_focus_color", "icon_hover_pressed_color"]:
		add_theme_color_override(c, ink)
	add_theme_color_override("font_disabled_color", Color(ink, 0.4))
	add_theme_color_override("icon_disabled_color", Color(ink, 0.3))


func _animate(target: float) -> void:
	pivot_offset = size / 2.0
	create_tween().tween_property(self, "scale", Vector2.ONE * target, 0.08).set_trans(Tween.TRANS_SINE)
