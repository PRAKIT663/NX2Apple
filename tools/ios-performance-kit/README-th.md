# ชุดปรับสมดุล Runtime iOS — Obsidian Ember
ชุด Source Code และปุ่มต้นฉบับสำหรับแอป iOS ที่ผู้พัฒนามีสิทธิ์แก้ไข ไม่ใช่ IPA และไม่มีไฟล์เกมหรือทรัพยากรของเกมเชิงพาณิชย์

## ผลวิเคราะห์ภาพและวิดีโอที่ได้รับ
- ภาพ HUD ที่เห็น 2096×1179, FPS ประมาณ 25–30 และ GPU หลายช่วงประมาณ 17–20 ms
- 60 FPS ต้องใช้เวลาเฉลี่ยต่อเฟรมไม่เกิน 16.67 ms และต้องรองรับจังหวะการจำลองของแอปด้วย
- ภาพส่งขึ้นจอ: 480p ≈ 853×480, 540p = 960×540, 720p = 1280×720 สำหรับสัดส่วน 16:9
- ขนาดพิกเซล 540p น้อยกว่า 2096×1179 ประมาณ 79%; ไม่ได้หมายความว่า GPU ภายในลดภาระ 79% เสมอไป
- ค่าใน Apple Metal HUD อาจแสดงขนาด compositor จึงเพิ่ม log ขนาด CAMetalLayer.drawableSize จริงในตัวปรับ
- ความละเอียด 3D ภายในกับขนาดภาพส่งขึ้นจอต่างกัน ต้องใช้จุดควบคุมความละเอียดภายในที่แอปรองรับจริงเท่านั้น

## ชุดทำงาน
- src/presentation_policy.h: คำนวณขนาด drawable แบบไม่ขยายเกิน native, default 540p, รองรับ 480p/540p/720p/860p/1080p/Native และ Auto ลดตามหน่วยความจำและอุณหภูมิ
- apply_runtime_display.py: ตัวเชื่อมสำหรับ source renderer ทั่วไปที่มี layoutSubviews รูปแบบที่ตรวจแล้วจาก revision 634829096267587aed7a578cdcc2ea72ed77ecd8 ของ nxnative-nobc เท่านั้น, ตั้ง UIView และ CAMetalLayer ให้ตรงกัน, log ขนาดจริง, ใส่คำอธิบายเมนูภาษาไทยและรีเฟรช Auto เมื่อสถานะพลังงานเปลี่ยน; ตรวจ anchor ก่อนแก้ ไม่ได้เพิ่มตัวเลือก FPS ที่ไม่มีจริง
- src/texture_policy.h: นโยบาย sampler ทั่วไป 4x/2x พร้อม LOD bias แบบอนุรักษ์นิยมเฉพาะ sampler สีแบบ repeat ที่มี mipmap และไม่มี bias เดิม ไม่เปลี่ยน compressed block, alpha, sRGB, mipchain, comparison หรือ texture allocation. เป็นฟังก์ชันแยกสำหรับผู้พัฒนา renderer; ยังไม่ได้ติดตั้งในตัวอ่าน Texture ของแอปใด
- controls/: ปุ่มต้นฉบับ Obsidian Ember, PNG โปร่งใส 160×160 RGBA จำนวน 20 ปุ่ม พร้อมชื่อปุ่มและสัญลักษณ์, ไม่คัดลอกตัวละคร โลโก้ หรือภาพจากเกม
- apply_runtime_controls.py: เชื่อมภาพต้นฉบับกับชั้นแสดงปุ่มของ overlay ทั่วไปโดยไม่แก้ input, hit-test หรือพฤติกรรมผู้ควบคุม
- encode_controls.py และ src/OriginalTouchSkin.h: แปลงปุ่มชุดนี้เป็น UIImage สำหรับผู้พัฒนาแอปต้นฉบับ
- control-preview.png: ภาพตัวอย่างชุดปุ่ม

## การเลือกคุณภาพระหว่างเล่น
ให้รักษารูปแบบ Texture, BC, alpha, mipmap และสีเดิมก่อน แล้วลดความละเอียดส่งขึ้นจอและการกรองพื้นผิว ไม่ควรแปลง Texture แบบบังคับทุกชิ้น
- รุ่นที่ RAM ต่ำหรือร้อน: 480p/540p, เป้าหมาย 30 FPS ที่คงที่ก่อน
- รุ่นที่เหลือทรัพยากร: 720p + เป้าหมาย 60 FPS เฉพาะเมื่อแอปรองรับจริง
- Auto: RAM ไม่เกิน 5 GiB เลือก 540p, มากกว่าเลือก 720p; Serious/Low Power ลดเป็น 540p, Critical ลดเป็น 480p
- อย่าประกาศรองรับรุ่น iPhone 13–18 จนกว่าจะทดสอบฮาร์ดแวร์และระบบที่เกี่ยวข้อง
- แนะนำเพิ่ม: HUD ขนาด drawable จริง, FPS ที่วัดได้, frame time, memory headroom และ thermal, โปรไฟล์คุณภาพ และการปรับขนาด/ความโปร่งใสปุ่ม

## ภาษา
คำไทยใช้กับเมนู Runtime เท่านั้น ไม่ได้เพิ่มภาษาไทยหรือซับไทยให้เกมที่ไม่มีข้อมูลภาษานั้น เกมจริงที่ต้องการภาษาใหม่จะต้องมีข้อความและสิทธิ์ localization จากเจ้าของเนื้อหา

## การทดสอบ
บน Linux:
```sh
cc -std=c11 -Wall -Wextra -Werror -Isrc tests/test_presentation.c -lm -o /tmp/test-present
/tmp/test-present
cc -std=c11 -Wall -Wextra -Werror -Isrc tests/test_texture_policy.c -lm -o /tmp/test-texture
/tmp/test-texture
```
ผ่าน 16 กรณีคำนวณขนาด + 9 กรณี sampler, ตรวจ PNG 20 ไฟล์ และทดสอบการใส่ adapter บนสำเนา source ทั่วไปทั้งก่อน/หลัง patch เดิม
ตรวจ Xcode โดย compile เฉพาะ layout และ visual helper ที่ถูกใส่เข้า source renderer ทั่วไป ไม่ใช่ทั้งแอป; ยังไม่ได้ทดสอบบน iPhone, ไม่ได้ Build/แก้ไข IPA หรือ Data เกมเดิมและไม่ได้ Deploy Cloudflare ใหม่

## ปุ่มโทนอ่อนและนำเข้า PNG
Obsidian Matte เป็นธีมต้นฉบับโทนหม่น แสดงตัวอักษร A/B/X/Y และปุ่มไหล่ชัดเจน ไม่กำหนดความหมายคำสั่งแทนแอปโดยอัตโนมัติ สัญลักษณ์เป็นตัวอย่าง ควรจับคู่กับคำสั่งที่แอปรองรับ
- apply_runtime_skin_import.py ใช้ต่อจาก apply_runtime_controls.py เชื่อมเมนูนำเข้ารูปของ overlay ทั่วไป
- RuntimeControlSkinPicker.swift ตรวจไฟล์ PNG ไม่เกิน 4 MB, ขนาดต้นฉบับไม่เกิน 4096×4096, แปลงเป็น 160×160 RGBA และใส่ตัวอักษรปุ่มหลัก เก็บเฉพาะไฟล์ใน sandbox แอป
- นำเข้าทีละปุ่มผ่านแอป Files, แสดงผลใหม่โดยไม่เปลี่ยน input หรือ hit-test, คืนค่ารูปต้นฉบับได้
- generate_muted_controls.py เป็น source สำหรับสร้างภาพต้นฉบับใหม่
