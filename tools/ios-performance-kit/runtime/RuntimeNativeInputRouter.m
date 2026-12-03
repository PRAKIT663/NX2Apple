#import "RuntimeNativeInputRouter.h"
#import <QuartzCore/QuartzCore.h>

@implementation EmberNativeInputRouter {
    EmberNativeInputSink _sink;
    EmberNativeInputState _input;
    NSTimer *_expiry;
}
- (instancetype)initWithSink:(EmberNativeInputSink)sink {
    if ((self=[super init])) { _sink=[sink copy]; }
    return self;
}
- (void)cancelExpiry {
    [_expiry invalidate]; _expiry=nil;
}
- (void)armExpiry {
    [self cancelExpiry];
    if (_input.camera_until==0) return;
    double remaining=_input.camera_until-CACurrentMediaTime();
    __weak EmberNativeInputRouter *weakSelf=self;
    _expiry=[NSTimer timerWithTimeInterval:MAX(0.001,remaining) repeats:NO block:^(NSTimer *timer) {
        EmberNativeInputRouter *owner=weakSelf;
        if (!owner || owner->_expiry!=timer) return;
        owner->_expiry=nil;
        if (ember_native_expire_camera(&owner->_input,CACurrentMediaTime())) {
            owner->_sink(owner->_input.state);
        } else { [owner armExpiry]; }
    }];
    [[NSRunLoop mainRunLoop] addTimer:_expiry forMode:NSRunLoopCommonModes];
}
- (void)acceptFrame:(EmberRuntimeInputFrame *)frame {
    NSParameterAssert(NSThread.isMainThread);
    uint64_t buttons=0;
    for (NSString *action in frame.pressedActions) buttons|=ember_native_action(action.UTF8String);
    ember_native_update(&_input,buttons,frame.movementX,frame.movementY,frame.cameraActive,
        frame.cameraDX,frame.cameraDY,CACurrentMediaTime());
    [self armExpiry];
    _sink(_input.state);
}
- (void)neutralize {
    NSParameterAssert(NSThread.isMainThread);
    [self cancelExpiry]; ember_native_reset(&_input); _sink(_input.state);
}
- (void)dealloc { [_expiry invalidate]; }
@end
