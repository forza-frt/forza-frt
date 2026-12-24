extends TestCase


func _solver(rows: Array[String]) -> LevelSolver:
	return LevelSolver.new(PuzzleEngine.new(level(rows)))


func test_finds_shortest() -> void:
	var s := _solver(["#######", "#@....#", "#..B..#", "#.....#", "#..b..#", "#######"])
	equal(s.solve(s.engine.initial_state()).length(), 4, "optimal length")


func test_reports_unsolvable_and_deadlock() -> void:
	var s := _solver(["######", "#B..@#", "#...b#", "######"])
	equal(s.solve(s.engine.initial_state()), "", "no path")
	equal(s.status, LevelSolver.Status.UNSOLVABLE, "says unsolvable")
	check(s.is_deadlocked(s.engine.initial_state()), "corner is a deadlock")


func test_respects_limit() -> void:
	var s := LevelSolver.new(PuzzleEngine.new(LevelManager.get_level(40)))
	s.solve(s.engine.initial_state(), 50)
	equal(s.status, LevelSolver.Status.LIMIT, "limit is reported, not faked")


func test_validator_rejects_broken_levels() -> void:
	var broken := {
		"count": ["######", "#@BBb#", "######"],
		"open": ["######", "#@B.b.", "######"],
		"unsolvable": ["######", "#B..@#", "#...b#", "######"],
		"plate": ["######", "#@Bbq#", "######"],
	}
	for name: String in broken:
		var rows: Array[String] = []
		rows.assign(broken[name])
		check(not LevelValidator.validate(level(rows)).errors.is_empty(), "rejects " + name)


## Following hints alone, from the start and from random positions, must finish the level.
func test_hints_are_legal_and_lead_to_the_goal() -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = 11
	for id: int in [3, 9, 15, 23, 28, 36, 43, 49, 54, 58, 60]:
		var l: LevelData = LevelManager.get_level(id)
		var s := PuzzleSession.new(l)
		for n in 6: s.move(rng.randi() % 4)
		var solver := LevelSolver.new(PuzzleEngine.new(l))
		var guard := 0
		while not s.is_solved() and guard < 200:
			guard += 1
			var hint := HintSystem.analyse(solver, s.state, s.history.states())
			if hint.status == LevelSolver.Status.UNSOLVABLE:
				check(hint.undo > 0, "level %d: tells how far to undo" % id)
				for n in hint.undo: s.undo()
				continue
			check(hint.path.length() > 0, "level %d: hint has moves" % id)
			for c: String in hint.path:
				check(s.move(PuzzleEngine.dir_from_char(c)) != null, "level %d: hint is legal" % id)
		check(s.is_solved(), "level %d solved by hints" % id)
