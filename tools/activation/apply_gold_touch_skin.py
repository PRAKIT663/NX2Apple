"""Embed original, alpha-channel button art without a separate app resource target."""
from __future__ import annotations

import base64
import struct
import sys
from pathlib import Path

NAMES = ("A", "B", "X", "Y", "LS", "RS", "L", "R", "ZL", "ZR", "PAUSE", "MINUS",
         "DLEFT", "DUP", "DRIGHT", "DDOWN", "GEAR", "STICK_RING", "STICK_KNOB", "PLUS")


def generate(source: Path, output: Path) -> None:
    lines = [
        "// Generated from original touch-control artwork. Do not edit.",
        "#pragma once",
        "static UIImage *dm_gold_skin_image(NSString *name) {",
        "    static NSDictionary<NSString *, UIImage *> *images;",
        "    static dispatch_once_t once;",
        "    dispatch_once(&once, ^{",
        "        NSMutableDictionary<NSString *, UIImage *> *loaded = [NSMutableDictionary dictionary];",
        "        NSDictionary<NSString *, NSString *> *packed = @{",
    ]
    for name in NAMES:
        data = (source / (name + ".png")).read_bytes()
        if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
            raise ValueError(f"{name}: not a PNG")
        width, height, depth, color = struct.unpack(">IIBB", data[16:26])
        if (width, height, depth, color) != (160, 160, 8, 6):
            raise ValueError(f"{name}: expected 160x160 8-bit RGBA PNG")
        encoded = base64.b64encode(data).decode("ascii")
        lines.append(f'            @"{name}":')
        lines.extend('                @"' + encoded[i:i+960] + '"' for i in range(0, len(encoded), 960))
        lines[-1] += ","
    lines.extend([
        "        };",
        "        [packed enumerateKeysAndObjectsUsingBlock:^(NSString *key, NSString *value, BOOL *stop) {",
        "            (void)stop;",
        "            NSData *data = [[NSData alloc] initWithBase64EncodedString:value options:0];",
        "            UIImage *image = [UIImage imageWithData:data scale:3];",
        "            if (image.CGImage) loaded[key] = image;",
        "        }];",
        "        images = [loaded copy];",
        "    });",
        "    return images[name];",
        "}",
        "",
    ])
    output.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    generate(Path(__file__).resolve().with_name("gold-touch-skin"),
             Path(sys.argv[1]).resolve() / "dm/ios/Sources/GoldTouchSkin.h")
