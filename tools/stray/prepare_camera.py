"""Install Stray's optional relative swipe in a disposable, kit-prepared engine."""
from pathlib import Path
import sys


def one(text, old, new):
    if text.count(old) != 1:
        raise ValueError('Unexpected touch input source: ' + old[:65])
    return text.replace(old, new, 1)


def patch_relative_camera(text):
    text = one(text, "    CGPoint _rCentre;", """    NSTimer *_relativeIdle;
    NSTimeInterval _relativeTimestamp;
    dm_relative_sample _relativeMotion;
    BOOL _relativeGesture;
    CGPoint _rCentre;""")
    text = one(text, "idx = 1; _rCentre = p;", """idx = 1; _rCentre = p;
            const char *mode = getenv("DM_CAMERA_MODE");
            _relativeGesture = mode && !strcmp(mode, "relative");
            _relativeTimestamp = t.timestamp;""")
    text = one(text, "else if (c == C_STICK) { _stickNow[v >> 8] = p;", """else if (c == C_STICK && (v >> 8) == 1 && _relativeGesture) {
            if (t.timestamp <= _relativeTimestamp) continue;
            CGPoint last = _stickNow[1];
            _relativeMotion = dm_relative_motion(p.x - last.x, p.y - last.y, t.timestamp - _relativeTimestamp);
            _relativeTimestamp = t.timestamp;
            _stickNow[1] = p;
            // UIKit does not send a move when a finger stops but stays down.
            // One reschedulable timer releases the stick independently of other touches.
            if (_relativeIdle) {
                _relativeIdle.fireDate = [NSDate dateWithTimeIntervalSinceNow:_relativeMotion.expiry];
            } else {
                _relativeIdle = [NSTimer timerWithTimeInterval:_relativeMotion.expiry
                    target:self selector:@selector(relativeCameraIdle:) userInfo:nil repeats:NO];
                [NSRunLoop.mainRunLoop addTimer:_relativeIdle forMode:NSRunLoopCommonModes];
            }
        }
        else if (c == C_STICK) { _stickNow[v >> 8] = p;""")
    text = one(text, "- (void)recompute {", """- (void)relativeCameraIdle:(NSTimer *)sender {
    if (sender != _relativeIdle) return;
    _relativeIdle = nil;
    _relativeMotion = (dm_relative_sample){0};
    [self recompute];
}
- (void)recompute {
    if (!_stick[1] && _relativeGesture) {
        [_relativeIdle invalidate];
        _relativeIdle = nil;
        _relativeGesture = NO;
        _relativeMotion = (dm_relative_sample){0};
    }""")
    point = "    dm_runtime_camera_apply(&ax[2], &ax[3]);"
    return one(text, point, """    if (_relativeGesture) {
        ax[2] = _relativeMotion.x;
        ax[3] = _relativeMotion.y;
    }
""" + point)


def prepare(engine):
    sources = engine / 'dm/ios/Sources'
    pad = sources / 'DmGamepad.m'
    header = sources / 'relative_camera.h'
    settings = engine / 'dm/games/settings.tsv'
    source = pad.read_text()
    table = settings.read_text()
    header_text = Path(__file__).with_name('relative_camera.h').read_text()
    include = '#include "relative_camera.h"'
    row = '\t'.join(('DM_CAMERA_MODE', 'choice', 'stick=Virtual stick,relative=Relative swipe',
                     'relative', 'platform:ios', 'Controls', 'Swipe camera mode',
                     'Relative swipe turns the camera while your finger moves.', 'level=basic'))
    if include in source:
        if row not in table.splitlines() or header.read_text() != header_text:
            raise ValueError('Incomplete relative camera installation')
        return
    if 'DM_CAMERA_MODE\t' in table or 'DM_CAMERA_AREA\t' not in table:
        raise ValueError('Unexpected camera settings in the synced engine')
    modified = patch_relative_camera(source)
    modified = one(modified, '#import "RuntimeCameraSettings.h"', '#import "RuntimeCameraSettings.h"\n' + include)
    header.write_text(header_text)
    settings.write_text(table.rstrip('\n') + '\n' + row + '\n')
    pad.write_text(modified)


if __name__ == '__main__':
    prepare(Path(sys.argv[1]))
