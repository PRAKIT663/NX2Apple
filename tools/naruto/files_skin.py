"""Install Files-based artwork on top of the pinned Naruto overlay."""
from pathlib import Path
import sys

path = Path(sys.argv[1]) / 'dm/ios/Sources/DmGamepad.m'
src = path.read_text()
def after(anchor, extra):
    global src
    if src.count(anchor) != 1:
        raise ValueError('Changed DmGamepad anchor: ' + anchor)
    src = src.replace(anchor, anchor + extra)

after('CALayer *_buttonArt[4];', '''
    CALayer *_skin[B_N], *_skinStick[2], *_skinCross;''')
after('        [self reloadButtonArt];', '''
        NSURL *dir = [[NSFileManager.defaultManager URLsForDirectory:NSDocumentDirectory inDomains:NSUserDomainMask].firstObject URLByAppendingPathComponent:@"custom_buttons" isDirectory:YES];
        [NSFileManager.defaultManager createDirectoryAtURL:dir withIntermediateDirectories:YES attributes:nil error:nil];
        CALayer *(^loadArt)(NSString *, CALayer *) = ^CALayer *(NSString *name, CALayer *parent) {
            NSURL *url = [dir URLByAppendingPathComponent:[name stringByAppendingString:@".png"]];
            CGImageSourceRef source = CGImageSourceCreateWithURL((__bridge CFURLRef)url, NULL);
            if (!source) return nil;
            NSDictionary *opts = @{(__bridge NSString *)kCGImageSourceCreateThumbnailFromImageAlways:@YES,
                                   (__bridge NSString *)kCGImageSourceThumbnailMaxPixelSize:@512};
            CGImageRef img = CGImageSourceCreateThumbnailAtIndex(source, 0, (__bridge CFDictionaryRef)opts);
            CFRelease(source);
            if (!img) return nil;
            CALayer *art = [CALayer layer];
            art.contents = (__bridge id)img;
            CGImageRelease(img);
            art.contentsGravity = kCAGravityResizeAspect;
            [parent addSublayer:art];
            return art;
        };
        NSArray *keys = @[@"A",@"B",@"X",@"Y",@"L3",@"R3",@"L",@"R",@"ZL",@"ZR",@"Plus",@"Minus",
                          @"Dpad_Left",@"Dpad_Up",@"Dpad_Right",@"Dpad_Down"];
        for (int b=0; b<B_N; ++b) _skin[b] = loadArt(keys[b], _key[b]);
        if (!_skin[B_LEFT] && !_skin[B_RIGHT] && !_skin[B_UP] && !_skin[B_DOWN])
            _skinCross = loadArt(@"Dpad", _controls);
        _skinStick[0] = loadArt(@"L_Stick", _knob);
        _skinStick[1] = loadArt(@"R_Stick", _controls);
        if (_skinStick[0]) in.hidden = YES;''')
after('_ring.hidden = _knob.hidden = _tap;', '''
    _skinCross.hidden = _tap || !_full;
    _skinStick[1].hidden = _tap || !_full || !_stick[1];''')
after('    _boxes.hidden = _selBox.hidden = !_editing;', '''
    for (int b=0; b<B_N; ++b) if (_skin[b]) {
        CGRect box = CGPathGetBoundingBox(_key[b].path);
        if (isDrop(b)) {
            CGPoint c = [self dropCenter:b]; CGFloat r = [self dropR:b];
            box = CGRectMake(c.x-r,c.y-r,2*r,2*r);
        }
        CGFloat pad = MIN(box.size.width,box.size.height)*0.12;
        _skin[b].frame = CGRectInset(box,-pad,-pad);
    }
    CGFloat crossR = self.dpadR * 1.24;
    _skinCross.frame = CGRectMake(self.dpadCenter.x-crossR,self.dpadCenter.y-crossR,2*crossR,2*crossR);
    _skinStick[0].frame = CGRectInset(_knob.bounds,-0.24*k,-0.24*k);''')
after('    _knob.position = CGPointMake(h.x + o.x, h.y + o.y); _knob.fillColor = (_stick[0] ? k_on : k_idle).CGColor;', '''
    for (int b=0; b<B_N; ++b) {
        BOOL cross = b >= B_LEFT && _skinCross != nil;
        if (!_skin[b] && !cross) continue;
        BOOL pressed = (all >> b) & 1;
        _key[b].strokeColor = nil;
        _key[b].fillColor = cross && pressed ? k_on.CGColor : NULL;
        _label[b].hidden = YES;
        _skin[b].opacity = pressed ? 0.60 : 1.0;
        if (b <= B_Y) _buttonArt[b].hidden = YES;
    }
    if (_skinStick[0]) {
        _knob.fillColor = nil; _knob.strokeColor = nil;
        _skinStick[0].opacity = _stick[0] ? 0.8 : 1;
    }
    if (_skinStick[1]) {
        _skinStick[1].hidden = _tap || !_full || !_stick[1];
        if (!_skinStick[1].hidden) {
            CGPoint d = [self knobOffset:1]; CGFloat r = _knob.bounds.size.width * 0.62;
            _skinStick[1].frame = CGRectMake(_rCentre.x+d.x-r,_rCentre.y+d.y-r,2*r,2*r);
        }
    }''')
path.write_text(src)
