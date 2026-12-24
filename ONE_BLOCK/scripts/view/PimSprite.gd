class_name PimSprite
extends Node2D
## Layered character sprite (body, accessory, eyes, mouth). Origin = centre of the cube.
## `cell` is the edge length of a grid cell in pixels.

var cell := 96.0: set = set_cell
var _body := Sprite2D.new()
var _accessory := Sprite2D.new()
var _eyes := Sprite2D.new()
var _mouth := Sprite2D.new()
var _face := Node2D.new()
var _rig := Node2D.new()
var _blink_in := 2.5
var _happy := false
var _dark_skin := true
var _squash: Tween


func _init() -> void:
	add_child(_rig)
	_rig.add_child(_body)
	_rig.add_child(_accessory)
	_rig.add_child(_face)
	_face.add_child(_eyes)
	_face.add_child(_mouth)
	for s: Sprite2D in [_body, _accessory, _eyes, _mouth]:
		s.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
		s.centered = false


func _ready() -> void:
	if _body.texture == null: dress(CosmeticsManager.skin(), CosmeticsManager.accessory())


func dress(skin: String, accessory: String) -> void:
	_body.texture = load("res://assets/characters/body_%s.png" % skin)
	_accessory.texture = null if accessory == "none" else load("res://assets/characters/acc_%s.png" % accessory)
	_dark_skin = skin in ["midnight", "cocoa"]
	_mouth.texture = load("res://assets/characters/mouth_smile.png")
	_set_eyes("open")
	set_cell(cell)


func set_cell(value: float) -> void:
	cell = value
	var k := value / 192.0
	# Canvas is 100x140 units, rendered 192 px wide; the cube centre sits at (50, 90).
	for s: Sprite2D in [_body, _accessory, _eyes, _mouth]:
		s.scale = Vector2(k, k)
		s.position = Vector2(-0.5, -0.9) * value


func look(dir: Vector2) -> void:
	create_tween().tween_property(_face, "position", dir * cell * 0.06, 0.08)


func celebrate() -> void:
	_happy = true
	_set_eyes("happy")
	_mouth.texture = load("res://assets/characters/mouth_open.png")
	var t := create_tween().set_loops(3)
	t.tween_property(_rig, "position:y", -cell * 0.3, 0.16).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_OUT)
	t.tween_property(_rig, "position:y", 0.0, 0.16).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_IN)


func calm() -> void:
	_happy = false
	_rig.position = Vector2.ZERO
	_mouth.texture = load("res://assets/characters/mouth_smile.png")
	_set_eyes("open")


## Little squash in the direction of travel, or a nudge against an obstacle.
func hop(dir: Vector2, duration: float) -> void:
	if _squash: _squash.kill()
	var stretch := Vector2(1.06, 0.95) if dir.x != 0 else Vector2(0.95, 1.06)
	_rig.scale = Vector2.ONE
	_rig.position = Vector2.ZERO
	_squash = create_tween()
	_squash.tween_property(_rig, "scale", stretch, duration * 0.4)
	_squash.tween_property(_rig, "scale", Vector2.ONE, duration * 0.6)


func bump(dir: Vector2) -> void:
	if _squash: _squash.kill()
	_rig.scale = Vector2.ONE
	_squash = create_tween()
	_squash.tween_property(_rig, "position", dir * cell * 0.09, 0.05)
	_squash.tween_property(_rig, "position", Vector2.ZERO, 0.09)


func _process(delta: float) -> void:
	if _happy: return
	_blink_in -= delta
	if _blink_in > 0.0: return
	_blink_in = randf_range(2.2, 4.8)
	_set_eyes("blink")
	get_tree().create_timer(0.12).timeout.connect(func() -> void:
		if is_instance_valid(self) and not _happy: _set_eyes("open"))


func _set_eyes(kind: String) -> void:
	_eyes.texture = load("res://assets/characters/eyes_%s.png" % kind)
	_eyes.modulate = Color.WHITE if kind == "open" or _dark_skin else AppTheme.INK
	_mouth.modulate = Color.WHITE if _dark_skin else AppTheme.INK
