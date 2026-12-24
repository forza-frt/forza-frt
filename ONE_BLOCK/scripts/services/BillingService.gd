class_name BillingService
extends Node
## The one-time purchase "remove ads" on Google Play and the App Store.
##
## Without a store plugin is_available() is false and every purchase fails; nothing is
## simulated. The service does not store anything: save the value from ownership_changed.

const PRODUCT_REMOVE_ADS := "remove_ads"

## The store's answer about ownership. Sent for the first answer of a session, then only
## when it changes. false also reports a refund, so the ads have to come back.
signal ownership_changed(owned: bool)
## message is one of the BillingProvider codes: "cancelled", "not_ready", "unavailable", "error".
signal purchase_failed(message: String)
signal price_updated(price: String)
## Payment is not finished yet (cash, parental approval). Nothing is owned so far.
signal purchase_pending
## A restore started by the player finished. owned = false means there was nothing to restore.
signal restore_finished(owned: bool)

var _provider: BillingProvider = null
var _price: String = ""
var _owned: bool = false
var _ownership_known: bool = false


func _ready() -> void:
	if _provider == null:
		set_provider(_detect_provider())


func _notification(what: int) -> void:
	if what == NOTIFICATION_APPLICATION_RESUMED and _provider != null:
		_provider.refresh()


## Installs a store adapter and starts it. null means no store.
func set_provider(provider: BillingProvider) -> void:
	_provider = provider
	if provider == null:
		return
	provider.ownership_known.connect(_on_ownership_known)
	provider.price_known.connect(_on_price_known)
	provider.purchase_pending.connect(purchase_pending.emit)
	provider.failed.connect(purchase_failed.emit)
	provider.restore_done.connect(restore_finished.emit)
	provider.start()


## True when a store plugin is part of this build. The store itself may still be offline.
func is_available() -> bool:
	return _provider != null


## Ends in ownership_changed(true), purchase_pending or purchase_failed.
func purchase_remove_ads() -> void:
	if _provider == null:
		purchase_failed.emit.call_deferred(BillingProvider.UNAVAILABLE)
	else:
		# Report the answer to this purchase even if it repeats what was known.
		_ownership_known = false
		_provider.purchase()


## Ends in restore_finished or purchase_failed. Apple requires a button for it.
func restore() -> void:
	if _provider == null:
		purchase_failed.emit.call_deferred(BillingProvider.UNAVAILABLE)
	else:
		_provider.restore()


## Localised price from the store, for example "2,99 €", or "" while it is unknown.
## Never show a hard-coded price instead.
func get_price() -> String:
	return _price


func _detect_provider() -> BillingProvider:
	if Engine.has_singleton(GooglePlayBillingProvider.SINGLETON):
		var play: Object = Engine.get_singleton(GooglePlayBillingProvider.SINGLETON)
		return GooglePlayBillingProvider.new(play, PRODUCT_REMOVE_ADS)
	if Engine.has_singleton(StoreKitBillingProvider.SINGLETON):
		var store_kit: Object = Engine.get_singleton(StoreKitBillingProvider.SINGLETON)
		return StoreKitBillingProvider.new(store_kit, PRODUCT_REMOVE_ADS)
	return null


func _on_ownership_known(owned: bool) -> void:
	if _ownership_known and owned == _owned:
		return
	_ownership_known = true
	_owned = owned
	ownership_changed.emit(owned)


func _on_price_known(price: String) -> void:
	if not price.is_empty() and price != _price:
		_price = price
		price_updated.emit(price)
