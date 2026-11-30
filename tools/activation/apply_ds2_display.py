"""Configure the v1.80 Slim launcher and patch the iOS presentation surface."""
from pathlib import Path
import subprocess
import sys

engine = Path(sys.argv[1]).resolve()
settings = engine / "dm/games/settings.tsv"
rows = settings.read_text(encoding="utf-8").splitlines()
updates = {
    "DM_SHOW_FPS": {3: "1|build:DM_SHOW_FPS", 6: "แสดง FPS"},
    "DM_OPMODE": {3: "0|DM_GAME_OPMODE", 6: "โหมดคอนโซล"},
    "DM_PRESENT_UPSCALE": {6: "การอัปสเกล"},
    "DM_PICTURE_FIT": {2: "fit=Fit (ภาพครบ),fill=Fill (เต็มจอ)", 6: "สัดส่วนภาพ", 7: "เลือก Fill (เต็มจอ) เพื่อขยายภาพให้เต็มหน้าจอ ขอบภาพอาจถูกตัด เลือก Fit (ภาพครบ) ถ้าแถบพลังหรือซับไตเติลหาย"},
    "DM_FPS": {2: "0=ตามเกม,30=30 FPS,60=60 FPS (ทดลอง)", 4: "platform:ios&gfxapi:nvn",
               6: "เป้าหมาย FPS ของการแสดงผล", 7: "กำหนดจังหวะส่งเฟรม ตัวเกมอาจยังจำกัด FPS และควรตรวจความเร็วการต่อสู้เมื่อใช้ 60 FPS"},
    "DM_LANG": {6: "ภาษาในเกม"},
    "DM_PRESENT_SNAP": {6: "บัฟเฟอร์เฟรม"},
    "DM_NVN_ANISO": {4: "gfxapi:nvn", 6: "ความคมพื้นผิว", 7: "ระดับสูงอาจเพิ่มภาระ GPU"},
}
for index, row in enumerate(rows):
    fields = row.split("\t")
    for column, value in updates.get(fields[0], {}).items():
        fields[column] = value
    rows[index] = "\t".join(fields)
output_resolution = "\t".join((
    "DM_OUTPUT_SCALE", "choice", "0=Native,540=540p (เบาสุด),720=720p,860=860p,1080=1080p", "720",
    "platform:ios", "Game", "ความละเอียดภาพส่งขึ้นจอ",
    "ปรับได้ระหว่างเล่น จำกัดด้านสั้นของภาพที่ส่งขึ้นจอโดยรักษาสัดส่วน ความละเอียด 3D ขึ้นกับโหมดคอนโซล", "level=basic",
))
for index, row in enumerate(rows):
    if row.startswith("DM_OUTPUT_SCALE\t"):
        rows[index] = output_resolution
        break
else:
    index = next(i for i, row in enumerate(rows) if row.startswith("DM_PRESENT_UPSCALE\t"))
    rows.insert(index, output_resolution)
memory_pressure = "\t".join((
    "DM_NVN_MEM_PRESSURE", "choice", "1=คืนหน่วยความจำเร็ว,2=คืนเมื่อวิกฤต", "2",
    "platform:ios&gfxapi:nvn", "Performance", "การคืนหน่วยความจำ",
    "คืนทรัพยากรเรนเดอร์ที่ไม่ได้ใช้เมื่อ iOS แจ้งแรงกดดัน การคืนเร็วอาจทำให้โหลดข้อมูลซ้ำ",
))
for index, row in enumerate(rows):
    if row.startswith("DM_NVN_MEM_PRESSURE\t"):
        rows[index] = memory_pressure
        break
else:
    index = next(i for i, row in enumerate(rows) if row.startswith("DM_FPS_HOLD\t"))
    rows.insert(index, memory_pressure)
patch = Path(__file__).resolve().with_name("ios-output-resolution.patch")
command = ["git", "-C", str(engine), "apply"]
if subprocess.run([*command, "--reverse", "--check", str(patch)], capture_output=True).returncode:
    subprocess.run([*command, "--check", str(patch)], check=True)
    subprocess.run([*command, str(patch)], check=True)
settings.write_text("\n".join(rows) + "\n", encoding="utf-8")
