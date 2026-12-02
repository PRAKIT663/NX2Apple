# ติดตั้งระบบป้องกัน Data สำหรับแอปที่คุณมีสิทธิ์จัดการ

สถานะ: เครื่องมือจัดแพ็กเกจจริงและ Worker พร้อมนำไปตั้งค่า ยังไม่ได้ Deploy ไปยังบัญชี Cloudflare ของคุณ และยังไม่ได้เชื่อมตัวอ่านไฟล์ของแอปจริง

## สร้างไฟล์ Data เข้ารหัส

บนเครื่องที่มีพื้นที่เพียงพอและไฟล์ต้นฉบับของคุณ ติดตั้ง Python 3 และ cryptography แล้วรันจากโฟลเดอร์นี้:

```sh
python3 -m pip install cryptography
python3 prepare_release.py --game dragon-ball-sparking-zero \
  --public-dir protected-release --private-dir private-release \
  /path/to/authorized-data.bin
```

สามารถระบุหลายไฟล์พร้อมกันได้ โปรแกรมจะสร้างคีย์ใหม่แยกต่อไฟล์ ตรวจสอบความถูกต้องทุก chunk และเขียนรายการ Package ID พร้อม SHA-256 ของไฟล์เข้ารหัส ไม่แก้ต้นฉบับ

- แจกเฉพาะไฟล์ใน `protected-release/`
- เก็บ `private-release/PROTECTED_DATA_KEYS.json` เป็นความลับ ห้ามส่งให้ผู้เล่น ห้ามแนบใน IPA หรือ GitHub artifacts
- รุ่นถัดไปใช้ `--previous-keys /path/to/previous-private/PROTECTED_DATA_KEYS.json` เพื่อคงการเข้าถึงแพ็กเกจเดิมที่ต้องการเก็บไว้
- ไม่สามารถทำให้ไฟล์ต้นฉบับที่คนอื่นได้รับไปก่อนหน้านี้ถูกเข้ารหัสย้อนหลังได้

## ตั้งค่า Cloudflare

Worker: `dragon-ball-activation` (ของเดิม)
Database binding: `DB` (D1 เดิม ไม่ต้องสร้างตารางใหม่)

1. สำรองโค้ด Worker เดิมก่อนใช้หน้าแก้ไข Cloudflare
2. เพิ่ม Secret ชื่อ `PROTECTED_DATA_KEYS` โดยใส่เนื้อหาจากไฟล์ private ใน Dashboard ของบัญชีคุณเท่านั้น คง Secret `ADMIN_TOKEN` เดิมไว้
3. ตรวจสอบและเผยแพร่ `worker-protected-data.mjs` ใน Worker เดิม โดยไม่เปลี่ยน D1 binding หรือคำสั่งลัดสร้างรหัส
4. ทดสอบสิทธิ์ด้วยแพ็กเกจทดสอบของคุณก่อนให้ผู้ใช้จริงอัปเดต

เส้นทาง /issue, /redeem, /check, /revoke ยังใช้รูปแบบเดิม ส่วน /data-key ต้องใช้ installation token ที่เปิดใช้งานแล้วและ Package ID ที่ตรงกับเกม

## แอป iOS

รวม Swift reader/session/native bridge ในแอปที่รองรับ CryptoKit จากนั้นใช้ ProtectedDataAccess เปิดแพ็กเกจด้วย installation token เดิมและ HTTPS endpoint เดิม
- ใช้ handle ที่ได้รับจาก authorize เพื่ออ่านผ่าน nxpd_size/nxpd_read/nxpd_close
- ตัวอ่านต่ออายุ lease อัตโนมัติโดยใช้ handle เดิม หากถูกปฏิเสธหรือเชื่อมต่อไม่ได้จะปิด handle และแจ้ง onAccessLost ให้แอปหยุดอ่าน
- ห้ามใช้ mmap/pread กับ ciphertext โดยตรง ให้เรียกตัวอ่านที่ตรวจ AES-GCM และจัดการข้อผิดพลาดก่อนส่งข้อมูลให้แอป
- เรียก close เมื่อเลิกใช้ และเมื่อถูกถอนสิทธิ์
- หากเครือข่ายหรือเซิร์ฟเวอร์ไม่อนุญาต ห้ามย้อนกลับไปเปิดไฟล์ plaintext
- ทดสอบการทำงานนานกว่า 5 นาที RAM ความเร็ว การพัก/กลับเข้าแอป และการถอนสิทธิ์บนเครื่องจริงก่อนแจก

การเชื่อมใหม่ต้อง Build IPA ใหม่และแจก Data เข้ารหัสคู่กัน ระบบไม่สามารถรับประกันป้องกันการคัดลอกคีย์หรือข้อมูลที่ถอดรหัสบนเครื่องผู้ใช้แล้วได้ 100%

## ผลตรวจของชุดไฟล์นี้

ผ่าน Python 10 tests และ Node 3 test suites รวมการสร้างแพ็กเกจใหม่ด้วยคีย์สุ่ม การถอดรหัสทุก chunk ด้วยคีย์ที่ Worker อนุญาต และการปฏิเสธหลังถอนสิทธิ์ (ฐานข้อมูลทดสอบเท่านั้น)
Swift reader/session/native bridge เคยผ่าน Xcode และ iPhone ในแอปตัวอย่างแล้ว ชุด ProtectedDataAccess รุ่นแรกผ่าน Xcode แล้ว ส่วนการต่ออายุอัตโนมัติและ native file source รุ่นใหม่นี้ต้องผ่าน preflight เพิ่มเติม
ไม่มีการเข้ารหัสข้อมูลจริงหรือ Deploy ระบบจริงในชุดไฟล์นี้
