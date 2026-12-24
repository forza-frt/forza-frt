class_name AdMobProvider
extends AdsProvider
## Adapter for the Poing Studios AdMob plugin (github.com/poingstudios/godot-admob-plugin, v5).
##
## It talks to the plugin's native singletons, which have the same methods and signals on
## Android and iOS. The plugin's own GDScript classes are not used, so this file compiles
## without the plugin, and its editor mock ads can never be mistaken for real ones.
##
## Order required by Google: consent (UMP), then SDK initialisation, then ad requests.

const SDK := "PoingGodotAdMob"
const REWARDED := "PoingGodotAdMobRewardedAd"
const INTERSTITIAL := "PoingGodotAdMobInterstitialAd"
const CONSENT := "PoingGodotAdMobConsentInformation"
const CONSENT_FORMS := "PoingGodotAdMobUserMessagingPlatform"

## Google's public test units. Used in debug builds only.
const TEST_UNITS := {
	"Android": {
		"rewarded": "ca-app-pub-3940256099942544/5224354917",
		"interstitial": "ca-app-pub-3940256099942544/1033173712",
	},
	"iOS": {
		"rewarded": "ca-app-pub-3940256099942544/1712485313",
		"interstitial": "ca-app-pub-3940256099942544/4411468910",
	},
}
## Fill these in from the AdMob console. While they are empty a release build has no ads.
const RELEASE_UNITS := {
	"Android": {"rewarded": "", "interstitial": ""},
	"iOS": {"rewarded": "", "interstitial": ""},
}

const CONSENT_NOT_REQUIRED := 1
const CONSENT_REQUIRED := 2
const CONSENT_OBTAINED := 3
const PRIVACY_OPTIONS_REQUIRED := 2
const MAX_AD_AGE_MSEC := 55 * 60 * 1000  # Google expires a loaded ad after an hour.
const RETRY_SECONDS: Array[float] = [15.0, 30.0, 60.0, 120.0, 300.0]


## One full-screen format. The plugin identifies every loaded ad by a uid.
class Slot:
	extends RefCounted
	var plugin: Object
	var unit_id: String
	var uid: int = -1
	var enabled: bool = true
	var loading: bool = false
	var loaded: bool = false
	var showing: bool = false
	var loaded_at_msec: int = 0
	var failures: int = 0


var _rewarded: Slot = null
var _interstitial: Slot = null
var _sdk_started: bool = false
var _sdk_ready: bool = false
var _consent_failures: int = 0
var _earned: bool = false


static func is_supported() -> bool:
	for singleton_name: String in [SDK, REWARDED, INTERSTITIAL, CONSENT, CONSENT_FORMS]:
		if not Engine.has_singleton(singleton_name):
			return false
	var units: Dictionary = unit_ids(OS.get_name(), OS.is_debug_build())
	return not (str(units.get("rewarded", "")).is_empty() and str(units.get("interstitial", "")).is_empty())


static func unit_ids(os_name: String, debug: bool) -> Dictionary:
	var units: Dictionary = TEST_UNITS if debug else RELEASE_UNITS
	return units.get(os_name, {})


func start() -> void:
	var units: Dictionary = unit_ids(OS.get_name(), OS.is_debug_build())
	_rewarded = _make_slot(REWARDED, str(units.get("rewarded", "")), "on_rewarded_ad_", _rewarded)
	_interstitial = _make_slot(
		INTERSTITIAL, str(units.get("interstitial", "")), "on_interstitial_ad_", _interstitial
	)
	_rewarded.plugin.connect("on_rewarded_ad_user_earned_reward", _on_user_earned_reward, CONNECT_DEFERRED)

	var consent: Object = Engine.get_singleton(CONSENT)
	consent.connect("on_consent_info_updated_success", _on_consent_updated, CONNECT_DEFERRED)
	consent.connect("on_consent_info_updated_failure", _on_consent_failed, CONNECT_DEFERRED)
	var forms: Object = Engine.get_singleton(CONSENT_FORMS)
	forms.connect("on_consent_form_load_success_listener", _on_consent_form_loaded, CONNECT_DEFERRED)
	forms.connect("on_consent_form_load_failure_listener", _on_consent_failed, CONNECT_DEFERRED)
	forms.connect("on_consent_form_dismissed", _on_consent_form_dismissed, CONNECT_DEFERRED)
	Engine.get_singleton(SDK).connect("on_initialization_complete", _on_sdk_ready, CONNECT_DEFERRED)
	_request_consent()


func set_interstitials_enabled(enabled: bool) -> void:
	if _interstitial == null:
		_interstitial = Slot.new()
	_interstitial.enabled = enabled
	_load(_interstitial)


func is_ready_rewarded() -> bool:
	return _is_ready(_rewarded)


func is_ready_interstitial() -> bool:
	return _is_ready(_interstitial)


func show_rewarded() -> void:
	if not is_ready_rewarded():
		rewarded_closed.emit.call_deferred(false)
		return
	_earned = false
	_show(_rewarded)


func show_interstitial() -> void:
	if not is_ready_interstitial():
		interstitial_closed.emit.call_deferred()
		return
	_show(_interstitial)


func is_privacy_options_required() -> bool:
	return (
		int(Engine.get_singleton(CONSENT).call("get_privacy_options_requirement_status"))
		== PRIVACY_OPTIONS_REQUIRED
	)


func show_privacy_options() -> void:
	Engine.get_singleton(CONSENT_FORMS).call("show_privacy_options_form")


# --- Consent ---------------------------------------------------------------


func _request_consent() -> void:
	Engine.get_singleton(CONSENT).call("update", {"tag_for_under_age_of_consent": false})


func _on_consent_updated() -> void:
	var consent: Object = Engine.get_singleton(CONSENT)
	var needs_form: bool = int(consent.call("get_consent_status")) == CONSENT_REQUIRED
	if needs_form and bool(consent.call("get_is_consent_form_available")):
		Engine.get_singleton(CONSENT_FORMS).call("load_consent_form")
	else:
		_start_sdk_if_allowed()


func _on_consent_form_loaded(uid: int) -> void:
	Engine.get_singleton(CONSENT_FORMS).call("show", uid)


func _on_consent_form_dismissed(_uid: int, _error: Dictionary) -> void:
	_start_sdk_if_allowed()


func _on_consent_failed(_error: Dictionary) -> void:
	# Consent given in an earlier session stays valid while the player is offline.
	_start_sdk_if_allowed()
	if not _sdk_started:
		_after(_retry_delay(_consent_failures), _request_consent)
		_consent_failures += 1


func _start_sdk_if_allowed() -> void:
	var status: int = int(Engine.get_singleton(CONSENT).call("get_consent_status"))
	if _sdk_started or not (status == CONSENT_NOT_REQUIRED or status == CONSENT_OBTAINED):
		return
	_sdk_started = true
	var sdk: Object = Engine.get_singleton(SDK)
	var configuration: Dictionary = {
		"max_ad_content_rating": "G",
		"tag_for_child_directed_treatment": -1,
		"tag_for_under_age_of_consent": -1,
	}
	sdk.call("set_request_configuration", configuration, PackedStringArray())
	sdk.call("initialize")


func _on_sdk_ready(_status: Dictionary) -> void:
	_sdk_ready = true
	_load(_rewarded)
	_load(_interstitial)


# --- Loading and showing ----------------------------------------------------


func _make_slot(singleton_name: String, unit_id: String, prefix: String, existing: Slot) -> Slot:
	var slot: Slot = existing if existing != null else Slot.new()
	slot.plugin = Engine.get_singleton(singleton_name)
	slot.unit_id = unit_id
	slot.plugin.connect(prefix + "loaded", _on_loaded.bind(slot), CONNECT_DEFERRED)
	slot.plugin.connect(prefix + "failed_to_load", _on_failed_to_load.bind(slot), CONNECT_DEFERRED)
	slot.plugin.connect(
		prefix + "dismissed_full_screen_content", _on_dismissed.bind(slot), CONNECT_DEFERRED
	)
	slot.plugin.connect(
		prefix + "failed_to_show_full_screen_content", _on_failed_to_show.bind(slot), CONNECT_DEFERRED
	)
	return slot


func _is_ready(slot: Slot) -> bool:
	if slot == null or not slot.enabled or slot.showing or not slot.loaded:
		return false
	if Time.get_ticks_msec() - slot.loaded_at_msec > MAX_AD_AGE_MSEC:
		_discard(slot)
		_load(slot)
		return false
	return true


func _load(slot: Slot) -> void:
	if not _sdk_ready or slot == null or not slot.enabled or slot.unit_id.is_empty():
		return
	if slot.loading or slot.loaded or slot.showing:
		return
	slot.loading = true
	slot.uid = int(slot.plugin.call("create"))
	var request: Dictionary = {
		"mediation_extras": {}, "extras": {}, "google_request_agent": "Godot-PoingStudios"
	}
	slot.plugin.call("load", slot.unit_id, request, PackedStringArray(), slot.uid)


func _show(slot: Slot) -> void:
	slot.loaded = false
	slot.showing = true
	slot.plugin.call("show", slot.uid)


func _discard(slot: Slot) -> void:
	slot.plugin.call("destroy", slot.uid)
	slot.loaded = false
	slot.showing = false


func _on_loaded(uid: int, slot: Slot) -> void:
	if uid != slot.uid:
		return
	slot.loading = false
	slot.loaded = true
	slot.loaded_at_msec = Time.get_ticks_msec()
	slot.failures = 0


func _on_failed_to_load(uid: int, _error: Dictionary, slot: Slot) -> void:
	if uid != slot.uid:
		return
	slot.loading = false
	_after(_retry_delay(slot.failures), _load.bind(slot))
	slot.failures += 1


func _on_user_earned_reward(uid: int, _reward: Dictionary) -> void:
	if uid == _rewarded.uid and _rewarded.showing:
		_earned = true


func _on_failed_to_show(uid: int, _error: Dictionary, slot: Slot) -> void:
	_on_dismissed(uid, slot)


func _on_dismissed(uid: int, slot: Slot) -> void:
	if uid != slot.uid or not slot.showing:
		return
	_discard(slot)
	if slot == _rewarded:
		rewarded_closed.emit(_earned)
	else:
		interstitial_closed.emit()
	_load(slot)


func _retry_delay(failures: int) -> float:
	return RETRY_SECONDS[mini(failures, RETRY_SECONDS.size() - 1)]


func _after(seconds: float, action: Callable) -> void:
	get_tree().create_timer(seconds).timeout.connect(action)
