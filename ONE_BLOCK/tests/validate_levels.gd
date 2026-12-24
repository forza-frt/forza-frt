extends SceneTree
## Proves every level solvable with the in-game solver.
##   godot --headless --path . -s tests/validate_levels.gd -- [shard=0/4] [out=res://build/v0.json]


func _init() -> void:
	var shard := 0
	var shards := 1
	var out := ""
	for a in OS.get_cmdline_user_args():
		if a.begins_with("shard="):
			shard = int(a.trim_prefix("shard=").get_slice("/", 0))
			shards = int(a.get_slice("/", 1))
		if a.begins_with("out="): out = a.trim_prefix("out=")
	var reports: Array = []
	var failed := 0
	var index := 0
	for world: String in ["garden", "ice", "space", "daily"]:
		var dir := "res://levels/" + world
		var files := Array(DirAccess.get_files_at(dir)).filter(func(f: String) -> bool: return f.ends_with(".json"))
		files.sort()
		for f: String in files:
			index += 1
			if index % shards != shard: continue
			var r := LevelValidator.validate(LevelData.from_file(dir + "/" + f))
			reports.append(r)
			if not r.errors.is_empty(): failed += 1
			print("%s %-7s %3d %-18s optimal=%2d pushes=%2d nodes=%6d %5d ms %s" % ["ok  " if r.errors.is_empty() else "FAIL",
				r.world, r.id, r.name, r.optimal, r.pushes, r.nodes, r.msec, "; ".join(r.errors)])
	if out: FileAccess.open(out, FileAccess.WRITE).store_string(JSON.stringify(reports))
	print("validated %d levels, %d failed" % [reports.size(), failed])
	quit(1 if failed else 0)
