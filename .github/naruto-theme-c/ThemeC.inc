    UIViewController *alert = [UIViewController new];
    alert.modalPresentationStyle = UIModalPresentationFullScreen;
    UIView *v = alert.view;
    v.backgroundColor = [UIColor colorWithWhite:0.035 alpha:1];
    UIColor *gold = [UIColor colorWithRed:1 green:0.79 blue:0.13 alpha:1];
    static const unsigned char artwork[] = { THEME_C_BYTES };
    UIImage *image = [UIImage imageWithData:[NSData dataWithBytesNoCopy:(void *)artwork length:sizeof artwork freeWhenDone:NO]];
    UIImageView *art = [[UIImageView alloc] initWithImage:image];
    art.contentMode = UIViewContentModeScaleAspectFit;
    art.translatesAutoresizingMaskIntoConstraints = NO;
    [v addSubview:art];
    UIScrollView *scroll = [UIScrollView new];
    scroll.translatesAutoresizingMaskIntoConstraints = NO;
    scroll.keyboardDismissMode = UIScrollViewKeyboardDismissModeOnDrag;
    [v addSubview:scroll];
    UIStackView *stack = [UIStackView new];
    stack.axis = UILayoutConstraintAxisVertical;
    stack.spacing = 8;
    stack.translatesAutoresizingMaskIntoConstraints = NO;
    [scroll addSubview:stack];
    UILabel *(^label)(NSString *, CGFloat) = ^UILabel *(NSString *s, CGFloat size) {
        UILabel *l = [UILabel new];
        l.text = s;
        l.font = [UIFont systemFontOfSize:size weight:size > 20 ? UIFontWeightBold : UIFontWeightMedium];
        l.textColor = UIColor.whiteColor;
        l.numberOfLines = 0;
        [stack addArrangedSubview:l];
        return l;
    };
    label(@"เปิดใช้งานเกม", 28);
    label(@"ใช้รหัส 36 ตัวจากคำสั่งลัด Cloudflare", 14);
    UITextField *field = [UITextField new];
    field.overrideUserInterfaceStyle = UIUserInterfaceStyleDark;
    field.textColor = UIColor.whiteColor;
    field.tintColor = gold;
    field.placeholder = @"กรอกรหัส";
    field.autocapitalizationType = UITextAutocapitalizationTypeNone;
    field.autocorrectionType = UITextAutocorrectionTypeNo;
    field.borderStyle = UITextBorderStyleRoundedRect;
    field.backgroundColor = [UIColor colorWithWhite:0.13 alpha:1];
    field.leftView = [[UIView alloc] initWithFrame:CGRectMake(0,0,10,1)];
    field.leftViewMode = UITextFieldViewModeAlways;
    [stack addArrangedSubview:field];
    __weak UITextField *weakField = field;
    UIButton *paste = [UIButton buttonWithType:UIButtonTypeSystem];
    paste.frame = CGRectMake(0,0,60,44);
    [paste setTitle:@"วาง" forState:UIControlStateNormal];
    paste.tintColor = gold;
    [paste addAction:[UIAction actionWithHandler:^(UIAction *a) {
        NSString *s = UIPasteboard.generalPasteboard.string;
        if (s.length) weakField.text = s;
    }] forControlEvents:UIControlEventTouchUpInside];
    field.rightView = paste;
    field.rightViewMode = UITextFieldViewModeAlways;
    UIButton *submit = [UIButton buttonWithType:UIButtonTypeSystem];
    submit.backgroundColor = gold;
    submit.layer.cornerRadius = 10;
    submit.titleLabel.font = [UIFont boldSystemFontOfSize:20];
    [submit setTitle:@"เปิดใช้งาน" forState:UIControlStateNormal];
    [submit setTitleColor:UIColor.blackColor forState:UIControlStateNormal];
    [stack addArrangedSubview:submit];
    label(status, 13).textColor = [UIColor colorWithWhite:0.87 alpha:1];
    UIButton *copyButton = [UIButton buttonWithType:UIButtonTypeSystem];
    [copyButton setTitle:@"คัดลอกรหัสเครื่อง (ระบบเดิม)" forState:UIControlStateNormal];
    copyButton.tintColor = gold;
    [stack addArrangedSubview:copyButton];
    UILayoutGuide *safe = v.safeAreaLayoutGuide;
    NSLayoutConstraint *center = [stack.centerYAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.centerYAnchor];
    center.priority = 1000;
    NSLayoutConstraint *bottom = [scroll.bottomAnchor constraintEqualToAnchor:safe.bottomAnchor];
    bottom.priority = 999;
    if (@available(iOS 15.0, *)) {
        [scroll.bottomAnchor constraintLessThanOrEqualToAnchor:v.keyboardLayoutGuide.topAnchor].active = YES;
    }
    [NSLayoutConstraint activateConstraints:@[
        [art.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor],
        [art.trailingAnchor constraintEqualToAnchor:safe.centerXAnchor constant:-8],
        [art.topAnchor constraintEqualToAnchor:v.topAnchor],
        [art.bottomAnchor constraintEqualToAnchor:v.bottomAnchor],
        [scroll.leadingAnchor constraintEqualToAnchor:safe.centerXAnchor constant:8],
        [scroll.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor constant:-12],
        [scroll.topAnchor constraintEqualToAnchor:safe.topAnchor], bottom,
        [stack.leadingAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.leadingAnchor],
        [stack.trailingAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.trailingAnchor],
        [stack.widthAnchor constraintEqualToAnchor:scroll.frameLayoutGuide.widthAnchor],
        [stack.topAnchor constraintGreaterThanOrEqualToAnchor:scroll.contentLayoutGuide.topAnchor constant:6],
        [scroll.contentLayoutGuide.heightAnchor constraintGreaterThanOrEqualToAnchor:scroll.frameLayoutGuide.heightAnchor], center,
        [field.heightAnchor constraintEqualToConstant:46],
        [submit.heightAnchor constraintEqualToConstant:48],
        [copyButton.heightAnchor constraintEqualToConstant:44]
    ]];
    __weak UIViewController *weakAlert = alert;
