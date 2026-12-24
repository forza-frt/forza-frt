extends Screen


func build() -> void:
	header("Worlds")
	var list := scroll_column(24)
	for w in LevelManager.WORLDS: list.add_child(_card(w))


func _card(w: Dictionary) -> Control:
	var open := LevelManager.is_world_unlocked(w)
	var b := TactileButton.make("", w.color.lerp(AppTheme.WHITE, 0.25) if open else AppTheme.LINE, func() -> void:
		if open: GameManager.go("LevelSelect", {"world": w.id})
		else: GameManager.toast("Finish level %d to open %s" % [w.first - 1, w.name]))
	b.custom_minimum_size.y = 226
	b.set_color(w.color.lerp(AppTheme.WHITE, 0.35) if open else AppTheme.LINE, 36)
	b.accessibility_name = "World " + w.name
	var art := HBoxContainer.new()
	art.alignment = BoxContainer.ALIGNMENT_CENTER
	for t: String in {"garden": ["tiles/garden_wall_1", "blocks/block_yellow", "tiles/target_yellow"],
			"ice": ["tiles/ice_wall_2", "tiles/ice", "blocks/block_red"],
			"space": ["tiles/portal_0", "tiles/switch_0_off", "tiles/space_wall_2"]}[w.id]:
		art.add_child(UI.image(load("res://assets/%s.png" % t), Vector2(76, 76)))
	art.mouse_filter = MOUSE_FILTER_IGNORE
	var text := UI.vbox(2, [UI.label(w.name, 44, AppTheme.INK, 600, HORIZONTAL_ALIGNMENT_LEFT),
		UI.label(w.blurb if open else "Finish level %d to open" % (w.first - 1), 25, Color(AppTheme.INK, 0.75), 500, HORIZONTAL_ALIGNMENT_LEFT)])
	var top := UI.hbox(8, [UI.expand(text), art])
	var body := UI.vbox(16, [top])
	if open:
		var stars := LevelManager.star_count(w.first, w.last)
		body.add_child(UI.hbox(10, [UI.image(load("res://assets/ui/star_full.png"), Vector2(34, 34)),
			UI.expand(UI.label("%d / 60" % stars, 26, AppTheme.INK, 600, HORIZONTAL_ALIGNMENT_LEFT)),
			UI.label("%d / 20 levels" % LevelManager.completed_count(w.first, w.last), 26, Color(AppTheme.INK, 0.75))]))
		body.add_child(UI.progress(LevelManager.completed_count(w.first, w.last) / 20.0, w.color.darkened(0.15)))
	else:
		art.modulate.a = 0.45
		body.add_child(UI.image(AppTheme.icon("lock"), Vector2(46, 46), AppTheme.MUTED))
	var m := MarginContainer.new()
	m.set_anchors_preset(PRESET_FULL_RECT)
	for side: String in ["left", "right", "top", "bottom"]: m.add_theme_constant_override("margin_" + side, 28)
	m.add_child(body)
	_ignore_mouse(m)
	b.add_child(m)
	return b


func _ignore_mouse(c: Control) -> void:
	c.mouse_filter = MOUSE_FILTER_IGNORE
	for child in c.get_children(): _ignore_mouse(child)
