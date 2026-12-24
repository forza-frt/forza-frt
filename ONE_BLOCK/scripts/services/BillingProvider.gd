class_name BillingProvider
extends RefCounted
## Base class of a store adapter for one non-consumable product.

## Codes for failed(). They are identifiers, not texts for the player.
const CANCELLED := "cancelled"
const NOT_READY := "not_ready"
const UNAVAILABLE := "unavailable"
const ERROR := "error"

## The store gave a definite answer. Never emitted when the store could not be asked.
signal ownership_known(owned: bool)
signal price_known(price: String)
signal purchase_pending
## A purchase or restore that the player started did not succeed.
signal failed(code: String)
signal restore_done(owned: bool)


func start() -> void:
	pass


## Asks the store again, silently. Called when the app returns to the foreground.
func refresh() -> void:
	pass


func purchase() -> void:
	failed.emit.call_deferred(UNAVAILABLE)


func restore() -> void:
	failed.emit.call_deferred(UNAVAILABLE)
