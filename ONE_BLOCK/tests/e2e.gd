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
