class_name ShareService
extends Node
## Shares the result picture through the system share sheet.
##
## Android: ACTION_SEND through JavaClassWrapper and the FileProvider of Godot's template.
## iOS: the OneBlockShare plugin (ios_plugins/oneblock_share).
## Anywhere else the PNG is saved to user:// and the text is copied to the clipboard.

enum Result { SHEET_OPENED, SAVED_LOCALLY, FAILED }

const IOS_SINGLETON := "OneBlockShare"
const ANDROID_SINGLETON := "AndroidRuntime"
## Must stay inside user://. On Android that is Context.getFilesDir(), which is the
## <files-path path="/"> entry of the template's godot_provider_paths.xml.
const SHARE_DIR := "user://share"
const FLAG_GRANT_READ_URI_PERMISSION := 1

## Absolute path of the last PNG written by share_image(), or "".
var last_saved_path: String = ""


## True when a real share sheet can be opened on this device.
func is_native_available() -> bool:
	match OS.get_name():
		"Android":
			return Engine.has_singleton(ANDROID_SINGLETON)
		"iOS":
			return Engine.has_singleton(IOS_SINGLETON)
	return false


## Returns a Result. SHEET_OPENED means the sheet was shown, not that something was sent.
func share_image(image: Image, text: String, file_name: String = "one_block_result.png") -> int:
	last_saved_path = _save_png(image, file_name)
	if last_saved_path.is_empty():
		return Result.FAILED
	return _share(last_saved_path, text)


func share_text(text: String) -> int:
	if text.is_empty():
		return Result.FAILED
	return _share("", text)


## Strips directories and forces a .png extension.
static func sanitize_file_name(file_name: String) -> String:
	var base: String = file_name.get_file().get_basename().validate_filename().strip_edges()
	if base.is_empty() or base.begins_with("."):
		base = "one_block_result"
	return base + ".png"


func _share(path: String, text: String) -> int:
	if is_native_available():
		var opened: bool = false
		if OS.get_name() == "Android":
			opened = _share_android(path, text)
		else:
			opened = bool(Engine.get_singleton(IOS_SINGLETON).call("share", path, text))
		return Result.SHEET_OPENED if opened else Result.FAILED
	if not text.is_empty():
		DisplayServer.clipboard_set(text)
	return Result.SAVED_LOCALLY


func _save_png(image: Image, file_name: String) -> String:
	if image == null or image.is_empty():
		return ""
	if DirAccess.make_dir_recursive_absolute(SHARE_DIR) != OK:
		return ""
	var path: String = SHARE_DIR.path_join(sanitize_file_name(file_name))
	if image.save_png(path) != OK:
		return ""
	return ProjectSettings.globalize_path(path)


func _share_android(path: String, text: String) -> bool:
	# Java objects stay untyped: their methods are resolved at run time.
	var activity: Variant = Engine.get_singleton(ANDROID_SINGLETON).call("getActivity")
	var intent_class: Variant = JavaClassWrapper.wrap("android.content.Intent")
	if activity == null or intent_class == null:
		return false
	var intent: Variant = intent_class.Intent("android.intent.action.SEND")
	if intent == null:
		return false
	if not text.is_empty():
		intent.putExtra("android.intent.extra.TEXT", text)
	if path.is_empty():
		intent.setType("text/plain")
	else:
		var uri: Variant = _android_content_uri(activity, path)
		var clip_data_class: Variant = JavaClassWrapper.wrap("android.content.ClipData")
		if uri == null or clip_data_class == null:
			return false
		intent.setType("image/png")
		intent.putExtra("android.intent.extra.STREAM", uri)
		# The read grant covers the ClipData too, so the chooser can draw a preview.
		intent.setClipData(clip_data_class.newRawUri("ONE BLOCK", uri))
		intent.addFlags(FLAG_GRANT_READ_URI_PERMISSION)
	# createChooser() copies the ClipData and the grant flag to the outer intent.
	var chooser: Variant = intent_class.createChooser(intent, "ONE BLOCK")
	if chooser == null:
		return false
	activity.startActivity(chooser)
	return not _java_exception("startActivity")


func _android_content_uri(activity: Variant, path: String) -> Variant:
	var file_class: Variant = JavaClassWrapper.wrap("java.io.File")
	var provider_class: Variant = JavaClassWrapper.wrap("androidx.core.content.FileProvider")
	if file_class == null or provider_class == null:
		return null
	var file: Variant = file_class.File(path)
	var authority: String = str(activity.getPackageName()) + ".fileprovider"
	var uri: Variant = provider_class.getUriForFile(activity, authority, file)
	if _java_exception("getUriForFile"):
		return null
	return uri


func _java_exception(where: String) -> bool:
	# get_exception() describes the most recent wrapped call only.
	var exception: Variant = JavaClassWrapper.get_exception()
	if exception == null:
		return false
	push_warning("ShareService: %s failed: %s" % [where, exception.toString()])
	return true
