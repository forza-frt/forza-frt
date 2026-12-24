class_name UI
extends RefCounted
## Small builders shared by all screens.


static func label(text: String, size := 28, color := AppTheme.INK, weight := 500, align := HORIZONTAL_ALIGNMENT_CENTER) -> Label:
	var l := Label.new()
	l.text = text
	l.horizontal_alignment = align
	l.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	l.add_theme_font_override("font", AppTheme.font(weight))
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", color)
	return l


static func paragraph(text: String, size := 26, color := AppTheme.MUTED, align := HORIZONTAL_ALIGNMENT_CENTER) -> Label:
	var l := label(text, size, color, 500, align)
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	return l


static func vbox(gap := 20, children: Array = []) -> VBoxContainer:
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", gap)
	for c: Node in children: v.add_child(c)
	return v


static func hbox(gap := 16, children: Array = []) -> HBoxContainer:
	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", gap)
	for c: Node in children: h.add_child(c)
	return h


static func expand(c: Control, vertical := false) -> Control:
	if vertical: c.size_flags_vertical = Control.SIZE_EXPAND_FILL
	else: c.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	return c


static func spacer(height := 0) -> Control:
	var c := Control.new()
	c.mouse_filter = Control.MOUSE_FILTER_IGNORE
	if height > 0: c.custom_minimum_size.y = height
	else: c.size_flags_vertical = Control.SIZE_EXPAND_FILL
	return c


static func panel(child: Control, color := Color.WHITE, padding := 28, radius := AppTheme.RADIUS) -> PanelContainer:
	var p := PanelContainer.new()
	p.add_theme_stylebox_override("panel", AppTheme.card(color, radius, padding))
	p.mouse_filter = Control.MOUSE_FILTER_PASS
	p.add_child(child)
	return p


static func image(texture: Texture2D, size: Vector2, tint := Color.WHITE) -> TextureRect:
	var t := TextureRect.new()
	t.texture = texture
	t.custom_minimum_size = size
	t.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	t.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	t.modulate = tint
	t.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return t


static func stars(count: int, size := 32.0, gap := 4) -> HBoxContainer:
	var h := hbox(gap)
	h.alignment = BoxContainer.ALIGNMENT_CENTER
	h.mouse_filter = Control.MOUSE_FILTER_IGNORE
	for i in 3:
		h.add_child(image(load("res://assets/ui/star_%s.png" % ("full" if i < count else "empty")), Vector2(size, size)))
	return h


static func progress(value: float, color: Color, height := 16) -> ProgressBar:
	var p := ProgressBar.new()
	p.max_value = 1.0
	p.step = 0.001
	p.value = value
	p.show_percentage = false
	p.custom_minimum_size.y = height
	p.mouse_filter = Control.MOUSE_FILTER_IGNORE
	for part: Array in [["background", Color(AppTheme.INK, 0.10)], ["fill", color]]:
		var s := StyleBoxFlat.new()
		s.bg_color = part[1]
		@warning_ignore("integer_division")
		s.set_corner_radius_all(height / 2)
		p.add_theme_stylebox_override(part[0], s)
	return p


static func clear(node: Node) -> void:
	for c in node.get_children():
		node.remove_child(c)
		c.queue_free()
