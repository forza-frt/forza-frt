extends Screen


func background() -> String:
	return args.get("world", "garden")


func music() -> String:
	return args.get("world", "garden")


func go_back() -> void:
	GameManager.go("WorldSelect")


func build() -> void:
	var w := LevelManager.world(args.get("world", "garden"))
	header(w.name)
	var list := scroll_column()
	var grid := GridContainer.new()
	grid.columns = 4
	grid.mouse_filter = MOUSE_FILTER_PASS
	grid.add_theme_constant_override("h_separation", 16)
	grid.add_theme_constant_override("v_separation", 18)
	list.add_child(grid)
	for id in range(w.first, w.last + 1): grid.add_child(_cell(id, w))


func _cell(id: int, w: Dictionary) -> Control:
	var open := LevelManager.is_unlocked(id)
	var done := LevelManager.is_completed(id)
	var color := AppTheme.WHITE if done else (w.color.lerp(AppTheme.WHITE, 0.2) as Color)
	var b := TactileButton.make(str(id) if open else "", color if open else AppTheme.LINE, GameManager.play_level.bind(id),
		"" if open else "lock", 128, 42)
	b.disabled = not open
	b.accessibility_name = "Level %d%s" % [id, "" if open else ", locked"]
	b.size_flags_horizontal = SIZE_EXPAND_FILL
	b.mouse_filter = MOUSE_FILTER_PASS
	b.set_color(color if open else AppTheme.LINE, 32)
	if done:
		for s: String in ["normal", "hover", "pressed", "hover_pressed"]:
			b.get_theme_stylebox(s).content_margin_bottom = 46
		var stars := UI.stars(int(SaveManager.level_record(id).get("stars", 0)), 28, 0)
		stars.set_anchors_and_offsets_preset(PRESET_BOTTOM_WIDE)
		stars.offset_top = -48
		stars.offset_bottom = -18
		b.add_child(stars)
	return b
