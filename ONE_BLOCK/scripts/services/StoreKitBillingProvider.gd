class_name StoreKitBillingProvider
extends BillingProvider
## Adapter for the StoreKit 2 plugin github.com/hrk4649/godot_ios_plugin_iap (checked
## against 0.5.0). The plugin verifies and finishes transactions by itself.
##
## The InAppStore plugin of godot-ios-plugins is not supported: it uses StoreKit 1,
## which Apple has deprecated.

const SINGLETON := "IOSInAppPurchase"
const REQUEST_ACCEPTED := 0

var _plugin: Object
var _product_id: String
var _has_product: bool = false
var _purchasing: bool = false
var _restoring: bool = false
var _synced: bool = false


func _init(plugin: Object, product_id: String) -> void:
	_plugin = plugin
	_product_id = product_id


func start() -> void:
	# Swift tasks answer from background threads, so every response has to be deferred.
	_plugin.connect("response", _on_response, CONNECT_DEFERRED)
	# Delivers purchases made or approved outside the app, and refunds.
	_request("startUpdateTask", {})
	refresh()


func refresh() -> void:
	if not _has_product:
		# The plugin converts Array only; a PackedStringArray would be dropped.
		_request("products", {"productIDs": [_product_id]})
	_request("purchasedProducts", {})


func purchase() -> void:
	_purchasing = true
	if not _request("purchase", {"productID": _product_id}):
		_fail_purchase.call_deferred(ERROR)


func restore() -> void:
	_restoring = true
	_synced = false
	# AppStore.sync() may ask for the Apple Account password: only after a button press.
	if not _request("appStoreSync", {}):
		_fail_restore.call_deferred(ERROR)


func _request(request_name: String, data: Dictionary) -> bool:
	return int(_plugin.call("request", request_name, data)) == REQUEST_ACCEPTED


func _on_response(response_name: String, data: Dictionary) -> void:
	var result: String = str(data.get("result", ""))
	match response_name:
		"products":
			if result == "success":
				_read_products(data.get("products", []))
		"purchase":
			_read_purchase(result, data)
		"purchasedProducts":
			if result == "success":
				var owned: bool = (data.get("productIDs", []) as Array).has(_product_id)
				ownership_known.emit(owned)
				# A refresh() caused by the password dialog may answer before the sync ends.
				if _restoring and _synced:
					_restoring = false
					restore_done.emit(owned)
		"appStoreSync":
			if result != "success":
				# Closing the password dialog also ends up here.
				_fail_restore(ERROR)
				return
			_synced = true
			if not _request("purchasedProducts", {}):
				_fail_restore(ERROR)


func _read_products(products: Array) -> void:
	for product: Dictionary in products:
		if str(product.get("id", "")) == _product_id:
			_has_product = true
			price_known.emit(str(product.get("displayPrice", "")))


func _read_purchase(result: String, data: Dictionary) -> void:
	# The error response of the plugin has no productID.
	var product_id: String = str(data.get("productID", _product_id))
	if product_id != _product_id:
		return
	match result:
		"success":
			_purchasing = false
			ownership_known.emit(true)
		"revoked":
			ownership_known.emit(false)
		"pending":
			# Ask to Buy: the approval arrives later through startUpdateTask.
			_purchasing = false
			purchase_pending.emit()
		"userCancelled":
			_fail_purchase(CANCELLED)
		_:
			push_warning("StoreKit: purchase failed: %s %s" % [result, data.get("error", "")])
			_fail_purchase(ERROR)


func _fail_purchase(code: String) -> void:
	if _purchasing:
		_purchasing = false
		failed.emit(code)


func _fail_restore(code: String) -> void:
	if _restoring:
		_restoring = false
		failed.emit(code)
