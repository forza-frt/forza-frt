class_name AdsService
extends Node
## Rewarded and interstitial ads behind a replaceable provider.
##
## Without a provider is_available() is false and nothing is ever shown or rewarded.
## Set ads_removed before adding the node to the tree.

signal rewarded_finished(placement: String, earned: bool)
signal interstitial_closed

const FREE_LEVELS := 8
const LEVELS_BETWEEN := 4
const SECONDS_BETWEEN := 180.0

## True when the player owns "remove ads". Stops interstitials; rewarded ads stay optional.
var ads_removed: bool = false:
	set(value):
		ads_removed = value
		if _provider != null:
			_provider.set_interstitials_enabled(not value)

var _provider: AdsProvider = null
var _placement: String = ""
var _rewarded_open: bool = false
var _interstitial_open: bool = false
# Level count at the last interstitial, or before the first level of this session.
var _last_level_count: int = -1
var _last_ad_msec: int = -1


func _ready() -> void:
	if _provider == null and AdMobProvider.is_supported():
		set_provider(AdMobProvider.new())


## Installs an ad network and starts it. Call it with null to switch ads off.
func set_provider(provider: AdsProvider) -> void:
	if _provider != null:
		_provider.queue_free()
	_provider = provider
	if provider == null:
		return
	add_child(provider)
	provider.rewarded_closed.connect(_on_rewarded_closed)
	provider.interstitial_closed.connect(_on_interstitial_closed)
	provider.set_interstitials_enabled(not ads_removed)
	provider.start()


func is_available() -> bool:
	return _provider != null


## True when a rewarded ad is loaded. Hide or disable the button otherwise.
func rewarded_ready() -> bool:
	return _provider != null and not is_showing() and _provider.is_ready_rewarded()


func is_showing() -> bool:
	return _rewarded_open or _interstitial_open


## Always answers with exactly one rewarded_finished, with earned = false if no ad was shown.
func show_rewarded(placement: String) -> void:
	if not rewarded_ready():
		rewarded_finished.emit.call_deferred(placement, false)
		return
	_placement = placement
	_rewarded_open = true
	_provider.show_rewarded()


## Call it once after every completed level. Returns true if an ad is being shown;
## interstitial_closed follows. Returns false when nothing happens and no signal follows.
func maybe_show_interstitial(levels_completed_total: int) -> bool:
	if _last_level_count < 0:
		# A restart must not lead straight into an ad.
		_last_level_count = maxi(levels_completed_total - 1, 0)
	if _provider == null or is_showing() or not _provider.is_ready_interstitial():
		return false
	var elapsed: float = INF
	if _last_ad_msec >= 0:
		elapsed = (Time.get_ticks_msec() - _last_ad_msec) / 1000.0
	if not can_show_interstitial(levels_completed_total, _last_level_count, elapsed, ads_removed):
		return false
	_last_level_count = levels_completed_total
	_interstitial_open = true
	_provider.show_interstitial()
	return true


## The frequency cap, without any state.
static func can_show_interstitial(
	levels_completed_total: int, last_level_count: int, seconds_since_last_ad: float, removed: bool
) -> bool:
	if removed or levels_completed_total <= FREE_LEVELS:
		return false
	if levels_completed_total - last_level_count < LEVELS_BETWEEN:
		return false
	return seconds_since_last_ad >= SECONDS_BETWEEN


func is_privacy_options_required() -> bool:
	return _provider != null and _provider.is_privacy_options_required()


func show_privacy_options() -> void:
	if _provider != null:
		_provider.show_privacy_options()


func _on_rewarded_closed(earned: bool) -> void:
	if not _rewarded_open:
		return
	_rewarded_open = false
	_last_ad_msec = Time.get_ticks_msec()
	rewarded_finished.emit(_placement, earned)


func _on_interstitial_closed() -> void:
	if not _interstitial_open:
		return
	_interstitial_open = false
	_last_ad_msec = Time.get_ticks_msec()
	interstitial_closed.emit()
