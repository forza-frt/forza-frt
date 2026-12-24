extends Node
## Drives the real game through input events only (swipes, taps, keys).
##   xvfb-run godot --path . --resolution 720x1280 res://tests/e2e.tscn -- mode=tour out=/abs/dir
##   godot --headless --path . res://tests/e2e.tscn -- mode=all        (plays all 60 levels)

var out := ""
var failed := 0
var steps := 0


func _ready() -> void:
	var mode := "tour"
	for a in OS.get_cmdline_user_args():
		if a.begins_with("out="): out = a.trim_prefix("out=")
		if a.begins_with("mode="): mode = a.trim_prefix("mode=")
	SaveManager.path = "user://e2e_save.json"
	for suffix: String in ["", ".bak", ".tmp", ".corrupt"]: DirAccess.remove_absolute(SaveManager.path + suffix)
	SaveManager.load_game()
	get_window().size_changed.connect(func() -> void: pass)
	add_child(load("res://scenes/Main.tscn").instantiate())
	await wait(0.9)
	await shot("01_splash")
	await wait(1.6)
	if mode == "all": await play_all()
	elif mode == "regress": await regress()
	else: await tour()
	print("e2e: %d checks, %d failed" % [steps, failed])
	get_tree().quit(1 if failed else 0)


func wait(seconds: float) -> void:
	await get_tree().create_timer(seconds).timeout
	while GameManager.main and GameManager.main._busy: await get_tree().process_frame


func check(ok: bool, what: String) -> void:
	steps += 1
	if not ok: failed += 1
	if not ok or out: print("ok   " if ok else "FAIL ", what)


func shot(name: String) -> void:
	if out.is_empty() or DisplayServer.get_name() == "headless": return
	OS.low_processor_usage_mode = false  # otherwise a static screen is never redrawn
	await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png("%s/%s.png" % [out, name])
	OS.low_processor_usage_mode = true


func screen_is(name: String) -> bool:
	return GameManager.current != null and GameManager.current.name == name


func find_button(node: Node, text: String) -> Control:
	# Last match wins: popups are added after the screen they cover.
	var hit: Control = null
	for c in node.get_children():
		if c is BaseButton and c.is_visible_in_tree() and (c.accessibility_name == text or (c is Button and c.text == text)): hit = c
		var deeper := find_button(c, text)
		if deeper: hit = deeper
	return hit


func _mouse(pos: Vector2, pressed: bool) -> void:
	var e := InputEventMouseButton.new()
	e.button_index = MOUSE_BUTTON_LEFT
	e.pressed = pressed
	e.button_mask = MOUSE_BUTTON_MASK_LEFT if pressed else 0
	e.position = pos
	get_viewport().push_input(e, true)


func tap(text: String, settle := 0.5) -> void:
	var b := find_button(get_tree().root, text)
	check(b != null, "button '%s' exists" % text)
	if b == null: return
	var parent := b.get_parent()
	while parent and not parent is ScrollContainer: parent = parent.get_parent()
	if parent:
		parent.ensure_control_visible(b)
		await get_tree().process_frame
	var p := b.get_global_rect().get_center()
	check(get_viewport().get_visible_rect().has_point(p), "button '%s' is on screen" % text)
	var move := InputEventMouseMotion.new()
	move.position = p
	get_viewport().push_input(move, true)
	_mouse(p, true)
	await get_tree().process_frame
	_mouse(p, false)
	await wait(settle)


func swipe(dir: int) -> void:
	var start := get_viewport().get_visible_rect().size * Vector2(0.5, 0.55)
	_mouse(start, true)
	for i in 3:
		var m := InputEventMouseMotion.new()
		m.button_mask = MOUSE_BUTTON_MASK_LEFT
		m.position = start + Vector2(GridManager.DIRS[dir]) * 14.0 * (i + 1)
		get_viewport().push_input(m, true)
	_mouse(start + Vector2(GridManager.DIRS[dir]) * 42.0, false)


func play(moves: String) -> void:
	for c in moves:
		var game: Screen = GameManager.current
		var before: int = game.session.state.moves
		swipe(PuzzleEngine.dir_from_char(c))
		check(game.session.state.moves == before + 1, "swipe %s moves" % c)
		while is_instance_valid(game) and game._moving: await get_tree().process_frame


func play_all() -> void:
	Engine.time_scale = 12.0
	await tap("PLAY")
	for id in range(1, 61):
		check(screen_is("Game") and GameManager.current.level.id == id, "level %d opened" % id)
		if failed: return
		await play(GameManager.current.level.solution)
		await wait(2.0)
		check(LevelManager.is_completed(id) and int(SaveManager.level_record(id).stars) == 3, "level %d recorded with 3 stars" % id)
		await tap("Finish" if id == 60 else "Next level", 0.8)
	check(screen_is("WorldSelect"), "after the last level")
	check(LevelManager.star_count() == 180, "180 stars")
	check(CosmeticsManager.is_unlocked(CosmeticsManager.ACCESSORIES[7]), "crown earned")


func open_level(id: int) -> Screen:
	GameManager.play_level(id)
	await wait(0.6)
	return GameManager.current


func block_offset(game: Screen) -> float:
	var worst := 0.0
	for i in game.session.state.blocks.size():
		worst = maxf(worst, game.board._blocks[i].position.distance_to(game.board._at(game.session.engine.grid.pos(game.session.state.blocks[i]))))
	return worst


## Defects found by the independent QA pass; see docs/QA_REPORT.md.
func regress() -> void:
	# 1 pause during the celebration
	var game := await open_level(1)
	await play("RRR")
	await tap("Pause", 0.1)
	check(get_tree().get_nodes_in_group("popups").is_empty(), "no pause popup after solving")
	await wait(1.2)
	await tap("Next level", 0.8)
	check(GameManager.current.level.id == 2, "overlay is usable")
	# 2 app closed during the winning move
	SaveManager.data.session["level"] = {"key": "level:2", "path": LevelManager.get_level(2).solution}
	await open_level(2)
	await wait(1.4)
	check(LevelManager.is_completed(2) and find_button(get_tree().root, "Next level") != null, "win is recorded after a restart")
	# 3 undo, then move while gliding
	game = await open_level(1)
	await play("RR")
	await tap("Undo", 0.0)
	swipe(3)
	await wait(0.6)
	check(block_offset(game) < 1.0, "blocks are drawn where they are")
	# 10 bump, then move
	game = await open_level(2)
	swipe(3)
	swipe(1)
	await wait(0.5)
	check(game.board._pim._rig.position.length() < 0.1, "Pim is centred after a bump")
	# 4 undo while a door is opening
	game = await open_level(43)
	for c: String in game.level.solution:
		swipe(PuzzleEngine.dir_from_char(c))
		if not game.board._door_tweens.is_empty(): break
		await wait(0.16)
		if not game.board._door_tweens.is_empty(): break
		await wait(0.15)
	await tap("Undo", 0.6)
	var door: Array = game.board._doors.values()[0]
	check(door[2] == false and absf(door[0].scale.x - game.board.cell / 192.0) < 0.001, "door is drawn closed")
	# 7 stale hint text
	game = await open_level(40)
	game.request_hint()
	game.request_move(PuzzleEngine.dir_from_char(game.level.solution[0]))
	await wait(0.3)
	check(game._tip.text == game.level.tip, "no 'Thinking...' without a search")
	# 6 long history in a dead position
	var s := PuzzleSession.new(LevelManager.get_level(18))
	var rng := RandomNumberGenerator.new()
	rng.seed = 5
	while s.history.size() < 1000: s.move(rng.randi() % 4)
	var t := Time.get_ticks_msec()
	var result := HintSystem.analyse(LevelSolver.new(s.engine), s.state, s.history.states())
	t = Time.get_ticks_msec() - t
	check(result.undo > 0 and t < 3000, "1000 lost moves analysed in %d ms" % t)
	for n in result.undo - 1: s.undo()
	check(HintSystem.analyse(LevelSolver.new(s.engine), s.state, []).status == LevelSolver.Status.UNSOLVABLE, "one undo less is not enough")
	s.undo()
	check(HintSystem.analyse(LevelSolver.new(s.engine), s.state, []).status == LevelSolver.Status.SOLVED, "undo count is exact")
	# 11 keys behind a popup, 12 separate sessions
	game = await open_level(10)
	await play(game.level.solution.left(4))
	await tap("Pause", 0.2)
	var key := InputEventKey.new()
	key.keycode = KEY_LEFT
	key.pressed = true
	get_viewport().push_input(key, true)
	check(game.session.state.moves == 4, "keys are ignored behind a popup")
	GameManager.play_daily("2026-12-24")
	await wait(0.6)
	await play(GameManager.current.level.solution.left(1))
	game = await open_level(10)
	check(game.session.state.moves == 4, "daily does not erase the unfinished level")
	# 5 double share
	var info := {"kind": "level", "id": 1, "moves": 3, "stars": 3, "completed": true, "date": ""}
	if DisplayServer.get_name() != "headless":
		GameManager.share_result(info)
		await GameManager.share_result(info)
		await wait(0.8)
		check(OS.low_processor_usage_mode, "power saving survives a double share")
	# 8 midnight on the daily screen
	DailyPuzzleManager.now_override = 1798156799
	GameManager.go("DailyPuzzle")
	await wait(0.6)
	DailyPuzzleManager.now_override += 2
	await wait(1.8)
	check(GameManager.current._today == "2026-12-25", "daily screen rolls over at midnight UTC")
	GameManager.go("DailyPuzzle", {"challenge": {"date": "2027-03-01", "moves": 5}})
	await wait(0.6)
	await tap("PLAY")
	check(GameManager.current.args.beat == 0 and GameManager.current.args.date == "2026-12-25", "unpublished challenge is ignored")


func tour() -> void:
	check(screen_is("MainMenu"), "splash leads to the menu")
	await shot("02_menu")
	await tap("PLAY")
	check(screen_is("Game"), "PLAY opens the level")
	await shot("03_level1")
	await play("RR")
	await tap("Undo")
	check(GameManager.current.session.state.moves == 1, "undo")
	await tap("Restart")
	check(GameManager.current.session.state.moves == 0, "restart")
	await play("RRR")
	await wait(2.6)
	await shot("04_complete")
	await tap("Share", 1.0)
	check(FileAccess.file_exists("user://share/one_block_result.png") or GameManager.share.last_saved_path != "", "share card saved")
	if out and GameManager.share.last_saved_path: DirAccess.copy_absolute(ProjectSettings.globalize_path(GameManager.share.last_saved_path), out + "/share_level.png")
	await tap("Next level", 0.8)
	check(GameManager.current.level.id == 2, "next level")
	for id in range(2, 61): SaveManager.record_level(id, LevelManager.get_level(id).par_moves + id % 7, 1 + id % 3)
	for item: Array in [[7, "garden"], [18, "garden"], [20, "garden"], [30, "ice"], [40, "ice"], [49, "space"], [53, "space"], [58, "space"], [60, "space"]]:
		GameManager.play_level(item[0])
		await wait(0.6)
		await shot("10_level_%d" % item[0])
	# door + hint on level 58
	GameManager.play_level(58)
	await wait(0.5)
	var solution: String = GameManager.current.level.solution
	await play(solution.left(18))
	await tap("Hint", 1.2)
	check(GameManager.current.board.has_hint(), "hint shown")
	await shot("11_hint")
	await play(solution.substr(18, 1))
	# dead position
	GameManager.play_level(3)
	await wait(0.5)
	await play("RDL")
	var game: Screen = GameManager.current
	await tap("Hint", 1.0)
	check(game._tip.text.contains("can't be solved") and game._tip.text.contains("Undo 1 move"), "dead position is reported with the way back")
	await shot("11b_dead")
	# resume after leaving
	var path: String = game.path
	await tap("Pause")
	await shot("12_pause")
	await tap("Direction buttons", 0.3)
	await tap("Main menu")
	check(screen_is("MainMenu"), "pause -> menu")
	GameManager.play_level(3)
	await wait(0.5)
	check(GameManager.current.path == path, "unfinished level is resumed")
	await shot("13_dpad")
	await tap("Restart")
	await tap("Down", 0.3)
	check(GameManager.current.session.state.moves == 1, "d-pad moves")
	await tap("Pause")
	await tap("Direction buttons", 0.3)
	GameManager.back()
	await wait(0.2)
	check(get_tree().get_nodes_in_group("popups").is_empty() and screen_is("Game"), "back closes the popup")
	await tap("Pause")
	await tap("Levels")
	check(screen_is("LevelSelect"), "pause -> levels")
	await shot("14_levels")
	await tap("Back")
	check(screen_is("WorldSelect"), "levels -> worlds")
	await shot("15_worlds")
	await tap("World Ice")
	await tap("Level 24")
	check(GameManager.current.level.id == 24, "level tile opens level 24")
	GameManager.back()
	await wait(0.2)
	await tap("Main menu")
	await tap("DAILY PUZZLE", 0.7)
	check(screen_is("DailyPuzzle"), "daily opens")
	await shot("16_daily")
	await tap("PLAY")
	await shot("17_daily_game")
	await play(GameManager.current.level.solution)
	await wait(2.6)
	await shot("18_daily_done")
	await tap("Share", 1.0)
	if out and GameManager.share.last_saved_path: DirAccess.copy_absolute(ProjectSettings.globalize_path(GameManager.share.last_saved_path), out + "/share_daily.png")
	await tap("Continue", 0.8)
	check(DailyPuzzleManager.streak() == 1, "streak starts")
	await shot("19_daily_after")
	await tap("Back")
	await tap("Wardrobe")
	await tap("Coral")
	await tap("Crown")
	check(CosmeticsManager.skin() == "coral" and CosmeticsManager.accessory() == "crown", "looks can be changed")
	await shot("20_wardrobe")
	await tap("Back")
	await tap("Statistics")
	await shot("21_stats")
	await tap("Back")
	await tap("Settings")
	await shot("22_settings")
	await tap("Music", 0.3)
	check(not SaveManager.setting("music"), "music toggle")
	await tap("Credits & licences")
	await shot("23_credits")
	await tap("Close")
	await tap("Reset progress")
	await tap("Keep my progress")
	check(LevelManager.completed_count() == 60, "progress kept")
	await tap("Reset progress")
	await tap("Erase everything")
	check(LevelManager.completed_count() == 0, "progress erased")
	await tap("Back")
	check(screen_is("MainMenu"), "back in the menu")
