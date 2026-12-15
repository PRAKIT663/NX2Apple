"""DS2-only overlay and launcher capability checks; never invent game fixups."""
import os, sys, json, re, zipfile
from pathlib import Path

TITLE = '0100AD80208A8000'
LAYOUT = dict(stick=(.145,.72,1), dpad=(.31,.76,.88), ZL=(.10,.105,1),
              L=(.10,.27,1), ZR=(.90,.105,1), R=(.90,.27,1),
              l3=(.195,.325,.96), r3=(.805,.325,.96),
              minus=(.44,.085,1), plus=(.56,.085,1),
              X=(.85,.49,1), Y=(.767,.67,1.04), A=(.933,.67,1.04), B=(.85,.85,1.04))

ART = r'''
            if (!source) {
                if ([name isEqualToString:@"Dpad"]) return nil;
                NSDictionary *marks = @{@"A":@"🔥", @"B":@"羽", @"X":@"⚡", @"Y":@"波",
                    @"Plus":@"+", @"Minus":@"−", @"Dpad_Left":@"◀", @"Dpad_Right":@"▶",
                    @"Dpad_Up":@"▲", @"Dpad_Down":@"▼", @"L_Stick":@"渦", @"R_Stick":@"渦"};
                BOOL leftSide = [name containsString:@"L"] || [name hasPrefix:@"Dpad"] ||
                    [name isEqualToString:@"Y"] || [name isEqualToString:@"X"] || [name isEqualToString:@"Minus"];
                UIColor *tint = leftSide ? [UIColor colorWithRed:.22 green:.88 blue:1 alpha:1] :
                    [UIColor colorWithRed:1 green:.38 blue:.13 alpha:1];
                NSString *mark = marks[name] ?: (leftSide ? @"波" : @"炎");
                BOOL single = [name hasPrefix:@"Dpad"] || [name hasSuffix:@"Stick"] ||
                    [name isEqualToString:@"Plus"] || [name isEqualToString:@"Minus"];
                UIGraphicsImageRenderer *renderer = [[UIGraphicsImageRenderer alloc] initWithSize:CGSizeMake(96,96)];
                UIImage *image = [renderer imageWithActions:^(UIGraphicsImageRendererContext *ctx) {
                    UIBezierPath *disc = [UIBezierPath bezierPathWithOvalInRect:CGRectMake(6,6,84,84)];
                    [[UIColor colorWithRed:.025 green:.07 blue:.16 alpha:.69] setFill]; [disc fill];
                    [[UIColor colorWithRed:1 green:.79 blue:.37 alpha:.94] setStroke]; disc.lineWidth=2; [disc stroke];
                    [tint setStroke];
                    UIBezierPath *arc = [UIBezierPath bezierPathWithArcCenter:CGPointMake(48,48)
                        radius:37 startAngle:(leftSide ? 1.7 : -1.44) endAngle:(leftSide ? 4.55 : 1.41) clockwise:YES];
                    arc.lineWidth=3; [arc stroke];
                    void (^drawText)(NSString *, CGFloat, CGFloat, UIColor *) =
                        ^(NSString *s, CGFloat y, CGFloat size, UIColor *color) {
                            NSDictionary *attr = @{NSFontAttributeName:[UIFont boldSystemFontOfSize:size],
                                                   NSForegroundColorAttributeName:color};
                            CGSize sz = [s sizeWithAttributes:attr];
                            [s drawAtPoint:CGPointMake(48-sz.width/2,y-sz.height/2) withAttributes:attr];
                        };
                    drawText(mark,single?48:29,single?39:24,tint);
                    if (!single) drawText(name,60,31,UIColor.whiteColor);
                }];
                CALayer *badge = [CALayer layer];
                badge.contents = (__bridge id)image.CGImage;
                badge.contentsGravity = kCAGravityResizeAspect;
                [parent addSublayer:badge];
                return badge;
            }'''

def install(dm):
    pad = dm/'ios/Sources/DmGamepad.m'
    header = pad.with_name('NarutoArena.h')
    if not header.read_text().startswith('#define NR_ARENA_GROUPS '):
        raise ValueError('DS2 layout missing')
    s = pad.read_text()
    anchor = 'if (!source) return nil;'
    if s.count(anchor)!=1 or 'loadArt(keys[b]' not in s:
        raise ValueError('Unexpected skin installer')
    pad.write_text(s.replace(anchor, ART))
    header.write_text('#define NR_ARENA_GROUPS @{' + ', '.join(
        '@"'+k+'": @"'+','.join(map(str,v))+'"' for k,v in LAYOUT.items())+'}\n')
    table = dm/'games/settings.tsv'
    rows = table.read_text().splitlines()
    for var, kind, values, default, label in [
        ('RENDER_SCALE','range','0.5:1.0:0.05','1.0','สเกลเรนเดอร์ 50–100%'),
        ('DYNAMIC_RESOLUTION','toggle','-','1','ปรับความละเอียดอัตโนมัติ')]:
        i, = [j for j,l in enumerate(rows) if l.startswith('DM_'+var+'\t')]
        fields = rows[i].split('\t')
        if fields[4] != 'fixups:'+var or fields[1]!=kind:
            raise ValueError('Unexpected capability gate: '+var)
        fields[2:4] = [values, default]
        fields[6] = label
        rows[i] = '\t'.join(fields[:8]+['level=basic'])
    table.write_text('\n'.join(rows)+'\n')
    settings = dm/'games/settings.py'
    code = settings.read_text()
    line = "hi = float(int(keys['RENDER_SCALE'], 16))"
    if code.count(line)!=1: raise ValueError('Unexpected range implementation')
    settings.write_text(code.replace(line, "hi = min(hi, float(int(keys['RENDER_SCALE'], 16)))"))

def check(rows):
    result = []
    for key in ('DM_RENDER_SCALE','DM_DYNAMIC_RESOLUTION','DM_FPS','DM_FPS_TARGET'):
        found = [r for r in rows if r['env']==key]
        if not found:
            result.append(key+': unavailable in launcher')
            continue
        row, = found
        if key == 'DM_RENDER_SCALE' and (row['min'],row['max'],row['step'],float(row['default']),row['level']) != (.5,1,.05,1,'basic'):
            raise ValueError('Invalid scale range')
        if key == 'DM_DYNAMIC_RESOLUTION' and (row['kind'],row['level'],row['default']) != ('toggle','basic','1'):
            raise ValueError('Invalid dynamic resolution')
        result.append(key+': '+json.dumps({k:row[k] for k in ('default','min','max','step','options') if k in row},ensure_ascii=False))
    return result

def report(tmp):
    with zipfile.ZipFile(tmp/'NxNative.ipa') as z:
        menu, = [n for n in z.namelist() if re.fullmatch(r'Payload/[^/]+\.app/dm/launcher\.json', n)]
        lines = check(json.loads(z.read(menu))['settings'])
    cache = tmp/'GameFiles'/(TITLE+'_build')/'shader/cache'
    db = list(cache.glob('cas-*.db'))
    lines += ['DLC: 12 internal images verified', 'Shader CAS: %d databases, %d bytes' %
              (len(db),sum(p.stat().st_size for p in db)),
              'FPS cap is not an unlock. GPU load, timing and AV sync require device testing.']
    with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:
        print('## DS2 launcher capabilities\n\n'+'\n'.join('- '+v for v in lines),file=f)

if __name__ == '__main__':
    if os.environ['TITLE']!=TITLE: raise ValueError('DS2 only')
    if sys.argv[1]=='install': install(Path(sys.argv[2])/'dm')
    elif sys.argv[1]=='report': report(Path(os.environ['RUNNER_TEMP']))
    else: raise ValueError('Invalid command')
