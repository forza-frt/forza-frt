class_name MoveHistory
extends RefCounted
## Undo stack of complete puzzle states.

var _states: Array[PuzzleState] = []


func push(state: PuzzleState) -> void:
	_states.append(state.copy())


func pop() -> PuzzleState:
	return null if _states.is_empty() else _states.pop_back()


func can_undo() -> bool:
	return not _states.is_empty()


func size() -> int:
	return _states.size()


func states() -> Array[PuzzleState]:
	return _states


func clear() -> void:
	_states.clear()
