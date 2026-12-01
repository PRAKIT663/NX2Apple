Protected Game Data Kit — เตรียมสำหรับโปรเจกต์ Dragon Ball

สถานะ: ชุดต้นแบบ (ยังไม่ได้รวมกับ IPA รุ่นจริง)
ไม่มีไฟล์เกม ลิงก์ ROM รหัสจริง ใบรับรอง หรือคีย์ของผู้ใช้
ใช้กับข้อมูลที่คุณเป็นเจ้าของหรือได้รับสิทธิ์ให้จัดการเท่านั้น

1. ติดตั้ง Python 3 และ cryptography:
   python -m pip install cryptography
2. สร้างคีย์ใหม่ต่อหนึ่งแพ็กเกจ และเก็บไว้เป็นความลับ:
   python protect_data.py keygen private.key
3. เข้ารหัสไฟล์ข้อมูลที่ได้รับอนุญาต:
   python protect_data.py pack data.bin data.nxdata --key private.key
   จะได้ Package ID สำหรับผูกกับสิทธิ์ในเซิร์ฟเวอร์
4. ทดสอบการคืนข้อมูลสำหรับเจ้าของ:
   python protect_data.py unpack data.nxdata restored.bin --key private.key
5. ทดสอบระบบ:
   python -m unittest -v test_protect_data.py

ProtectedDataReader.swift: ตัวอ่านข้อมูลแบบสุ่มตำแหน่งผ่าน CryptoKit
ใช้ AES-256-GCM แบ่งข้อมูลเป็นส่วนขนาด 1 MiB ตรวจความถูกต้องก่อนคืนข้อมูล
ไม่ต้องแตกข้อมูลทั้งหมดลงพื้นที่เก็บไฟล์และไม่เก็บข้อมูลถอดรหัสบนดิสก์
Swift source ยังไม่ได้คอมไพล์ใน Xcode หรือรวมเข้ากับตัวเกม

การเชื่อมต่อจริง:
- Backend ต้องตรวจสถานะสิทธิ์ของ installation ที่เซิร์ฟเวอร์ทุกครั้งก่อนให้คีย์
- ผูก Package ID กับเกมและเวอร์ชันอย่างชัดเจน
- ใช้ HTTPS และดูแลคีย์ฝั่งเซิร์ฟเวอร์เท่านั้น ไม่ฝังคีย์ใน IPA
- เก็บคีย์ในหน่วยความจำเท่าที่จำเป็น ล้างเมื่อออกจากเซสชัน
- การถอนสิทธิ์ใช้กับคำขอคีย์ในอนาคต ไม่รับประกันว่าจะลบคีย์ที่ผู้เล่นเคยได้รับ
- การเข้ารหัสไม่ได้ป้องกันการคัดลอกข้อมูลที่ถอดรหัสแล้วได้ 100%
- ยังต้องแก้ระบบอ่านไฟล์ข้อมูลของแอปและตรวจการใช้ RAM/ความเร็วบน iPhone
- ห้ามเผยแพร่ไฟล์คีย์หรือคีย์จริงใน GitHub Actions artifacts

โครงสร้าง NXDATA1: header 44 bytes (magic 8, chunk size uint32 BE,
plaintext length uint64 BE, package ID 16, nonce prefix 8)
แต่ละ chunk เป็น AES-GCM ciphertext+tag 16 bytes
nonce = prefix + chunk index uint32 BE
AAD = exact header + index uint32 BE + plaintext length uint32 BE
ใช้คีย์สุ่ม 256 บิตใหม่สำหรับแต่ละแพ็กเกจเท่านั้น

ส่วนเชื่อมระบบเปิดใช้งาน (เพิ่มเติม)
worker-protected-data.mjs: ฉบับทดลองของ Worker เดิม มี POST /data-key
ตรวจ active license จากฐานข้อมูลเดิม (เกม + installation hash + revoked)
คืนคีย์จาก server secret PROTECTED_DATA_KEYS เมื่อ license และ package ID ตรงกัน
ตัวแปร secret เป็น JSON mapping: game -> package ID -> 32-byte key hex
เก็บค่า secret ผ่านระบบ secrets ของเซิร์ฟเวอร์เท่านั้น ไม่ใส่ค่าไว้ในไฟล์หรือ repo
ProtectedDataSession.swift: ขอคีย์ผ่าน HTTPS ไม่ตาม redirect ไม่ cache
ตัวอ่านจะตรวจ AES-GCM และจำกัด session 300 วินาที (หมดเวลาให้ขอ session ใหม่)
การหมดอายุใน client ไม่สามารถเพิกถอนคีย์ที่ถูกคัดลอกออกไปแล้วได้
ทดสอบด้วย node --test test_worker_data.mjs
ยังไม่ติดตั้ง Worker จริง ไม่แก้ฐานข้อมูลจริง และไม่เปิดใช้กับ IPA/ROM เดิม

การทดสอบรหัสเดียว:
test_single_activation.mjs ใช้ SQL schema เดิมกับฐานข้อมูล SQLite ชั่วคราว
ออก code -> redeem ครั้งเดียว -> check -> ขอ data key โดยไม่ส่ง code ซ้ำ
ตรวจการปฏิเสธใช้รหัสซ้ำบนเครื่องอื่นและการถอนสิทธิ์
ProtectedDataReaderTest.swift ใช้ URLProtocol จำลองเฉพาะ local fixture
ทดสอบรับคีย์จาก installation ที่อนุญาตแล้วอ่านไฟล์สำเร็จ
สาขาทดสอบนี้ไม่ deploy, ไม่สั่ง Build เกม, ไม่เปลี่ยนกราฟิก/controls

Native integration (โค้ด C):
ProtectedDataNativeBridge.swift + protected_data_native.h
รับ handle จาก session ที่เปิดใช้งานแล้ว ไม่ส่งคีย์เข้า native engine
nxpd_size, nxpd_read, nxpd_close เป็น API สำหรับอ่านข้อมูลตามตำแหน่ง
จำกัด 16 MiB ต่อคำขอ และ cache สอง chunk เท่านั้น
ทดสอบกับข้อมูลต้นฉบับตัวอย่างหลาย chunk และอ่านพร้อมกันจากสองเธรด
ยังไม่ได้เปลี่ยน engine ที่ใช้ mmap: ระบบเก่าต้องเปลี่ยนมาใช้ API นี้
การปิด handle หยุดการอ่านครั้งต่อไป แต่การอ่านที่เริ่มก่อนปิดอาจเสร็จได้
ไฟล์ข้อมูลต้องไม่ถูกแก้ระหว่าง session; chunk ที่ cache เป็นข้อมูลที่ตรวจแล้ว
ไม่มีการ deploy server จริงหรือสร้าง Game Data เชิงพาณิชย์
