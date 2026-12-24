class_name LevelSolver
extends RefCounted
## A* search over full game states, using PuzzleEngine.simulate() for transitions, so ice,
## portals, switches and doors are handled by definition. The heuristic (sum over blocks of
## the minimum number of pushes to a matching target on an otherwise empty board) never
## overestimates, therefore solutions are move-optimal.

enum Status { SOLVED, UNSOLVABLE, LIMIT, CANCELLED }

const INF := 1 << 20

var engine: PuzzleEngine
var status: Status = Status.LIMIT
var nodes: int = 0
var cancel := false  ## may be set from another thread
var _push_distance: Array[PackedInt32Array] = []  ## [colour][cell]


func _init(p_engine: PuzzleEngine) -> void:
	engine = p_engine
	for color in LevelData.COLORS.size():
		_push_distance.append(_compute_push_distance(color))


## Returns the shortest move string ("URDL" letters). Check `status` when it is empty.
func solve(start: PuzzleState, max_nodes: int = 400000, max_msec: int = 0) -> String:
	nodes = 0
	status = Status.LIMIT
	if engine.is_solved(start.blocks):
		status = Status.SOLVED
		return ""
	var deadline := Time.get_ticks_msec() + max_msec
	var h0 := _heuristic(start.blocks)
	if h0 >= INF:
		status = Status.UNSOLVABLE
		return ""
	var players := PackedInt32Array([start.player])
	var boards: Array[PackedInt32Array] = [start.blocks.duplicate()]
	var latches := PackedInt32Array([start.latches])
	var cost := PackedInt32Array([0])
	var parent := PackedInt32Array([-1])
	var via := PackedByteArray([0])
	var best := {_key(start.player, start.blocks, start.latches): 0}
	var buckets := {h0: PackedInt32Array([0])}
	var f := h0
	var f_max := h0
	while f <= f_max:
		if not buckets.has(f):
			f += 1
			continue
		var bucket: PackedInt32Array = buckets[f]
		buckets.erase(f)
		var i := 0
		while i < bucket.size():
			var id := bucket[i]
			i += 1
			var blocks := boards[id]
			var key := _key(players[id], blocks, latches[id])
			if best[key] != id: continue
			if engine.is_solved(blocks):
				status = Status.SOLVED
				return _path(id, parent, via)
			nodes += 1
			if nodes > max_nodes or cancel or (max_msec > 0 and nodes % 256 == 0 and Time.get_ticks_msec() > deadline):
				status = Status.CANCELLED if cancel else Status.LIMIT
				return ""
			for d in 4:
				if not engine.simulate(players[id], blocks, latches[id], d): continue
				var next := blocks
				if engine.out_block >= 0:
					if _push_distance[engine.block_colors[engine.out_block]][engine.out_block_cell] >= INF: continue
					next = blocks.duplicate()
					next[engine.out_block] = engine.out_block_cell
				var next_player := engine.out_player
				var next_latches := engine.out_latches
				var next_key := _key(next_player, next, next_latches)
				var g := cost[id] + 1
				var known: int = best.get(next_key, -1)
				if known >= 0 and cost[known] <= g: continue
				var nid := players.size()
				best[next_key] = nid
				players.append(next_player)
				boards.append(next)
				latches.append(next_latches)
				cost.append(g)
				parent.append(id)
				via.append(d)
				var h := _heuristic(next)
				if h == 0 and engine.is_solved(next) and g <= f:
					status = Status.SOLVED
					return _path(nid, parent, via)
				var nf := g + h
				f_max = maxi(f_max, nf)
				if nf <= f:
					bucket.append(nid)
				else:
					if not buckets.has(nf): buckets[nf] = PackedInt32Array()
					buckets[nf].append(nid)
		f += 1
	status = Status.UNSOLVABLE
	return ""


## True when some block can never reach a matching target again (cornered etc.).
func is_deadlocked(state: PuzzleState) -> bool:
	return _heuristic(state.blocks) >= INF


func dead_cells(color: int) -> PackedInt32Array:
	var out := PackedInt32Array()
	for c in engine.grid.floor_cells:
		if _push_distance[color][c] >= INF: out.append(c)
	return out


func _heuristic(blocks: PackedInt32Array) -> int:
	var sum := 0
	for i in blocks.size():
		var d := _push_distance[engine.block_colors[i]][blocks[i]]
		if d >= INF: return INF
		sum += d
	return sum


## Reverse BFS over "a lone block could be pushed from c to n" edges. Deliberately
## optimistic (doors open, a slide may stop on any ice cell) so it never prunes a real solution.
func _compute_push_distance(color: int) -> PackedInt32Array:
	var g := engine.grid
	var dist := PackedInt32Array()
	dist.resize(g.size)
	if color == LevelData.STONE:
		return dist
	dist.fill(INF)
	var reverse := {}
	for c in g.floor_cells:
		for d in 4:
			var behind := g.neighbour[c * 4 + (d + 2) % 4]
			if behind < 0 and g.portal[c] < 0: continue
			var n := g.neighbour[c * 4 + d]
			while n >= 0:
				var stop := n
				if g.portal[n] >= 0: stop = g.portal[n]
				if not reverse.has(stop): reverse[stop] = PackedInt32Array()
				reverse[stop].append(c)
				if stop != n or not g.ice[n]: break
				n = g.neighbour[n * 4 + d]
	var queue := PackedInt32Array()
	for t in g.targets:
		if g.target_color[t] == color:
			dist[t] = 0
			queue.append(t)
	var i := 0
	while i < queue.size():
		var c := queue[i]
		i += 1
		for p: int in reverse.get(c, PackedInt32Array()):
			if dist[p] >= INF:
				dist[p] = dist[c] + 1
				queue.append(p)
	return dist


## Packs a state into one integer; blocks of equal colour are interchangeable.
func _key(player: int, blocks: PackedInt32Array, latches: int) -> int:
	var index := engine.grid.floor_index
	var key := (latches << 6) | index[player]
	var colors := engine.block_colors
	var count := blocks.size()
	var i := 0
	while i < count:
		var j := i + 1
		while j < count and colors[j] == colors[i]: j += 1
		if j == i + 1:
			key = (key << 6) | index[blocks[i]]
		else:
			var group := blocks.slice(i, j)
			group.sort()
			for c in group: key = (key << 6) | index[c]
		i = j
	return key


func _path(id: int, parent: PackedInt32Array, via: PackedByteArray) -> String:
	var out := ""
	while parent[id] >= 0:
		out = GridManager.DIR_CHARS[via[id]] + out
		id = parent[id]
	return out
