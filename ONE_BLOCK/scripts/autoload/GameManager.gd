extends Node
## Navigation, app-level services and cross-screen flows (hints, ads, sharing, deep links).

const FREE_HINTS_PER_DAY := 10

var ads: AdsService
var billing: BillingService
var share: ShareService
var main: Node  ## Main.tscn root; provides show_screen()
var current: Screen
var _sharing := false
var safe_override := Vector4(-1, 0, 0, 0)  ## tests: left, top, right, bottom in viewport units


func _ready() -> void:
	get_tree().set_auto_accept_quit(true)
	ads = AdsService.new()
	billing = BillingService.new()
	share = ShareService.new()
	billing.ownership_changed.connect(func(owned: bool) -> void:
		SaveManager.data.ads_removed = owned
		ads.ads_removed = owned
		SaveManager.save_game())
	billing.purchase_failed.connect(func(code: String) -> void:
		if code != "cancelled": toast("Purchase did not go through"))
	billing.purchase_pending.connect(func() -> void: toast("Purchase is waiting for approval"))
	ads.ads_removed = SaveManager.data.ads_removed
	for s: Node in [ads, billing, share]: add_child(s)


func go(screen: String, args: Dictionary = {}) -> void:
	if main: main.show_screen(screen, args)


func play_level(id: int) -> void:
	SaveManager.data.current_world = LevelManager.world_of(id).id
	go("Game", {"kind": "level", "id": id})


func play_daily(date: String) -> void:
	go("Game", {"kind": "daily", "date": date})


func toast(text: String) -> void:
	if main: main.toast(text)


func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_GO_BACK_REQUEST: back()
	elif what == NOTIFICATION_APPLICATION_RESUMED:
		if not check_launch_link() and current: current.resumed()


func check_launch_link() -> bool:
	var url := DeepLinkService.get_launch_url()
	if url.is_empty(): return false
	DeepLinkService.clear_launch_url()
	return open_link(url)


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("ui_cancel"): back()


func back() -> void:
	var popups := get_tree().get_nodes_in_group("popups")
	if not popups.is_empty():
		var top: GamePopup = popups.back()
		if top.dismissable: top.close()
	elif current:
		current.go_back()


## Notch / home-indicator insets converted to viewport units: (left, top, right, bottom).
func safe_margins(viewport_size: Vector2) -> Vector4:
	if safe_override.x >= 0: return safe_override
	if not OS.has_feature("mobile"): return Vector4.ZERO
	var window := Vector2(DisplayServer.window_get_size())
	var safe := DisplayServer.get_display_safe_area()
	if window.x <= 0 or window.y <= 0 or safe.size.x <= 0: return Vector4.ZERO
	var k := viewport_size / window
	return Vector4(maxf(0, safe.position.x * k.x), maxf(0, safe.position.y * k.y),
		maxf(0, (window.x - safe.end.x) * k.x), maxf(0, (window.y - safe.end.y) * k.y))


# --- hints ---------------------------------------------------------------------

func hints_used_today() -> int:
	return int(SaveManager.data.hints.used) if SaveManager.data.hints.day == DailyPuzzleManager.today() else 0


## True when the next hint should be offered in exchange for a rewarded ad. Without a loaded
## ad hints simply stay free, so nobody is ever blocked by monetisation or being offline.
func hint_needs_ad() -> bool:
	return hints_used_today() >= FREE_HINTS_PER_DAY and ads.rewarded_ready()


func count_hint() -> void:
	SaveManager.data.hints = {"day": DailyPuzzleManager.today(), "used": hints_used_today() + 1}
	SaveManager.add_stat("hints")
	SaveManager.save_game()


# --- sharing ---------------------------------------------------------------------

func share_result(info: Dictionary) -> void:
	if _sharing: return
	_sharing = true
	var image := await ResultCard.render(self, info)
	_sharing = false
	var text := ResultCard.headline(info) + "\nCAN YOU SOLVE IT?"
	# Links are only added once the oneblock:// scheme is registered in the native builds
	# (docs/ANDROID_RELEASE_GUIDE.md, docs/IOS_RELEASE_GUIDE.md); a dead link helps nobody.
	if ProjectSettings.get_setting("one_block/deep_links_registered", false):
		text += "\n" + (DeepLinkService.build_challenge(info.date, info.moves) if info.kind == "daily"
			else DeepLinkService.build_level(info.id, info.moves))
	if OS.has_feature("web"):
		# The page shows the card as a normal image, so it can be saved with a long press.
		JavaScriptBridge.get_interface("window").oneBlockShare(Marshalls.raw_to_base64(image.save_png_to_buffer()), text)
		return
	match share.share_image(image, text):
		ShareService.Result.SAVED_LOCALLY: toast("Result copied - paste it anywhere")
		ShareService.Result.FAILED: toast("Sharing is not available right now")


## Opens a oneblock:// challenge. Locked levels are not opened; the player is told instead.
func open_link(url: String) -> bool:
	var link := DeepLinkService.parse(url)
	if link.is_empty(): return false
	if link.type == "daily":
		go("DailyPuzzle", {"challenge": link})
		return true
	if LevelManager.is_unlocked(link.level_id):
		go("Game", {"kind": "level", "id": link.level_id, "beat": link.moves})
	else:
		go("MainMenu")
		toast("Reach level %d first to accept this challenge" % link.level_id)
	return true
