#import <Foundation/Foundation.h>
#import <EmberRuntimeControls/EmberRuntimeControls-Swift.h>
#import "RuntimeNativeInput.h"

NS_ASSUME_NONNULL_BEGIN
// The host owns the sole virtual-touch publisher. It can merge this state
// with other existing host-owned inputs before calling dm_input_set.
typedef void (^EmberNativeInputSink)(EmberNativeInput state);
@interface EmberNativeInputRouter : NSObject
- (instancetype)initWithSink:(EmberNativeInputSink)sink;
- (instancetype)init NS_UNAVAILABLE;
- (void)acceptFrame:(EmberRuntimeInputFrame *)frame;
- (void)neutralize;
@end
NS_ASSUME_NONNULL_END
