// Only included by the empty shell. Preview the same Files snapshot and
// safe-area geometry without loading a game or manufacturing game input.
#import "NXButtonFiles.h"

@interface NXButtonPreview : UIViewController
@end

@implementation NXButtonPreview {
    NXButtonFiles *_files;
    UIButton *_buttons[NXCount];
    UIButton *_reload;
}

- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = [UIColor colorWithRed:.045 green:.075 blue:.12 alpha:1];
    for (int i = 0; i < NXCount; ++i) {
        UIButton *b = [UIButton buttonWithType:UIButtonTypeCustom];
        b.accessibilityLabel = NXNames[i];
        b.titleLabel.adjustsFontSizeToFitWidth = YES;
        b.titleLabel.minimumScaleFactor = .4;
        b.contentHorizontalAlignment = UIControlContentHorizontalAlignmentFill;
        b.contentVerticalAlignment = UIControlContentVerticalAlignmentFill;
        b.titleLabel.textAlignment = NSTextAlignmentCenter;
        b.imageView.contentMode = UIViewContentModeScaleAspectFit;
        _buttons[i] = b;
        [self.view addSubview:b];
    }
    _reload = [UIButton buttonWithType:UIButtonTypeSystem];
    [_reload setImage:[UIImage systemImageNamed:@"arrow.clockwise"] forState:UIControlStateNormal];
    _reload.accessibilityLabel = @"Reload";
    [_reload addTarget:self action:@selector(reloadFiles) forControlEvents:UIControlEventTouchUpInside];
    [self.view addSubview:_reload];
    UIButton *close = [UIButton buttonWithType:UIButtonTypeSystem];
    [close setImage:[UIImage systemImageNamed:@"xmark.circle.fill"] forState:UIControlStateNormal];
    close.accessibilityLabel = @"Close";
    [close addTarget:self action:@selector(closePreview) forControlEvents:UIControlEventTouchUpInside];
    close.translatesAutoresizingMaskIntoConstraints = NO;
    [self.view addSubview:close];
    [NSLayoutConstraint activateConstraints:@[
        [close.centerXAnchor constraintEqualToAnchor:self.view.safeAreaLayoutGuide.centerXAnchor constant:23],
        [close.topAnchor constraintEqualToAnchor:self.view.safeAreaLayoutGuide.topAnchor],
        [close.widthAnchor constraintEqualToConstant:44], [close.heightAnchor constraintEqualToConstant:44]
    ]];
    [self reloadFiles];
}

- (void)closePreview { [self dismissViewControllerAnimated:YES completion:nil]; }

- (void)reloadFiles {
    _files = [NXButtonFiles new];
    _reload.tintColor = _files ? UIColor.systemBlueColor : UIColor.systemOrangeColor;
    for (int i = 0; i < NXCount; ++i) {
        UIButton *b = _buttons[i];
        b.hidden = !_files;
        if (!_files) continue;
        UIImage *image = _files->image[i];
        [b setImage:image forState:UIControlStateNormal];
        [b setTitle:image ? nil : NXNames[i] forState:UIControlStateNormal];
        b.layer.borderColor = UIColor.lightGrayColor.CGColor;
        b.layer.borderWidth = image ? 0 : 1;
        b.backgroundColor = image ? UIColor.clearColor : [UIColor colorWithWhite:1 alpha:.15];
        b.alpha = _files->spec[i].opacity;
    }
    [self.view setNeedsLayout];
}

- (void)viewDidLayoutSubviews {
    [super viewDidLayoutSubviews];
    CGRect area = self.view.safeAreaLayoutGuide.layoutFrame;
    _reload.frame = CGRectMake(CGRectGetMidX(area)-45, CGRectGetMinY(area), 44, 44);
    if (!_files) return;
    [_files fit:area];
    for (int i = 0; i < NXCount; ++i) {
        NXTarget t = _files->target[i];
        _buttons[i].bounds = CGRectMake(0, 0, 2*t.r, 2*t.r);
        _buttons[i].center = CGPointMake(t.x, t.y);
        _buttons[i].layer.cornerRadius = t.r;
    }
}
@end

static void nxInstallPreview(UIViewController *library) {
    __weak UIViewController *host = library;
    UIButton *open = [UIButton buttonWithType:UIButtonTypeSystem];
    open.configuration = UIButtonConfiguration.filledButtonConfiguration;
    [open setImage:[UIImage systemImageNamed:@"gamecontroller.fill"] forState:UIControlStateNormal];
    open.accessibilityLabel = @"Preview custom buttons";
    [open addAction:[UIAction actionWithHandler:^(UIAction *action) {
        NXButtonPreview *vc = [NXButtonPreview new];
        vc.modalPresentationStyle = UIModalPresentationFullScreen;
        [host presentViewController:vc animated:YES completion:nil];
    }] forControlEvents:UIControlEventTouchUpInside];
    open.translatesAutoresizingMaskIntoConstraints = NO;
    [library.view addSubview:open];
    [NSLayoutConstraint activateConstraints:@[
        [open.trailingAnchor constraintEqualToAnchor:library.view.safeAreaLayoutGuide.trailingAnchor constant:-16],
        [open.bottomAnchor constraintEqualToAnchor:library.view.safeAreaLayoutGuide.bottomAnchor constant:-68],
        [open.widthAnchor constraintEqualToConstant:56], [open.heightAnchor constraintEqualToConstant:48]
    ]];
}
