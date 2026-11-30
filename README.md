# API Tech Mechanic Assistant

ค้นคู่มือซ่อม Markdown ผ่าน CLI ด้วยคำถามไทยและอังกฤษ โดยกรองรุ่นก่อนค้นหา และคืนข้อความพร้อมชื่อบท เลขหน้า PDF และไฟล์ภาพอ้างอิง

ใช้ lexical BM25 และคำศัพท์สองภาษา ยังไม่มี LLM หรือ embedding model จึงคงภาษาของคู่มือต้นฉบับ ตัว `app.py` เป็น CLI ไม่ต้องเปิดเว็บเซิร์ฟเวอร์หรือ Codex

## เริ่มใช้งานบน Windows

ต้องมี Python 3.10 ขึ้นไป ไม่ต้องติดตั้ง package เพิ่ม เปิด PowerShell:

```powershell
Set-Location 'C:\Users\User\Documents\Codex\apitech-mechanic-assistant'
$env:PYTHONIOENCODING = 'utf-8'
$pythonExe = 'C:\Users\User\AppData\Local\Programs\Python\Python313\python.exe'
& $pythonExe app.py --help
```

เปลี่ยน path ให้ตรงกับเครื่องของคุณ ข้อมูลคู่มือไม่ได้รวมใน Git ต้องใช้ชุดข้อมูลที่เตรียมไว้ เครื่องที่ทำงานนี้ใช้โฟลเดอร์เดิมได้โดยไม่ต้องคัดลอก:

```powershell
$env:MANUAL_RAG_DATA_ROOT = 'C:\Users\User\Documents\Codex\2026-11-03\senior-ai-integration-engineer-hippocraft-cli\outputs'
& $pythonExe app.py --build
& $pythonExe app.py 'MSX125 โซ่ต้องหย่อนกี่มิล' --top 1
& $pythonExe app.py 'CB500F fork fluid capacity?' --top 1
```

Repository มีโค้ดและการทดสอบ ส่วนข้อมูลคู่มือและผลลัพธ์อยู่ใน `outputs/` ซึ่งไม่ติดตามด้วย Git รายละเอียดโครงสร้างข้อมูลและคำสั่งเพิ่มเติมอยู่ใน [คู่มือรัน](docs/RUN.md)

## โครงสร้าง

```text
app.py                       จุดเข้า CLI
work/manual_rag.py           สร้างดัชนี กรองรุ่น และค้นหา
work/msx125_rag.py           ตัวอ่านข้อมูลและคำศัพท์ MSX125
work/manual_rag_eval.py      ชุดคำถามหลัก 84 ข้อ
work/manual_rag_holdout.py   ชุดเพิ่มเติม 30 กรณี
tests/test_cli.py            ทดสอบโดยไม่ต้องมีคู่มือ
docs/RUN.md                  คู่มือรัน
docs/VALIDATION.md           ผลตรวจและข้อจำกัด
outputs/                     ข้อมูลและผลลัพธ์ในเครื่อง
```

## การทดสอบ

```powershell
& $pythonExe -m unittest discover -s tests -v
# สองคำสั่งต่อไปนี้ต้องเตรียมข้อมูลและสร้างดัชนีแล้ว
& $pythonExe work/manual_rag_eval.py
& $pythonExe work/manual_rag_holdout.py
```

รองรับ MSX125 K26A, CBR500R/RA, CB500F/FA, CB500X/XA ไม่ใช่การรับรองทุกปีรุ่นหรือทุกตลาด ดู [ผลตรวจและข้อจำกัด](docs/VALIDATION.md)
