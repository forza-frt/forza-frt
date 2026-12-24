class_name LevelComplete
extends Control
## Celebration overlay shown on top of the solved board.

signal next_pressed
signal replay_pressed

var info: Dictionary = {}


func _ready() -> void:
	set_anchors_preset(PRESET_FULL_RECT)
	z_index = 90
	var dim := ColorRect.new()
	dim.color = Color(0.16, 0.13, 0.17, 0.0)
	dim.set_anchors_preset(PRESET_FULL_RECT)
	add_child(dim)
	create_tween().tween_property(dim, "color:a", 0.34, 0.25)
	_confetti()
	var center := CenterContainer.new()
	center.set_anchors_preset(PRESET_FULL_RECT)
	add_child(center)
	var body := UI.vbox(16)
	body.custom_minimum_size.x = 500
	var card := UI.panel(body, AppTheme.BG, 36, 44)
	center.add_child(card)

	body.add_child(UI.label(["Solved!", "Great work!", "Perfect!"][info.stars - 1], 54, AppTheme.INK, 700))
	var stars := UI.hbox(8)
	stars.alignment = BoxContainer.ALIGNMENT_CENTER
	for i in 3:
		var s := UI.image(load("res://assets/ui/star_empty.png"), Vector2(120, 120) if i == 1 else Vector2(100, 100))
		s.pivot_offset = s.custom_minimum_size / 2.0
		stars.add_child(s)
		if i < info.stars: _pop_star(s, i)
	body.add_child(stars)
	var numbers := UI.hbox(14)
	numbers.add_child(UI.expand(_number("Moves", info.moves)))
	numbers.add_child(UI.expand(_number("Best", info.best)))
	body.add_child(numbers)
	var note := _note()
	if note: body.add_child(UI.paragraph(note, 26, AppTheme.INK))
	for item: Dictionary in info.unlocks.slice(0, 2):
		body.add_child(_unlock(item))
	if info.unlocks.size() > 2:
		body.add_child(UI.label("+%d more in the wardrobe" % (info.unlocks.size() - 2), 24, AppTheme.MUTED))
	body.add_child(TactileButton.make("Continue" if info.kind == "daily" else ("Finish" if info.id >= LevelManager.LEVEL_COUNT else "Next level"),
		AppTheme.YELLOW, func() -> void: next_pressed.emit(), "next", 100, 36))
	body.add_child(UI.hbox(14, [
		UI.expand(TactileButton.make("Replay", AppTheme.WHITE, func() -> void: replay_pressed.emit(), "restart", 88, 28)),
		UI.expand(TactileButton.make("Share", AppTheme.WHITE, func() -> void: GameManager.share_result(info), "share", 88, 28))]))

	card.modulate.a = 0.0
	await get_tree().process_frame
	card.pivot_offset = card.size / 2.0
	card.scale = Vector2.ONE * 0.85
	var t := create_tween().set_parallel()
	t.tween_property(card, "modulate:a", 1.0, 0.18)
	t.tween_property(card, "scale", Vector2.ONE, 0.32).set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)
	if not info.unlocks.is_empty(): get_tree().create_timer(1.2).timeout.connect(AudioManager.play.bind("unlock"))


func _note() -> String:
	if info.beat > 0:
		return "Challenge beaten!" if info.moves <= info.beat else "Challenge was %d moves - so close!" % info.beat
	if info.kind == "daily":
		return "Daily streak: %d" % DailyPuzzleManager.streak()
	if info.stars == 3: return ""
	var level := LevelManager.get_level(info.id)
	return "Three stars: %d moves or fewer" % level.three_star_moves


func _number(caption: String, value: int) -> Control:
	return UI.panel(UI.vbox(-4, [UI.label(str(value), 44, AppTheme.INK, 600), UI.label(caption, 24, AppTheme.MUTED)]), AppTheme.WHITE, 12, 24)


func _unlock(item: Dictionary) -> Control:
	return UI.panel(UI.hbox(12, [UI.image(AppTheme.icon("hanger"), Vector2(38, 38), AppTheme.INK),
		UI.expand(UI.label("New look: %s" % item.name, 26, AppTheme.INK, 600, HORIZONTAL_ALIGNMENT_LEFT))]), AppTheme.YELLOW.lerp(AppTheme.WHITE, 0.45), 14, 22)


func _pop_star(star: TextureRect, index: int) -> void:
	var t := star.create_tween()
	t.tween_interval(0.35 + index * 0.24)
	t.tween_callback(func() -> void:
		star.texture = load("res://assets/ui/star_full.png")
		star.scale = Vector2.ONE * 0.4
		AudioManager.play("star", [1.0, 1.122, 1.26][index])
		AudioManager.haptic(15))
	t.tween_property(star, "scale", Vector2.ONE, 0.3).set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)


func _confetti() -> void:
	var width := get_viewport_rect().size.x
	for color: String in ["blue", "green", "yellow", "red", "purple"]:
		var p := CPUParticles2D.new()
		p.texture = load("res://assets/ui/confetti_%s.png" % color)
		p.position = Vector2(width / 2.0, -30)
		p.emission_shape = CPUParticles2D.EMISSION_SHAPE_RECTANGLE
		p.emission_rect_extents = Vector2(width / 2.0, 10)
		p.amount = 14
		p.lifetime = 3.2
		p.explosiveness = 0.75
		p.one_shot = true
		p.direction = Vector2.DOWN
		p.spread = 35.0
		p.gravity = Vector2(0, 230)
		p.initial_velocity_min = 90.0
		p.initial_velocity_max = 330.0
		p.angular_velocity_min = -260.0
		p.angular_velocity_max = 260.0
		p.angle_max = 360.0
		p.scale_amount_min = 0.6
		p.scale_amount_max = 1.0
		add_child(p)
		p.emitting = true
