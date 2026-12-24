extends Screen
## Short animated logo; tap to skip. Then the menu, or a deep-linked challenge.

var _done := false


func build() -> void:
	mouse_filter = MOUSE_FILTER_STOP
	column.alignment = BoxContainer.ALIGNMENT_CENTER
	var logo := UI.image(load("res://assets/ui/logo.png"), Vector2(560, 310))
	var tagline := UI.label("MOVE. PUSH. SOLVE.", 34, AppTheme.MUTED, 600)
	column.add_child(logo)
	column.add_child(tagline)
	column.add_child(UI.spacer(120))
	await get_tree().process_frame
	logo.pivot_offset = logo.size / 2.0
	logo.scale = Vector2.ONE * 0.8
	logo.modulate.a = 0.0
	tagline.modulate.a = 0.0
	var t := create_tween()
	t.tween_property(logo, "modulate:a", 1.0, 0.2)
	t.parallel().tween_property(logo, "scale", Vector2.ONE, 0.45).set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)
	t.tween_property(tagline, "modulate:a", 1.0, 0.25)
	t.tween_interval(0.5)
	t.tween_callback(_finish)


func _gui_input(event: InputEvent) -> void:
	if event is InputEventMouseButton and event.pressed: _finish()


func go_back() -> void:
	_finish()


func _finish() -> void:
	if _done: return
	_done = true
	if not GameManager.check_launch_link(): GameManager.go("MainMenu")
