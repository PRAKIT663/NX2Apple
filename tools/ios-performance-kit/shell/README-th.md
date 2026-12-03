# NX2Apple · Standalone shell 2.0

บิวด์จาก `frontend-ios/Shell/App`, `ShellHost`, `ShellUI` และ `ShellControllers`
ของ Repository เดิม. เพิ่มเมนูคอนโทรลและกราฟิกที่หน้าคลังเดิม โดยไม่รวมไฟล์เกม
หรือ framework ของเกมใดใน IPA และไม่เปลี่ยน Data/Workflow ของแต่ละเกม.

- คลัง การตั้งค่า และบริการของ Shell เดิมใช้ซอร์สเดิม.
- เพิ่มเมนูไทยเปิด Framework คอนโทรล 1.9.3 ที่มีธีม/โปรไฟล์/PNG, จอย/PC/Hybrid,
  และฉากปรับปุ่มต้นฉบับสำหรับตรวจตำแหน่งและการปัดกล้อง.
- โปรไฟล์กราฟิกและความละเอียด 540/720/860/1080/Native กับ FPS 30/60
  ถูกส่งให้ SceneKit ในฉากปรับคอนโทรลจริง โดยจำกัดตามความร้อน.
  ไม่อ้างว่าเปลี่ยน renderer ของ framework อื่นที่โหลดใน Shell.
- ระบบออฟไลน์: ใช้ `OfflineLicenseClient` เดิม, ตรวจ receipt P-256 24 ชั่วโมง,
  เก็บใน Keychain และตรวจเมื่อเริ่ม/กลับออนไลน์. ถ้าไม่ได้กำหนดผู้ให้สิทธิ์
  โปรแกรมทั่วไปยังเปิดใช้ได้และแสดงสถานะว่าไม่ได้ตั้งค่า ไม่ใช้ signer จำลอง.
  หากกำหนด provider ใช้ public GitHub Variables `NX_SHELL_OFFLINE_ENDPOINT`
  และ `NX_SHELL_OFFLINE_PUBLIC_KEY` (P-256 X9.63 base64) ของบริการที่เจ้าของแอปดูแล.
  ไม่มี private key หรือการเข้ารหัส Data ใน IPA.
- Bundle ID ตรงกับตัว Framework Host Test ก่อนหน้า เพื่อคงโปรไฟล์ปุ่มเมื่อ
  ติดตั้งทับตัว **Ember Framework Test** ด้วย signing identity เดิมได้.
  ไม่ใช้ Bundle ID ของเกม; การคงข้อมูลจริงขึ้นกับเครื่องมือเซ็นและ sandbox ของ iOS.
- ต้องใช้ iOS 26+ ตาม Shell เดิม. สำหรับ SDK 26 เครื่องมือสร้าง project จะเลือก
  fallback ที่ซอร์สเดิมมีอยู่แล้วเฉพาะส่วน API iOS 27/27.1 ที่ SDK ไม่รู้จัก
  โดยแก้เฉพาะสำเนา generated project ไม่ตัดทิ้งจาก Repository.

Build ใน workflow `ios-custom-controls-offline.yml` แยก job standalone-shell.
แอปนี้เป็นตัวโปรแกรมทั่วไป ไม่ใช่เกมหรือ IPA ของเกมเฉพาะ.
