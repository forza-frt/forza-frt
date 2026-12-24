class_name Screen
extends Control
## Base class of all screens: safe-area aware, width-limited column plus a header helper.

const MAX_WIDTH := 640.0

var args: Dictionary = {}
var column: VBoxContainer
var _margins: MarginContainer


## Called by GameManager before the screen enters the tree.
func setup(p_args: Dictionary) -> void:
	args = p_args


func background() -> String:
	return "menu"


func music() -> String:
	return "menu"


## Android back button / Esc. Screens override this to go to their parent.
func go_back() -> void:
	GameManager.go("MainMenu")


## The app came back to the foreground (possibly on another day).
func resumed() -> void:
	pass


func _ready() -> void:
	set_anchors_preset(PRESET_FULL_RECT)
	mouse_filter = MOUSE_FILTER_IGNORE
	_margins = MarginContainer.new()
	_margins.set_anchors_preset(PRESET_FULL_RECT)
	_margins.mouse_filter = MOUSE_FILTER_IGNORE
	add_child(_margins)
	column = UI.vbox(20)
	column.mouse_filter = MOUSE_FILTER_IGNORE
	_margins.add_child(column)
	resized.connect(_layout)
	_layout()
	build()


func build() -> void:
	pass


func _layout() -> void:
	var safe := GameManager.safe_margins(get_viewport_rect().size)
	var side := maxf(36.0, (get_viewport_rect().size.x - MAX_WIDTH) / 2.0)
	_margins.add_theme_constant_override("margin_left", int(maxf(side, safe.x + 16)))
	_margins.add_theme_constant_override("margin_right", int(maxf(side, safe.z + 16)))
	_margins.add_theme_constant_override("margin_top", int(safe.y + 28))
	_margins.add_theme_constant_override("margin_bottom", int(safe.w + 28))


func header(title: String, right: Control = null) -> void:
	var h := UI.hbox(12)
	h.add_child(TactileButton.make_icon("back", "Back", go_back, Color.WHITE, 96))
	h.add_child(UI.expand(UI.label(title, 40, AppTheme.INK, 600)))
	if right == null:
		right = Control.new()
	right.custom_minimum_size.x = maxf(right.custom_minimum_size.x, 96)
	h.add_child(right)
	column.add_child(h)


func scroll_column(gap := 20) -> VBoxContainer:
	var s := ScrollContainer.new()
	s.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	s.vertical_scroll_mode = ScrollContainer.SCROLL_MODE_SHOW_NEVER
	s.scroll_deadzone = 16
	column.add_child(UI.expand(s, true))
	# Inner margin keeps card shadows from being clipped by the scroll area.
	var m := MarginContainer.new()
	m.size_flags_horizontal = SIZE_EXPAND_FILL
	m.size_flags_vertical = SIZE_EXPAND_FILL
	for side: String in ["left", "right", "top", "bottom"]:
		m.add_theme_constant_override("margin_" + side, 14)
	m.mouse_filter = MOUSE_FILTER_PASS
	s.add_child(m)
	var v := UI.vbox(gap)
	v.mouse_filter = MOUSE_FILTER_PASS
	m.add_child(v)
	return v
