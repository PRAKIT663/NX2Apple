#import <UIKit/UIKit.h>
#import <QuartzCore/QuartzCore.h>
#include <mach/mach.h>
#include <math.h>
#include <stdlib.h>

/* Standalone, original procedural drawing workload. No engine or game assets. */
static double residentMiB(void) {
    mach_task_basic_info_data_t info = {0};
    mach_msg_type_number_t count = MACH_TASK_BASIC_INFO_COUNT;
    if (task_info(mach_task_self(), MACH_TASK_BASIC_INFO, (task_info_t)&info, &count) != KERN_SUCCESS) return -1;
    return (double)info.resident_size / 1048576.0;
}
static int compareDouble(const void *a, const void *b) {
    double x = *(const double *)a, y = *(const double *)b;
    return (x > y) - (x < y);
}
static NSString *thermalName(NSProcessInfoThermalState state) {
    switch (state) {
        case NSProcessInfoThermalStateNominal: return @"Nominal";
        case NSProcessInfoThermalStateFair: return @"Fair";
        case NSProcessInfoThermalStateSerious: return @"Serious";
        case NSProcessInfoThermalStateCritical: return @"Critical";
        default: return @"Unknown";
    }
}

@interface SampleView : UIView
@property(nonatomic) double phase;
@property(nonatomic) NSInteger shapeCount;
@end
@implementation SampleView
- (void)drawRect:(CGRect)rect {
    (void)rect;
    CGContextRef context = UIGraphicsGetCurrentContext();
    if (!context) return;
    double w = self.bounds.size.width, h = self.bounds.size.height;
    CGContextSetRGBFillColor(context, 0.025, 0.055, 0.095, 1);
    CGContextFillRect(context, self.bounds);
    for (NSInteger i=0; i<self.shapeCount; i++) {
        double a = self.phase * (0.7 + (i % 7) * 0.07) + i * 2.399963;
        double radius = 8 + (i % 7) * 2;
        double x = w * (0.5 + 0.44 * sin(a));
        double y = h * (0.5 + 0.44 * cos(a * 1.13));
        CGContextSetRGBFillColor(context, 0.2 + 0.3 * (1+sin(a)), 0.3 + 0.25 * (1+cos(a)), 0.85, 0.65);
        CGContextFillEllipseInRect(context, CGRectMake(x-radius, y-radius, radius*2, radius*2));
    }
}
@end

@interface BenchmarkController : UIViewController
@end
@implementation BenchmarkController {
    CADisplayLink *_link;
    SampleView *_sample;
    UILabel *_stats;
    double _last, _windowSeconds, _peakRAM, _elapsed;
    double _intervals[512];
    NSUInteger _count, _late;
}
- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = UIColor.blackColor;
    _sample = [SampleView new];
    _sample.shapeCount = 144;
    _sample.translatesAutoresizingMaskIntoConstraints = NO;
    _stats = [UILabel new];
    _stats.translatesAutoresizingMaskIntoConstraints = NO;
    _stats.textColor = UIColor.whiteColor;
    _stats.font = [UIFont monospacedDigitSystemFontOfSize:15 weight:UIFontWeightMedium];
    _stats.numberOfLines = 0;
    _stats.text = @"Original synthetic drawing benchmark\nWarming up…";
    [self.view addSubview:_sample];
    [self.view addSubview:_stats];
    UILayoutGuide *safe = self.view.safeAreaLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [_stats.topAnchor constraintEqualToAnchor:safe.topAnchor constant:16],
        [_stats.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor constant:16],
        [_stats.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor constant:-16],
        [_stats.heightAnchor constraintEqualToConstant:192],
        [_sample.topAnchor constraintEqualToAnchor:_stats.bottomAnchor constant:12],
        [_sample.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor],
        [_sample.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor],
        [_sample.bottomAnchor constraintEqualToAnchor:safe.bottomAnchor]
    ]];
    [NSNotificationCenter.defaultCenter addObserver:self selector:@selector(pause:) name:UIApplicationWillResignActiveNotification object:nil];
    [NSNotificationCenter.defaultCenter addObserver:self selector:@selector(resume:) name:UIApplicationDidBecomeActiveNotification object:nil];
    _link = [CADisplayLink displayLinkWithTarget:self selector:@selector(tick:)];
    _link.preferredFramesPerSecond = 60;
    [_link addToRunLoop:NSRunLoop.mainRunLoop forMode:NSRunLoopCommonModes];
}
- (void)resetWindow { _last = 0; _windowSeconds = 0; _count = 0; _late = 0; }
- (void)pause:(NSNotification *)note { (void)note; _link.paused = YES; [self resetWindow]; }
- (void)resume:(NSNotification *)note { (void)note; [self resetWindow]; _link.paused = NO; }
- (void)tick:(CADisplayLink *)link {
    if (_last > 0) {
        double delta = link.timestamp - _last;
        if (delta > 0 && isfinite(delta) && _count < 512) {
            _intervals[_count++] = delta * 1000.0;
            _windowSeconds += delta;
            _elapsed += delta;
            double expected = link.targetTimestamp - link.timestamp;
            if (expected > 0 && delta > expected * 1.5) _late++;
        }
    }
    _last = link.timestamp;
    NSProcessInfoThermalState thermal = NSProcessInfo.processInfo.thermalState;
    // Only this synthetic workload changes; it does not represent internal game resolution.
    _sample.shapeCount = thermal >= NSProcessInfoThermalStateCritical ? 0 : thermal >= NSProcessInfoThermalStateSerious ? 48 : 144;
    _sample.phase = _elapsed;
    [_sample setNeedsDisplay];
    if ((_windowSeconds >= 2.0 || _count == 512) && _count > 0) {
        qsort(_intervals, _count, sizeof(double), compareDouble);
        double p95 = _intervals[(NSUInteger)ceil(_count * 0.95) - 1];
        double fps = _count / _windowSeconds;
        double ram = residentMiB();
        if (ram >= 0) _peakRAM = fmax(_peakRAM, ram);
        NSString *ramText = ram < 0 ? @"Unavailable" : [NSString stringWithFormat:@"%.1f / %.1f MiB", ram, _peakRAM];
        NSString *profile = [NSBundle.mainBundle objectForInfoDictionaryKey:@"BenchmarkProfile"] ?: @"Unknown";
        _stats.text = [NSString stringWithFormat:@"Synthetic benchmark · %@\nCallback FPS: %.1f | P95: %.2f ms\nLate callbacks: %lu / %lu\nResident RAM / peak: %@\nThermal: %@ | %ld shapes\nElapsed: %.0f s · not game/GPU FPS", profile, fps, p95, (unsigned long)_late, (unsigned long)_count, ramText, thermalName(thermal), (long)_sample.shapeCount, _elapsed];
        NSLog(@"%@", _stats.text);
        _windowSeconds = 0; _count = 0; _late = 0;
    }
}
@end

@interface BenchmarkDelegate : UIResponder <UIApplicationDelegate>
@property(nonatomic, strong) UIWindow *window;
@end
@implementation BenchmarkDelegate
- (BOOL)application:(UIApplication *)application didFinishLaunchingWithOptions:(NSDictionary *)options {
    (void)application; (void)options;
    self.window = [[UIWindow alloc] initWithFrame:UIScreen.mainScreen.bounds];
    self.window.rootViewController = [BenchmarkController new];
    [self.window makeKeyAndVisible];
    return YES;
}
@end
int main(int argc, char *argv[]) {
    @autoreleasepool { return UIApplicationMain(argc, argv, nil, NSStringFromClass(BenchmarkDelegate.class)); }
}
