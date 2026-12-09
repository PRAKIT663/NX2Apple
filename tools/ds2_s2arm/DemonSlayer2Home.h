static NSDictionary *bmReadLayout(void) {
    NSMutableDictionary *result = [bmDefaults() mutableCopy];
    NSDictionary *saved = [NSUserDefaults.standardUserDefaults dictionaryForKey:bmSavedLayout];
    for (NSString *k in result.allKeys) {
        NSArray *a=saved[k];
        if (![a isKindOfClass:NSArray.class] || a.count!=4) continue;
        BOOL valid=YES;
        for (id v in a) if (![v isKindOfClass:NSNumber.class] || !isfinite([v doubleValue])) valid=NO;
        if (valid && [a[0] doubleValue]>=0 && [a[0] doubleValue]<=1 && [a[1] doubleValue]>=0 &&
            [a[1] doubleValue]<=1 && [a[2] doubleValue]>=.07 && [a[2] doubleValue]<=.68) result[k]=a;
    }
    return result;
}
static CGRect bmFrame(NSString *k, NSArray *a, CGRect safe) {
    UIImage *im=bmArt(k);
    CGFloat w=MIN(safe.size.width, MIN(safe.size.width,safe.size.height)*[a[2] doubleValue]);
    CGFloat h=MIN(safe.size.height,im ? w*im.size.height/im.size.width : w);
    CGFloat x=MAX(0,MIN(safe.size.width-w,safe.size.width*[a[0] doubleValue]-w/2));
    CGFloat y=MAX(0,MIN(safe.size.height-h,safe.size.height*[a[1] doubleValue]-h/2));
    return CGRectMake(safe.origin.x+x,safe.origin.y+y,w,h);
}
static int bmDirections(CGPoint p, CGRect r) {
    if (CGRectIsEmpty(r) || !CGRectContainsPoint(r,p)) return -1;
    double x=(p.x-CGRectGetMidX(r))/(r.size.width*.5), y=(p.y-CGRectGetMidY(r))/(r.size.height*.5);
    if (hypot(x,y)>1.03) return -1;
    if (hypot(x,y)<.16) return 0;
    static const int bits[]={8,10,2,6,4,5,1,9};
    return bits[((int)floor(atan2(y,x)*4/M_PI+8.5))%8];
}

@interface PortThaiLayoutEditor : UIViewController
@property(nonatomic,strong) UIView *canvas;
@property(nonatomic,strong) UIStackView *toolbar;
@property(nonatomic,strong) UISlider *scale;
@property(nonatomic,strong) UIButton *add;
@property(nonatomic,copy) NSString *selected;
@property(nonatomic,strong) NSMutableDictionary *layout;
@property(nonatomic,strong) NSMutableDictionary<NSString *,UIButton *> *keys;
@property(nonatomic,copy) dispatch_block_t onClose;
@end
@implementation PortThaiLayoutEditor
- (void)viewDidLoad {
    [super viewDidLoad]; self.view.backgroundColor=[UIColor colorWithRed:.10 green:.11 blue:.22 alpha:1];
    self.layout=[bmReadLayout() mutableCopy]; self.keys=[NSMutableDictionary new]; self.selected=@"A";
    self.canvas=[UIView new]; [self.view addSubview:self.canvas];
    for (NSString *k in bmControlIDs()) {
        UIButton *b=[UIButton buttonWithType:UIButtonTypeCustom]; self.keys[k]=b;
        b.accessibilityIdentifier=k; b.accessibilityLabel=bmName(k);
        UIImage *im=bmArt(k); if (im) [b setImage:im forState:UIControlStateNormal];
        else { [b setTitle:k forState:UIControlStateNormal]; b.backgroundColor=UIColor.darkGrayColor; }
        b.imageView.contentMode=UIViewContentModeScaleAspectFit;
        [b addTarget:self action:@selector(pick:) forControlEvents:UIControlEventTouchUpInside];
        [b addGestureRecognizer:[[UIPanGestureRecognizer alloc] initWithTarget:self action:@selector(drag:)]];
        [self.canvas addSubview:b];
    }
    UIButton *(^button)(NSString *, SEL)=^UIButton *(NSString *s,SEL action) {
        UIButton *b=[UIButton buttonWithType:UIButtonTypeSystem]; [b setTitle:s forState:UIControlStateNormal];
        [b addTarget:self action:action forControlEvents:UIControlEventTouchUpInside]; return b; };
    self.add=[UIButton buttonWithType:UIButtonTypeSystem]; [self.add setTitle:@"เพิ่มปุ่ม" forState:UIControlStateNormal];
    self.add.showsMenuAsPrimaryAction=YES; self.scale=[UISlider new]; self.scale.minimumValue=.07; self.scale.maximumValue=.68;
    self.scale.accessibilityLabel=@"ขนาดปุ่มที่เลือก";
    [self.scale addTarget:self action:@selector(resize) forControlEvents:UIControlEventValueChanged];
    self.toolbar=[[UIStackView alloc] initWithArrangedSubviews:@[button(@"กลับ",@selector(closeEditor)),self.add, self.scale,
        button(@"ซ่อน",@selector(hideKey)),button(@"บันทึก",@selector(save))]];
    self.toolbar.spacing=14; self.toolbar.tintColor=UIColor.whiteColor; [self.view addSubview:self.toolbar];
    [self refresh];
}
- (void)viewDidLayoutSubviews {
    [super viewDidLayoutSubviews]; CGRect r=self.view.safeAreaLayoutGuide.layoutFrame;
    self.toolbar.frame=CGRectMake(r.origin.x+8,r.origin.y,r.size.width-16,44);
    CGRect area=CGRectMake(r.origin.x,r.origin.y+46,r.size.width,MAX(1,r.size.height-46));
    CGFloat aspect=r.size.width/MAX(1,r.size.height);
    CGFloat w=MIN(area.size.width,area.size.height*aspect), h=w/aspect;
    self.canvas.frame=CGRectMake(CGRectGetMidX(area)-w/2,CGRectGetMidY(area)-h/2,w,h);
    for (NSString *k in self.keys) self.keys[k].frame=bmFrame(k,self.layout[k],self.canvas.bounds);
}
- (void)refresh {
    NSMutableArray *items=[NSMutableArray new]; __weak typeof(self) weak=self;
    for (NSString *k in bmControlIDs()) {
        UIButton *b=self.keys[k]; b.hidden=![self.layout[k][3] boolValue]; b.layer.borderWidth=[k isEqual:self.selected]?2:0;
        b.layer.borderColor=UIColor.whiteColor.CGColor; b.layer.cornerRadius=8;
        if (b.hidden) [items addObject:[UIAction actionWithTitle:bmName(k) image:nil identifier:nil handler:^(UIAction *action){
            PortThaiLayoutEditor *s=weak; if (!s) return;
            NSMutableArray *a=[s.layout[k] mutableCopy]; a[3]=@YES; s.layout[k]=a; s.selected=k; [s refresh]; }]];
    }
    self.scale.value=[self.layout[self.selected][2] floatValue]; self.add.menu=[UIMenu menuWithTitle:@"" children:items]; self.add.enabled=items.count>0;
    [self.view setNeedsLayout];
}
- (void)pick:(UIButton *)b { self.selected=b.accessibilityIdentifier; [self refresh]; }
- (void)drag:(UIPanGestureRecognizer *)g {
    NSString *k=g.view.accessibilityIdentifier; if (g.state==UIGestureRecognizerStateBegan) { self.selected=k; [self refresh]; }
    CGPoint off=[g translationInView:self.canvas]; [g setTranslation:CGPointZero inView:self.canvas];
    CGRect r=self.canvas.bounds; if (CGRectIsEmpty(r)) return;
    CGPoint c=g.view.center; CGFloat hw=g.view.bounds.size.width/2,hh=g.view.bounds.size.height/2;
    NSMutableArray *a=[self.layout[k] mutableCopy]; a[0]=@(MAX(hw,MIN(r.size.width-hw,c.x+off.x))/r.size.width);
    a[1]=@(MAX(hh,MIN(r.size.height-hh,c.y+off.y))/r.size.height);
    self.layout[k]=a; g.view.frame=bmFrame(k,a,r);
}
- (void)resize { NSMutableArray *a=[self.layout[self.selected] mutableCopy]; a[2]=@(self.scale.value); self.layout[self.selected]=a; [self.view setNeedsLayout]; }
- (void)hideKey {
    if ([self.selected isEqual:@"GEAR"] || [self.selected isEqual:@"MOVE"] || [self.selected isEqual:@"A"]) return;
    NSMutableArray *a=[self.layout[self.selected] mutableCopy]; a[3]=@NO; self.layout[self.selected]=a; self.selected=@"A"; [self refresh];
}
- (void)closeEditor { [self dismissViewControllerAnimated:YES completion:self.onClose]; }
- (void)save {
    [NSUserDefaults.standardUserDefaults setObject:self.layout forKey:bmSavedLayout];
    [self dismissViewControllerAnimated:YES completion:self.onClose];
}
@end

static NSArray<NSNumber *> *bmOutputChoices(void) { return @[@480, @540, @720, @1080]; }
static NSInteger bmOutputHeight(void) {
    NSInteger value = [NSUserDefaults.standardUserDefaults integerForKey:PORT_OUTPUT_KEY];
    return [bmOutputChoices() containsObject:@(value)] ? value : nrDefaultHeight();
}
// Read at cold launch, before S2Arm initializes Metal and its presentation queue.
typedef NS_ENUM(NSInteger, DS2RenderMode) {
    DS2RenderAutomatic,
    DS2RenderNative30,
    DS2RenderSerial30,
    DS2RenderRE4A16
};

static NSString *const ds2RenderModeKey = @"DS2RenderMode";
static NSArray<NSString *> *ds2RenderModeNames(void) {
    return @[@"ตามการตั้งค่า S2Arm", @"30 FPS ปิดการสร้างเฟรม", @"30 FPS ปิดการสร้างเฟรม + ทดลองวาดแบบเธรดเดียว", @"RE4 A16 · Handheld"];
}

static DS2RenderMode ds2RenderMode(void) {
    NSUserDefaults *defaults = NSUserDefaults.standardUserDefaults;
    if (![defaults objectForKey:ds2RenderModeKey])
        return DS2_DEFAULT_RE4 ? DS2RenderRE4A16 : DS2RenderAutomatic;
    NSInteger value = [defaults integerForKey:ds2RenderModeKey];
    return value >= DS2RenderAutomatic && value <= DS2RenderRE4A16 ? (DS2RenderMode)value : DS2RenderAutomatic;
}

static void ds2ApplyRenderMode(DS2RenderMode mode) {
    fprintf(stderr, "[DS2] %s; selected render mode %ld\n", DS2_RENDER_MARKER, (long)mode);
    if (mode == DS2RenderRE4A16) {
        setenv("S2A_DOCKED", "0", 1);
        setenv("DM_PRESENT_FI", "0", 1);
        setenv("S2A_SCALING_FILTER", "Bilinear", 1);
        setenv("S2A_HDR", "off", 1);
        setenv("S2A_HDR_SDR_MAP", "0", 1);
        setenv("DM_NVN_ENC_THREAD", "1", 1);
        setenv("DM_NVN_SHPRE", "1", 1);
        [NSUserDefaults.standardUserDefaults registerDefaults:@{@"S2APerfHUD": @YES}];
        return;
    }
    if (mode == DS2RenderAutomatic) return;
    setenv("DM_PRESENT_FI", "0", 1);
    setenv("S2A_FPS60", "0", 1);
    setenv("S2A_FPS", "30", 1);
    if (mode == DS2RenderSerial30) setenv("DM_NVN_ENC_THREAD", "0", 1);
    fprintf(stderr, "[DS2] native-30 comparison: interpolation off, Metal encoding %s\n",
            mode == DS2RenderSerial30 ? "serial" : "engine default");
}

@interface PortThaiHome : UIViewController
@property(nonatomic,copy) dispatch_block_t onPlay;
@end
@implementation PortThaiHome
- (void)viewDidLoad {
    [super viewDidLoad]; self.view.backgroundColor=[UIColor colorWithRed:.10 green:.11 blue:.23 alpha:1];
    UILabel *title=[UILabel new]; title.text=PORT_TITLE; title.font=[UIFont boldSystemFontOfSize:27]; title.textColor=UIColor.whiteColor;
    UIStackView *s=[[UIStackView alloc] initWithArrangedSubviews:@[title]]; s.axis=UILayoutConstraintAxisVertical;
    s.spacing=8; s.alignment=UIStackViewAlignmentCenter; s.translatesAutoresizingMaskIntoConstraints=NO;
    for (NSString *t in @[@"เริ่มเกม",@"ปรับผังปุ่ม",@"ตั้งค่าเกม",@"ม็อดภาษาไทย"]) {
        UIButton *b=[UIButton buttonWithType:UIButtonTypeSystem]; UIButtonConfiguration *conf=[UIButtonConfiguration tintedButtonConfiguration];
        conf.title=t; conf.baseForegroundColor=UIColor.whiteColor; b.configuration=conf;
        SEL action=[t isEqual:@"เริ่มเกม"]?@selector(play):[t isEqual:@"ปรับผังปุ่ม"]?@selector(editPad):[t isEqual:@"ม็อดภาษาไทย"]?@selector(mods):@selector(settings);
        [b addTarget:self action:action forControlEvents:UIControlEventTouchUpInside]; [s addArrangedSubview:b];
        [b.widthAnchor constraintEqualToConstant:222].active=YES;
    }
    UILabel *resolutionLabel = [UILabel new];
    resolutionLabel.text = @"ความละเอียดภาพ";
    resolutionLabel.textColor = UIColor.whiteColor;
    [s addArrangedSubview:resolutionLabel];
    NSArray *heights = bmOutputChoices();
    NSMutableArray *labels = [NSMutableArray new];
    for (NSNumber *height in heights) [labels addObject:[height.stringValue stringByAppendingString:@"p"]];
    UISegmentedControl *selector = [[UISegmentedControl alloc] initWithItems:labels];
    selector.selectedSegmentIndex = [heights indexOfObject:@(bmOutputHeight())];
    selector.accessibilityLabel = resolutionLabel.text;
    [NSUserDefaults.standardUserDefaults setInteger:bmOutputHeight() forKey:PORT_OUTPUT_KEY];
    [selector addTarget:self action:@selector(changeOutputHeight:) forControlEvents:UIControlEventValueChanged];
    [s addArrangedSubview:selector];
    [self.view addSubview:s]; [NSLayoutConstraint activateConstraints:@[[s.centerXAnchor constraintEqualToAnchor:self.view.safeAreaLayoutGuide.centerXAnchor],
        [s.centerYAnchor constraintEqualToAnchor:self.view.safeAreaLayoutGuide.centerYAnchor]]];
}
- (void)changeOutputHeight:(UISegmentedControl *)sender {
    NSInteger index = sender.selectedSegmentIndex;
    NSArray *heights = bmOutputChoices();
    if (index >= 0 && index < (NSInteger)heights.count)
        [NSUserDefaults.standardUserDefaults setObject:heights[index] forKey:PORT_OUTPUT_KEY];
}
- (void)mods {
    UIViewController *panel = s2a_mods_controller();
    panel.navigationItem.leftBarButtonItem = [[UIBarButtonItem alloc] initWithTitle:@"กลับ" style:UIBarButtonItemStylePlain target:self action:@selector(closeMods)];
    [self presentViewController:[[UINavigationController alloc] initWithRootViewController:panel] animated:YES completion:nil];
}
- (void)closeMods { [self dismissViewControllerAnimated:YES completion:nil]; }
- (void)play {
    ds2ApplyRenderMode(ds2RenderMode());
    if ([NSUserDefaults.standardUserDefaults boolForKey:@"DemonSlayer2TextureCompatibility"])
        setenv("DM_TEST_NO_BC", "1", 1);
    if (self.onPlay) self.onPlay();
}
- (void)editPad { PortThaiLayoutEditor *vc=[PortThaiLayoutEditor new]; vc.modalPresentationStyle=UIModalPresentationFullScreen; [self presentViewController:vc animated:YES completion:nil]; }
- (void)settings {
    UIAlertController *sheet = [UIAlertController alertControllerWithTitle:@"ตั้งค่าภาพเกม"
        message:@"เลือกความละเอียดที่เกมใช้วาดภาพ ส่วนความละเอียดภาพออกเลือกได้ที่หน้าแรก"
        preferredStyle:UIAlertControllerStyleAlert];
    NSUserDefaults *prefs = s2a_ios_settings_defaults();
    BOOL compat = [NSUserDefaults.standardUserDefaults boolForKey:@"DemonSlayer2TextureCompatibility"];
    NSString *toggle = compat ? @"พื้นผิว: เข้ากันได้ → เปลี่ยนเป็นอัตโนมัติ" : @"พื้นผิว: อัตโนมัติ → ทดสอบถอดรหัส BC";
    [sheet addAction:[UIAlertAction actionWithTitle:toggle style:UIAlertActionStyleDefault handler:^(UIAlertAction *action) {
        [NSUserDefaults.standardUserDefaults setBool:!compat forKey:@"DemonSlayer2TextureCompatibility"];
    }]];
    NSArray<NSString *> *modes = ds2RenderModeNames();
    DS2RenderMode currentMode = ds2RenderMode();
    [modes enumerateObjectsUsingBlock:^(NSString *title, NSUInteger index, BOOL *stop) {
        NSString *label = index == (NSUInteger)currentMode ? [@"✓ " stringByAppendingString:title] : title;
        [sheet addAction:[UIAlertAction actionWithTitle:label style:UIAlertActionStyleDefault handler:^(UIAlertAction *action) {
            [NSUserDefaults.standardUserDefaults setInteger:(NSInteger)index forKey:ds2RenderModeKey];
        }]];
    }];
    for (NSString *scale in @[@"0.5", @"0.75", @"1"]) {
        NSString *label = [NSString stringWithFormat:@"ความละเอียดภายใน %@×", scale];
        [sheet addAction:[UIAlertAction actionWithTitle:label style:UIAlertActionStyleDefault handler:^(UIAlertAction *action) {
            [prefs setObject:scale forKey:@"S2AResolutionScale"];
        }]];
    }
    [sheet addAction:[UIAlertAction actionWithTitle:@"ตั้งค่าขั้นสูงของ S2Arm" style:UIAlertActionStyleDefault handler:^(UIAlertAction *action) {
        [self dismissViewControllerAnimated:YES completion:^{ s2a_settings_present(self); }];
    }]];
    [sheet addAction:[UIAlertAction actionWithTitle:@"กลับ" style:UIAlertActionStyleCancel handler:nil]];
    [self presentViewController:sheet animated:YES completion:nil];
}
@end
