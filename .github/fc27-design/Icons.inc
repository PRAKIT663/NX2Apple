// FC 27 touch buttons: a drawing of what each button does (Switch controls of the game), in a 24-unit box.
// B ground pass, A shoot, X through pass, Y lob / cross, R finesse, ZR sprint, L change player, ZL protect the ball.
static CGPathRef fc_icon_path(int b) CF_RETURNS_RETAINED {
    CGMutablePathRef p = CGPathCreateMutable();
#define MV(x, y) CGPathMoveToPoint(p, NULL, x, y)
#define LN(x, y) CGPathAddLineToPoint(p, NULL, x, y)
#define CV(a, b, c, d, x, y) CGPathAddCurveToPoint(p, NULL, a, b, c, d, x, y)
#define DOT(x, y, r) CGPathAddEllipseInRect(p, NULL, CGRectMake((x) - (r), (y) - (r), 2 * (r), 2 * (r)))
    switch (b) {
        case B_B: DOT(4.6, 16, 2.1); MV(8.4, 14.6); LN(19.6, 9.2); MV(15.4, 7.8); LN(19.8, 9.1); LN(18, 13.3); break;
        case B_A: MV(9, 18.5); LN(9, 5); LN(21.5, 5); LN(21.5, 18.5); DOT(15.2, 11.6, 2.6); MV(2.5, 9); LN(6.4, 9); MV(1.6, 12.6); LN(6.4, 12.6); MV(2.5, 16.2); LN(6.4, 16.2); break;
        case B_X: DOT(10.5, 4.8, 2); DOT(10.5, 19.2, 2); MV(2.6, 12); LN(20.6, 12); MV(16.8, 8.2); LN(20.8, 12); LN(16.8, 15.8); break;
        case B_Y: DOT(4, 18.8, 1.8); MV(5, 14.6); CV(7, 3.6, 16.6, 3.6, 19.4, 14.6); MV(15.4, 12.4); LN(19.6, 15); LN(21.8, 10.8); break;
        case B_R: DOT(4.6, 18.6, 2.1); MV(8.4, 17.8); CV(17.8, 16.6, 20.6, 11.4, 16.6, 4.6); MV(16, 9.2); LN(16.3, 4.2); LN(21.2, 5.6); break;
        case B_ZR: MV(4, 5.5); LN(10.5, 12); LN(4, 18.5); MV(12, 5.5); LN(18.5, 12); LN(12, 18.5); break;
        case B_L: DOT(5.6, 8, 2.5); DOT(18.4, 16, 2.5); MV(11, 6); LN(19.4, 6); MV(16.4, 3); LN(19.6, 6); LN(16.4, 9); MV(13, 18); LN(4.6, 18); MV(7.6, 15); LN(4.4, 18); LN(7.6, 21); break;
        case B_ZL: MV(12, 2.8); LN(19.6, 5.6); LN(19.6, 11.4); CV(19.6, 16.2, 16.4, 19.4, 12, 21.4); CV(7.6, 19.4, 4.4, 16.2, 4.4, 11.4); LN(4.4, 5.6); CGPathCloseSubpath(p); DOT(12, 11.6, 2.8); break;
        default: CGPathRelease(p); return NULL;
    }
#undef MV
#undef LN
#undef CV
#undef DOT
    return p;
}
static void fc_icon_place(CAShapeLayer *icon, int b, CGPoint c, CGFloat r) {
    CGPathRef unit = fc_icon_path(b); if (!unit) return;
    CGFloat k = r * 1.12 / 24;
    CGAffineTransform t = CGAffineTransformMake(k, 0, 0, k, c.x - 12 * k, c.y - 12 * k - r * 0.14);
    CGPathRef placed = CGPathCreateCopyByTransformingPath(unit, &t);
    icon.path = placed; icon.lineWidth = MAX(1.4, 2.1 * k);
    CGPathRelease(placed); CGPathRelease(unit);
}
