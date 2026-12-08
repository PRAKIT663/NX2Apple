#import "DemonSlayer2Preset.h"
#import "vpad_layout.h"

static void bmInstallPad(S2AVPadLayoutStore *store) {
    NSURL *marker = [store.directory URLByAppendingPathComponent:@".ds2-pad-v1"];
    if ([NSFileManager.defaultManager fileExistsAtPath:marker.path]) return;
    NSError *error = nil;
    NSData *data = [NSData dataWithBytes:bmPresetJSON length:sizeof(bmPresetJSON) - 1];
    S2AVPadLayout *preset = [S2AVPadLayout readData:data error:&error];
    if (!preset) { NSLog(@"DemonSlayer2 pad: %@", error.localizedDescription); return; }
    BOOL exists = NO;
    for (S2AVPadLayout *layout in store.layouts)
        if ([layout.identifier isEqual:preset.identifier]) { exists = YES; break; }
    if (!exists && ![store saveLayout:preset error:&error]) { NSLog(@"DemonSlayer2 pad: %@", error.localizedDescription); return; }
    if (!store.manualChosen && [store.selectedIdentifier isEqual:S2AVPadLayoutDefaultIdentifier]) {
        if (![store applyKeyStyles:preset.keyStyles error:&error] ||
            ![store selectIdentifier:preset.identifier error:&error]) {
            NSLog(@"DemonSlayer2 pad: %@", error.localizedDescription);
            return;
        }
    }
    if ([store.selectedIdentifier isEqual:preset.identifier] && ![store markManual:&error]) return;
    [[NSData data] writeToURL:marker options:NSDataWritingAtomic error:nil];
}

@interface DemonSlayer2ActionKey : UILabel
@property(nonatomic, strong) UILabel *badge;
- (void)displayInput:(NSString *)identifier glyph:(NSString *)glyph;
- (void)setGamePressed:(BOOL)pressed;
@end

@implementation DemonSlayer2ActionKey
- (void)displayInput:(NSString *)identifier glyph:(NSString *)glyph {
    self.text = glyph;
    self.badge = [UILabel new];
    self.badge.text = identifier;
    self.badge.textColor = UIColor.whiteColor;
    self.badge.textAlignment = NSTextAlignmentCenter;
    self.badge.backgroundColor = [UIColor colorWithRed:0.16 green:0.14 blue:0.28 alpha:1];
    self.badge.clipsToBounds = YES;
    self.badge.isAccessibilityElement = NO;
    [self addSubview:self.badge];
    [self setGamePressed:NO];
}
- (void)setGamePressed:(BOOL)pressed {
    BOOL primary = [self.accessibilityLabel isEqual:@"A"];
    self.layer.backgroundColor = (pressed ? [UIColor colorWithRed:1 green:.84 blue:.39 alpha:.96] :
        primary ? [UIColor colorWithRed:.67 green:.14 blue:.42 alpha:.9] :
                  [UIColor colorWithRed:.27 green:.22 blue:.59 alpha:.9]).CGColor;
    self.layer.borderColor = [UIColor colorWithRed:1 green:.78 blue:.30 alpha:1].CGColor;
}
- (void)layoutSubviews {
    [super layoutSubviews];
    CGFloat side = MIN(self.bounds.size.width, self.bounds.size.height);
    if (side <= 0) return;
    self.font = [UIFont boldSystemFontOfSize:side * .52];
    CGFloat badge = side * .33;
    self.badge.frame = CGRectMake(CGRectGetMaxX(self.bounds) - badge, CGRectGetMaxY(self.bounds) - badge, badge, badge);
    self.badge.layer.cornerRadius = badge / 2;
    self.badge.font = [UIFont boldSystemFontOfSize:badge * .70];
}
@end
