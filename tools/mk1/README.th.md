# ร่าง Mortal Kombat 1 สำหรับ NX2Apple

ยังไม่เคยรัน ทุกไฟล์เป็นไฟล์ใหม่ ไม่แตะไฟล์หรือ workflow ของเกมอื่น

## ไฟล์
- `.github/workflows/build-mortal-kombat-1.yml` กดรันเองเท่านั้น ค่าเริ่มต้นคือ `check`
- `tools/mk1/profile/game.tsv.draft` ร่างโปรไฟล์ ช่อง TODO ต้องอ่านจากไฟล์เกมจริง
- `tools/mk1/mk1.py`, `menu.py`, `dlc_requires.py` ตรวจไฟล์ DLC เมนู และ IPA
- `tools/mk1/patches/dlc.patch` ระบบ DLC ในแอป (ใหม่กว่าใน MK1-DLC.zip เฉพาะชุดทดสอบ)
- `tools/mk1/nxperf/` ชุดความลื่นจาก Dragon Ball
- `tools/mk1/tests/` ชุดทดสอบ

## Secrets (คุณตั้งค่าเองใน Settings > Secrets and variables > Actions)
| ชื่อ | ใช้กับ |
|---|---|
| `MK1_GAME_URL` | เกมหลัก |
| `MK1_UPDATE_URL` | อัปเดต |
| `MK1_DLC_URL` | DLC ไม่บังคับ |
| `Keys_URL`, `ARTIFACT_PASSWORD` | ตัวเดิม |

ทุก URL เป็นลิงก์ Google Drive ของไฟล์ที่ dump จากเกมของคุณเอง ไม่มี URL ในซอร์สโค้ด
แต่ละลิงก์เป็น NSP/NSZ/XCI/XCZ หรือ .zip/.7z/.rar ที่มีหลายไฟล์ข้างในได้ (ไม่รองรับไฟล์ที่ใส่รหัสผ่านหรือแบ่งเป็นหลายส่วน)

## ลำดับการใช้
1. `check` ตรวจเกมหลัก อัปเดต และ DLC พร้อมกัน อ่าน Title ID เวอร์ชัน Build ID ฟังก์ชัน DLC ที่เกมเรียก และตรวจ DLC ทุกตัว ไม่บิลด์ IPA
2. ตรวจ `game.tsv` จาก MK1-Check แล้วบันทึกเป็น `tools/mk1/profile/game.tsv`
3. `build` รวม DLC ที่ผ่านการตรวจตั้งแต่ครั้งแรก (`include_dlc` เปิดไว้แล้ว) ปิด `perf_kit` และเปิด `include_romfs` ครั้งแรกเพื่อเอา `romfs.img`
4. เพิ่ม DLC ภายหลังได้โดยใช้โหมด `dlc` สร้าง `.nxdlc` แล้ววางใน `Documents/DLC`

ถ้าเกมเปิดไม่ได้ในบิลด์แรก ให้บิลด์อีกครั้งโดยปิด `include_dlc` เพื่อแยกว่าเกิดจากเกมหรือ DLC

## DLC ถูกตรวจอะไรก่อนบิลด์
Title ID ของเกม, ตั๋ว (ticket) ใน dump, เวอร์ชันอัปเดตที่ DLC ต้องการ, ไฟล์ครบ และ Shader ของตัวเอง
ตัวที่ไม่ผ่านจะถูกตัดออกพร้อมเหตุผล และเกมหลักยังบิลด์ต่อ ถ้าไม่มี DLC เลยก็บิลด์ตามปกติ
หลังบิลด์จะเทียบว่า DLC ใน IPA ตรงกับรายการที่ผ่าน

การมีตั๋วไม่ใช่หลักฐานการซื้อ ระบบนี้ยืนยันการซื้อแทนคุณไม่ได้

`build` จะหยุดเองถ้าโปรไฟล์ยังมี TODO, Build ID ไม่ตรง, มีไฟล์เกมอื่นในเกมหลักหรืออัปเดต หรือพื้นที่ว่างน้อยกว่า 80 GB
