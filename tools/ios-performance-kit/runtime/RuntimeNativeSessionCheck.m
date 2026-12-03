#import "RuntimeNativeSession.h"

// Independent generic UIKit linker consumer. The native publisher used for
// linking is the exact installed shared source extracted by the CI harness.
@interface OriginalNativeConsumer : UIViewController
@property(nonatomic,strong) EmberNativeControlsSession *controls;
@end
@implementation OriginalNativeConsumer
- (void)prepare {
    self.controls=[EmberNativeControlsSession new];
    [self.controls mountInViewController:self container:self.view];
}
- (void)hostSessionChanged:(BOOL)authorized foreground:(BOOL)foreground {
    [self.controls applyVerifiedAuthorization:authorized foreground:foreground];
}
- (void)stop { [self.controls unmount]; self.controls=nil; }
@end
int main(void) { return 0; }
