class_name HintSystem
extends Node
## Runs the exact solver from the current position on a worker thread.
## Emits only moves the engine accepts; if there is no solution it says so and reports how
## many undos lead back to a solvable position.

signal finished(result: Dictionary)
## {status: LevelSolver.Status, path: String (moves up to and including the next push), undo: int}

const MAX_NODES := 600000
const MAX_MSEC := 6000

var _task := -1
var _solver: LevelSolver
var _token := 0


func is_busy() -> bool:
	return _task >= 0


func request(level: LevelData, state: PuzzleState, history: Array[PuzzleState] = []) -> void:
	cancel()
	_token += 1
	_solver = LevelSolver.new(PuzzleEngine.new(level))
	var past: Array[PuzzleState] = []
	for s in history: past.append(s.copy())
	_task = WorkerThreadPool.add_task(_work.bind(_solver, state.copy(), past, _token), true, "hint")


func cancel() -> void:
	_token += 1
	if _task < 0: return
	_solver.cancel = true
	WorkerThreadPool.wait_for_task_completion(_task)
	_task = -1


func _exit_tree() -> void:
	cancel()


## Synchronous core, also used directly by the tests.
static func analyse(solver: LevelSolver, state: PuzzleState, history: Array[PuzzleState]) -> Dictionary:
	var solution := solver.solve(state, MAX_NODES, MAX_MSEC)
	var result := {"status": solver.status, "path": "", "undo": 0}
	if solver.status == LevelSolver.Status.SOLVED:
		var engine := solver.engine
		var s := state
		for c in solution:
			var r := engine.move(s, PuzzleEngine.dir_from_char(c))
			if r == null: break
			result.path += c
			s = r.state
			if r.block >= 0: break
	elif solver.status == LevelSolver.Status.UNSOLVABLE:
		for i in range(history.size() - 1, -1, -1):
			solver.solve(history[i], MAX_NODES, MAX_MSEC)
			if solver.status == LevelSolver.Status.SOLVED:
				result.undo = history.size() - i
				break
			if solver.status != LevelSolver.Status.UNSOLVABLE: break
	return result


func _work(solver: LevelSolver, state: PuzzleState, history: Array[PuzzleState], token: int) -> void:
	_deliver.call_deferred(analyse(solver, state, history), token)


func _deliver(result: Dictionary, token: int) -> void:
	if token != _token: return
	WorkerThreadPool.wait_for_task_completion(_task)
	_task = -1
	finished.emit(result)
