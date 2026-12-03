#!/usr/bin/env python3
"""Generate a UIKit UIImage loader for this original control artwork."""
from pathlib import Path
import base64,struct,argparse
HERE=Path(__file__).resolve().parent
NAMES=("A","B","X","Y","L","R","ZL","ZR","LS","RS","DLEFT","DUP","DRIGHT","DDOWN","PAUSE","MINUS","PLUS","GEAR","STICK_RING","STICK_KNOB")
def build(output):
    lines=['// Original Obsidian Ember generic controller artwork.','#pragma once',
           '#import <UIKit/UIKit.h>','static UIImage *dm_original_skin_image(NSString *key) {',
           '    static NSDictionary<NSString *, UIImage *> *images;', '    static dispatch_once_t once;',
           '    dispatch_once(&once, ^{','        NSMutableDictionary *loaded=[NSMutableDictionary dictionary];',
           '        NSDictionary *encoded=@{']
    for name in NAMES:
        raw=(HERE/'controls'/(name+'.png')).read_bytes()
        if raw[:8]!=b'\x89PNG\r\n\x1a\n' or struct.unpack('>IIBB',raw[16:26])!=(160,160,8,6):
            raise ValueError(name+': invalid image')
        enc=base64.b64encode(raw).decode()
        lines.append('            @"'+name+'":')
        lines.extend('                @"'+enc[i:i+960]+'"' for i in range(0,len(enc),960))
        lines[-1]+=','
    lines+=['        };','        [encoded enumerateKeysAndObjectsUsingBlock:^(NSString *name, NSString *data, BOOL *stop) {',
            '            (void)stop; UIImage *image=[UIImage imageWithData:[[NSData alloc] initWithBase64EncodedString:data options:0] scale:3];',
            '            if (image.CGImage) loaded[name]=image;','        }];','        images=[loaded copy];','    });',
            '    return images[key];','}','']
    output.write_text('\n'.join(lines))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output',type=Path); build(p.parse_args().output)
