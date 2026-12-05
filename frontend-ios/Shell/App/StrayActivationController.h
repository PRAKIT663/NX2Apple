#import <UIKit/UIKit.h>

@interface StrayActivationController : UIViewController
@property (nonatomic, copy) void (^onAllowed)(void);
@end
