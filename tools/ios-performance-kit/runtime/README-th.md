# Ember Runtime Controls 1.9.3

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
ตัว host ต้นฉบับ 1.9.2 ที่ฝัง Framework ผ่านการทดสอบบน iPhone แล้ว
แต่ยังไม่ผ่านการทดสอบในแอปปลายทางอื่น. ตัวแอปต้องฝังและเซ็น Framework
โดยใช้ provisioning ของตนเอง และเชื่อม callback กับ renderer ที่ได้รับอนุญาต
ก่อนทดสอบจริง. ไม่รวมไฟล์เกมหรือข้อมูลเกมใด ๆ.

## การทดสอบ Framework ที่ถูกฝังใน executable แยก
Workflow บิวด์ RuntimeFrameworkHostDemo.ipa ด้วย host ต้นฉบับที่ import
EmberRuntimeControls จาก Framework จริง (ไม่ได้ compile โค้ดคอนโทรลซ้ำใน host)
ตรวจ Mach-O dependency และ rpath แล้วฝัง Framework พร้อมรูปปุ่มใน IPA เดียว
ผู้ทดสอบสามารถตรวจการเดิน/หมุนกล้องในฉากทรงเรขาคณิตต้นฉบับ พร้อมดูคำสั่งที่
Framework ส่งกลับ host. ระบบสิทธิ์ยังเป็น signed local fixture สำหรับการทดสอบ
เท่านั้น ไม่ใช้ server จริง ไม่รวม Data เกม และไม่ล็อก Data.

## ตัวเชื่อม Objective-C สำหรับ UIKit host ที่มี renderer ของตนเอง

Framework 1.9.3 เพิ่ม header `EmberRuntimeControls-Swift.h` ใน Headers
และคลาส `EmberRuntimeControlBridge` สำหรับซอร์ส Objective-C เดิม
โดยคง Swift API และการตั้งค่าคอนโทรลเดิมไว้ ตัวอย่าง consumer ที่คอมไพล์และลิงก์
กับ binary จริงอยู่ใน `RuntimeHostConsumerCheck.m`.

- สร้าง bridge ด้วย `initWithInputHandler:` และเก็บไว้เป็น strong property
  callback ส่ง `EmberRuntimeInputFrame` (ชุดคำสั่งที่ค้างอยู่ทั้งหมด, movement X/Y, camera delta X/Y และสถานะ camera)
- เรียก `mountInViewController:container:` บน main thread หลัง host มี render view แล้ว
  การ mount/remount เริ่มในสถานะล็อกและพักเสมอ
- host ตรวจสิทธิ์ของตนเองก่อนส่งสถานะให้ `setAuthorized:` และ resume ด้วย `setSuspended:`
  ห้ามใช้ผล callback เป็นหลักฐานสิทธิ์ การพัก/ถอนสิทธิ์ส่ง neutral frame
- `openSettings` เปิดหน้าปรับคอนโทรลภาษาไทย และ `unmount` ล้างอินพุตเมื่อออกจากฉาก
- callback ต้องเชื่อมเข้ากับ action mapping ของ host เอง ใช้ชุดคำสั่งเป็น snapshot เพื่อไม่ให้ปุ่มค้าง
  ไม่ส่งเป็นการกดซ้ำทุกครั้งที่ frame เปลี่ยน และใช้ camera delta เพียงครั้งเดียวต่อ callback

ฝังและเซ็น Framework ในโปรเจกต์ที่ได้รับอนุญาต ไม่ต้องเปลี่ยนรูปแบบ Data
หรือเพิ่มระบบล็อก Data. ตัว bridge ไม่ได้เปิดไฟล์เกม ไม่เปลี่ยนระบบสิทธิ์ของแอป
และยังไม่ได้เชื่อมกับ renderer ของเกมใดเป็นการเฉพาะ.

## ตัวเชื่อมอินพุต C เดิมของ runtime (source-only)

ใช้ `RuntimeNativeInput.h` และ `RuntimeNativeInputRouter.h/.m` กับ Framework 1.9.3
และ header `dm_input.h` ของซอร์สรันไทม์เดิม โดยไม่คัดลอก binary หรือเปลี่ยน Data.
ตัวเชื่อมใช้ค่า `DM_BTN_*` ของ host จริง แปลงแกนเดินให้ขึ้นเป็นบวก และ
แปลงการปัดเป็น right-stick pulse แบบจำกัดเวลา 50 ms ซึ่งคืนแกนขวาเป็นศูนย์
โดยไม่ปล่อยปุ่ม/แกนเดินที่ยังค้างอยู่. ผลการปัดจริงขึ้นกับการตอบสนองของ renderer.

`RuntimeNativeInputCheck.m` แสดงจุดเชื่อมที่คอมไพล์กับ Framework และ header
ของ runtime จริง ใช้ `dm_input_set` แบบจำลองเพื่อทดสอบการลิงก์เท่านั้น.
เมื่อรวมใน host ที่ได้รับอนุญาต ต้องเลือกผู้เขียน virtual-touch state เพียงตัวเดียว
และผสาน source เดิมในเจ้าของอินพุตเดิม เช่น สถานะ motion ก่อน publish.
อย่าเรียก `dm_input_set` ซ้ำจากทั้ง overlay เก่าและใหม่ และไม่แก้ทางเดินจอย Bluetooth.
ให้ host ตรวจสิทธิ์ของตนเองก่อน mount/resume ตามสัญญาเดิม และ neutralize ตอนพัก
ถอนสิทธิ์หรือออกจากฉาก. ไม่มีการเปลี่ยน format Data ระบบตรวจสิทธิ์ หรือชุดคอนโทรลเดิม.
