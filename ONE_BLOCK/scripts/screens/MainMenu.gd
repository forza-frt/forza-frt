extends Screen

var _date := DailyPuzzleManager.today()


func build() -> void:
	column.add_theme_constant_override("separation", 20)
	column.add_child(UI.spacer())
	column.add_child(UI.image(load("res://assets/ui/logo.png"), Vector2(520, 288)))
	column.add_child(UI.label("MOVE. PUSH. SOLVE.", 28, AppTheme.MUTED, 600))
	column.add_child(UI.spacer())

	var next := LevelManager.next_unfinished()
	var play := TactileButton.make("PLAY", AppTheme.YELLOW, func() -> void: GameManager.play_level(next), "play", 116, 46)
	column.add_child(play)
	var all_done := LevelManager.completed_count() == LevelManager.LEVEL_COUNT
	column.add_child(UI.label("All levels complete! Replay any time." if all_done else
		"Level %d  ·  %s" % [next, LevelManager.get_level(next).title], 25, AppTheme.MUTED))

	var daily_done := DailyPuzzleManager.is_completed(DailyPuzzleManager.today())
	column.add_child(TactileButton.make("DAILY PUZZLE", AppTheme.GREEN if daily_done else AppTheme.BLUE,
		GameManager.go.bind("DailyPuzzle"), "check" if daily_done else "calendar", 92))

	var row := UI.hbox(16)
	for item: Array in [["Levels", "moves", "WorldSelect"], ["Wardrobe", "hanger", "Wardrobe"], ["Statistics", "stats", "Statistics"], ["Settings", "settings", "Settings"]]:
		var b := TactileButton.make_icon(item[1], item[0], GameManager.go.bind(item[2]), AppTheme.WHITE, 92)
		var v := UI.vbox(4, [b, UI.label(item[0], 22, AppTheme.MUTED)])
		row.add_child(UI.expand(v))
	column.add_child(row)

	var stars := LevelManager.star_count()
	var info := UI.hbox(12, [UI.image(load("res://assets/ui/star_full.png"), Vector2(36, 36)),
		UI.expand(UI.label("%d of %d stars" % [stars, LevelManager.LEVEL_COUNT * 3], 26, AppTheme.INK, 500, HORIZONTAL_ALIGNMENT_LEFT)),
		UI.label("%d / %d levels" % [LevelManager.completed_count(), LevelManager.LEVEL_COUNT], 26, AppTheme.MUTED)])
	column.add_child(UI.panel(UI.vbox(12, [info, UI.progress(stars / float(LevelManager.LEVEL_COUNT * 3), AppTheme.YELLOW)]), AppTheme.WHITE, 22))


func resumed() -> void:
	if DailyPuzzleManager.today() != _date: GameManager.go("MainMenu")


func go_back() -> void:
	SaveManager.save_game()
	if not OS.has_feature("web"): get_tree().quit()
