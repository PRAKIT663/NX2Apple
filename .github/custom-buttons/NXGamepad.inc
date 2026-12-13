// Included in DmGamepad.m. Keep the engine's touch ownership, axis response,
// haptics, physical controller arbitration and game touch forwarding.
- (void)nxReload:(NSNotification *)note {
    if (note && note.object != self.window.windowScene) return;
    if (note) [self reset];
    _nxFiles = [NXButtonFiles new];
    [self setNeedsLayout];
}

- (BOOL)nxVisible:(int)b {
    if (_tap || _padOff) return NO;
    if (b == NX_L_Stick) return self.leftStickOn;
    if (b == NX_R_Stick) return self.rightStickOn;
    if (b >= NX_Dpad_Left) return self.dpadOn;
    if (b == NX_L3 || b == NX_R3) return self.stickClicksOn;
    return YES;
}

- (int)nxHit:(CGPoint)p {
    int hit = -1;
    double best = INFINITY;
    for (int b = 0; b < NXCount; ++b) {
        if (![self nxVisible:b] || (b >= B_N && _stick[b-B_N])) continue;
        double d = nxDistance(_nxFiles->target[b], p.x, p.y);
        double limit = b >= B_N ? 1 : b >= B_LEFT ? 1.56 : b <= B_Y ? 1.23 : 1.1;
        if (d <= limit && d < best) { best = d; hit = b; }
    }
    return hit;
}

- (BOOL)nxBegin:(UITouch *)touch point:(CGPoint)p {
    int b = [self nxHit:p];
    if (b < 0) return [self gameBegin:touch];
    int code;
    if (b >= B_N) {
        int i = b - B_N;
        _stick[i] = touch;
        _stickNow[i] = p;
        code = C_STICK | (i << 8);
    } else if (b >= B_LEFT) {
        code = C_DPAD;
    } else if (b <= B_Y) {
        code = C_FACE;
        [_faceOf setObject:@([self faceAt:p]) forKey:touch];
    } else {
        code = C_BTN | (b << 8);
    }
    [_owner setObject:@(code) forKey:touch];
    return NO;
}

// The stock keys draw their path and label in pad coordinates, with no
// layer bounds. Map that path to the new center without rasterizing it.
- (void)nxPlaceControls {
    BOOL active = self.nxActive;
    for (int b = 0; b < NXCount; ++b) {
        BOOL show = active && [self nxVisible:b];
        UIImage *image = show ? _nxFiles->image[b] : nil;
        NXTarget t = show ? _nxFiles->target[b] : (NXTarget){0};
        if (image && !_nxArt[b]) {
            _nxArt[b] = [CALayer layer];
            _nxArt[b].contentsGravity = kCAGravityResizeAspect;
            [_controls addSublayer:_nxArt[b]];
        }
        CALayer *art = _nxArt[b];
        art.hidden = !image;
        art.contents = (__bridge id)image.CGImage;
        if (image) {
            art.bounds = CGRectMake(0, 0, 2*t.r, 2*t.r);
            art.position = CGPointMake(t.x, t.y);
            art.opacity = _nxFiles->spec[b].opacity;
        }
        if (b >= B_N) continue;
        CAShapeLayer *key = _key[b];
        key.opacity = !active ? 1 : (show && !image ? _nxFiles->spec[b].opacity : 0);
        key.affineTransform = CGAffineTransformIdentity;
        if (show && !image && key.path) {
            CGRect box = CGPathGetPathBoundingBox(key.path);
            CGFloat width = MAX(box.size.width, box.size.height);
            if (width > 0) {
                CGFloat k = 2*t.r / width;
                key.affineTransform = CGAffineTransformMake(k, 0, 0, k,
                    t.x - k*CGRectGetMidX(box), t.y - k*CGRectGetMidY(box));
            }
        }
    }
    _ring.opacity = _knob.opacity = active ? 0 : 1;
    for (int i = 0; i < 2; ++i) {
        int b = B_N + i;
        BOOL fallback = active && [self nxVisible:b] && !_nxFiles->image[b];
        if (fallback && !_nxRing[i]) {
            _nxRing[i] = shape(_controls);
            _nxKnob[i] = shape(_controls);
        }
        _nxRing[i].hidden = _nxKnob[i].hidden = !fallback;
        if (!fallback) continue;
        NXTarget t = _nxFiles->target[b];
        _nxRing[i].opacity = _nxKnob[i].opacity = _nxFiles->spec[b].opacity;
        _nxRing[i].fillColor = _ring.fillColor;
        _nxRing[i].strokeColor = _nxKnob[i].strokeColor = _ring.strokeColor;
        setPath(_nxRing[i], circlePath(CGPointMake(t.x, t.y), t.r));
        setPath(_nxKnob[i], circlePath(CGPointZero, t.r * .38));
    }
}

- (void)nxRefresh:(uint64_t)bits {
    if (!self.nxActive) return;
    for (int b = 0; b < B_N; ++b) {
        CALayer *art = _nxArt[b];
        if (art) art.affineTransform = (bits & (UINT64_C(1) << b))
            ? CGAffineTransformMakeScale(.91, .91) : CGAffineTransformIdentity;
    }
    for (int i = 0; i < 2; ++i) {
        NXTarget t = _nxFiles->target[B_N+i];
        CGPoint o = [self knobOffset:i];
        _nxKnob[i].position = CGPointMake(t.x + o.x, t.y + o.y);
        _nxKnob[i].fillColor = (_stick[i] ? k_on : k_idle).CGColor;
        _nxArt[B_N+i].position = CGPointMake(t.x + .35*o.x, t.y + .35*o.y);
    }
}
