"""Load a separately distributed, matching packed shader image from Documents."""
from pathlib import Path
import argparse


INCLUDE = '#include "../../gfx/nvn/dmsh_chain.h"\n'
ANCHOR = '    setenv("DM_MSL_DIR", msl.fileSystemRepresentation, 0);'
REPLACEMENT = '''    NSString *shaderIdentity = [res stringByAppendingPathComponent:@"ExternalShaders"];
    if ([fm fileExistsAtPath:shaderIdentity]) {
        msl = [doc stringByAppendingPathComponent:@"msl"];
        if (prog) msl = [msl stringByAppendingPathComponent:prog];
        NSString *library = [msl stringByAppendingPathComponent:@("b-" DMSH_CHAIN ".img")];
        romfs_id want, got;
        int rc = romfs_id_check(shaderIdentity.fileSystemRepresentation,
                                library.fileSystemRepresentation, &want, &got);
        if (rc != ROMFS_ID_OK || !romfs_image_complete(library)) {
            snprintf(g_boot_message, sizeof g_boot_message,
                     "Copy the matching msl folder from the same build into this game's folder in Files, then reopen the app.");
            fprintf(stderr, "[RED] boot: %s (shader identity verdict %d)\\n", g_boot_message, rc);
            return nil;
        }
        fprintf(stderr, "boot: verified external shader image %s\\n", library.fileSystemRepresentation);
        setenv("DM_MSL_DIR", msl.fileSystemRepresentation, 1);
    } else {
        setenv("DM_MSL_DIR", msl.fileSystemRepresentation, 0);
    }'''
BACKUP_OLD = '@[@"romfs", @"aoc", @"temp", @"save-backups"]'
BACKUP_NEW = '@[@"romfs", @"msl", @"aoc", @"temp", @"save-backups"]'


def apply(engine: Path) -> None:
    path = engine / "dm/ios/Sources/main.m"
    source = path.read_text(encoding="utf-8")
    if INCLUDE in source:
        if source.count(REPLACEMENT) != 1 or BACKUP_NEW not in source:
            raise ValueError("Existing external shader support differs")
        return
    if source.count(ANCHOR) != 1 or source.count(BACKUP_OLD) != 1 or 'ExternalShaders' in source:
        raise ValueError("Unexpected shader initialization")
    path.write_text(INCLUDE + source.replace(ANCHOR, REPLACEMENT).replace(BACKUP_OLD, BACKUP_NEW), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", type=Path)
    apply(parser.parse_args().engine)
