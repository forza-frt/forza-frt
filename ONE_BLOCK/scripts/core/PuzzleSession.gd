class_name PuzzleSession
extends RefCounted
## One play-through of a level: current state + history. Used by the Game screen and tests.

var level: LevelData
var engine: PuzzleEngine
var state: PuzzleState
var history := MoveHistory.new()


func _init(p_level: LevelData) -> void:
	level = p_level
	engine = PuzzleEngine.new(level)
	state = engine.initial_state()


func move(dir: int) -> MoveResult:
	if is_solved(): return null
	var result := engine.move(state, dir)
	if result:
		history.push(state)
		state = result.state
	return result


func undo() -> bool:
	var previous := history.pop()
	if previous == null: return false
	state = previous
	return true


func restart() -> void:
	history.clear()
	state = engine.initial_state()


func is_solved() -> bool:
	return engine.is_solved(state.blocks)
