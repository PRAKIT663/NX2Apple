"""Allow the slim iOS IPA to read its matching shader assets from Documents."""
from pathlib import Path
import sys

main = Path(sys.argv[1]) / "dm/ios/Sources/main.m"
source = main.read_text()
anchor = '    setenv("DM_MSL_DIR", msl.fileSystemRepresentation, 0);'
if source.count(anchor) != 1 or "ExternalShaders" in source:
    raise SystemExit("Unexpected iOS shader initialization")
source = source.replace(anchor, '''    if ([fm fileExistsAtPath:[res stringByAppendingPathComponent:@"ExternalShaders"]]) {
        msl = [doc stringByAppendingPathComponent:@"msl"];
        if (prog) msl = [msl stringByAppendingPathComponent:prog];
        NSString *library = [msl stringByAppendingPathComponent:@("b-" DMSH_CHAIN ".img")];
        if (!romfs_image_complete(library)) {
            snprintf(g_boot_message, sizeof g_boot_message,
                     "Copy the matching msl folder into this game's folder in Files, then reopen the app.");
            fprintf(stderr, "[RED] boot: %s (%s)\\n", g_boot_message, library.fileSystemRepresentation);
            return nil;
        }
        fprintf(stderr, "boot: shader files %s\\n", msl.fileSystemRepresentation);
        setenv("DM_MSL_DIR", msl.fileSystemRepresentation, 1);
    } else {
''' + anchor.replace("    ", "        ", 1) + '''
    }''')
main.write_text('#include "../../gfx/nvn/dmsh_chain.h"\n' + source)
