# สิทธิ์ออฟไลน์ 24 ชั่วโมง (สำหรับแอปและบริการของผู้พัฒนาเอง)
- เปิดใช้งานออนไลน์ก่อนเสมอ; เซิร์ฟเวอร์ออก receipt ที่ลงลายเซ็น P-256 เฉพาะการติดตั้งที่ได้รับสิทธิ์จริง
- อายุ receipt 86400 วินาที ผูกกับ appID และ hash ของ installation token เดิม; ไม่เก็บรหัสเปิดใช้งานหรือกุญแจ Data ใน receipt
- กุญแจส่วนตัวเก็บเป็น secret ฝั่งบริการเท่านั้น (OFFLINE_LICENSE_SIGNING_KEY, PKCS#8 แบบ base64url); แอปใช้ public key X9.63 65 ไบต์ที่ pin ใน build
- ที่เก็บ receipt ใน iOS Keychain แบบ AfterFirstUnlockThisDeviceOnly ไม่ซิงก์; ต้องตรวจลายเซ็น, เวลา, appID และ token ทุกครั้ง
- แอปควรตรวจเซิร์ฟเวอร์เมื่อเริ่มใหม่, กลับมา foreground และเมื่อเชื่อมเครือข่ายได้; ตรวจ checkLocalExpiry เป็นระยะเมื่อออฟไลน์และหยุดผู้ใช้เมื่อหมดอายุ. HTTP 401/403 ลบ receipt และปฏิเสธ; เฉพาะ network error ที่ระบุจึงตรวจ receipt ออฟไลน์
- การถอนสิทธิ์ขณะไม่มีเน็ตไม่สามารถมีผลทันที; ผู้ใช้จะหยุดได้เมื่อ reconnect หรือตรวจพบหมดอายุ ภายใน 24 ชั่วโมงนับจากออกสิทธิ์ล่าสุด. การป้องกันย้อนเวลาเป็นแบบอนุรักษ์นิยม ไม่เป็นหลักประกันต่อระบบ/ไคลเอนต์ที่ถูกดัดแปลง
- OfflineLicense.swift เป็นไลบรารีทั่วไป ไม่ได้เก็บ content keys เพื่อเปิด Data เข้ารหัสแบบออฟไลน์ การอนุญาตอ่าน Data เข้ารหัสเป็นนโยบายแยกต่างหาก
- worker-candidate.mjs เป็นตัวเชื่อมแบบ source-only: /offline-lease แยกจาก route เดิม, ไม่มีการเขียน D1. ต้องให้ผู้ดูแลทดสอบและกำหนด signing key และ public key ที่สอดคล้องกันก่อน Deploy จริง
- ไม่มี key จริง, ไม่ได้ Deploy Worker, ไม่ได้แก้ IPA/Game Data เดิม, ไม่มีเกม/ไฟล์เชิงพาณิชย์ในชุดนี้

## รวมทดสอบกับ Data ต้นฉบับจำลอง (Ember Energy 1.8)
- OfflineArchiveGate.swift ตรวจ signed receipt ก่อนขอ key grant และก่อนอ่าน
  แต่ละครั้ง โดยผูก grant กับ app, installation และ package ที่กำหนด
- key grant ต้องไม่หมดอายุก่อนอ่าน และต้องไม่เกินวันหมดอายุของ receipt
  ไม่มีการเปลี่ยน lease ของ server ให้ยาวขึ้นโดยอัตโนมัติ
- ใช้ ProtectedDataReader.swift ตรวจ AES-GCM ของไฟล์จริงและปล่อย reader เมื่อ
  ถูกปฏิเสธหรือหมดอายุ การปล่อย reader ไม่ใช่การรับประกันล้างหน่วยความจำทั้ง process
- Fixture ใน Ember Energy ใช้ไฟล์ทดสอบดั้งเดิม byte-for-byte กับ public test key
  เท่านั้น การทดสอบนี้ไม่ยืนยันว่า Data ของเกมจริงถูกเข้ารหัสหรือเล่นออฟไลน์ได้
  การใช้งานจริงต้องมี key provider ที่ตรวจสิทธิ์ package และนโยบายออฟไลน์บน
  server อย่างถูกต้อง ไม่ใส่ production key ใน IPA
