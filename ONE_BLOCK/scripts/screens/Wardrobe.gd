extends Screen

var _pim: PimSprite
var _list: VBoxContainer


func build() -> void:
	header("Wardrobe")
	var stage := Control.new()
	stage.custom_minimum_size.y = 330
	_pim = PimSprite.new()
	stage.add_child(_pim)
	_pim.set_cell(210)
	stage.resized.connect(func() -> void: _pim.position = Vector2(stage.size.x / 2.0, 205))
	column.add_child(stage)
	_list = scroll_column(18)
	_fill()


func _fill() -> void:
	UI.clear(_list)
	for section: Array in [["Color", "skin", CosmeticsManager.SKINS], ["Accessory", "accessory", CosmeticsManager.ACCESSORIES]]:
		_list.add_child(UI.label(section[0], 32, AppTheme.INK, 600, HORIZONTAL_ALIGNMENT_LEFT))
		var g := GridContainer.new()
		g.columns = 4
		g.mouse_filter = MOUSE_FILTER_PASS
		g.add_theme_constant_override("h_separation", 14)
		g.add_theme_constant_override("v_separation", 14)
		for item: Dictionary in section[2]: g.add_child(_cell(section[1], item))
		_list.add_child(g)


func _cell(slot: String, item: Dictionary) -> Control:
	var open := CosmeticsManager.is_unlocked(item)
	var chosen: bool = item.id == (CosmeticsManager.skin() if slot == "skin" else CosmeticsManager.accessory())
	var b := TactileButton.make("", AppTheme.BLUE.lerp(AppTheme.WHITE, 0.35) if chosen else (AppTheme.WHITE if open else AppTheme.LINE), func() -> void:
		if not open:
			GameManager.toast(CosmeticsManager.requirement_text(item))
			return
		CosmeticsManager.equip(slot, item.id)
		_pim.dress(CosmeticsManager.skin(), CosmeticsManager.accessory())
		_fill())
	b.custom_minimum_size = Vector2(0, 178)
	b.size_flags_horizontal = SIZE_EXPAND_FILL
	b.mouse_filter = MOUSE_FILTER_PASS
	b.accessibility_name = item.name + ("" if open else ", locked: " + CosmeticsManager.requirement_text(item))
	var picture: Control
	if slot == "skin": picture = UI.image(load("res://assets/characters/body_%s.png" % item.id), Vector2(80, 100))
	elif item.id == "none": picture = UI.image(AppTheme.icon("close"), Vector2(50, 100), AppTheme.MUTED)
	else: picture = UI.image(load("res://assets/characters/acc_%s.png" % item.id), Vector2(100, 140))
	if not open: picture.modulate.a = 0.4
	picture.set_anchors_and_offsets_preset(PRESET_FULL_RECT)
	picture.offset_bottom = -58 if open else -78
	if slot == "accessory" and item.id != "none":
		picture.offset_top = 14
		picture.offset_bottom = -30
	b.add_child(picture)
	var l := UI.label(item.name if open else CosmeticsManager.requirement_text(item), 22, AppTheme.INK)
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	l.mouse_filter = MOUSE_FILTER_IGNORE
	l.set_anchors_and_offsets_preset(PRESET_BOTTOM_WIDE)
	l.offset_top = -70
	l.offset_bottom = -14
	l.offset_left = 6
	l.offset_right = -6
	b.add_child(l)
	return b
