extends Screen
## Gameplay screen: owns a PuzzleSession and connects input, board view, hints and results.
## args: {kind: "level", id: int, beat?: int} or {kind: "daily", date: String, beat?: int}

const MAX_QUEUE := 2

var level: LevelData
var session: PuzzleSession
var board: BoardView
var hints: HintSystem
var input: PlayerController
var path := ""             ## moves of the current run; saved to resume after the app is closed
var finished := false
var _queue: Array[int] = []
var _moving := false
var _moves: Label
var _tip: Label
var _undo: TactileButton
var _hint: TactileButton
var _dpad: Control


func setup(p_args: Dictionary) -> void:
	super(p_args)
	level = DailyPuzzleManager.get_puzzle(args.date) if args.kind == "daily" else LevelManager.get_level(args.id)
	session = PuzzleSession.new(level)
	var saved: Dictionary = SaveManager.data.session.get(args.kind, {})
	if saved.get("key", "") == _key():
		for c: String in str(saved.path):
			if session.move(PuzzleEngine.dir_from_char(c)) == null: break
			path += c


func background() -> String:
	return _theme_name()


func music() -> String:
	return _theme_name()


func _theme_name() -> String:
	if args.kind == "level": return level.world
	if level.mechanics.has("ice"): return "ice"
	return "garden" if level.mechanics.is_empty() else "space"


func _key() -> String:
	return "%s:%s" % [args.kind, args.get("date", args.get("id"))]


func go_back() -> void:
	if finished: _leave()
	else: _pause()


func _leave() -> void:
	if args.kind == "daily": GameManager.go("DailyPuzzle")
	else: GameManager.go("LevelSelect", {"world": level.world})


func build() -> void:
	input = PlayerController.new()
	input.set_anchors_preset(PRESET_FULL_RECT)
	input.direction.connect(request_move)
	add_child(input)
	move_child(input, 0)
	hints = HintSystem.new()
	hints.finished.connect(_on_hint)
	add_child(hints)

	column.add_theme_constant_override("separation", 14)
	var title := UI.vbox(0, [
		UI.label("Daily #%d" % DailyPuzzleManager.day_number(args.date) if args.kind == "daily" else "Level %d" % level.id, 38, AppTheme.INK, 600),
		UI.label(level.title, 25, AppTheme.MUTED)])
	_moves = UI.label("0", 38, AppTheme.INK, 600)
	var counter := UI.panel(UI.vbox(-6, [_moves, UI.label("moves", 20, AppTheme.MUTED)]), Color(AppTheme.WHITE, 0.9), 8, 26)
	counter.custom_minimum_size = Vector2(96, 88)
	column.add_child(UI.hbox(12, [TactileButton.make_icon("pause", "Pause", _pause), UI.expand(title), counter]))

	_tip = UI.paragraph("", 27, AppTheme.INK)
	_tip.custom_minimum_size.y = 76
	column.add_child(_tip)
	_show_default_tip()

	board = BoardView.new()
	column.add_child(UI.expand(board, true))
	board.show_level(session.engine, session.state)

	_dpad = _build_dpad()
	column.add_child(_dpad)
	_undo = TactileButton.make("Undo", AppTheme.WHITE, undo, "undo", 92, 26)
	_undo.sound = "undo"
	_hint = TactileButton.make("Hint", AppTheme.YELLOW, request_hint, "hint", 92, 26)
	var restart_button := TactileButton.make("Restart", AppTheme.WHITE, restart, "restart", 92, 26)
	for b: TactileButton in [_undo, _hint, restart_button]:
		for s: String in ["normal", "hover", "pressed", "hover_pressed", "disabled"]:
			b.get_theme_stylebox(s).content_margin_left = 14
			b.get_theme_stylebox(s).content_margin_right = 14
	column.add_child(UI.hbox(14, [UI.expand(_undo), UI.expand(_hint), UI.expand(restart_button)]))
	SaveManager.settings_changed.connect(func(_k: String) -> void: _dpad.visible = SaveManager.setting("dpad"))
	_refresh()
	# The app may have been closed during the winning move: finish the level now.
	if session.is_solved(): _complete.call_deferred()


func _build_dpad() -> Control:
	var grid := GridContainer.new()
	grid.columns = 3
	grid.size_flags_horizontal = SIZE_SHRINK_CENTER
	grid.add_theme_constant_override("h_separation", 10)
	grid.add_theme_constant_override("v_separation", 8)
	for d: int in [-1, 0, -1, 3, 2, 1]:
		if d < 0:
			grid.add_child(Control.new())
			continue
		var b := TactileButton.make_icon("next", ["Up", "Right", "Down", "Left"][d], func() -> void: request_move(d), AppTheme.WHITE, 92)
		b.sound = "step"
		b.icon = _rotated_icon(d)
		grid.add_child(b)
	grid.visible = SaveManager.setting("dpad")
	return grid


static func _rotated_icon(dir: int) -> Texture2D:
	var img := AppTheme.icon("next").get_image()
	if img.is_compressed(): img.decompress()
	for i in posmod(dir - 1, 4): img.rotate_90(CLOCKWISE)
	return ImageTexture.create_from_image(img)


# --- play ------------------------------------------------------------------------

func request_move(dir: int) -> void:
	if finished: return
	if _moving:
		if _queue.size() < MAX_QUEUE: _queue.append(dir)
		return
	_do_move(dir)


func _do_move(dir: int) -> void:
	var result := session.move(dir)
	if result == null:
		_queue.clear()
		board.bump(dir)
		AudioManager.play("bump")
		return
	_moving = true
	var was_thinking := hints.is_busy()
	hints.cancel()
	path += GridManager.DIR_CHARS[dir]
	SaveManager.add_stat("moves")
	if result.block >= 0: SaveManager.add_stat("pushes")
	_remember()
	_move_sounds(result)
	var had_hint := board.has_hint()
	board.play(result, _on_settled.bind(result))
	if was_thinking or (had_hint and not board.has_hint()): _show_default_tip()
	_refresh()


func _move_sounds(r: MoveResult) -> void:
	var g := session.engine.grid
	var slides := false
	for c in r.block_path + r.player_path: slides = slides or g.ice[c] == 1
	AudioManager.play("push" if r.block >= 0 else "step", randf_range(0.96, 1.05))
	if slides: AudioManager.play("slide")
	if r.player_warp or r.block_warp: AudioManager.play("portal")
	if r.block >= 0: AudioManager.haptic(12)


func _on_settled(r: MoveResult) -> void:
	_moving = false
	if r.placed:
		AudioManager.play("place")
		AudioManager.haptic(28)
	elif r.unplaced: AudioManager.play("unplace")
	if r.switched_on: AudioManager.play("switch_on")
	elif r.switched_off: AudioManager.play("switch_off")
	if not r.opened_groups.is_empty(): AudioManager.play("door_open")
	elif not r.closed_groups.is_empty(): AudioManager.play("door_close")
	if r.solved:
		_complete()
	elif not _queue.is_empty():
		_do_move(_queue.pop_front())


func undo() -> void:
	if finished or not session.undo(): return
	path = path.left(-1)
	SaveManager.add_stat("undos")
	_after_jump()


func restart() -> void:
	if finished or not session.history.can_undo(): return
	session.restart()
	path = ""
	SaveManager.add_stat("restarts")
	_after_jump()


func _after_jump() -> void:
	_moving = false
	_queue.clear()
	hints.cancel()
	board.sync(session.state)
	_remember()
	_show_default_tip()
	_refresh()


func _remember() -> void:
	SaveManager.data.session[args.kind] = {"key": _key(), "path": path} if path else {}


func _refresh() -> void:
	_moves.text = str(session.state.moves)
	_undo.disabled = not session.history.can_undo()
	_hint.disabled = hints.is_busy()


func _show_default_tip() -> void:
	_tip.text = level.tip
	if args.get("beat", 0) > 0: _tip.text = "Challenge: solve it in %d moves or fewer!" % args.beat


# --- hints -------------------------------------------------------------------------

func request_hint() -> void:
	if finished or _moving or hints.is_busy() or board.has_hint(): return
	if GameManager.hint_needs_ad():
		GamePopup.open(self, "Another hint?", "Today's %d free hints are used up. Watch a short video for one more?" % GameManager.FREE_HINTS_PER_DAY) \
			.button("Watch video", AppTheme.YELLOW, _hint_for_ad, "play").button("Not now", AppTheme.WHITE, func() -> void: pass)
		return
	_start_hint()


func _hint_for_ad() -> void:
	GameManager.ads.rewarded_finished.connect(func(_placement: String, earned: bool) -> void:
		if is_inside_tree() and earned: _start_hint(), CONNECT_ONE_SHOT)
	GameManager.ads.show_rewarded("hint")


func _start_hint() -> void:
	_tip.text = "Thinking..."
	hints.request(level, session.state, session.history.states())
	_refresh()


func _on_hint(result: Dictionary) -> void:
	_refresh()
	match result.status:
		LevelSolver.Status.SOLVED:
			GameManager.count_hint()
			AudioManager.play("hint")
			board.show_hint(result.path)
			_tip.text = "Follow the arrows."
		LevelSolver.Status.UNSOLVABLE:
			AudioManager.play("hint", 0.8)
			if result.undo > 0:
				_tip.text = "This position can't be solved any more. Undo %d move%s." % [result.undo, "" if result.undo == 1 else "s"]
			else:
				_tip.text = "This position can't be solved any more. Try Restart."
		_:
			_tip.text = "I couldn't find a solution from here in time. Undo a few moves and ask again."


# --- pause / finish -------------------------------------------------------------------

func _pause() -> void:
	if finished or not get_tree().get_nodes_in_group("popups").is_empty(): return
	var p := GamePopup.open(self, "Paused")
	p.button("Resume", AppTheme.YELLOW, func() -> void: pass, "play")
	p.body.add_child(SettingsToggles.build(["sound", "music", "dpad"]))
	p.button("Restart", AppTheme.WHITE, restart, "restart")
	p.button("Levels" if args.kind == "level" else "Daily puzzle", AppTheme.WHITE, _leave, "moves" if args.kind == "level" else "calendar")
	p.button("Main menu", AppTheme.WHITE, GameManager.go.bind("MainMenu"), "home")


func _complete() -> void:
	if finished: return
	finished = true
	input.enabled = false
	for popup in get_tree().get_nodes_in_group("popups"): popup.close()
	SaveManager.data.session.erase(args.kind)
	var moves := session.state.moves
	var stars := level.stars_for(moves)
	var info := {"kind": args.kind, "id": level.id, "date": args.get("date", ""), "title": level.title, "moves": moves,
		"stars": stars, "completed": true, "beat": args.get("beat", 0)}
	info["is_best"] = DailyPuzzleManager.complete(args.date, moves, stars) if args.kind == "daily" else SaveManager.record_level(level.id, moves, stars)
	info["best"] = int((DailyPuzzleManager.record(args.date) if args.kind == "daily" else SaveManager.level_record(level.id)).best)
	info["unlocks"] = CosmeticsManager.take_new_unlocks()
	AudioManager.play("complete")
	AudioManager.haptic(45)
	board.celebrate()
	_tip.text = ""
	await get_tree().create_timer(0.95).timeout
	if not is_inside_tree(): return
	var overlay: LevelComplete = load("res://scenes/LevelComplete.tscn").instantiate()
	overlay.info = info
	overlay.next_pressed.connect(_next)
	overlay.replay_pressed.connect(func() -> void: GameManager.go("Game", args))
	add_child(overlay)


func _next() -> void:
	# Interstitials may appear only here, between finished levels, and are frequency capped.
	if GameManager.ads.maybe_show_interstitial(LevelManager.completed_count()):
		await GameManager.ads.interstitial_closed
	if args.kind == "daily": GameManager.go("DailyPuzzle")
	elif level.id >= LevelManager.LEVEL_COUNT: GameManager.go("WorldSelect")
	else: GameManager.play_level(level.id + 1)
