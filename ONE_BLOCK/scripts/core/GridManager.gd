class_name GridManager
extends RefCounted
## Static topology of a level: which cells exist, what they are, and their neighbours.
## Never changes while playing; everything dynamic lives in PuzzleState.

const DIRS: Array[Vector2i] = [Vector2i.UP, Vector2i.RIGHT, Vector2i.DOWN, Vector2i.LEFT]
const DIR_CHARS := "URDL"

var width: int
var height: int
var size: int
var neighbour: PackedInt32Array   ## [cell * 4 + dir] -> cell, or -1 for wall / outside
var solid: PackedByteArray        ## 1 = wall or unreachable outside
var ice: PackedByteArray
var portal: PackedInt32Array      ## partner cell or -1
var target_color: PackedInt32Array ## colour index or -1
var door_group: PackedInt32Array  ## group or -1
var latch_bit: PackedInt32Array   ## bit mask of the latch switch on the cell, 0 if none
var switch_index: PackedInt32Array ## index into switches or -1
var floor_cells: PackedInt32Array
var floor_index: PackedInt32Array ## compact index used for solver keys, -1 for solid
var targets: PackedInt32Array
var switches: Array[Dictionary] = [] ## {cell, group, latch, bit}
var groups: Array[int] = []


func _init(level: LevelData) -> void:
	width = level.width
	height = level.height
	size = width * height
	solid.resize(size)
	ice.resize(size)
	portal.resize(size); portal.fill(-1)
	target_color.resize(size); target_color.fill(-1)
	door_group.resize(size); door_group.fill(-1)
	latch_bit.resize(size)
	switch_index.resize(size); switch_index.fill(-1)
	floor_index.resize(size); floor_index.fill(-1)
	neighbour.resize(size * 4); neighbour.fill(-1)
	for w in level.walls:
		if inside(w): solid[cell(w)] = 1
	for c in level.ice:
		if inside(c): ice[cell(c)] = 1
	for p in level.portals:
		if inside(p.a) and inside(p.b):
			portal[cell(p.a)] = cell(p.b)
			portal[cell(p.b)] = cell(p.a)
	for t in level.targets:
		if inside(t.position):
			target_color[cell(t.position)] = t.color
			targets.append(cell(t.position))
	for d in level.doors:
		if inside(d.position): door_group[cell(d.position)] = d.group
		if not groups.has(d.group): groups.append(d.group)
	var bits := 0
	for s in level.switches:
		if not inside(s.position): continue
		var c := cell(s.position)
		var bit := 0
		if s.latch:
			bit = 1 << bits
			bits += 1
		latch_bit[c] = bit
		switch_index[c] = switches.size()
		switches.append({"cell": c, "group": s.group, "latch": s.latch, "bit": bit})
		if not groups.has(s.group): groups.append(s.group)
	_mark_outside(level)
	for c in size:
		if solid[c]: continue
		floor_index[c] = floor_cells.size()
		floor_cells.append(c)
	for c in floor_cells:
		for d in 4:
			var n := pos(c) + DIRS[d]
			if inside(n) and not solid[cell(n)]:
				neighbour[c * 4 + d] = cell(n)


## Anything that cannot be reached from the player, a block or a portal is outside the board.
func _mark_outside(level: LevelData) -> void:
	var seen := {}
	var queue: Array[Vector2i] = [level.player]
	for b in level.blocks:
		queue.append(b.position)
	while not queue.is_empty():
		var v: Vector2i = queue.pop_back()
		if not inside(v) or solid[cell(v)] or seen.has(v): continue
		seen[v] = true
		for d in DIRS: queue.append(v + d)
		if portal[cell(v)] >= 0: queue.append(pos(portal[cell(v)]))
	for c in size:
		if not solid[c] and not seen.has(pos(c)): solid[c] = 1


func inside(v: Vector2i) -> bool:
	return v.x >= 0 and v.y >= 0 and v.x < width and v.y < height


func cell(v: Vector2i) -> int:
	return v.y * width + v.x


func pos(c: int) -> Vector2i:
	@warning_ignore("integer_division")
	return Vector2i(c % width, c / width)
