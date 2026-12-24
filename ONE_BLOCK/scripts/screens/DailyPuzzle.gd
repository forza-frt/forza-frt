extends Screen
## args: {challenge?: parsed deep link}

var _countdown: Label
var _today := DailyPuzzleManager.today()


func build() -> void:
	var date: String = DailyPuzzleManager.today()
	var challenge: Dictionary = args.get("challenge", {})
	if challenge:
		if DailyPuzzleManager.day_number(challenge.date) in range(1, DailyPuzzleManager.day_number(date) + 1): date = challenge.date
		else: challenge = {}  # not published yet
	var number := DailyPuzzleManager.day_number(date)
	var record := DailyPuzzleManager.record(date)
	var done := not record.is_empty()
	header("Daily Puzzle")
	var list := scroll_column(18)
	var level := DailyPuzzleManager.get_puzzle(date)
	var engine := PuzzleEngine.new(level)
	var board := BoardView.new()
	board.custom_minimum_size.y = 400
	var top := UI.hbox(8, [UI.expand(UI.vbox(0, [UI.label("#%d  %s" % [number, level.title], 36, AppTheme.INK, 600, HORIZONTAL_ALIGNMENT_LEFT),
		UI.label(DailyPuzzleManager.pretty_date(date), 25, AppTheme.MUTED, 500, HORIZONTAL_ALIGNMENT_LEFT)]))])
	if done: top.add_child(UI.stars(int(record.stars), 44))
	list.add_child(UI.panel(UI.vbox(8, [top, board]), AppTheme.WHITE, 22))
	board.show_level(engine, engine.initial_state())
	if challenge: list.add_child(UI.paragraph("A friend solved this in %d moves. Your turn!" % challenge.moves, 27, AppTheme.INK))
	var play_args := {"kind": "daily", "date": date, "beat": int(challenge.get("moves", 0))}
	list.add_child(TactileButton.make("PLAY AGAIN" if done else "PLAY", AppTheme.YELLOW, GameManager.go.bind("Game", play_args), "play", 100, 38))
	if done:
		var info := {"kind": "daily", "id": level.id, "date": date, "moves": int(record.best), "stars": int(record.stars), "completed": true}
		list.add_child(TactileButton.make("Share result", AppTheme.BLUE, func() -> void: GameManager.share_result(info), "share", 88))
	list.add_child(_streak_card())
	_countdown = UI.label("", 24, AppTheme.MUTED)
	list.add_child(_countdown)
	var timer := Timer.new()
	timer.autostart = true
	timer.timeout.connect(_tick)
	add_child(timer)
	_tick()


func resumed() -> void:
	_tick()


func _tick() -> void:
	if DailyPuzzleManager.today() != _today:
		_today = DailyPuzzleManager.today()
		GameManager.go("DailyPuzzle")
		return
	var s := DailyPuzzleManager.seconds_until_next()
	@warning_ignore("integer_division")
	_countdown.text = "Next puzzle in %d h %02d min" % [s / 3600, (s / 60) % 60]


func _streak_card() -> Control:
	var streak := DailyPuzzleManager.streak()
	var week := UI.hbox(8)
	for i in range(-6, 1):
		var d := DailyPuzzleManager.offset_date(DailyPuzzleManager.today(), i)
		var ok := DailyPuzzleManager.is_completed(d)
		var dot := UI.panel(UI.image(AppTheme.icon("check"), Vector2(30, 30), AppTheme.INK if ok else Color.TRANSPARENT), AppTheme.GREEN if ok else AppTheme.BG, 10, 18)
		(dot.get_theme_stylebox("panel") as StyleBoxFlat).shadow_size = 0
		var name: String = ["S", "M", "T", "W", "T", "F", "S"][Time.get_datetime_dict_from_datetime_string(d, true).weekday]
		week.add_child(UI.expand(UI.vbox(4, [dot, UI.label(name, 22, AppTheme.INK if i == 0 else AppTheme.MUTED, 600 if i == 0 else 500)])))
	return UI.panel(UI.vbox(14, [UI.hbox(12, [UI.image(AppTheme.icon("flame"), Vector2(40, 40), AppTheme.RED),
		UI.expand(UI.label("%d day streak" % streak, 30, AppTheme.INK, 600, HORIZONTAL_ALIGNMENT_LEFT)),
		UI.label("Best %d" % int(SaveManager.data.best_streak), 26, AppTheme.MUTED)]), week]), AppTheme.WHITE, 24)
