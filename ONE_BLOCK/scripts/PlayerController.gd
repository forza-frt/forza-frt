class_name PlayerController
extends Control
## Turns touches, mouse drags and keys into grid directions. Covers the whole screen behind
## the buttons, so a swipe may start anywhere. Holding a drag keeps walking.

signal direction(dir: int)

const FIRST_STEP := 26.0   ## viewport units before a drag counts as a swipe
const NEXT_STEP := 58.0    ## further travel for each repeated step

const KEYS := {KEY_UP: 0, KEY_W: 0, KEY_RIGHT: 1, KEY_D: 1, KEY_DOWN: 2, KEY_S: 2, KEY_LEFT: 3, KEY_A: 3}

var enabled := true
var _origin := Vector2.ZERO
var _dragging := false
var _threshold := FIRST_STEP


func _gui_input(event: InputEvent) -> void:
	# Mouse events only: touches arrive as emulated mouse events, which ignores extra fingers.
	if event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT:
		_dragging = event.pressed
		_origin = event.position
		_threshold = FIRST_STEP
	elif event is InputEventMouseMotion and _dragging and enabled:
		var delta: Vector2 = event.position - _origin
		if maxf(absf(delta.x), absf(delta.y)) < _threshold: return
		# Ignore ambiguous diagonals until one axis clearly wins.
		if minf(absf(delta.x), absf(delta.y)) > 0.8 * maxf(absf(delta.x), absf(delta.y)): return
		_origin = event.position
		_threshold = NEXT_STEP
		direction.emit(from_vector(delta))


func _unhandled_key_input(event: InputEvent) -> void:
	if enabled and event.is_pressed() and KEYS.has(event.keycode) and get_tree().get_nodes_in_group("popups").is_empty():
		get_viewport().set_input_as_handled()
		direction.emit(KEYS[event.keycode])


static func from_vector(v: Vector2) -> int:
	if absf(v.x) > absf(v.y): return 1 if v.x > 0 else 3
	return 2 if v.y > 0 else 0
