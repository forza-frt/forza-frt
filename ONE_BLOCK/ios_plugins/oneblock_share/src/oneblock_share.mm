#include "oneblock_share.h"

#import "drivers/apple_embedded/godot_app_delegate.h"

#import <UIKit/UIKit.h>

OneBlockShare *OneBlockShare::instance = nullptr;

// The URL of a cold start arrives before Godot creates its singletons, so it is kept here.
// Read and written on the main thread only: Godot runs its iOS main loop there.
static NSString *launch_url = nil;

// MARK: Deep links

@interface OneBlockShareAppService : NSObject <UIApplicationDelegate, UIWindowSceneDelegate>
@end

@implementation OneBlockShareAppService

- (void)storeURLContexts:(NSSet<UIOpenURLContext *> *)contexts {
	for (UIOpenURLContext *context in contexts) {
		NSString *url = context.URL.absoluteString;
		if (url.length == 0) {
			continue;
		}
		launch_url = [url copy];
		OneBlockShare *singleton = OneBlockShare::get_singleton();
		if (singleton) {
			singleton->call_deferred(SNAME("emit_signal"), SNAME("url_opened"), String::utf8(launch_url.UTF8String));
		}
	}
}

- (void)scene:(UIScene *)scene willConnectToSession:(UISceneSession *)session options:(UISceneConnectionOptions *)connectionOptions {
	[self storeURLContexts:connectionOptions.URLContexts];
}

- (void)scene:(UIScene *)scene openURLContexts:(NSSet<UIOpenURLContext *> *)URLContexts {
	[self storeURLContexts:URLContexts];
}

@end

// Same registration pattern as the official "apn" plugin: static constructors run after
// GDTApplicationDelegate's +load, which creates the list of services.
struct OneBlockShareInitializer {
	OneBlockShareInitializer() {
		[GDTApplicationDelegate addService:[OneBlockShareAppService new]];
	}
};
static OneBlockShareInitializer oneblock_share_initializer;

// MARK: Singleton

void OneBlockShare::_bind_methods() {
	ClassDB::bind_method(D_METHOD("share", "path", "text"), &OneBlockShare::share);
	ClassDB::bind_method(D_METHOD("get_launch_url"), &OneBlockShare::get_launch_url);
	ClassDB::bind_method(D_METHOD("clear_launch_url"), &OneBlockShare::clear_launch_url);

	ADD_SIGNAL(MethodInfo("url_opened", PropertyInfo(Variant::STRING, "url")));
	ADD_SIGNAL(MethodInfo("share_finished", PropertyInfo(Variant::BOOL, "completed")));
}

OneBlockShare *OneBlockShare::get_singleton() {
	return instance;
}

bool OneBlockShare::share(const String &p_path, const String &p_text) {
	ERR_FAIL_COND_V_MSG(![NSThread isMainThread], false, "OneBlockShare.share() must be called on the main thread.");

	NSMutableArray *items = [NSMutableArray array];
	if (!p_path.is_empty()) {
		NSString *path = [NSString stringWithUTF8String:p_path.utf8().get_data()];
		UIImage *image = [UIImage imageWithContentsOfFile:path];
		ERR_FAIL_NULL_V_MSG(image, false, "OneBlockShare: the image could not be read.");
		[items addObject:image];
	}
	if (!p_text.is_empty()) {
		[items addObject:[NSString stringWithUTF8String:p_text.utf8().get_data()]];
	}
	if (items.count == 0) {
		return false;
	}

	UIViewController *presenter = [UIApplication sharedApplication].delegate.window.rootViewController;
	while (presenter.presentedViewController && !presenter.presentedViewController.isBeingDismissed) {
		presenter = presenter.presentedViewController;
	}
	if (!presenter || [presenter isKindOfClass:[UIActivityViewController class]]) {
		return false;
	}

	UIActivityViewController *sheet = [[UIActivityViewController alloc] initWithActivityItems:items applicationActivities:nil];
	sheet.completionWithItemsHandler = ^(UIActivityType type, BOOL completed, NSArray *returned_items, NSError *error) {
		OneBlockShare *singleton = OneBlockShare::get_singleton();
		if (singleton) {
			singleton->call_deferred(SNAME("emit_signal"), SNAME("share_finished"), (bool)completed);
		}
	};

	// iPad shows the sheet as a popover and raises an exception without an anchor.
	UIPopoverPresentationController *popover = sheet.popoverPresentationController;
	if (popover) {
		CGRect bounds = presenter.view.bounds;
		popover.sourceView = presenter.view;
		popover.sourceRect = CGRectMake(CGRectGetMidX(bounds), CGRectGetMidY(bounds), 1.0, 1.0);
		popover.permittedArrowDirections = (UIPopoverArrowDirection)0;
	}

	[presenter presentViewController:sheet animated:YES completion:nil];
	return true;
}

String OneBlockShare::get_launch_url() const {
	return launch_url ? String::utf8(launch_url.UTF8String) : String();
}

void OneBlockShare::clear_launch_url() {
	launch_url = nil;
}

OneBlockShare::OneBlockShare() {
	ERR_FAIL_COND(instance != nullptr);
	instance = this;
}

OneBlockShare::~OneBlockShare() {
	if (instance == this) {
		instance = nullptr;
	}
}
