# วิธีรันโปรเจกต์ผ่าน CLI

## 1. เปิด PowerShell

```powershell
Set-Location 'C:\Users\User\Documents\Codex\apitech-mechanic-assistant'
$env:PYTHONIOENCODING = 'utf-8'
$pythonExe = 'C:\Users\User\AppData\Local\Programs\Python\Python313\python.exe'
& $pythonExe --version
& $pythonExe app.py --help
```

ใช้ Python 3.10 ขึ้นไป ไม่ต้อง `pip install` เปลี่ยน path ให้ตรงกับเครื่อง ตัว `app.py` เป็น CLI ไม่มีเว็บให้เปิดและไม่มีหน่วยความจำสนทนาต่อเนื่อง

## 2. เตรียมข้อมูลและสร้างดัชนี

Repository ไม่รวม PDF ภาพ Markdown คู่มือ หรือดัชนีที่สร้างแล้ว ต้องมีข้อมูลที่เตรียมไว้:

```text
<DATA_ROOT>/
├── CBR500-CB500F-2013-2015-Knowledge-Base/
│   ├── rag/chunks.jsonl
│   ├── chapters/*.md
│   └── images/*.png
└── MSX125-Knowledge-Base-v2/
    ├── page-index.json
    ├── SOURCE-GAPS.md
    ├── SOURCE-ISSUES.md
    ├── chapters/*.md
    └── images/*.png
```

ต้องรักษาโครงสร้างและชื่อไฟล์ตาม path ใน metadata หากข้อมูลจริงใช้ชื่อโฟลเดอร์ย่อยต่างจากตัวอย่าง ให้คงตามชุดต้นทาง เครื่องที่ทำงานนี้มีข้อมูลเดิมอยู่แล้ว:

```powershell
$env:MANUAL_RAG_DATA_ROOT = 'C:\Users\User\Documents\Codex\2026-11-03\senior-ai-integration-engineer-hippocraft-cli\outputs'
& $pythonExe app.py --build
```

หรือวางสองโฟลเดอร์ข้อมูลใน `outputs/` ของ repository นี้ โดยไม่ต้องตั้ง `MANUAL_RAG_DATA_ROOT`

คำสั่ง build เขียนทับ `outputs/Manual-RAG-bilingual/index.jsonl` และ `ingestion.json` ใน repository นี้ โดยไม่แก้ไข PDF ดัชนีเก็บ path แบบ absolute ต้อง build ใหม่เมื่อย้ายโปรเจกต์หรือข้อมูล และไม่ต้อง build ทุกครั้งที่ถาม

## 3. ถามภาษาไทยและอังกฤษ

```powershell
& $pythonExe app.py 'MSX125 โซ่ต้องหย่อนกี่มิล' --top 1
& $pythonExe app.py 'CB500F fork fluid capacity?' --top 1
& $pythonExe app.py 'ระดับน้ำมันโช้คหน้าเท่าไร' --model CB500X --top 1
```

รุ่นสำหรับ `--model`: `MSX125`, `CBR500R`, `CBR500RA`, `CB500F`, `CB500FA`, `CB500X`, `CB500XA` รุ่นลงท้าย A ของตระกูล CB/CBR ในชุดนี้เป็น ABS

ระบุรุ่นเดียวให้ชัด รุ่นในคำถามมีผลเหนือ `--model` ถ้าไม่ระบุทั้งสองแห่ง ระบบจะขอข้อมูลเพิ่ม `--top` คือจำนวนชิ้นหลักฐานใน `hits` ค่าเริ่มต้น 5 ต้องอย่างน้อย 1 ไม่ใช่จำนวนคำตอบ

## 4. อ่านผลลัพธ์แบบง่าย

```powershell
$responseJson = & $pythonExe app.py 'CB500F fork fluid capacity?' --top 1
if ($LASTEXITCODE -ne 0) { throw 'RAG command failed' }
$result = $responseJson | ConvertFrom-Json
$result.answer
$result.sources | Format-List model, pdf_page, printed_page, chapter, path, image_path
```

| ฟิลด์ | ความหมาย |
| --- | --- |
| `status` | สถานะหลักฐานหรือข้อจำกัด |
| `model` | รุ่นที่เลือก |
| `answer` | ข้อความที่ดึงจากคู่มือ คงภาษาต้นฉบับ |
| `sources` | ชื่อบท ไฟล์ Markdown เลขหน้า PDF เลขหน้าพิมพ์ และภาพ |
| `hits` | หลักฐานเรียงตามคะแนนค้นหา |

## 5. รันทดสอบ

```powershell
& $pythonExe -m unittest discover -s tests -v
& $pythonExe work/manual_rag_eval.py
& $pythonExe work/manual_rag_holdout.py
```

คำสั่งแรกไม่ต้องมีข้อมูล อีกสองคำสั่งต้องมีดัชนีและข้อมูลต้นทาง และเขียนผลล่าสุดทับใน `outputs/Manual-RAG-bilingual/`:

- `test-results.json`: ผล 84 คำถามหลักพร้อมคำตอบและแหล่งอ้างอิง
- `holdout-results.json`: ผลเพิ่ม 30 กรณี โดยชุดนี้เคยใช้ปรับระบบแล้ว จึงเป็น regression tests
- `questions.json`: รายการคำถามหลัก

สคริปต์ประเมินรายงานจำนวนที่ผ่านและ `failed_ids` ใน JSON ค่า exit code 0 หมายถึงสคริปต์รันจบ ไม่ใช่การยืนยันว่าผ่านทุกคำถาม ต้องอ่านผลด้วย ดู [ผลตรวจ](VALIDATION.md)

## 6. สถานะที่ควรอ่านก่อนใช้ข้อมูล

| สถานะ | ความหมาย |
| --- | --- |
| `evidence_found` | พบหลักฐานด้วยการค้นหา ยังต้องตรวจว่าตรงประเด็น |
| `clarification_*` | รุ่นไม่ชัด หลายรุ่น หรือ ABS ขัดกัน |
| `out_of_scope*` | ไม่รองรับรุ่น รุ่นย่อย หรือหัวข้อนี้ |
| `missing_source` | หน้าที่ต้องใช้ขาดจากเอกสาร |
| `source_conflict` | มีปัญหาหรือข้อมูลขัดกัน ไม่ควรเลือกค่าหนึ่งเอง |
| `verification_required` | ต้องตรวจภาพก่อนยืนยันตัวเลข |
| `image_required` | ต้องดูภาพวงจรหรือเส้นทางประกอบ |
| `year_unverified` | ยังยืนยันปีรุ่นที่ถามไม่ได้ |
| `insufficient` | ไม่พบหลักฐานจากการค้นหา |

ยังไม่มี LLM: ถามไทยอาจได้ข้อความอังกฤษจากคู่มือ CBR และถามอังกฤษอาจได้ข้อความไทยจาก MSX ยังไม่ได้แยกตลาด A/AC/CM และคำถามที่ไม่มีหลักฐานตรงอาจได้ข้อความใกล้เคียงที่ยังไม่ตอบประเด็น จึงต้องตรวจเอกสารก่อนใช้เป็นค่าซ่อมจริง

## 7. แก้ปัญหาเบื้องต้น

- **Index missing:** เตรียมข้อมูลและทำ `app.py --build`
- **File not found ตอน build:** ตรวจ `MANUAL_RAG_DATA_ROOT` และข้อมูลทั้งสองชุด CLI ไม่ได้ทำ OCR ใหม่
- **ภาษาไทยผิด:** ตั้ง `PYTHONIOENCODING=utf-8` และใช้ Terminal ที่รองรับ UTF-8
- **ภาพเปิดไม่ได้หลังย้าย:** build ใหม่ให้ path ตรงกับที่เก็บข้อมูล
- **มี app.py หลายที่:** ตรวจ `Get-Location` ให้ตรงกับ repository นี้ก่อนรัน
