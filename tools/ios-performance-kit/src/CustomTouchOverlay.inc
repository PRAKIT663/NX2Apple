// Included inside @implementation DmGamepad; the established native owner map,
// recompute(), reset(), controller visibility and game-touch publisher remain authoritative.
static NSString *const dm_files_names[] = {@"A",@"B",@"X",@"Y",@"L3",@"R3",@"L",@"R",
    @"ZL",@"ZR",@"Plus",@"Minus",@"Dpad_Left",@"Dpad_Up",@"Dpad_Right",@"Dpad_Down",@"L_Stick",@"R_Stick"};
static NSString *const dm_files_labels[] = {@"A",@"B",@"X",@"Y",@"L3",@"R3",@"L",@"R",
    @"ZL",@"ZR",@"+",@"−",@"←",@"↑",@"→",@"↓",@"L",@"R"};
static NSData *dm_files_read(NSURL *file, NSUInteger limit) {
    NSDictionary *v=[file resourceValuesForKeys:@[NSURLIsRegularFileKey,NSURLIsSymbolicLinkKey,NSURLFileSizeKey] error:NULL];
    if (![v[NSURLIsRegularFileKey] boolValue] || [v[NSURLIsSymbolicLinkKey] boolValue] ||
        ![v[NSURLFileSizeKey] unsignedLongLongValue] || [v[NSURLFileSizeKey] unsignedLongLongValue]>limit) return nil;
    NSData *data=[NSData dataWithContentsOfURL:file options:0 error:NULL];
    return data.length && data.length<=limit ? data : nil;
}
static double dm_files_number(id value, double fallback, double lo, double hi) {
    if (![value isKindOfClass:NSNumber.class] || CFGetTypeID((__bridge CFTypeRef)value)==CFBooleanGetTypeID()) return fallback;
    double n=[value doubleValue];
    return isfinite(n) && n>=lo && n<=hi ? n : fallback;
}
static UIImage *dm_files_png(NSURL *folder, NSString *name) {
    NSData *data=dm_files_read([folder URLByAppendingPathComponent:[name stringByAppendingString:@".png"]],4*1024*1024);
    static const unsigned char signature[]={137,80,78,71,13,10,26,10};
    if (data.length<24 || memcmp(data.bytes,signature,8)) return nil;
    // Reject oversized images before decoding. At most 1024² pixels per icon.
    CGImageSourceRef src=CGImageSourceCreateWithData((__bridge CFDataRef)data,NULL);
    if (!src) return nil;
    NSDictionary *p=CFBridgingRelease(CGImageSourceCopyPropertiesAtIndex(src,0,NULL));
    NSUInteger w=[p[(__bridge NSString *)kCGImagePropertyPixelWidth] unsignedIntegerValue];
    NSUInteger h=[p[(__bridge NSString *)kCGImagePropertyPixelHeight] unsignedIntegerValue];
    UIImage *image=nil;
    if (w && h && w<=1024 && h<=1024 && CGImageSourceGetCount(src)==1) {
        CGImageRef decoded=CGImageSourceCreateImageAtIndex(src,0,NULL);
        if (decoded) { image=[UIImage imageWithCGImage:decoded]; CGImageRelease(decoded); }
    }
    CFRelease(src);
    return image;
}
- (void)dm_files_reload:(NSNotification *)notification {
    (void)notification;
    // Release old touches before loading new geometry; never read files from touch callbacks.
    if (notification || _filesConfig) [self reset];
    NSURL *folder=dm_custom_button_seed();
    NSData *json=folder ? dm_files_read([folder URLByAppendingPathComponent:@"layout.json"],64*1024) : nil;
    id raw=json ? [NSJSONSerialization JSONObjectWithData:json options:0 error:NULL] : nil;
    _filesConfig=nil; _filesImages=nil;
    if ([raw isKindOfClass:NSDictionary.class] &&
        [raw[@"buttons"] isKindOfClass:NSDictionary.class] &&
        dm_files_number(raw[@"version"],raw[@"version"]?0:1,1,1)==1 &&
        !(raw[@"enabled"] && [raw[@"enabled"] isEqual:@NO])) {
        NSDictionary *defaults=dm_custom_button_defaults()[@"buttons"];
        NSMutableDictionary *buttons=[NSMutableDictionary dictionary], *images=[NSMutableDictionary dictionary];
        for (int b=0;b<B_N+2;b++) {
            NSString *name=dm_files_names[b];
            NSDictionary *d=defaults[name], *v=[raw[@"buttons"][name] isKindOfClass:NSDictionary.class] ? raw[@"buttons"][name] : @{};
            buttons[name]=@{
                @"x":@(dm_files_number(v[@"x"],[d[@"x"] doubleValue],0,1)),
                @"y":@(dm_files_number(v[@"y"],[d[@"y"] doubleValue],0,1)),
                @"size":@(dm_files_number(v[@"size"],[d[@"size"] doubleValue],0.04,0.45))};
            UIImage *im=dm_files_png(folder,name);
            if (im) images[name]=im;
        }
        _filesConfig=@{@"opacity":@(dm_files_number(raw[@"opacity"],1,0,1)),@"buttons":buttons};
        _filesImages=images;
    }
    [self setNeedsLayout];
}
- (BOOL)dm_files_active {
    // Non-landscape, split arrangements and TV play retain the native layout.
    CGRect safe=self.geo->safe;
    return _filesConfig && !_layout.separated && !_layout.onTV &&
        self.bounds.size.width>self.bounds.size.height && !CGRectIsNull(safe) && !CGRectIsEmpty(safe);
}
- (CGRect)dm_files_rect:(int)b {
    NSDictionary *v=_filesConfig[@"buttons"][dm_files_names[b]];
    CGRect s=self.geo->safe; CGFloat unit=MIN(s.size.width,s.size.height);
    CGFloat w=[v[@"size"] doubleValue]*unit, h=(b==B_PLUS || b==B_MINUS) ? w*64/120 : w;
    CGFloat x=CGRectGetMinX(s)+[v[@"x"] doubleValue]*s.size.width;
    CGFloat y=CGRectGetMinY(s)+[v[@"y"] doubleValue]*s.size.height;
    x=MIN(CGRectGetMaxX(s)-w/2,MAX(CGRectGetMinX(s)+w/2,x));
    y=MIN(CGRectGetMaxY(s)-h/2,MAX(CGRectGetMinY(s)+h/2,y));
    return CGRectMake(x-w/2,y-h/2,w,h);
}
- (CGPoint)dm_files_center:(int)b {
    CGRect r=[self dm_files_rect:b];return CGPointMake(CGRectGetMidX(r),CGRectGetMidY(r));
}
- (int)dm_files_hit:(CGPoint)p {
    if (_tap || _padOff) return -1;
    int best=-1; CGFloat distance=CGFLOAT_MAX;
    for (int b=0;b<B_N+2;b++) {
        if (b>=B_N && _stick[b-B_N]) continue;
        CGRect r=[self dm_files_rect:b];
        if (!CGRectContainsPoint(r,p)) continue;
        CGFloat d=hypot((p.x-CGRectGetMidX(r))/MAX(r.size.width,1),(p.y-CGRectGetMidY(r))/MAX(r.size.height,1));
        if (d<distance) { best=b; distance=d; }
    }
    return best;
}
- (void)dm_files_render {
    BOOL active=[self dm_files_active];
    CGFloat opacity=[_filesConfig[@"opacity"] doubleValue];
    uint64_t all=_faceBits|_dpadBits|_btnBits;
    for (int b=0;b<B_N+2;b++) {
        // Do not disturb the native art/style layer values when custom mode is off.
        if (b<B_N) _key[b].hidden=active || _tap || (fullOnly(b) && !_full);
        if (!active || _tap) { _filesDraw[b].hidden=YES; continue; }
        if (!_filesDraw[b]) {
            _filesDraw[b]=shape(_controls);
            _filesText[b]=label(_filesDraw[b],dm_files_labels[b]);
            _filesArt[b]=[CALayer layer]; _filesArt[b].contentsGravity=kCAGravityResizeAspect;
            [_filesDraw[b] addSublayer:_filesArt[b]];
        }
        CAShapeLayer *owner=_filesDraw[b]; CGRect frame=[self dm_files_rect:b];
        owner.frame=frame; CGRect local=CGRectMake(0,0,frame.size.width,frame.size.height);
        CGFloat radius=MIN(local.size.width,local.size.height)/2;
        CGPathRef path=CGPathCreateWithRoundedRect(local,radius,radius,NULL); owner.path=path; CGPathRelease(path);
        UIImage *im=_filesImages[dm_files_names[b]]; BOOL has=im.CGImage!=NULL;
        BOOL down=b<B_N ? ((all>>b)&1) : _stick[b-B_N]!=nil;
        owner.hidden=NO; owner.opacity=opacity;
        owner.fillColor=has ? NULL : (down?k_on:k_idle).CGColor;
        owner.strokeColor=has ? NULL : k_line.CGColor;
        owner.shadowOpacity=has?0:0.2;
        _filesArt[b].contents=has?(__bridge id)im.CGImage:nil; _filesArt[b].frame=local;
        _filesArt[b].hidden=!has; _filesArt[b].opacity=down?0.72:1;
        CATextLayer *text=_filesText[b]; text.hidden=has;
        text.contentsScale=MAX(self.traitCollection.displayScale,1); text.fontSize=radius*0.75;
        text.frame=CGRectMake(0,local.size.height/2-text.fontSize*0.63,local.size.width,text.fontSize*1.5);
        text.foregroundColor=(down?k_textOn:k_text).CGColor;
    }
    _ring.hidden=_knob.hidden=active || _tap;
}
