// Included inside DmGamepad so the picker updates the same geometry used for hit testing.
- (UIViewController *)padPresenter {
    UIViewController *vc = self.window.rootViewController;
    while (vc.presentedViewController && !vc.presentedViewController.isBeingDismissed)
        vc = vc.presentedViewController;
    return vc;
}

- (void)padFileError:(NSString *)message {
    UIAlertController *alert = [UIAlertController alertControllerWithTitle:@"Touch controls" message:message preferredStyle:UIAlertControllerStyleAlert];
    [alert addAction:[UIAlertAction actionWithTitle:@"OK" style:UIAlertActionStyleDefault handler:nil]];
    [[self padPresenter] presentViewController:alert animated:YES completion:nil];
}

- (void)reloadButtonArt {
    NSDictionary *saved = [NSUserDefaults.standardUserDefaults dictionaryForKey:@"NarutoButtonArt"];
    for (int b = B_A; b <= B_Y; b++) {
        NSData *bytes = saved[k_group_names[G_A+b]];
        UIImage *image = bytes ? [UIImage imageWithData:bytes] : nil;
        _buttonArt[b].contents = (__bridge id)image.CGImage;
        _label[b].hidden = image != nil;
    }
}

- (void)setButtonArt:(NSData *)data group:(int)group {
    NSMutableDictionary *art = [[NSUserDefaults.standardUserDefaults dictionaryForKey:@"NarutoButtonArt"] mutableCopy] ?: [NSMutableDictionary dictionary];
    if (data) art[k_group_names[group]] = data;
    else [art removeObjectForKey:k_group_names[group]];
    [NSUserDefaults.standardUserDefaults setObject:art forKey:@"NarutoButtonArt"];
    [self reloadButtonArt];
    [self setNeedsLayout];
}

- (void)restoreButtonArt {
    if (_sel < G_A || _sel > G_Y) { [self padFileError:@"Select A, B, X or Y in the editor first."]; return; }
    [self setButtonArt:nil group:_sel];
}

- (void)choosePadFile:(BOOL)image {
    if (image && (_sel < G_A || _sel > G_Y)) { [self padFileError:@"Select A, B, X or Y in the editor first."]; return; }
    _artTarget = image ? _sel : -1;
    UIDocumentPickerViewController *picker = [[UIDocumentPickerViewController alloc]
        initForOpeningContentTypes:@[image ? UTTypePNG : UTTypeJSON] asCopy:YES];
    picker.delegate = self;
    [[self padPresenter] presentViewController:picker animated:YES completion:nil];
}

- (void)exportPadLayout {
    [self groupSave];
    NSDictionary *groups = [NSUserDefaults.standardUserDefaults dictionaryForKey:self.groupKey] ?: @{};
    NSDictionary *payload = @{@"format": @"naruto-pad-v1", @"groups": groups, @"opacity": @(_opacity), @"floating": @(_floating)};
    NSData *bytes = [NSJSONSerialization dataWithJSONObject:payload options:NSJSONWritingPrettyPrinted | NSJSONWritingSortedKeys error:nil];
    NSURL *url = [[NSURL fileURLWithPath:NSTemporaryDirectory()] URLByAppendingPathComponent:@"Naruto-controls.json"];
    if (![bytes writeToURL:url atomically:YES]) { [self padFileError:@"Could not save the layout."]; return; }
    UIDocumentPickerViewController *picker = [[UIDocumentPickerViewController alloc] initForExportingURLs:@[url] asCopy:YES];
    [[self padPresenter] presentViewController:picker animated:YES completion:nil];
}

- (BOOL)importPadLayout:(NSData *)bytes {
    NSDictionary *payload = [NSJSONSerialization JSONObjectWithData:bytes options:0 error:nil];
    if (![payload isKindOfClass:NSDictionary.class] || ![payload[@"format"] isEqual:@"naruto-pad-v1"]) return NO;
    NSDictionary *groups = payload[@"groups"];
    NSNumber *opacity = payload[@"opacity"], *floating = payload[@"floating"];
    if (![groups isKindOfClass:NSDictionary.class] || groups.count > G_N ||
        ![opacity isKindOfClass:NSNumber.class] || !isfinite(opacity.doubleValue) || opacity.doubleValue < .2 || opacity.doubleValue > 1 ||
        ![floating isKindOfClass:NSNumber.class] || CFGetTypeID((__bridge CFTypeRef)floating) != CFBooleanGetTypeID()) return NO;
    for (NSString *key in groups) {
        BOOL known = NO;
        for (int g=0; g<G_N; g++) if ([key isEqualToString:k_group_names[g]]) { known = YES; break; }
        NSString *v = groups[key]; double x, y, scale; char tail;
        if (!known || ![v isKindOfClass:NSString.class] || v.length > 80 ||
            sscanf(v.UTF8String,"%lf,%lf,%lf%c",&x,&y,&scale,&tail) != 3 ||
            !isfinite(x) || !isfinite(y) || !isfinite(scale) || scale < .5 || scale > 2 ||
            !((x == -9 && y == -9) || (x >= -.5 && x <= 1.5 && y >= -.5 && y <= 1.5))) return NO;
    }
    NSUserDefaults *prefs = NSUserDefaults.standardUserDefaults;
    [prefs setObject:groups forKey:self.groupKey];
    _opacity = opacity.doubleValue; _floating = floating.boolValue;
    _controls.opacity = _opacity;
    [self groupLoad]; [self groupSave]; _sel = -1;
    [self editSync];
    return YES;
}

- (void)documentPicker:(UIDocumentPickerViewController *)picker didPickDocumentsAtURLs:(NSArray<NSURL *> *)urls {
    NSURL *url = urls.firstObject;
    if (!url || !_editing) return;
    NSNumber *fileSize = nil;
    NSUInteger limit = _artTarget >= 0 ? 2*1024*1024 : 64*1024;
    if (![url getResourceValue:&fileSize forKey:NSURLFileSizeKey error:nil] || fileSize.unsignedLongLongValue > limit) {
        [self padFileError:@"File too large. Use a JSON layout under 64 KB or a PNG under 2 MB."]; return;
    }
    NSData *bytes = [NSData dataWithContentsOfURL:url];
    if (!bytes.length || bytes.length > limit) { [self padFileError:@"Could not read the file."]; return; }
    if (_artTarget < 0) {
        if (![self importPadLayout:bytes]) [self padFileError:@"This file is not a valid Naruto touch layout."];
        return;
    }
    CGImageSourceRef input = CGImageSourceCreateWithData((__bridge CFDataRef)bytes, NULL);
    CGImageRef thumb = NULL;
    if (input && CGImageSourceGetType(input) && CFEqual(CGImageSourceGetType(input), (__bridge CFStringRef)UTTypePNG.identifier)) {
        NSDictionary *options = @{(__bridge NSString *)kCGImageSourceCreateThumbnailFromImageAlways:@YES,
                                  (__bridge NSString *)kCGImageSourceThumbnailMaxPixelSize:@192};
        thumb = CGImageSourceCreateThumbnailAtIndex(input, 0, (__bridge CFDictionaryRef)options);
    }
    if (input) CFRelease(input);
    if (!thumb) { [self padFileError:@"Choose a readable PNG image."]; return; }
    NSData *art = UIImagePNGRepresentation([UIImage imageWithCGImage:thumb]);
    CGImageRelease(thumb);
    if (art) [self setButtonArt:art group:_artTarget];
}
