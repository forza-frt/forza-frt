extends Node
## Lays every screen out at several device shapes (with notch insets) and reports controls
## that leave the safe area. godot --headless --path . res://tests/layouts.tscn


func _ready() -> void:
	SaveManager.path = "user://layout_save.json"
	SaveManager.reset_progress()
	for id in range(1, 61): SaveManager.record_level(id, 20, 2)
	SaveManager.data.settings.dpad = true
	GameManager.main = null
	var bad := 0
	var checked := 0
	# width x height in viewport units after "expand" stretching, with (l, t, r, b) insets
	var shapes := {"iPhone SE 16:9": [Vector2i(720, 1280), Vector4.ZERO], "iPhone 16 Pro": [Vector2i(720, 1565), Vector4(0, 105, 0, 61)],
		"Android 20:9": [Vector2i(720, 1600), Vector4(0, 60, 0, 40)], "Fold inner 1:1.1": [Vector2i(1164, 1280), Vector4(0, 40, 0, 30)], "iPad 3:4": [Vector2i(960, 1280), Vector4(0, 24, 0, 20)]}
	for shape: String in shapes:
		var vp := SubViewport.new()
		vp.size = shapes[shape][0]
		add_child(vp)
		var insets: Vector4 = shapes[shape][1]
		GameManager.safe_override = insets
		var area := Rect2(insets.x, insets.y, vp.size.x - insets.x - insets.z, vp.size.y - insets.y - insets.w)
		var cases: Array = [["MainMenu", {}], ["WorldSelect", {}], ["LevelSelect", {"world": "space"}], ["DailyPuzzle", {}], ["Statistics", {}], ["Settings", {}], ["Wardrobe", {}],
			["Game", {"kind": "daily", "date": "2026-12-24"}]]
		for id: int in [1, 20, 44, 58, 60]: cases.append(["Game", {"kind": "level", "id": id}])
		for c: Array in cases:
			var s: Screen = load("res://scenes/%s.tscn" % c[0]).instantiate()
			s.theme = AppTheme.theme()
			s.setup(c[1])
			vp.add_child(s)
			for n in 3: await get_tree().process_frame
			var problems := _outside(s, area)
			if s.get("board") is BoardView:
				var cell_px: float = s.board.cell * s.board._root.scale.x
				if cell_px < 58: problems.append("cells only %d wide" % cell_px)
			checked += 1
			if problems:
				bad += 1
				print("FAIL %s / %s %s: %s" % [shape, c[0], c[1], problems.slice(0, 4)])
			s.free()
		vp.free()
	print("%d layouts, %d with problems" % [checked, bad])
	get_tree().quit(1 if bad else 0)


func _outside(node: Node, area: Rect2) -> Array[String]:
	var out: Array[String] = []
	for c in node.get_children():
		if c is ScrollContainer:
			if c.get_child(0).get_combined_minimum_size().x > c.size.x + 1: out.append("scroll content too wide")
			continue
		if c is PlayerController or not (c is CanvasItem and c.visible): continue
		if (c is Label or c is BaseButton or c is PanelContainer) and not area.grow(1.0).encloses(c.get_global_rect()):
			out.append("%s '%s' %s" % [c.get_class(), c.get("text"), c.get_global_rect()])
		out.append_array(_outside(c, area))
	return out
