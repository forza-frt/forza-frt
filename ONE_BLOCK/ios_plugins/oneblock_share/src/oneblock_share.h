#pragma once

#include "core/object/class_db.h"
#include "core/object/object.h"

// Engine singleton "OneBlockShare".
// Presents the system share sheet and hands over oneblock:// links.
class OneBlockShare : public Object {
	GDCLASS(OneBlockShare, Object);

	static OneBlockShare *instance;
	static void _bind_methods();

public:
	static OneBlockShare *get_singleton();

	// p_path: absolute path of a PNG, or empty for text only.
	// Returns true only if the share sheet was handed to UIKit.
	bool share(const String &p_path, const String &p_text);

	// Last oneblock:// URL that opened the app, or an empty string.
	String get_launch_url() const;
	void clear_launch_url();

	OneBlockShare();
	~OneBlockShare();
};
