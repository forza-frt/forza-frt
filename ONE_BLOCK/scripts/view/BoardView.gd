class_name BoardView
extends Control
## Draws a level and animates MoveResults. Knows nothing about rules, input or progress.

const MAX_CELL := 104.0
const STEP_TIME := 0.115
const SLIDE_TIME := 0.062
const DOOR_TIME := 0.18

var engine: PuzzleEngine
var state: PuzzleState
var cell := 96.0
var animated := true
var _root := Node2D.new()
var _pim: PimSprite
var _blocks: Array[BlockController] = []
var _targets := {}      # cell -> Sprite2D
var _switches := {}     # switch index -> Sprite2D
var _doors := {}        # cell -> [left, right, is_open]
var _door_tweens := {}  # cell -> Tween
var _swirls: Array[Sprite2D] = []
var _hint := Node2D.new()
var _bounds := Rect2i()
var _tween: Tween
var _world := "garden"


func _init() -> void:
	mouse_filter = MOUSE_FILTER_IGNORE
	add_child(_root)
	resized.connect(_fit)


func show_level(p_engine: PuzzleEngine, p_state: PuzzleState) -> void:
	engine = p_engine
	state = p_state
	_world = engine.level.world if engine.level.world != "daily" else _daily_theme()
	_build()
	_fit()
	sync(state, false)


func theme_name() -> String:
	return _world


func _daily_theme() -> String:
	if engine.level.mechanics.has("ice"): return "ice"
	return "garden" if engine.level.mechanics.is_empty() else "space"


# --- construction -------------------------------------------------------------

func _build() -> void:
	for c in _root.get_children():
		_root.remove_child(c)
		if c != _hint: c.queue_free()
	_blocks.clear(); _targets.clear(); _switches.clear(); _doors.clear(); _swirls.clear(); _door_tweens.clear()
	var g := engine.grid
	_bounds = Rect2i(g.pos(g.floor_cells[0]), Vector2i.ONE)
	for w in engine.level.walls: _bounds = _bounds.merge(Rect2i(w, Vector2i.ONE))
	cell = 96.0
	var plate := _Plate.new()
	for w in engine.level.walls: plate.cells.append(w)
	for c in g.floor_cells: plate.cells.append(g.pos(c))
	plate.cell = cell
	plate.color = {"ice": Color("D3E3F0"), "space": Color("F6F2FC")}.get(_world, Color("FFFDF8"))
	_root.add_child(plate)
	for c in g.floor_cells:
		var p := g.pos(c)
		if g.ice[c]: _tile("tiles/ice", p)
		else: _tile("tiles/%s_floor_%s" % [_world, "a" if (p.x + p.y) % 2 == 0 else "b"], p)
		if g.target_color[c] >= 0:
			_targets[c] = _tile("tiles/target_" + LevelData.COLORS[g.target_color[c]], p)
		if g.door_group[c] >= 0:
			_tile("tiles/door_%d_frame" % g.door_group[c], p)
			_doors[c] = [_tile("tiles/door_%d_left" % g.door_group[c], p), _tile("tiles/door_%d_right" % g.door_group[c], p), false]
	for i in engine.level.portals.size():
		var portal := engine.level.portals[i]
		for p: Vector2i in [portal.a, portal.b]:
			_tile("tiles/portal_%d" % (i % 2), p)
			_swirls.append(_tile("tiles/portal_swirl_%d" % (i % 2), p))
	for i in g.switches.size():
		_switches[i] = _tile("tiles/switch_%d_off" % g.switches[i].group, g.pos(g.switches[i].cell))
	for w in engine.level.walls:
		var variant: int = [0, 0, 1, 0, 2, 0, 0, 1][(w.x * 5 + w.y * 11 + engine.level.id) % 8]
		var s := _tile("tiles/%s_wall_%d" % [_world, variant], w)
		s.z_index = w.y * 2 + 1
	for i in engine.block_colors.size():
		var b := BlockController.new()
		b.setup(engine.block_colors[i], cell)
		_root.add_child(b)
		_blocks.append(b)
	_pim = PimSprite.new()
	_root.add_child(_pim)
	_pim.set_cell(cell)
	_hint.z_index = 60
	_root.add_child(_hint)


func _tile(texture: String, p: Vector2i) -> Sprite2D:
	var s := Sprite2D.new()
	s.texture = load("res://assets/%s.png" % texture)
	s.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	s.scale = Vector2.ONE * cell / 192.0
	s.position = _at(p)
	_root.add_child(s)
	return s


func _at(p: Vector2i) -> Vector2:
	return (Vector2(p) + Vector2(0.5, 0.5)) * cell


## The board is built at 96 px per cell and scaled as a whole to fit any screen.
func _fit() -> void:
	if engine == null or size.x <= 0: return
	var board := Vector2(_bounds.size) * cell
	var pad := 16.0
	var k := minf(MAX_CELL / cell, minf((size.x - pad) / board.x, (size.y - pad * 2) / board.y))
	_root.scale = Vector2.ONE * maxf(k, 0.05)
	_root.position = size / 2.0 - (Vector2(_bounds.position) * cell + board / 2.0) * _root.scale


func _process(delta: float) -> void:
	for s in _swirls: s.rotation += delta * 1.6


# --- state -> view --------------------------------------------------------------

func is_animating() -> bool:
	return _tween != null and _tween.is_running()


## Jumps (or glides, for undo) to a state without playing move effects.
func sync(p_state: PuzzleState, glide := true) -> void:
	state = p_state
	if _tween: _tween.kill()
	clear_hint()
	var g := engine.grid
	_pim.calm()
	_pim.scale = Vector2.ONE
	if glide and animated:
		_tween = create_tween().set_parallel()
		_tween.tween_property(_pim, "position", _at(g.pos(state.player)), 0.1)
	else:
		_pim.position = _at(g.pos(state.player))
	for i in _blocks.size():
		var to := _at(g.pos(state.blocks[i]))
		_blocks[i].scale = Vector2.ONE
		if glide and animated: _tween.tween_property(_blocks[i], "position", to, 0.1)
		else: _blocks[i].position = to
	_refresh(false)


## Animates one move; `done` fires when everything has settled.
func play(result: MoveResult, done: Callable) -> void:
	if _tween: _tween.kill()
	var g := engine.grid
	var from := state
	state = result.state
	_advance_hint(result.direction)
	var dir := Vector2(GridManager.DIRS[result.direction])
	_pim.look(dir)
	# Snap leftovers from an interrupted glide.
	_pim.position = _at(g.pos(from.player))
	for i in _blocks.size(): _blocks[i].position = _at(g.pos(from.blocks[i]))
	_pim.z_index = 40
	_tween = create_tween().set_parallel()
	_pim.hop(dir, STEP_TIME)
	var t_player := _animate_path(_pim, from.player, result.player_path)
	var t_block := 0.0
	if result.block >= 0:
		var b := _blocks[result.block]
		b.position = _at(g.pos(from.blocks[result.block]))
		b.z_index = 39
		t_block = _animate_path(b, from.blocks[result.block], result.block_path)
	_tween.chain().tween_callback(func() -> void:
		_refresh(true)
		done.call())
	# Plates and doors react as soon as the first cell is reached.
	get_tree().create_timer(minf(maxf(t_player, t_block), STEP_TIME) * 0.9).timeout.connect(func() -> void:
		if is_inside_tree() and state == result.state: _refresh_mechanics(true))


func _animate_path(node: Node2D, from: int, path: PackedInt32Array) -> float:
	var g := engine.grid
	var t := 0.0
	var previous := from
	for i in path.size():
		var c := path[i]
		var warp := i > 0 and g.portal[previous] == c
		if warp:
			_tween.tween_property(node, "scale", Vector2.ONE * 0.15, 0.09).set_delay(t)
			_tween.tween_property(node, "position", _at(g.pos(c)), 0.0).set_delay(t + 0.09)
			_tween.tween_property(node, "scale", Vector2.ONE, 0.14).set_delay(t + 0.1).set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)
			t += 0.24
		else:
			var d := STEP_TIME if i == 0 else SLIDE_TIME
			var tw := _tween.tween_property(node, "position", _at(g.pos(c)), d).set_delay(t)
			if path.size() == 1: tw.set_trans(Tween.TRANS_SINE).set_ease(Tween.EASE_IN_OUT)
			t += d
		previous = c
	return t


func bump(dir: int) -> void:
	_pim.look(Vector2(GridManager.DIRS[dir]))
	_pim.bump(Vector2(GridManager.DIRS[dir]))


func celebrate() -> void:
	clear_hint()
	_pim.celebrate()


func _refresh(with_effects: bool) -> void:
	var g := engine.grid
	_pim.z_index = g.pos(state.player).y * 2 + 2
	var filled := {}
	for i in _blocks.size():
		var c := state.blocks[i]
		_blocks[i].z_index = g.pos(c).y * 2 + 1
		var home := engine.block_colors[i] != LevelData.STONE and g.target_color[c] == engine.block_colors[i]
		_blocks[i].set_home(home, with_effects)
		if home: filled[c] = true
	for c: int in _targets:
		var name := LevelData.COLORS[g.target_color[c]]
		_targets[c].texture = load("res://assets/tiles/target_%s%s.png" % [name, "_done" if filled.has(c) else ""])
	_refresh_mechanics(with_effects)


func _refresh_mechanics(with_effects: bool) -> void:
	var g := engine.grid
	for i: int in _switches:
		_switches[i].texture = load("res://assets/tiles/switch_%d_%s.png" % [g.switches[i].group, "on" if engine.is_switch_active(state, i) else "off"])
	for c: int in _doors:
		var open := engine.is_door_open(state, c)
		var door: Array = _doors[c]
		if door[2] == open and with_effects: continue
		if _door_tweens.has(c): _door_tweens[c].kill()
		_door_tweens.erase(c)
		if with_effects and animated: _door_tweens[c] = create_tween().set_parallel()
		door[2] = open
		var shift := cell * 0.36 if open else 0.0
		var base := _at(g.pos(c))
		for side in 2:
			var s: Sprite2D = door[side]
			var sign := -1.0 if side == 0 else 1.0
			var squeeze := 0.3 if open else 1.0
			var k := cell / 192.0
			var to := base + Vector2(sign * shift * 0.42, 0)
			# Doors fold towards their frame so they never cover the neighbours.
			if with_effects and animated:
				var t: Tween = _door_tweens[c]
				t.tween_property(s, "position", to, DOOR_TIME)
				t.tween_property(s, "scale:x", k * squeeze, DOOR_TIME)
			else:
				s.position = to
				s.scale.x = k * squeeze


# --- hint trail -------------------------------------------------------------------

var _trail := ""


## Shows arrows for the given moves (up to and including the next push).
func show_hint(path: String) -> void:
	clear_hint()
	_trail = path
	var s := state
	for i in path.length():
		var d := PuzzleEngine.dir_from_char(path[i])
		var r := engine.move(s, d)
		if r == null: break
		var arrow := Sprite2D.new()
		arrow.texture = load("res://assets/ui/hint_arrow.png")
		arrow.scale = Vector2.ONE * cell / 192.0 * (1.0 if r.block >= 0 else 0.72)
		arrow.position = _at(engine.grid.pos(s.player)) + Vector2(GridManager.DIRS[d]) * cell * 0.5
		arrow.rotation = d * PI / 2.0
		arrow.modulate = Color(1, 1, 1, 0.0)
		_hint.add_child(arrow)
		create_tween().tween_property(arrow, "modulate:a", 1.0 if i == 0 or r.block >= 0 else 0.75, 0.15).set_delay(i * 0.06)
		s = r.state
	if _hint.get_child_count() > 0: _pulse(_hint.get_child(0))


func clear_hint() -> void:
	_trail = ""
	UI.clear(_hint)


func has_hint() -> bool:
	return not _trail.is_empty()


func _advance_hint(dir: int) -> void:
	if _trail.is_empty(): return
	if PuzzleEngine.dir_from_char(_trail[0]) != dir or _hint.get_child_count() <= 1:
		clear_hint()
		return
	_trail = _trail.substr(1)
	var first := _hint.get_child(0)
	_hint.remove_child(first)
	first.queue_free()
	_pulse(_hint.get_child(0))


func _pulse(arrow: Node2D) -> void:
	arrow.modulate.a = 1.0
	var base := arrow.scale
	var t := arrow.create_tween().set_loops()
	t.tween_property(arrow, "scale", base * 1.2, 0.35).set_trans(Tween.TRANS_SINE)
	t.tween_property(arrow, "scale", base, 0.35).set_trans(Tween.TRANS_SINE)


## Soft white island under the whole board.
class _Plate extends Node2D:
	var cells: Array[Vector2i] = []
	var cell := 96.0
	var color := Color.WHITE

	func _draw() -> void:
		var s := StyleBoxFlat.new()
		s.set_corner_radius_all(30)
		s.bg_color = Color(0.36, 0.29, 0.24, 0.07)
		for c in cells: draw_style_box(s, Rect2(Vector2(c) * cell - Vector2(9, 3), Vector2(cell + 18, cell + 20)))
		s.bg_color = color
		for c in cells: draw_style_box(s, Rect2(Vector2(c) * cell - Vector2(9, 9), Vector2(cell + 18, cell + 18)))
