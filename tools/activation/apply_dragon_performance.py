"""Expose only real engine performance controls; keep the render-scale gate."""
import argparse
from pathlib import Path
import subprocess


def update_settings(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    changes = {
        "DM_METAL_HUD": {6: "Metal HUD (GPU / Frame Time / หน่วยความจำ)", 7: "แสดงข้อมูลระบบ Metal จริงบนหน้าจอ ใช้สำหรับวัดประสิทธิภาพ"},
        "DM_PRESENT_SNAP": {6: "Frame Buffering", 7: "เก็บภาพสำหรับส่งขึ้นจอแยกจาก swapchain อาจลื่นขึ้นแต่เพิ่มความหน่วงได้หนึ่งเฟรม"},
        "DM_PSO_MTL4": {3: "0", 6: "แคชไปป์ไลน์ Metal 4 (ใช้ RAM เพิ่ม)", 7: "ปิดเป็นค่าประหยัด RAM บน A16 เปิดเพื่อใช้แคชไปป์ไลน์ข้ามการเล่น แล้วทดสอบหน่วยความจำ"},
        "DM_PSO_PREBUILD": {3: "0", 6: "สร้างไปป์ไลน์ล่วงหน้าทั้งชุด", 7: "เมื่อเปิด Metal 4 จะใช้เวลาและหน่วยความจำเพิ่ม เหมาะสำหรับทดสอบแยก"},
        "DM_FPS_HOLD": {6: "Frame pacing แบบปรับการค้างเฟรม", 7: "เปิดเพื่อให้ระบบปรับจังหวะเมื่อ GPU เรนเดอร์ไม่ทัน ปิดเพื่อแสดงเฟรมทันทีเมื่อพร้อม"},
        "DM_RENDER_SCALE": {6: "สเกลเรนเดอร์ภายในเกม", 7: "แสดงเฉพาะเกมที่รองรับการปรับเรนเดอร์จริง ไม่ใช่ความละเอียดภาพขาออก"},
        "DM_OPMODE": {6: "โหมดเรนเดอร์ของคอนโซล", 7: "โหมดพกพาหรือโหมดแท่นมีผลต่อความละเอียดตามที่เกมกำหนด ไม่ใช่การปรับสเกลแบบอิสระ"},
    }
    additions = [
        "DM_SHOW_PERF\ttoggle\t-\t0\tplatform:ios&gfxapi:nvn\tPerformance\tHUD แบบย่อ FPS / GPU / RAM / ความร้อน\tแสดงค่าจากเฟรมที่ GPU ทำเสร็จแล้วและ RAM ของแอป อัปเดตทุกวินาที เปิดปิดได้จากการตั้งค่าระหว่างเล่น\tlevel=basic",
        "DM_THERMAL_GUARD\ttoggle\t-\t1\tplatform:ios&gfxapi:nvn\tPerformance\tป้องกันความร้อน (ลดภาพขาออก)\tเมื่อเครื่องร้อนระดับ Serious จำกัดภาพส่งขึ้นจอที่ 720p และ Critical ที่ 540p กลับค่าที่เลือกเมื่อเย็นต่อเนื่อง 30 วินาที ไม่เปลี่ยน FPS หรือเรนเดอร์ 3D ภายใน",
        "DM_NVN_ANISO_MAX\tchoice\t0=ไม่จำกัด (ภาพเดิม),2=สูงสุด 2x,4=สูงสุด 4x,8=สูงสุด 8x\t0\tplatform:ios&gfxapi:nvn\tGame\tจำกัดความคมชัดพื้นผิวเพื่อ FPS\tจำกัด anisotropy เฉพาะ sampler พื้นผิวที่เหมาะสม ไม่เปลี่ยน sampler เงาและตัวลดค่าพิเศษ\tlevel=basic",
        "DM_NVN_TEX_LOD_BIAS\tchoice\t0=ภาพต้นฉบับ,0.5=ลดรายละเอียดเล็กน้อย,1=ลดรายละเอียดเพิ่ม\t0\tplatform:ios&gfxapi:nvn\tGame\tรายละเอียดพื้นผิว (Texture LOD)\tปรับการสุ่มอ่าน mip ที่หยาบขึ้นเฉพาะพื้นผิวประเภทที่เหมาะสม ไม่ลดขนาด Texture ที่จัดสรรใน RAM\tlevel=basic",
        "DM_NVN_TEX_EVICT_IDLE\tchoice\tauto=อัตโนมัติ (แนะนำ),1=คืนแคชเป็นระยะ,0=คืนเมื่อหน่วยความจำตึงตัว\tauto\tplatform:ios&gfxapi:nvn\tPerformance\tนโยบายแคชพื้นผิว\tคืนเฉพาะ Texture ที่ไม่ได้ใช้งานและสร้างใหม่ได้ ไม่ตัด mip หรือพื้นผิวที่ GPU เขียน",
        "DM_NVN_TEX_CACHE_IDLE\tchoice\t15=15 วินาที (ประหยัด RAM),30=30 วินาที (สมดุล),60=60 วินาที (ลดการโหลดซ้ำ)\t30\tplatform:ios&gfxapi:nvn\tPerformance\tเวลาคืนแคชพื้นผิว\tTexture ที่ไม่ได้ใช้งานนานพอและผ่านการตรวจความปลอดภัยจึงคืนหน่วยความจำ ค่า 15 อาจทำให้โหลดซ้ำบ่อยขึ้น",
        "DM_PSO_PREPARE\ttoggle\t-\t1\tplatform:ios&gfxapi:nvn\tPerformance\tเตรียม Shader ก่อนเริ่มเล่น\tอุ่น Shader และไปป์ไลน์ที่รู้จักก่อนเฟรมแรก ลดการแย่งทรัพยากรระหว่างเล่น ไม่ต้องเปิด Metal 4 archive\tlevel=basic",
        "DM_PSO_PREPARE_THREADS\tchoice\t0=อัตโนมัติ (A16 ไม่เกิน 2),1=1 งาน (ประหยัดที่สุด),2=2 งาน,4=4 งาน (เตรียมเร็วขึ้น)\t0\tplatform:ios&gfxapi:nvn\tPerformance\tจำนวนงานเตรียม Shader\tจำนวนงานพร้อมกันระหว่างเตรียม Shader อัตโนมัติจำกัดไว้ที่ 2 งานบนชิปที่ไม่มี Native BC\tneeds=DM_PSO_PREPARE=1",
        "DM_FPS_HOLD_LIMIT\tchoice\t0=ตามระบบเดิม,2=จำกัดการค้างเฟรมที่ 30 FPS\t2\tplatform:ios&gfxapi:nvn&DM_GAME_FPS_TARGET!=0\tPerformance\tขอบเขตการค้างเฟรม\tจำกัดเฉพาะการค้างเฟรมโดยเจตนา หาก GPU ไม่ทันจริง FPS ยังอาจต่ำกว่า 30 ได้\tneeds=DM_FPS_HOLD=on",
    ]
    for index, line in enumerate(lines):
        fields = line.split("\t")
        if fields[0] in changes:
            fields += [""] * (9 - len(fields))
            for column, value in changes[fields[0]].items():
                fields[column] = value
            lines[index] = "\t".join(fields).rstrip("\t")
    for row in additions:
        key = row.split("\t", 1)[0]
        indices = [i for i, line in enumerate(lines) if line.startswith(key + "\t")]
        if len(indices) > 1:
            raise ValueError(f"duplicate setting {key}")
        if indices:
            lines[indices[0]] = row
        else:
            lines.append(row)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def apply(engine):
    patch = Path(__file__).resolve().with_name("dragon-ball-performance-tuning.patch")
    command = ["git", "-C", str(engine), "apply"]
    if subprocess.run([*command, "--reverse", "--check", str(patch)], capture_output=True).returncode:
        subprocess.run([*command, "--check", str(patch)], check=True)
        subprocess.run([*command, str(patch)], check=True)
    texture_patch = patch.with_name("dragon-ball-texture-controls.patch")
    if subprocess.run([*command, "--reverse", "--check", str(texture_patch)], capture_output=True).returncode:
        subprocess.run([*command, "--check", str(texture_patch)], check=True)
        subprocess.run([*command, str(texture_patch)], check=True)
    monitor_patch = patch.with_name("dragon-ball-monitor-profiles.patch")
    if subprocess.run([*command, "--reverse", "--check", str(monitor_patch)], capture_output=True).returncode:
        subprocess.run([*command, "--check", str(monitor_patch)], check=True)
        subprocess.run([*command, str(monitor_patch)], check=True)
    update_settings(engine / "dm/games/settings.tsv")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("engine", type=Path)
    apply(parser.parse_args().engine)
