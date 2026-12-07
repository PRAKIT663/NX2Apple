"""Compile only the six controller sprites into the standalone executable."""
from pathlib import Path
import sys
import os
import subprocess

SKINS = {'A': 'attack', 'X': 'chakra', 'Y': 'shuriken', 'B': 'jump', 'MOVE': 'items', 'GEAR': 'gear', 'PLUS': 'plus', 'MINUS': 'minus', 'L': 'l', 'R': 'r', 'ZL': 'zl', 'ZR': 'zr', 'STICK': 'stick', 'CAM': 'cam', 'LS': 'ls', 'RS': 'rs'}

def sprite(name):
    return ((Path(os.environ["RUNNER_TEMP"]) / "naruto-art") / (name + ".png")).read_bytes()

def write_header(path):
    target = Path(os.environ["RUNNER_TEMP"]) / "naruto-art"
    target.mkdir(exist_ok=True)
    for name in SKINS.values():
        src = Path(__file__).with_name("vector") / (name + ".svg")
        subprocess.run(["rsvg-convert", "-o", str(target / (name + ".png")), str(src)], check=True)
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
