class_name GooglePlayBillingProvider
extends BillingProvider
## Adapter for the official plugin github.com/godot-sdk-integrations/godot-google-play-billing
## (checked against 3.3.0, Play Billing Library 9.1.0). It uses the native singleton
## directly, so the project compiles without the addon.

const SINGLETON := "GodotGooglePlayBilling"
const PRODUCT_TYPE := "inapp"

const RESPONSE_OK := 0
const RESPONSE_USER_CANCELED := 1
const RESPONSE_ITEM_UNAVAILABLE := 4
const RESPONSE_ITEM_ALREADY_OWNED := 7

const STATE_PURCHASED := 1
const STATE_PENDING := 2

var _plugin: Object
var _product_id: String
var _has_details: bool = false
var _connecting: bool = false
var _purchasing: bool = false
var _restoring: bool = false


func _init(plugin: Object, product_id: String) -> void:
	_plugin = plugin
	_product_id = product_id


func start() -> void:
	_plugin.connect("connected", _on_connected, CONNECT_DEFERRED)
	_plugin.connect("disconnected", _on_disconnected, CONNECT_DEFERRED)
	_plugin.connect("connect_error", _on_connect_error, CONNECT_DEFERRED)
	_plugin.connect("query_product_details_response", _on_product_details, CONNECT_DEFERRED)
	_plugin.connect("query_purchases_response", _on_purchases, CONNECT_DEFERRED)
	_plugin.connect("on_purchase_updated", _on_purchase_updated, CONNECT_DEFERRED)
	_plugin.connect("acknowledge_purchase_response", _on_acknowledged, CONNECT_DEFERRED)
	_plugin.call("initPlugin")
	_connect_store()


func refresh() -> void:
	if not bool(_plugin.call("isReady")):
		_connect_store()
		return
	if not _has_details:
		_plugin.call("queryProductDetails", PackedStringArray([_product_id]), PRODUCT_TYPE)
	_plugin.call("queryPurchases", PRODUCT_TYPE, false)


func purchase() -> void:
	if not _has_details:
		# Play needs the product details before it can open the purchase sheet.
		refresh()
		failed.emit.call_deferred(NOT_READY)
		return
	_purchasing = true
	var result: Dictionary = _plugin.call("purchase", _product_id, "", "", false)
	var code: int = int(result.get("response_code", -1))
	if code != RESPONSE_OK:
		_purchase_error.call_deferred(code)


func restore() -> void:
	_restoring = true
	refresh()


func _connect_store() -> void:
	if _connecting:
		return
	_connecting = true
	_plugin.call("startConnection")


func _on_connected() -> void:
	_connecting = false
	refresh()


func _on_disconnected() -> void:
	# The plugin reconnects by itself (enableAutoServiceReconnection).
	_connecting = false


func _on_connect_error(code: int, message: String) -> void:
	_connecting = false
	push_warning("Google Play Billing: connection failed (%d) %s" % [code, message])
	_finish_restore_with_error()


func _on_product_details(response: Dictionary) -> void:
	if int(response.get("response_code", -1)) != RESPONSE_OK:
		return
	for product: Variant in _as_array(response.get("product_details")):
		if str(product.get("product_id")) != _product_id:
			continue
		_has_details = true
		var offers: Array = _as_array(product.get("one_time_purchase_offer_details_list"))
		if not offers.is_empty():
			price_known.emit(str(offers[0].get("formatted_price", "")))


func _on_purchases(response: Dictionary) -> void:
	if int(response.get("response_code", -1)) != RESPONSE_OK:
		_finish_restore_with_error()
		return
	var owned: bool = _process(_as_array(response.get("purchases")))
	# A refunded or revoked purchase is missing here, so false is a real answer.
	ownership_known.emit(owned)
	if _restoring:
		_restoring = false
		restore_done.emit(owned)


func _on_purchase_updated(response: Dictionary) -> void:
	var code: int = int(response.get("response_code", -1))
	if code != RESPONSE_OK:
		_purchase_error(code)
		return
	_purchasing = false
	if _process(_as_array(response.get("purchases"))):
		ownership_known.emit(true)


## Acknowledges what has been paid. Google refunds a purchase that is not acknowledged
## within three days; a failed attempt is repeated by the next refresh().
func _process(purchases: Array) -> bool:
	var owned: bool = false
	for purchase_data: Variant in purchases:
		if not _as_array(purchase_data.get("product_ids")).has(_product_id):
			continue
		match int(purchase_data.get("purchase_state", 0)):
			STATE_PURCHASED:
				owned = true
				if not bool(purchase_data.get("is_acknowledged", false)):
					_plugin.call("acknowledgePurchase", str(purchase_data.get("purchase_token", "")))
			STATE_PENDING:
				# Cash or slow card: nothing is owned until the state becomes PURCHASED.
				purchase_pending.emit()
	return owned


func _on_acknowledged(response: Dictionary) -> void:
	if int(response.get("response_code", -1)) != RESPONSE_OK:
		push_warning("Google Play Billing: acknowledge failed: %s" % response.get("debug_message", ""))


func _purchase_error(code: int) -> void:
	if not _purchasing:
		return
	_purchasing = false
	match code:
		RESPONSE_USER_CANCELED:
			failed.emit(CANCELLED)
		RESPONSE_ITEM_ALREADY_OWNED:
			restore()
		RESPONSE_ITEM_UNAVAILABLE:
			failed.emit(UNAVAILABLE)
		_:
			push_warning("Google Play Billing: purchase failed (%d)" % code)
			failed.emit(ERROR)


func _finish_restore_with_error() -> void:
	if _restoring:
		_restoring = false
		failed.emit(ERROR)


## Kotlin arrays arrive as Array or PackedStringArray, and missing lists as null.
static func _as_array(value: Variant) -> Array:
	if value is Array:
		return value
	if value is PackedStringArray:
		return Array(value)
	return []
