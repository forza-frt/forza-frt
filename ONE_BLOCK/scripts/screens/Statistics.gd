extends Screen


func build() -> void:
	header("Statistics")
	var list := scroll_column(18)
	var stats: Dictionary = SaveManager.data.stats
	var perfect := 0
	for id: String in SaveManager.data.levels:
		if int(SaveManager.data.levels[id].stars) == 3: perfect += 1
	list.add_child(_grid([
		["Levels", "%d / %d" % [LevelManager.completed_count(), LevelManager.LEVEL_COUNT], AppTheme.GREEN],
		["Stars", "%d / %d" % [LevelManager.star_count(), LevelManager.LEVEL_COUNT * 3], AppTheme.YELLOW],
		["Perfect levels", str(perfect), AppTheme.PURPLE],
		["Daily puzzles", str(SaveManager.data.daily.size()), AppTheme.BLUE],
		["Daily streak", str(DailyPuzzleManager.streak()), AppTheme.RED],
		["Best streak", str(int(SaveManager.data.best_streak)), AppTheme.RED]]))
	var rows := UI.vbox(16)
	for item: Array in [["Moves made", "moves"], ["Blocks pushed", "pushes"], ["Undos", "undos"], ["Restarts", "restarts"], ["Hints used", "hints"], ["Puzzles finished", "completions"]]:
		rows.add_child(UI.hbox(8, [UI.expand(UI.label(item[0], 28, AppTheme.MUTED, 500, HORIZONTAL_ALIGNMENT_LEFT)), UI.label(str(int(stats[item[1]])), 30, AppTheme.INK, 600)]))
	list.add_child(UI.panel(rows))
	for w in LevelManager.WORLDS:
		var n := LevelManager.completed_count(w.first, w.last)
		list.add_child(UI.panel(UI.vbox(10, [UI.hbox(8, [UI.expand(UI.label(w.name, 28, AppTheme.INK, 600, HORIZONTAL_ALIGNMENT_LEFT)), UI.label("%d / 20" % n, 26, AppTheme.MUTED)]), UI.progress(n / 20.0, w.color)]), AppTheme.WHITE, 22))


func _grid(items: Array) -> Control:
	var g := GridContainer.new()
	g.columns = 2
	g.add_theme_constant_override("h_separation", 16)
	g.add_theme_constant_override("v_separation", 16)
	for i: Array in items:
		g.add_child(UI.expand(UI.panel(UI.vbox(0, [UI.label(i[1], 42, AppTheme.INK, 700), UI.label(i[0], 24, Color(AppTheme.INK, 0.75))]), (i[2] as Color).lerp(AppTheme.WHITE, 0.5), 20)))
	return g
