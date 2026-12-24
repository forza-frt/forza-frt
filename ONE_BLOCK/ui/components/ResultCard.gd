class_name ResultCard
extends Control
## 1080x1350 share image. Shows the starting board, never the solution.

const CARD_SIZE := Vector2i(1080, 1350)

var info: Dictionary


static func headline(i: Dictionary) -> String:
	if i.kind == "daily":
		return "ONE BLOCK Daily #%d %s %d moves" % [DailyPuzzleManager.day_number(i.date), "- solved in" if i.completed else "-", i.moves]
	return "ONE BLOCK Level %d - solved in %d moves" % [i.id, i.moves]


static func render(host: Node, i: Dictionary) -> Image:
	var vp := SubViewport.new()
	vp.size = CARD_SIZE
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	var card := ResultCard.new()
	card.info = i
	card.theme = AppTheme.theme()
	vp.add_child(card)
	host.add_child(vp)
	# In low-processor mode a static screen produces no frames, so frame_post_draw may never fire.
	OS.low_processor_usage_mode = false
	for n in 3: await host.get_tree().process_frame
	await RenderingServer.frame_post_draw
	var image := vp.get_texture().get_image()
	OS.low_processor_usage_mode = ProjectSettings.get_setting("application/run/low_processor_mode", true)
	vp.queue_free()
	return image


func _ready() -> void:
	size = CARD_SIZE
	var level := DailyPuzzleManager.get_puzzle(info.date) if info.kind == "daily" else LevelManager.get_level(info.id)
	var board := BoardView.new()
	var engine := PuzzleEngine.new(level)
	board.size = Vector2(900, 640)
	board.show_level(engine, engine.initial_state())
	var bg := UI.image(load("res://assets/backgrounds/%s.png" % board.theme_name()), Vector2(CARD_SIZE))
	bg.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_COVERED
	bg.size = CARD_SIZE
	add_child(bg)
	add_child(board)
	board.position = Vector2(90, 330)
	_place(UI.image(load("res://assets/ui/logo.png"), Vector2(420, 232)), Rect2(60, 40, 420, 232))
	var daily: bool = info.kind == "daily"
	_place(UI.label("Daily #%d" % DailyPuzzleManager.day_number(info.date) if daily else "Level %d" % info.id, 72, AppTheme.INK, 700, HORIZONTAL_ALIGNMENT_RIGHT), Rect2(480, 70, 540, 90))
	_place(UI.label(DailyPuzzleManager.pretty_date(info.date if daily else DailyPuzzleManager.today()), 42, AppTheme.MUTED, 500, HORIZONTAL_ALIGNMENT_RIGHT), Rect2(480, 165, 540, 60))
	var completed: bool = info.completed
	var row := UI.hbox(28)
	row.alignment = BoxContainer.ALIGNMENT_CENTER
	if completed: row.add_child(UI.stars(info.stars, 92, 6))
	row.add_child(UI.label("Solved in %d moves" % info.moves if completed else "Not solved yet", 56, AppTheme.INK, 600))
	_place(UI.panel(row, Color(AppTheme.WHITE, 0.94), 24, 44), Rect2(60, 1000, 960, 140))
	_place(UI.label("CAN YOU SOLVE IT?", 78, AppTheme.INK, 700), Rect2(60, 1175, 960, 110))


func _place(c: Control, rect: Rect2) -> void:
	add_child(c)
	c.position = rect.position
	c.size = rect.size
