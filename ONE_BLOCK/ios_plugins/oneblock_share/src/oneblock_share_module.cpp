#include "oneblock_share_module.h"

#include "oneblock_share.h"

#include "core/config/engine.h"

static OneBlockShare *oneblock_share = nullptr;

void register_oneblock_share() {
	oneblock_share = memnew(OneBlockShare);
	Engine::get_singleton()->add_singleton(Engine::Singleton("OneBlockShare", oneblock_share));
}

void unregister_oneblock_share() {
	if (oneblock_share) {
		Engine::get_singleton()->remove_singleton("OneBlockShare");
		memdelete(oneblock_share);
		oneblock_share = nullptr;
	}
}
