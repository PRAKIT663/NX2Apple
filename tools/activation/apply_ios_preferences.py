"""Apply Dragon Ball iPhone touch artwork, renderer diagnostics and launcher defaults."""
import argparse
import json
from shutil import copyfile
from pathlib import Path
import subprocess


def apply(engine):
    settings = engine / "dm/games/settings.tsv"
    rows = settings.read_text(encoding="utf-8").splitlines(keepends=True)
    matches = [i for i, row in enumerate(rows) if row.startswith("DM_FPS_TARGET\t")]
    if len(matches) != 1:
        raise SystemExit("Expected one Frame rate setting")
    index = matches[0]
    fields = rows[index].split("\t")
    if fields[3] not in ("DM_GAME_FPS_TARGET", "30|DM_GAME_FPS_TARGET"):
        raise SystemExit("Unexpected Frame rate default")
    fields[3] = "30|DM_GAME_FPS_TARGET"
    rows[index] = "\t".join(fields)

    index = next(i for i, line in enumerate(rows) if line.startswith("DM_OPMODE\t"))
    fields = rows[index].split("\t")
    if fields[3] not in ("DM_GAME_OPMODE", "0|DM_GAME_OPMODE"):
        raise SystemExit("Unexpected Console mode default")
    fields[3] = "0|DM_GAME_OPMODE"
    rows[index] = "\t".join(fields)

    index = next(i for i, line in enumerate(rows) if line.startswith("DM_NVN_ANISO\t"))
    fields = rows[index].split("\t")
    fields[4] = "gfxapi:nvn"
    fields[7] = "Makes angled textures sharper. Higher levels can cost GPU time on iPhone.\n"
    rows[index] = "\t".join(fields)

    index = next(i for i, line in enumerate(rows) if line.startswith("DM_PICTURE_FIT\t"))
    fields = rows[index].rstrip("\n").split("\t")
    fields[2] = "fit=Fit (show full picture),fill=Fill (crop to screen)"
    rows[index] = "\t".join(fields) + "\n"

    additions = {
        "DM_PRESENT_UPSCALE": (
            "DM_OUTPUT_SCALE\tchoice\t0=Native,540=540p,720=720p,1080=1080p\t720\tplatform:ios\tGame\t"
            "Output resolution\tCaps the short edge of the final Metal image. Change during play from Settings. Internal game resolution follows Console mode.\tlevel=basic\n"
        ),
        "DM_FPS_HOLD": (
            "DM_NVN_MEM_PRESSURE\tchoice\t1=Trim early,2=Trim at critical pressure\t1\tplatform:ios&gfxapi:nvn\tPerformance\t"
            "Memory pressure\tReleases unused renderer resources when iOS reports memory pressure. Early trimming can cause brief reloads.\n"
        ),
        "DM_TOUCH_HAPTICS": (
            "DM_TOUCH_OPACITY\tchoice\t0=100%,3=75%,2=55%,1=35%\t0\tplatform:ios\tControls\t"
            "Touch control opacity\tSets how much of the game is visible through the touch overlay.\n"
        ),
    }
    for anchor, row in additions.items():
        key = row.split("\t", 1)[0]
        existing = next((i for i, line in enumerate(rows) if line.startswith(key + "\t")), None)
        if existing is not None:
            rows[existing] = row
            continue
        index = next(i for i, line in enumerate(rows) if line.startswith(anchor + "\t"))
        rows.insert(index, row)

    labels = {
        'DM_FPS_TARGET': 'เฟรมเรต',
        'DM_DYNAMIC_RESOLUTION': 'ความละเอียดแบบปรับอัตโนมัติ',
        'DM_RENDER_SCALE': 'สเกลเรนเดอร์',
        'DM_OPMODE': 'โหมดคอนโซล',
        'DM_FPS': 'เฟรมเรต',
        'DM_OUTPUT_SCALE': 'ความละเอียดภาพส่งขึ้นจอ',
        'DM_PRESENT_UPSCALE': 'การอัปสเกล',
        'DM_UPSCALER': 'ตัวอัปสเกลของเกม',
        'DM_NVN_ANISO': 'ความคมชัดพื้นผิว',
        'DM_LANG': 'ภาษาในเกม',
        'DM_FULLSCREEN': 'โหมดแสดงผล',
        'DM_PICTURE_FIT': 'ขนาดภาพบนจอ',
        'DM_ROTATION': 'การหมุนหน้าจอ',
        'DM_SHOW_FPS': 'แสดงตัวเลข FPS',
        'DM_TOUCH_OPACITY': 'ความทึบของปุ่มสัมผัส',
        'DM_TOUCH_HAPTICS': 'สั่นตอบสนองเมื่อสัมผัส',
        'DM_MOTION': 'ควบคุมด้วยการเคลื่อนไหว',
        'DM_RUMBLE': 'การสั่นในเกม',
        'DM_RUMBLE_GAIN': 'ความแรงการสั่น',
        'DM_RUMBLE_MIN': 'เกณฑ์เริ่มสั่น',
        'DM_PAD_PRESS_TO_JOIN': 'กดปุ่มเพื่อเข้าร่วม',
        'DM_SW2': 'จอย Switch 2',
        'DM_MIC': 'ไมโครโฟน',
        'DM_MIC_GAIN': 'ระดับเสียงไมโครโฟน',
        'DM_SCREEN_ASPECT': 'สัดส่วนภาพ',
        'DM_PRESENT_SNAP': 'บัฟเฟอร์เฟรม',
        'DM_PSO_MTL4': 'ไปป์ไลน์ Metal 4',
        'DM_PSO_PREBUILD': 'เตรียมไปป์ไลน์ล่วงหน้า',
        'DM_NVN_ENC_THREAD': 'เธรดเข้ารหัสคำสั่ง',
        'DM_NVN_MEM_PRESSURE': 'การคืนหน่วยความจำ',
        'DM_FPS_HOLD': 'ค้างเฟรมเมื่อเรนเดอร์ไม่ทัน',
        'DM_METAL_HUD': 'แสดงข้อมูลประสิทธิภาพ',
    }
    option_labels = {'Native': 'ตามหน้าจอ', 'Docked': 'โหมดแท่น', 'Handheld': 'โหมดพกพา', 'Auto': 'อัตโนมัติ', 'Standard': 'มาตรฐาน', 'Game default': 'ตามเกม', "Game's own": 'ตามเกม', 'Window': 'หน้าต่าง', 'Fullscreen': 'เต็มจอ', 'Fit (show full picture)': 'แสดงภาพครบ', 'Fill (crop to screen)': 'เต็มจอแบบตัดขอบ', 'Automatic': 'อัตโนมัติ', 'Landscape': 'แนวนอน', 'Portrait': 'แนวตั้ง', 'Match screen': 'ตามหน้าจอ', 'Trim early': 'คืนหน่วยความจำเร็ว', 'Trim at critical pressure': 'คืนหน่วยความจำเมื่อวิกฤต'}
    notes = {'DM_DYNAMIC_RESOLUTION': 'ลดความละเอียดเมื่อเกมทำงานหนัก', 'DM_FPS': 'เลือกอัตโนมัติเพื่อใช้ค่าของเกม หรือเลือก 30 FPS เพื่อลดภาระ GPU', 'DM_OUTPUT_SCALE': 'จำกัดความละเอียดภาพที่ส่งขึ้นจอ ปรับได้จากเมนูระหว่างเล่น ความละเอียด 3D ขึ้นกับโหมดคอนโซล', 'DM_PRESENT_UPSCALE': 'อาจใช้ GPU เพิ่มและทำให้เครื่องร้อนขึ้น', 'DM_NVN_ANISO': 'ทำให้พื้นผิวในมุมเอียงคมขึ้น ระดับสูงใช้ GPU เพิ่ม', 'DM_PICTURE_FIT': 'แสดงภาพครบเพื่อเห็นซับและ HUD ทุกส่วน โหมดเต็มจออาจตัดขอบ', 'DM_TOUCH_OPACITY': 'กำหนดความทึบของปุ่มสัมผัส', 'DM_MOTION': 'เอียงเครื่องเพื่อเล็ง กด L3 และ R3 ค้างพร้อมกันเพื่อจัดศูนย์ใหม่', 'DM_SW2': 'กด Sync บนจอยเพื่อจับคู่ผ่านบลูทูธ', 'DM_MIC': 'อนุญาตให้เกมใช้ไมโครโฟน', 'DM_SCREEN_ASPECT': 'สัดส่วนที่สูงขึ้นอาจเพิ่มภาระ GPU', 'DM_PRESENT_SNAP': 'อาจเพิ่มความหน่วงได้หนึ่งเฟรม', 'DM_PSO_MTL4': 'เก็บแคชไปป์ไลน์และใช้หน่วยความจำเพิ่ม', 'DM_PSO_PREBUILD': 'การเปิดเกมครั้งแรกอาจต้องรอเตรียมข้อมูล', 'DM_NVN_MEM_PRESSURE': 'คืนทรัพยากรเรนเดอร์เมื่อหน่วยความจำตึงตัว การคืนเร็วอาจทำให้เกมโหลดข้อมูลซ้ำชั่วคราว'}
    for index, row in enumerate(rows):
        fields = row.rstrip("\n").split("\t")
        if fields[0] not in labels:
            continue
        fields[6] = labels[fields[0]]
        if fields[0] in notes:
            fields[7] = notes[fields[0]]
        if fields[1] == "choice" and "=" in fields[2]:
            localized = []
            for option in fields[2].split(","):
                key, label = option.split("=", 1)
                title, marker, condition = label.partition("?")
                localized.append(key + "=" + option_labels.get(title, title) + marker + condition)
            fields[2] = ",".join(localized)
        rows[index] = "\t".join(fields) + "\n"

    command = ["git", "-C", str(engine), "apply"]
    pending = []
    for name in ("combat-touch-icons.patch", "bc-writeback-diagnostic.patch", "ios-output-resolution.patch", "ios-graphics-presets.patch"):
        patch = Path(__file__).resolve().with_name(name)
        already_applied = subprocess.run(
            [*command, "--reverse", "--check", str(patch)], capture_output=True
        ).returncode == 0
        if not already_applied:
            pending.append(str(patch))
    if pending:
        subprocess.run([*command, "--check", *pending], check=True)
        subprocess.run([*command, *pending], check=True)
    catalog = engine / "dm/ios/Sources/DragonBallControls.xcassets"
    catalog.mkdir(parents=True, exist_ok=True)
    info = {"author": "xcode", "version": 1}
    (catalog / "Contents.json").write_text(json.dumps({"info": info}) + "\n", encoding="utf-8")
    sources = Path(__file__).with_name("dragon-ball-controls")
    for source in sorted(sources.glob("*.png")):
        imageset = catalog / f"DragonBall{source.stem}.imageset"
        imageset.mkdir(exist_ok=True)
        copyfile(source, imageset / source.name)
        (imageset / "Contents.json").write_text(json.dumps({
            "images": [{"filename": source.name, "idiom": "universal", "scale": "1x"}],
            "info": info,
        }, indent=2) + "\n", encoding="utf-8")
    settings.write_text("".join(rows), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", type=Path)
    apply(parser.parse_args().engine)
