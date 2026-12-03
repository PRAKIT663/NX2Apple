# Ember Runtime Controls 1.9

โมดูลคอนโทรลสำหรับแอป iOS ของผู้พัฒนาที่มีสิทธิ์ใช้งานซอร์สและทรัพยากรของแอป
ใช้เมนูไทย รูปปุ่มต้นฉบับ ธีม โปรไฟล์ การนำเข้า/ส่งออก และ Gamepad/PC/Hybrid
จากชุดทดสอบเดิม โดยไม่มีฉากทดสอบหรือระบบสร้างรหัสจำลองใน Framework

## สัญญาระหว่างตัวแอปและโมดูล

- RuntimeControlHost เป็น UIViewController child overlay ที่ host เป็นผู้ mount และ unmount
- callback RuntimeControlFrame ส่งชุดคำสั่งจอยที่ค้างอยู่ เวกเตอร์เดิน และ camera delta
  แบบ normalized ให้ renderer/input subsystem ของ host เป็นผู้ตีความ
- setAuthorized เริ่มจาก false และ host ต้องเป็นผู้ตรวจสิทธิ์จริงก่อนอนุญาต
  การเปลี่ยนสถานะ พักแอป เปลี่ยนโปรไฟล์ หรือเปิดตัวแก้ไข ส่ง neutral frame เสมอ
- setSuspended(true) เมื่อออกจากการเล่น ตัว overlay พักตัวเองเมื่อแอปออกจาก foreground
  host ต้องตรวจสิทธิ์ก่อน resume การเล่น
- openSettings เปิดเมนูไทยพร้อมปรับตำแหน่ง ขนาด รูปทรง ไอคอนและโปรไฟล์
- ไม่มีการขอหรือเก็บ key ของ Data ไม่มีการเปลี่ยนแปลงระบบ DRM หรือระบบเกม

Framework นี้ตรวจการคอมไพล์ iOS ARM64 และ consumer API จากโมดูลภายนอก
แต่ยังไม่ผ่านการทดสอบฝังในแอปจริงบน iPhone. ตัวแอปต้องฝังและเซ็น Framework
โดยใช้ provisioning ของตนเอง และเชื่อม callback กับ renderer ที่ได้รับอนุญาต
ก่อนทดสอบจริง. ไม่รวมไฟล์เกมหรือข้อมูลเกมใด ๆ.

## การทดสอบ Framework ที่ถูกฝังใน executable แยก
Workflow บิวด์ RuntimeFrameworkHostDemo.ipa ด้วย host ต้นฉบับที่ import
EmberRuntimeControls จาก Framework จริง (ไม่ได้ compile โค้ดคอนโทรลซ้ำใน host)
ตรวจ Mach-O dependency และ rpath แล้วฝัง Framework พร้อมรูปปุ่มใน IPA เดียว
ผู้ทดสอบสามารถตรวจการเดิน/หมุนกล้องในฉากทรงเรขาคณิตต้นฉบับ พร้อมดูคำสั่งที่
Framework ส่งกลับ host. ระบบสิทธิ์ยังเป็น signed local fixture สำหรับการทดสอบ
เท่านั้น ไม่ใช้ server จริง ไม่รวม Data เกม และไม่ล็อก Data.
