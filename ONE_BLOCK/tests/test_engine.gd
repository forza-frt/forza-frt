extends TestCase


func _session(rows: Array[String]) -> PuzzleSession:
	return PuzzleSession.new(level(rows))


func _play(s: PuzzleSession, moves: String) -> bool:
	for c in moves:
		if s.move(PuzzleEngine.dir_from_char(c)) == null: return false
	return true


func _player(s: PuzzleSession) -> Vector2i:
	return s.engine.grid.pos(s.state.player)


func _block(s: PuzzleSession, i := 0) -> Vector2i:
	return s.engine.grid.pos(s.state.blocks[i])


func test_moves_in_all_directions() -> void:
	var s := _session(["#####", "#...#", "#.@.#", "#...#", "#Bb.#", "#####"])
	for d in 4:
		s.restart()
		check(s.move(d) != null, "direction %d is free" % d)
		equal(_player(s), Vector2i(2, 2) + GridManager.DIRS[d], "moved")
		equal(s.state.moves, 1, "counted")


func test_walls_stop_player() -> void:
	var s := _session(["####", "#@.#", "#Bb#", "####"])
	check(s.move(0) == null and s.move(3) == null, "walls block")
	equal(s.state.moves, 0, "blocked moves are not counted")
	check(not s.history.can_undo(), "blocked moves are not in history")


func test_push_one_block() -> void:
	var s := _session(["#######", "#@B..b#", "#######"])
	check(_play(s, "R"), "push")
	equal(_player(s), Vector2i(2, 1), "player follows")
	equal(_block(s), Vector2i(3, 1), "block moved")


func test_cannot_push_two_blocks_or_into_wall() -> void:
	var s := _session(["#######", "#@BG.b#", "#..g..#", "#######"])
	check(s.move(1) == null, "two blocks in a row do not move")
	s = _session(["####", "#@B#", "#b.#", "####"])
	check(s.move(1) == null, "block against wall does not move")


func test_only_matching_color_wins() -> void:
	var s := _session(["#######", "#@Bg..#", "#.G..b#", "#######"])
	check(_play(s, "R"), "push blue on green")
	check(not s.is_solved(), "wrong color does not count")


func test_win_is_detected_and_locks_input() -> void:
	var s := _session(["######", "#@B.b#", "######"])
	s.move(1)
	check(not s.is_solved(), "not yet")
	var r := s.move(1)
	check(r.solved and r.placed and s.is_solved(), "solved")
	check(s.move(3) == null, "no moves after the end")


func test_all_blocks_required() -> void:
	var s := _session(["######", "#@Bb.#", "#.G.g#", "######"])
	s.move(1)
	check(not s.is_solved(), "second block missing")
	check(_play(s, "LDRR") and s.is_solved(), "both home")


func test_ice_slides_block_and_player() -> void:
	var s := _session(["########", "#@B~~~.#", "#b.....#", "########"])
	s.move(1)
	equal(_block(s), Vector2i(6, 1), "block leaves the ice and stops")
	equal(_player(s), Vector2i(2, 1), "player stands where the block was")
	s.move(1)
	equal(_player(s), Vector2i(5, 1), "player slides and stops against the block without pushing")
	equal(_block(s), Vector2i(6, 1), "block untouched")


func test_ice_stops_at_wall() -> void:
	var s := _session(["######", "#@~~~#", "#Bb..#", "######"])
	s.move(1)
	equal(_player(s), Vector2i(4, 1), "stops on last ice cell")


func test_portal_moves_player_and_block() -> void:
	var s := _session(["#########", "#@B1#1..#", "#b..#...#", "#########"])
	s.move(1)
	equal(_block(s), Vector2i(5, 1), "block comes out of the partner")
	var r := s.move(1)
	equal(_player(s), Vector2i(5, 1), "player follows through")
	equal(_block(s), Vector2i(6, 1), "block on the exit is pushed on")
	check(r.player_warp, "teleport reported")


func test_portal_blocked_exit() -> void:
	var s := _session(["#######", "#@B1#1#", "#b..#.#", "#######"])
	s.move(1)
	check(s.move(1) == null, "exit block against a wall: portal is closed")


func test_hold_switch_door() -> void:
	var s := _session(["########", "#Sq.Q..#", "#@..#Bb#", "########"])
	check(_play(s, "RR") and s.engine.is_group_open(s.state.player, s.state.blocks, s.state.latches, 0) == false, "closed at first")
	s = _session(["########", "#@Sq#..#", "#...Q..#", "#...#Bb#", "########"])
	check(_play(s, "DRR"), "walk to the door")
	check(s.move(1) == null, "closed door blocks")
	check(_play(s, "LLU"), "back")
	var r := s.move(1)
	check(r.switched_on and r.opened_groups == [0], "weight opens the door")
	check(_play(s, "DRR"), "door can be entered")
	s = _session(["######", "#.q@.#", "##Q###", "#.Bb.#", "######"])
	r = s.move(3)
	check(r.switched_on, "player is a weight too")
	r = s.move(3)
	check(r.switched_off and r.closed_groups == [0], "door closes when released")


func test_latch_stays_on() -> void:
	var s := _session(["######", "#@k..#", "###K##", "#.Bb.#", "######"])
	s.move(1)
	s.move(1)
	check(s.state.latches == 1, "latched")
	check(s.move(2) != null, "door open after leaving the button")


func test_undo_restores_everything() -> void:
	for spec: Array in [["garden", 18], ["ice", 39], ["space", 58], ["space", 60]]:
		var l := LevelData.from_file("res://levels/%s/level_%02d.json" % spec)
		var s := PuzzleSession.new(l)
		var snapshots: Array[PuzzleState] = [s.state.copy()]
		for c in l.solution:
			s.move(PuzzleEngine.dir_from_char(c))
			snapshots.append(s.state.copy())
		check(s.is_solved(), "solution works")
		while s.history.can_undo():
			snapshots.pop_back()
			s.undo()
			check(s.state.same_position(snapshots.back()) and s.state.moves == snapshots.back().moves, "undo of level %d restores the full state" % l.id)
		equal(snapshots.size(), 1, "back at the start")
		check(not s.undo(), "nothing left to undo")


func test_restart() -> void:
	var l := LevelData.from_file("res://levels/space/level_53.json")
	var s := PuzzleSession.new(l)
	var start := s.state.copy()
	_play(s, l.solution.left(9))
	s.restart()
	check(s.state.same_position(start) and s.state.moves == 0 and not s.history.can_undo(), "restart is a clean start")


func test_random_walk_invariants() -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = 7
	for id in range(1, 61):
		var l: LevelData = LevelManager.get_level(id)
		var s := PuzzleSession.new(l)
		for n in 150:
			var r := s.move(rng.randi() % 4)
			if r == null:
				if s.is_solved(): s.restart()
				continue
			var used := {s.state.player: true}
			for b in s.state.blocks:
				check(not used.has(b), "level %d: no overlaps" % id)
				used[b] = true
			for c: int in used: check(s.engine.grid.solid[c] == 0, "level %d: nothing inside walls" % id)
			var end: int = r.player_path[-1]
			equal(end, s.state.player, "path ends at the player")
			if r.block >= 0: equal(r.block_path[-1], s.state.blocks[r.block], "path ends at the block")
