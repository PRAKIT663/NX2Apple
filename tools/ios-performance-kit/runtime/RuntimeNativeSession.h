#import <UIKit/UIKit.h>
#import "RuntimeNativeInputRouter.h"

NS_ASSUME_NONNULL_BEGIN
// Reusable session glue for a UIKit app that owns its renderer and the native
// input publisher. No license generation, storage, or content loading.
// All public calls must be made on the main thread by the owning app.
@interface EmberNativeControlsSession : NSObject
- (void)mountInViewController:(UIViewController *)parent container:(UIView *)container;
- (void)applyVerifiedAuthorization:(BOOL)authorized foreground:(BOOL)foreground;
- (void)pause;
- (void)openSettings;
- (void)unmount;
@end
NS_ASSUME_NONNULL_END
