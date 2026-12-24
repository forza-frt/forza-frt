class_name MoveResult
extends RefCounted
## What happened during one successful move; consumed by the view for animation.

var state: PuzzleState
var direction: int = 0
var player_path: PackedInt32Array = []  ## cells visited after the start cell
var player_warp: bool = false           ## path contains a teleport
var block: int = -1                     ## index of the pushed block, or -1
var block_path: PackedInt32Array = []
var block_warp: bool = false
var placed: bool = false                ## pushed block now rests on its matching target
var unplaced: bool = false
var switched_on: bool = false
var switched_off: bool = false
var opened_groups: Array[int] = []
var closed_groups: Array[int] = []
var solved: bool = false
