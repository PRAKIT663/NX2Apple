# CONNECTIONS EU • ตัวอ่านไฟล์เมนูใน Documents

ใช้เฉพาะ Title ID 01005A20190A6000 กับ build-connections.yml และ engine 9d12f4ef33edf96728ecefaee80c9db26f5c1e16 บิลด์ IPA ใหม่หนึ่งครั้งโดยคงค่าเดิม ใช้ ipa_only=true และ check_only=false เลือก revision ที่ติดตั้งตัวอ่านแล้ว หากใช้ ZIP ให้วาง ThaiNative ที่รากรีโปแล้วรัน python3 ThaiNative/install.py workflow . ก่อนบันทึก revision ของ workflow และสคริปต์

เมื่อเริ่มเกม main.m ตั้ง working directory เป็น Documents ตัวอ่านใช้เฉพาะคำขออ่านไฟล์จาก image ที่มีไฟล์เดิมอยู่แล้ว ไม่มีการจับหน้าจอ OCR หรือแปลสด ไม่มีการตั้ง DM_ROMFS_OVERLAY ไม่ต้องแก้ env.txt โค้ดไม่เปิดเขียน romfs.img

## ติดตั้งไฟล์ภาษาที่เตรียมไว้แล้ว

ปิดเกม เปิด Files บน iPhone เข้าโฟลเดอร์เอกสารของเกมที่มี romfs.img แล้วสร้างโฟลเดอร์ ThaiLanguage ข้างไฟล์นั้น เลือกภาษาที่แสดงในเกมเป็น English วางเฉพาะ GFX ที่แปลและแพ็กสำหรับเกมรุ่นนี้แล้ว ตามรายชื่อด้านล่าง เปิดเกมใหม่ ตรวจ Documents/log.txt ค้นคำว่า ThaiLanguage: loaded แล้วลองเข้าเมนูที่เกี่ยวข้อง บรรทัดนี้ยืนยันเพียงการเปิดไฟล์ ถ้าต้องการกลับไปใช้ไฟล์เดิมให้ปิดเกมแล้วเปลี่ยนชื่อโฟลเดอร์ ThaiLanguage เป็น ThaiLanguage.off

| ชื่อไฟล์ใน ThaiLanguage | ส่วนของเกม |
|---|---|
| gametitle_lang.gfx | ชื่อเกม |
| modesel_txt.gfx | เลือกโหมด |
| stagesel_txt.gfx | เลือกสนาม |
| freebtl_top_txt.gfx | หน้าหลักต่อสู้อิสระ |
| freebtl_msg_txt.gfx | ข้อความต่อสู้อิสระ |
| freebtl_cp_txt.gfx | ตัวเลือกต่อสู้อิสระ |
| freebtl_rlt_txt.gfx | ผลการต่อสู้ |

รายชื่อนี้เป็นไฟล์ GFX แยกใน RomFS ต่างจากภาพ XFBIN เจ็ดไฟล์ภายใน CPK ไม่รองรับ JSON, CSV, DDS, XFBIN, CPK หรือบทพูด Story ชุดนี้ไม่มีไฟล์แปลพร้อมใช้ การวาง GFX ที่อ้างอิงรูปอังกฤษเดิมจะยังแสดงอังกฤษ
ตรวจชนิด ขนาด และเวอร์ชันส่วนหัวเท่านั้น ไม่ได้ตรวจเนื้อหา GFX ทุกจุด จึงควรใช้เฉพาะไฟล์ที่ทดสอบแล้ว หากไม่มีไฟล์ที่ตรงเงื่อนไขจะใช้ข้อมูลเดิม หากชื่อ mount หรือรูปสะกด guest path ต่างจาก rom:/data/ui/flash/OTHER/.../eng/... จะข้ามเช่นกัน ต้องตรวจบิลด์บน iPhone จริงอีกครั้ง
