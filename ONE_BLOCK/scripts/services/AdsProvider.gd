class_name AdsProvider
extends Node
## Base class of an ad network adapter. The base never has an ad and never shows anything.

## Emitted once after every show_rewarded() call.
signal rewarded_closed(earned: bool)
## Emitted once after every show_interstitial() call.
signal interstitial_closed


## Starts consent, SDK initialisation and preloading.
func start() -> void:
	pass


## Turns interstitial loading off, for players who own "remove ads".
func set_interstitials_enabled(_enabled: bool) -> void:
	pass


func is_ready_rewarded() -> bool:
	return false


func show_rewarded() -> void:
	rewarded_closed.emit.call_deferred(false)


func is_ready_interstitial() -> bool:
	return false


func show_interstitial() -> void:
	interstitial_closed.emit.call_deferred()


## True when the settings screen has to offer a "privacy options" button.
func is_privacy_options_required() -> bool:
	return false


func show_privacy_options() -> void:
	pass
