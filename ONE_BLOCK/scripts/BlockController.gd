class_name BlockController
extends Node2D
## View of one block: sprite, travel animation and the "home" pop when it is on its target.

var color: int
var cell: float
var _sprite := Sprite2D.new()
var _glow := Sprite2D.new()
var _home := false


func setup(p_color: int, p_cell: float) -> void:
	color = p_color
	cell = p_cell
	_glow.texture = load("res://assets/blocks/glow.png")
	_glow.scale = Vector2.ONE * cell / 192.0
	_glow.modulate.a = 0.0
	add_child(_glow)
	_sprite.texture = load("res://assets/blocks/block_%s.png" % LevelData.COLORS[color])
	_sprite.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	_sprite.scale = Vector2.ONE * cell / 192.0
	add_child(_sprite)


func set_home(home: bool, animated: bool) -> void:
	if home and not _home and animated:
		var base := Vector2.ONE * cell / 192.0
		var t := create_tween()
		t.tween_property(_sprite, "scale", base * 1.13, 0.09).set_trans(Tween.TRANS_SINE)
		t.tween_property(_sprite, "scale", base, 0.22).set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)
		_glow.scale = base * 0.9
		_glow.modulate = Color(1, 1, 1, 0.9)
		var g := create_tween().set_parallel()
		g.tween_property(_glow, "scale", base * 2.0, 0.4)
		g.tween_property(_glow, "modulate:a", 0.0, 0.4)
	_home = home
