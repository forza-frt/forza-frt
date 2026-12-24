extends TestCase


func test_save_roundtrip_and_unlocking() -> void:
	SaveManager.reset_progress()
	check(LevelManager.is_unlocked(1) and not LevelManager.is_unlocked(2), "fresh game")
	check(SaveManager.record_level(1, 9, 1), "first result is best")
	check(LevelManager.is_unlocked(2) and not LevelManager.is_unlocked(3), "next level opens")
	check(not SaveManager.record_level(1, 12, 1), "worse result")
	check(SaveManager.record_level(1, 3, 3), "better result")
	check(not SaveManager.record_level(1, 20, 1), "stars never go down")
	SaveManager.data = {}
	SaveManager.load_game()
	equal(int(SaveManager.level_record(1).best), 3, "best survives reload")
	equal(int(SaveManager.level_record(1).stars), 3, "stars survive reload")
	equal(LevelManager.next_unfinished(), 2, "next level")
	for id in range(1, 21): SaveManager.record_level(id, 10, 2)
	check(LevelManager.is_world_unlocked(LevelManager.WORLDS[1]) and not LevelManager.is_world_unlocked(LevelManager.WORLDS[2]), "world 2 opens after 20")
	for id in range(21, 61): SaveManager.record_level(id, 10, 2)
	equal(LevelManager.next_unfinished(), 60, "all done")


func test_corrupted_save_uses_backup() -> void:
	SaveManager.reset_progress()
	SaveManager.record_level(1, 5, 2)
	SaveManager.record_level(2, 6, 2)
	FileAccess.open(SaveManager.path, FileAccess.WRITE).store_string("{ broken")
	SaveManager.load_game()
	check(LevelManager.is_completed(1), "backup restored")
	check(FileAccess.file_exists(SaveManager.path + ".corrupt"), "bad file kept aside")


func test_tampered_and_missing_backup_falls_back_to_defaults() -> void:
	SaveManager.reset_progress()
	SaveManager.save_game()
	for f: String in [SaveManager.path, SaveManager.path + ".bak"]:
		var t := FileAccess.get_file_as_string(f).replace("garden", "gardex")
		FileAccess.open(f, FileAccess.WRITE).store_string(t)
	SaveManager.load_game()
	equal(SaveManager.data.current_world, "garden", "defaults")


func test_interrupted_write_keeps_progress() -> void:
	SaveManager.reset_progress()
	SaveManager.record_level(1, 5, 2)
	# Crash between the two renames: only the backup and temp file exist.
	DirAccess.rename_absolute(SaveManager.path, SaveManager.path + ".bak")
	SaveManager.load_game()
	check(LevelManager.is_completed(1), "progress survives")


func test_migration() -> void:
	var d: Dictionary = SaveManager.migrate({"stars": {"4": 2.0}, "best": {"4": 11.0}, "settings": {"sound": false}})
	equal(int(d.levels["4"].best), 11, "v1 best")
	equal(int(d.levels["4"].stars), 2, "v1 stars")
	check(d.settings.sound == false and d.settings.music == true, "old settings kept, new ones added")
	equal(int(d.version), SaveManager.VERSION, "version")
	d = SaveManager.migrate({"version": 2, "levels": "oops", "settings": {"music": false}})
	check(d.levels is Dictionary and d.settings.music == false, "damaged field falls back alone")


func test_star_thresholds() -> void:
	for id in range(1, 61):
		var l: LevelData = LevelManager.get_level(id)
		equal(l.stars_for(l.par_moves), 3, "par earns three stars")
		equal(l.stars_for(l.three_star_moves + 1), 2, "two")
		equal(l.stars_for(l.two_star_moves + 1), 1, "one")
		check(l.title != "", "level %d has a name" % id)


func test_daily_is_deterministic() -> void:
	equal(DailyPuzzleManager.day_number("2026-01-01"), 1, "epoch")
	equal(DailyPuzzleManager.day_number("2026-12-24"), 358, "number")
	equal(DailyPuzzleManager.puzzle_index("2026-01-01"), 1, "first")
	equal(DailyPuzzleManager.puzzle_index("2026-02-06"), 1, "wraps after 36")
	equal(DailyPuzzleManager.offset_date("2028-02-28", 1), "2028-02-29", "leap year")
	# 23:59:59 UTC and one second later
	DailyPuzzleManager.now_override = 1798156799
	equal(DailyPuzzleManager.today(), "2026-12-24", "UTC date")
	DailyPuzzleManager.now_override += 1
	equal(DailyPuzzleManager.today(), "2026-12-25", "UTC midnight")
	DailyPuzzleManager.now_override = 0


func test_daily_streak() -> void:
	SaveManager.reset_progress()
	DailyPuzzleManager.now_override = 1798156799
	DailyPuzzleManager.complete("2026-12-22", 20, 1)
	DailyPuzzleManager.complete("2026-12-23", 20, 1)
	equal(DailyPuzzleManager.streak(), 2, "today still open")
	DailyPuzzleManager.complete("2026-12-24", 20, 1)
	equal(DailyPuzzleManager.streak(), 3, "three days")
	DailyPuzzleManager.now_override += 86400 * 3
	equal(DailyPuzzleManager.streak(), 0, "broken")
	equal(int(SaveManager.data.best_streak), 3, "best kept")
	DailyPuzzleManager.now_override = 0


func test_cosmetics() -> void:
	SaveManager.reset_progress()
	check(not CosmeticsManager.is_unlocked(CosmeticsManager.SKINS[1]), "locked")
	for id in range(1, 6): SaveManager.record_level(id, 10, 1)
	var fresh := CosmeticsManager.take_new_unlocks()
	check(fresh.size() == 1 and fresh[0].id == "snow", "unlocked once")
	check(CosmeticsManager.take_new_unlocks().is_empty(), "not reported twice")


func test_monetisation_is_inert_without_plugins() -> void:
	SaveManager.reset_progress()
	check(not GameManager.ads.is_available() and not GameManager.ads.rewarded_ready(), "no ads")
	check(not GameManager.billing.is_available(), "no billing")
	SaveManager.data.hints = {"day": DailyPuzzleManager.today(), "used": 999}
	check(not GameManager.hint_needs_ad(), "hints stay free without ads")
	check(not AdsService.can_show_interstitial(5, 10, 999.0, false), "no ads in the first levels")


func test_deep_links() -> void:
	var d := DeepLinkService.parse(DeepLinkService.build_challenge("2026-12-24", 34))
	check(d.type == "daily" and d.date == "2026-12-24" and d.moves == 34, "daily link")
	d = DeepLinkService.parse(DeepLinkService.build_level(12, 20))
	check(d.type == "level" and d.level_id == 12, "level link")
	for bad: String in ["", "http://x", "oneblock://level?id=-1&m=2", "oneblock://daily?d=2026-13-40&m=3"]:
		check(DeepLinkService.parse(bad).is_empty(), "rejects " + bad)
