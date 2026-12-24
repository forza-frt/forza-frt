class_name PuzzleState
extends RefCounted
## Complete dynamic state of a puzzle. Switches of the "hold" kind and all doors are
## derived from it (PuzzleEngine), so copying this object captures everything for Undo.

var player: int = 0
var blocks: PackedInt32Array = []  ## cell per block, order matches LevelData.blocks
var latches: int = 0               ## bit set of latch switches that were pressed
var moves: int = 0


func copy() -> PuzzleState:
	var s := PuzzleState.new()
	s.player = player
	s.blocks = blocks.duplicate()
	s.latches = latches
	s.moves = moves
	return s


func same_position(other: PuzzleState) -> bool:
	return player == other.player and blocks == other.blocks and latches == other.latches


func to_dict() -> Dictionary:
	return {"player": player, "blocks": Array(blocks), "latches": latches, "moves": moves}


static func from_dict(d: Dictionary) -> PuzzleState:
	var s := PuzzleState.new()
	s.player = int(d.player)
	for b: Variant in d.blocks: s.blocks.append(int(b))
	s.latches = int(d.latches)
	s.moves = int(d.moves)
	return s
