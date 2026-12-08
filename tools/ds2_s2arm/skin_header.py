"""Compile the Demon Slayer 2 touch art from its pinned existing profile."""
from pathlib import Path
import sys

SKINS = {key: key for key in ("A", "B", "X", "Y", "L", "R", "ZL", "ZR", "PLUS", "MINUS", "GEAR", "LS", "RS")}
SKINS.update(STICK="STICK_RING", CAM="STICK_KNOB", MOVE="DPAD")


def sprite(name):
    return (Path(__file__).with_name("art") / (name + ".png")).read_bytes()


def write_header(path):
    with path.open("w") as out:
        for name in SKINS.values():
            data = sprite(name)
            out.write(f"static const unsigned char bm_{name}[] = {{\n")
            for i in range(0, len(data), 32):
                out.write(",".join(map(str, data[i:i+32])) + ",\n")
            out.write("};\n")
        out.write("static UIImage *bmArt(NSString *key) {\nstatic NSDictionary *images; static dispatch_once_t once;\ndispatch_once(&once, ^{ images = @{\n")
        for key, name in SKINS.items():
            out.write(f'@"{key}":[[UIImage imageWithData:[NSData dataWithBytesNoCopy:(void *)bm_{name} length:sizeof(bm_{name}) freeWhenDone:NO]] imageWithRenderingMode:UIImageRenderingModeAlwaysOriginal],\n')
        out.write("}; }); return images[key]; }\n")

if __name__ == "__main__":
    write_header(Path(sys.argv[1]))
