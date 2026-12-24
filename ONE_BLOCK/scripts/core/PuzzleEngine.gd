class_name PuzzleEngine
extends RefCounted
## Rules of ONE BLOCK. Pure logic: no nodes, no globals. The game, the hint system, the
## solver and the validator all go through simulate(), so the rules exist exactly once.
##
## Rules in short
##  - A step is blocked by walls, closed doors and blocks that cannot move.
##  - One block is pushed at a time.
##  - Ice: whatever lands on ice keeps sliding until it leaves the ice or hits something.
##    A sliding player never pushes.
##  - Portals: entering a pad moves you to its partner, momentum ends there. If a block
##    rests on the partner it is pushed onward; if it cannot move the step is blocked.
##  - Hold switches are active while covered, latch switches forever once pressed.
##    A door is open while every switch of its group is active, or while occupied.

var level: LevelData
var grid: GridManager
var block_colors: PackedInt32Array = []

# Output registers of simulate(); avoids allocations inside the solver's hot loop.
var out_player: int
var out_block: int
var out_block_cell: int
var out_latches: int
var _record := false
var _p_path: PackedInt32Array = []
var _b_path: PackedInt32Array = []
var _p_warp := false
var _b_warp := false


func _init(p_level: LevelData) -> void:
	level = p_level
	grid = GridManager.new(level)
	for b in level.blocks:
		block_colors.append(b.color)


func initial_state() -> PuzzleState:
	var s := PuzzleState.new()
	s.player = grid.cell(level.player)
	for b in level.blocks:
		s.blocks.append(grid.cell(b.position))
	s.latches = _touch_latches(s.player, s.blocks, 0)
	return s


## Applies a move and returns its description, or null when the move is illegal.
func move(state: PuzzleState, dir: int) -> MoveResult:
	_record = true
	_p_path = PackedInt32Array()
	_b_path = PackedInt32Array()
	_p_warp = false
	_b_warp = false
	var ok := simulate(state.player, state.blocks, state.latches, dir)
	_record = false
	if not ok:
		return null
	var next := state.copy()
	next.player = out_player
	next.latches = out_latches
	next.moves += 1
	var r := MoveResult.new()
	r.direction = dir
	r.block = out_block
	if out_block >= 0:
		var from := state.blocks[out_block]
		next.blocks[out_block] = out_block_cell
		var color := block_colors[out_block]
		r.placed = grid.target_color[out_block_cell] == color
		r.unplaced = grid.target_color[from] == color and not r.placed
	r.state = next
	r.player_path = _p_path
	r.block_path = _b_path
	r.player_warp = _p_warp
	r.block_warp = _b_warp
	for i in grid.switches.size():
		var was := is_switch_active(state, i)
		var now := is_switch_active(next, i)
		r.switched_on = r.switched_on or (now and not was)
		r.switched_off = r.switched_off or (was and not now)
	for g in grid.groups:
		var was_open := is_group_open(state.player, state.blocks, state.latches, g)
		var now_open := is_group_open(next.player, next.blocks, next.latches, g)
		if now_open and not was_open: r.opened_groups.append(g)
		if was_open and not now_open: r.closed_groups.append(g)
	r.solved = is_solved(next.blocks)
	return r


## Core transition. Returns false if illegal, otherwise fills the out_* registers.
func simulate(player: int, blocks: PackedInt32Array, latches: int, dir: int) -> bool:
	var g := grid
	var n := g.neighbour[player * 4 + dir]
	if n < 0:
		return false
	var b := blocks.find(n)
	if b < 0 and _door_closed(n, player, blocks, latches):
		return false
	var dest := n
	var warped := false
	if b < 0 and g.portal[n] >= 0:
		dest = g.portal[n]
		warped = true
		b = blocks.find(dest)
	var block_to := -1
	if b >= 0:
		block_to = _travel(dest, dir, player, player, blocks, latches)
		if block_to < 0:
			return false
	out_block = b
	out_block_cell = block_to
	if _record:
		if warped:
			_p_path.append(n)
			_p_warp = true
		_p_path.append(dest)
	# The player slides on after the block has settled.
	if not warped and g.ice[dest]:
		var after := blocks
		if b >= 0:
			after = blocks.duplicate()
			after[b] = block_to
		dest = _slide(dest, dir, -1, player, blocks, after, latches, false)
	out_player = dest
	out_latches = latches | g.latch_bit[dest]
	if b >= 0:
		out_latches |= g.latch_bit[block_to]
	return true


## Moves a block one step from `from`, including portal and ice. -1 if it cannot move.
func _travel(from: int, dir: int, avoid: int, door_player: int, blocks: PackedInt32Array, latches: int) -> int:
	var g := grid
	var n := g.neighbour[from * 4 + dir]
	if n < 0 or n == avoid or blocks.has(n) or _door_closed(n, door_player, blocks, latches):
		return -1
	var q := g.portal[n]
	if q >= 0:
		if q == avoid or blocks.has(q):
			return -1
		if _record:
			_b_path.append(n)
			_b_path.append(q)
			_b_warp = true
		return q
	if _record:
		_b_path.append(n)
	if g.ice[n]:
		return _slide(n, dir, avoid, door_player, blocks, blocks, latches, true)
	return n


func _slide(start: int, dir: int, avoid: int, door_player: int, door_blocks: PackedInt32Array, obstacles: PackedInt32Array, latches: int, is_block: bool) -> int:
	var g := grid
	var c := start
	while g.ice[c]:
		var n := g.neighbour[c * 4 + dir]
		if n < 0 or n == avoid or obstacles.has(n) or _door_closed(n, door_player, door_blocks, latches):
			break
		var q := g.portal[n]
		if q >= 0:
			if q == avoid or obstacles.has(q):
				break
			if _record:
				if is_block:
					_b_path.append(n); _b_path.append(q); _b_warp = true
				else:
					_p_path.append(n); _p_path.append(q); _p_warp = true
			return q
		c = n
		if _record:
			if is_block: _b_path.append(n)
			else: _p_path.append(n)
	return c


func _door_closed(c: int, player: int, blocks: PackedInt32Array, latches: int) -> bool:
	var group := grid.door_group[c]
	return group >= 0 and not is_group_open(player, blocks, latches, group)


func is_group_open(player: int, blocks: PackedInt32Array, latches: int, group: int) -> bool:
	for s in grid.switches:
		if s.group != group: continue
		if s.latch:
			if not (latches & int(s.bit)): return false
		elif s.cell != player and not blocks.has(s.cell):
			return false
	return true


func is_switch_active(state: PuzzleState, index: int) -> bool:
	var s := grid.switches[index]
	if s.latch:
		return (state.latches & int(s.bit)) != 0
	return s.cell == state.player or state.blocks.has(s.cell)


## Visual door state: a released door stays open while something stands in it.
func is_door_open(state: PuzzleState, c: int) -> bool:
	return c == state.player or state.blocks.has(c) \
		or is_group_open(state.player, state.blocks, state.latches, grid.door_group[c])


func is_solved(blocks: PackedInt32Array) -> bool:
	var g := grid
	var matched := 0
	for i in blocks.size():
		if block_colors[i] != LevelData.STONE and g.target_color[blocks[i]] == block_colors[i]:
			matched += 1
	return matched == g.targets.size()


func _touch_latches(player: int, blocks: PackedInt32Array, latches: int) -> int:
	latches |= grid.latch_bit[player]
	for b in blocks: latches |= grid.latch_bit[b]
	return latches


static func dir_from_char(c: String) -> int:
	return GridManager.DIR_CHARS.find(c)
