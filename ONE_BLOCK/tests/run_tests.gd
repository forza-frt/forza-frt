extends Node
## godot --headless --path . res://tests/run_tests.tscn      (uses its own save file)


func _ready() -> void:
	SaveManager.path = "user://test_save.json"
	for suffix: String in ["", ".bak", ".tmp", ".corrupt"]: DirAccess.remove_absolute(SaveManager.path + suffix)
	SaveManager.load_game()
	var failed := 0
	var total := 0
	for file: String in ["test_engine", "test_solver", "test_progress"]:
		var script: GDScript = load("res://tests/%s.gd" % file)
		for m: Dictionary in script.get_script_method_list():
			if not str(m.name).begins_with("test_"): continue
			var t: TestCase = script.new()
			t.tree = get_tree()
			t.call(m.name)
			total += 1
			if t.checks == 0: t.failures.append("made no checks (script error?)")
			if t.failures.is_empty(): print("ok    %s.%s (%d checks)" % [file, m.name, t.checks])
			else:
				failed += 1
				print("FAIL  %s.%s\n      %s" % [file, m.name, "\n      ".join(t.failures.slice(0, 5))])
	print("%d tests, %d failed" % [total, failed])
	get_tree().quit(1 if failed else 0)
