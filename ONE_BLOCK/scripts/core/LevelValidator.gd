class_name LevelValidator
extends RefCounted
## Structural checks + solvability proof for a single level.

const MAX_FLOOR := 63   ## LevelSolver packs cells into 6 bits
const MAX_BLOCKS := 8


static func validate(level: LevelData, solve: bool = true) -> Dictionary:
	var report := {"id": level.id, "world": level.world, "name": level.title, "errors": [] as Array[String],
		"optimal": 0, "nodes": 0, "msec": 0, "pushes": 0, "solution": ""}
	var errors: Array[String] = report.errors
	if not level.parse_error.is_empty():
		errors.append(level.parse_error)
		return report
	_check_structure(level, errors)
	if not errors.is_empty():
		return report
	var engine := PuzzleEngine.new(level)
	_check_reachability(level, engine, errors)
	var start := engine.initial_state()
	if engine.is_solved(start.blocks): errors.append("already solved at start")
	# The shipped reference solution must work in the real engine.
	var played := replay(engine, level.solution)
	report.pushes = played.pushes
	if not played.legal: errors.append("reference solution contains an illegal move")
	elif not played.solved: errors.append("reference solution does not solve the level")
	elif level.solution.length() != level.par_moves: errors.append("par_moves differs from reference solution length")
	for mechanic in level.mechanics:
		if not played.used.has(mechanic): errors.append("mechanic '%s' is not used by the solution" % mechanic)
	if level.three_star_moves < level.par_moves or level.two_star_moves <= level.three_star_moves:
		errors.append("star thresholds are inconsistent")
	if solve:
		var solver := LevelSolver.new(engine)
		if solver.is_deadlocked(start): errors.append("a block starts in a dead cell")
		var t := Time.get_ticks_msec()
		var path := solver.solve(start, 3000000)
		report.msec = Time.get_ticks_msec() - t
		report.nodes = solver.nodes
		report.solution = path
		report.optimal = path.length()
		if solver.status != LevelSolver.Status.SOLVED:
			errors.append("solver: " + str(LevelSolver.Status.keys()[solver.status]))
		elif path.length() != level.par_moves:
			errors.append("solver optimum %d differs from par %d" % [path.length(), level.par_moves])
		elif not replay(engine, path).solved:
			errors.append("solver path fails in the engine")
	return report


## Plays a move string through the real engine.
static func replay(engine: PuzzleEngine, path: String) -> Dictionary:
	var state := engine.initial_state()
	var out := {"legal": true, "solved": false, "pushes": 0, "used": {}, "state": state}
	for c in path:
		var r := engine.move(state, PuzzleEngine.dir_from_char(c))
		if r == null:
			out.legal = false
			return out
		if r.block >= 0: out.pushes += 1
		if r.player_warp or r.block_warp: out.used["portal"] = true
		if r.switched_on: out.used["switch"] = true
		for path_cells: PackedInt32Array in [r.player_path, r.block_path]:
			for cell in path_cells:
				if engine.grid.door_group[cell] >= 0: out.used["door"] = true
				if engine.grid.ice[cell]: out.used["ice"] = true
		state = r.state
	out.state = state
	out.solved = engine.is_solved(state.blocks)
	return out


static func _check_structure(level: LevelData, errors: Array[String]) -> void:
	var solid := {}
	for w in level.walls: solid[w] = true
	var inside := func(v: Vector2i) -> bool:
		return v.x >= 0 and v.y >= 0 and v.x < level.width and v.y < level.height
	var entities := {}
	var check := func(v: Vector2i, what: String, occupied: Dictionary) -> void:
		if not inside.call(v): errors.append("%s outside the board at %s" % [what, v])
		if solid.has(v): errors.append("%s inside a wall at %s" % [what, v])
		if occupied.has(v): errors.append("%s overlaps %s at %s" % [what, occupied[v], v])
		occupied[v] = what
	check.call(level.player, "player", entities)
	var balance := {}
	var last_colors: Array[int] = []
	for b in level.blocks:
		check.call(b.position, "block", entities)
		if b.color < 0:
			errors.append("unknown block color")
			continue
		if b.color != LevelData.STONE: balance[b.color] = balance.get(b.color, 0) + 1
		if last_colors.has(b.color) and last_colors.back() != b.color: errors.append("blocks must be grouped by color")
		last_colors.append(b.color)
	var tiles := {}
	for t in level.targets:
		check.call(t.position, "target", tiles)
		if t.color < 0 or t.color == LevelData.STONE: errors.append("invalid target color")
		else: balance[t.color] = balance.get(t.color, 0) - 1
	for c: int in balance:
		if balance[c] != 0: errors.append("%s: block and target counts differ" % LevelData.COLORS[c])
	if level.targets.is_empty(): errors.append("no targets")
	if level.blocks.size() > MAX_BLOCKS: errors.append("too many blocks")
	for c in level.ice: check.call(c, "ice", tiles)
	for p in level.portals:
		check.call(p.a, "portal", tiles)
		check.call(p.b, "portal", tiles)
	var switch_groups := {}
	var door_groups := {}
	for s in level.switches:
		check.call(s.position, "switch", tiles)
		switch_groups[s.group] = true
	for d in level.doors:
		check.call(d.position, "door", tiles)
		door_groups[d.group] = true
	if switch_groups.keys().any(func(g: int) -> bool: return not door_groups.has(g)): errors.append("switch without door")
	if door_groups.keys().any(func(g: int) -> bool: return not switch_groups.has(g)): errors.append("door without switch")


static func _check_reachability(level: LevelData, engine: PuzzleEngine, errors: Array[String]) -> void:
	var grid := engine.grid
	if grid.floor_cells.size() > MAX_FLOOR: errors.append("board has too many floor cells")
	for c in grid.floor_cells:
		var p := grid.pos(c)
		if p.x == 0 or p.y == 0 or p.x == level.width - 1 or p.y == level.height - 1:
			errors.append("board is not enclosed at %s" % p)
	var positions: Array = level.targets.map(func(t: Dictionary) -> Vector2i: return t.position)
	positions.append_array(level.switches.map(func(s: Dictionary) -> Vector2i: return s.position))
	for v: Vector2i in positions:
		if grid.solid[grid.cell(v)]: errors.append("unreachable tile at %s" % v)
