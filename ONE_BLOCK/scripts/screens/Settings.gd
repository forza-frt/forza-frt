extends Screen


func build() -> void:
	header("Settings")
	var list := scroll_column(20)
	list.add_child(UI.panel(SettingsToggles.build(["sound", "music", "haptics", "dpad"]), AppTheme.WHITE, 24))
	if GameManager.billing.is_available():
		var owned: bool = SaveManager.data.ads_removed
		var price := GameManager.billing.get_price()
		var remove := TactileButton.make("Ads removed - thank you!" if owned else "Remove ads" + ("  " + price if price else ""), AppTheme.YELLOW, GameManager.billing.purchase_remove_ads, "noads", 92, 30)
		remove.disabled = owned
		list.add_child(remove)
		list.add_child(TactileButton.make("Restore purchase", AppTheme.WHITE, GameManager.billing.restore, "restore", 84, 28))
		GameManager.billing.restore_finished.connect(func(found: bool) -> void:
			if is_inside_tree(): GameManager.toast("Purchase restored" if found else "No purchase found"))
	if GameManager.ads.is_privacy_options_required():
		list.add_child(TactileButton.make("Ad privacy choices", AppTheme.WHITE, GameManager.ads.show_privacy_options, "", 84, 28))
	list.add_child(TactileButton.make("Credits & licences", AppTheme.WHITE, _credits, "", 84, 28))
	list.add_child(TactileButton.make("Reset progress", AppTheme.WHITE, _confirm_reset, "restart", 84, 28))
	list.add_child(UI.paragraph("ONE BLOCK %s\nPlays fully offline. Progress is stored only on this device." % ProjectSettings.get_setting("application/config/version"), 23))


func _confirm_reset() -> void:
	GamePopup.open(self, "Reset progress?", "All levels, stars, daily results and looks will be erased. This can't be undone.") \
		.button("Keep my progress", AppTheme.GREEN, func() -> void: pass, "check") \
		.button("Erase everything", AppTheme.RED, func() -> void:
			SaveManager.reset_progress()
			GameManager.toast("Progress was reset"))


func _credits() -> void:
	var p := GamePopup.open(self, "Credits")
	var scroll := ScrollContainer.new()
	scroll.custom_minimum_size = Vector2(480, 620)
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	var text := "Levels, art, sound and music made for ONE BLOCK.\n\nTypeface: Fredoka, SIL Open Font License 1.1.\n\nMade with Godot Engine.\n\n" + Engine.get_license_text() \
		+ "\n\n" + FileAccess.get_file_as_string("res://assets/fonts/Fredoka-OFL.txt") + "\n\nThird-party components of the engine:\n"
	for c: Dictionary in Engine.get_copyright_info(): text += "\n" + c.name
	var l := UI.paragraph(text, 20, AppTheme.MUTED, HORIZONTAL_ALIGNMENT_LEFT)
	l.mouse_filter = MOUSE_FILTER_PASS
	scroll.add_child(UI.expand(l))
	p.body.add_child(scroll)
	p.button("Close", AppTheme.YELLOW, func() -> void: pass)
