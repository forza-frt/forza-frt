class_name AppTheme
extends RefCounted
## Design tokens and the shared Theme. Every screen takes colours, sizes and type from here.

const BG := Color("F8F0E2")
const INK := Color("29272B")
const MUTED := Color("756E66")   ## a touch darker than #817A72 for readable small text
const WHITE := Color.WHITE
const BLUE := Color("6AADE0")
const GREEN := Color("93C987")
const YELLOW := Color("F4C75D")
const RED := Color("E88787")
const PURPLE := Color("AA94D6")
const LINE := Color("EADFCB")
const RADIUS := 28

static var _fonts := {}
static var _theme: Theme


static func font(weight: int) -> Font:
	if not _fonts.has(weight):
		var f := FontVariation.new()
		f.base_font = load("res://assets/fonts/Fredoka.ttf")
		f.variation_opentype = {TextServerManager.get_primary_interface().name_to_tag("wght"): weight}
		_fonts[weight] = f
	return _fonts[weight]


static func theme() -> Theme:
	if _theme: return _theme
	var t := Theme.new()
	t.default_font = font(500)
	t.default_font_size = 28
	t.set_color("font_color", "Label", INK)
	t.set_stylebox("panel", "PanelContainer", card())
	t.set_stylebox("focus", "Button", focus())
	t.set_stylebox("scroll", "VScrollBar", StyleBoxEmpty.new())
	t.set_stylebox("grabber", "VScrollBar", StyleBoxEmpty.new())
	_theme = t
	return t


static func card(color: Color = WHITE, radius: int = RADIUS, padding: int = 28) -> StyleBoxFlat:
	var s := StyleBoxFlat.new()
	s.bg_color = color
	s.set_corner_radius_all(radius)
	s.corner_detail = 10
	s.set_content_margin_all(padding)
	s.shadow_color = Color(0.36, 0.29, 0.24, 0.10)
	s.shadow_size = 14
	s.shadow_offset = Vector2(0, 6)
	return s


## Button face with a thick lower lip, matching the block sprites.
static func button(color: Color, pressed: bool, radius: int = RADIUS) -> StyleBoxFlat:
	var s := StyleBoxFlat.new()
	s.bg_color = color.darkened(0.04) if pressed else color
	s.set_corner_radius_all(radius)
	s.corner_detail = 10
	s.border_color = color.lerp(Color("3A2C50"), 0.22)
	s.border_width_bottom = 3 if pressed else 8
	s.content_margin_left = 24
	s.content_margin_right = 24
	s.content_margin_top = 16 if pressed else 11
	s.content_margin_bottom = 13 if pressed else 18
	if pressed: s.expand_margin_top = -5
	return s


static func focus() -> StyleBoxFlat:
	var s := StyleBoxFlat.new()
	s.draw_center = false
	s.set_corner_radius_all(RADIUS)
	s.set_border_width_all(4)
	s.border_color = Color(INK, 0.45)
	s.set_expand_margin_all(4)
	return s


static func icon(name: String) -> Texture2D:
	return load("res://assets/ui/icon_%s.png" % name)


## Dark text on light fills, white text on dark fills.
static func text_on(color: Color) -> Color:
	return INK if color.get_luminance() > 0.35 else WHITE
