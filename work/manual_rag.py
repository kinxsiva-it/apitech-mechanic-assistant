"""Local bilingual lexical retrieval and extractive replies; no external LLM or API."""
import argparse
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import re
import unicodedata

from msx125_rag import corpus as msx_corpus, features as msx_features

BASE = Path(__file__).resolve().parents[1]
OUT = BASE / 'outputs/Manual-RAG-bilingual'
DATA_ROOT = Path(os.environ.get('MANUAL_RAG_DATA_ROOT', str(BASE / 'outputs'))).expanduser().resolve()
CBR_ROOT = DATA_ROOT / 'CBR500-CB500F-2013-2015-Knowledge-Base'
MSX_ROOT = DATA_ROOT / 'MSX125-Knowledge-Base-v2'
MODELS = {'CBR500R', 'CBR500RA', 'CB500F', 'CB500FA', 'CB500X', 'CB500XA'}
ABS_MODELS = {'CBR500RA', 'CB500FA', 'CB500XA'}
MODEL_PATTERN = re.compile(r'\b(?:CBR500|CB500)(?:RA|FA|XA|R|F|X)(?:/(?:CBR500|CB500)?(?:RA|FA|XA|R|F|X))*\b', re.I)

# Vocabulary mapping only: no answer values, PDF-page IDs or benchmark questions.
CONCEPTS = [
    ('chain slack', 'drive chain slack', 'ความหย่อนของโซ่ โซ่ขับเคลื่อน', r'โซ่.*(?:หย่อน|ตึง)|(?:หย่อน|ตึง).*โซ่|chain slack'),
    ('fork capacity', 'fork fluid capacity fork oil', 'ความจุน้ำมันโช๊ค น้ำมันโช๊คอัพหน้า', r'(?:น้ำมัน|ความจุ).*โช[๊้]?ค|fork (?:oil|fluid).*capacity|fork capacity|how much.*fork.*(?:oil|fluid)'),
    ('fork level', 'fork fluid level', 'ระดับน้ำมันโช๊ค', r'ระดับ.*โช[๊้]?ค|fork (?:oil|fluid) level'),
    ('spark plug', 'spark plug', 'หัวเทียน', r'หัวเทียน|spark plug'),
    ('valve clearance', 'valve clearance', 'ระยะห่างวาล์ว', r'(?:ระยะ|ตั้ง).*วาล์ว|valve clearance'),
    ('engine oil', 'engine oil capacity', 'น้ำมันเครื่อง ความจุ', r'น้ำมันเครื่อง|engine oil'),
    ('oil filter', 'engine oil filter cartridge torque', 'ไส้กรองน้ำมันเครื่อง', r'กรองน้ำมันเครื่อง|oil filter'),
    ('brake fluid', 'brake fluid specified DOT', 'น้ำมันเบรก', r'น้ำมันเบรก|brake fluid'),
    ('front tire', 'front cold tire pressure', 'ล้อหน้า แรงดันลมยาง', r'(?:ลมยาง|แรงดัน).*หน้า|front tire pressure'),
    ('rear tire', 'rear cold tire pressure', 'ล้อหลัง แรงดันลมยาง', r'(?:ลมยาง|แรงดัน).*หลัง|rear tire pressure'),
    ('battery voltage', 'battery fully charged voltage', 'แบตเตอรี่ หลังชาร์จเต็ม แรงเคลื่อนไฟฟ้า', r'แบต.*(?:โวลต์|เต็ม)|(?:fully charged|battery).*voltage'),
    ('alternator', 'alternator charging coil resistance', 'คอยล์ไฟชาร์จ อัลเตอร์เนเตอร์ ความต้านทาน', r'ขดชาร์จ|คอยล์ไฟชาร์จ|alternator|charging coil'),
    ('fuel sender', 'fuel level sensor resistance', 'ลูกลอย ตัวตรวจจับระดับน้ำมันเชื้อเพลิง ความต้านทาน', r'ลูกลอย|fuel (?:level|sender)'),
    ('injector', 'fuel injector resistance', 'หัวฉีด ความต้านทาน', r'หัวฉีด|injector resistance'),
    ('idle speed', 'engine idle speed', 'รอบเดินเบา', r'รอบเดินเบา|idle speed'),
    ('compression', 'cylinder compression pressure', 'แรงอัดกระบอกสูบ', r'แรงอัด|compression pressure'),
    ('air gap', 'wheel speed sensor air gap', 'ระยะห่าง เซ็นเซอร์ความเร็วล้อ', r'ระยะห่าง.*(?:เซ็น|เซน).*ล้อ|sensor air gap'),
    ('leakage', 'battery current leakage', 'กระแสไฟรั่ว', r'กระแส.*รั่ว|current leakage'),
    ('schedule', 'maintenance schedule', 'ตารางการบำรุงรักษา', r'ตาราง.*บำรุง|maintenance schedule'),
    ('wiring', 'wiring diagrams circuit', 'แผนภาพวงจรไฟฟ้า แผนผัง', r'ผัง.*(?:ไฟ|วงจร)|wiring|circuit'),
    ('bearing', 'wheel bearing', 'ลูกปืนล้อหน้า', r'ลูกปืน|bearing'),
]
THAI_WORDS = [('แรงขัน', 'torque'), ('กี่โอห์ม', 'resistance'), ('ความต้านทาน', 'resistance'),
              ('ไอดี', 'IN intake'), ('ไอเสีย', 'EX exhaust'), ('กี่ลิตร', 'capacity'),
              ('ระยะเขี้ยว', 'gap'), ('เปลี่ยนกรอง', 'oil filter change'), ('ถ่าย', 'draining'),
              ('หน้า', 'front'), ('หลัง', 'rear')]
STOP = set('what is the of a an for how much does do please tell me and in on to with are can my honda mm litre liters required specified'.split())


def model_mentions(text):
    found = set()
    for m in MODEL_PATTERN.finditer(text.upper()):
        for part in m[0].split('/'):
            if part.startswith(('CBR500', 'CB500')):
                found.add(part)
            else:
                found.add(('CBR500' if part.startswith('R') else 'CB500') + part)
    return found & MODELS


def route(question, model=None):
    upper = question.upper()
    explicit = model_mentions(question)
    msx = bool(re.search(r'\b(?:MSX|GROM)\s*-?\s*125\b', upper))
    if msx:
        explicit.add('MSX125')
    raw_names=re.findall(r'\b(?:CBR|CB|MSX|GROM)\s*-?\s*\d+[A-Z]*\b',upper)
    if any(re.sub(r'[\s-]','',n) not in MODELS|{'MSX125','GROM125','CB500','CBR500'} for n in raw_names):
        return None, 'out_of_scope'
    if msx and re.search(r'\bK26[A-Z]\b',upper) and 'K26A' not in upper:
        return None, 'out_of_scope_variant'
    if re.search(r'\b(?:YAMAHA|NMAX|R15|WAVE|PCX|CLICK|CBR600|CBR650|CB500R|NCH50|METROPOLITAN)\b|เวฟ|เอ็นแม็กซ์', upper):
        return None, 'out_of_scope'
    if not explicit and re.search(r'\b(?:CBR500|CB500)\b', upper):
        return None, 'clarification_model'
    if len(explicit) > 1:
        return None, 'clarification_multiple_models'
    selected = next(iter(explicit), model.upper() if model else None)
    if selected not in MODELS | {'MSX125'}:
        return None, 'clarification_model'
    negative_abs = bool(re.search(r'NON[- ]?ABS|WITHOUT ABS|CONVENTIONAL BRAKE|ไม่มี\s*ABS|ไม่(?:มี|ใช่).*ABS', upper))
    positive_abs = bool(re.search(r'\bABS\b', upper)) and not negative_abs
    if selected in ABS_MODELS and negative_abs:
        return None, 'clarification_abs_conflict'
    if positive_abs and selected == 'MSX125':
        return None, 'out_of_scope_variant'
    if positive_abs and selected in MODELS - ABS_MODELS:
        selected += 'A'
    return selected, None


def expand(question):
    pieces = [MODEL_PATTERN.sub(' ', question)]
    level_query = bool(re.search(r'ระดับ.*โช[๊้]?ค|fork (?:oil|fluid) level', question, re.I))
    for concept, en, th, pat in CONCEPTS:
        if concept == 'fork capacity' and level_query:
            continue
        if re.search(pat, question, re.I):
            pieces.extend([en, th])
    for th, en in THAI_WORDS:
        if th in question:
            pieces.append(en)
    if re.search(r'ลูกลอย|fuel (?:level|sender)',question,re.I):
        if re.search(r'ว่าง|empty',question,re.I): pieces.append('empty ว่าง')
        elif re.search(r'เต็ม|full',question,re.I): pieces.append('full เต็ม')
    return ' '.join(pieces)


def features(text):
    text = unicodedata.normalize('NFC', text).casefold()
    c = Counter(t for t in re.findall(r'[a-z0-9]+(?:[./-][a-z0-9]+)*', text) if t not in STOP)
    c.update({k: v for k, v in msx_features(text).items() if not k.isascii()})
    return c


def segments(text, models):
    headings = []
    scope = set(models)
    table_headers = ''
    paragraph = []
    def make(body):
        row_scope = model_mentions(body)
        effective = scope & row_scope if row_scope else scope
        return {'text': body, 'context': ' / '.join(h[1] for h in headings), 'models': sorted(effective)}
    for line in text.splitlines() + ['']:
        if re.fullmatch(r'\*\*[^*]+:\*\*',line.strip()):
            if paragraph:
                yield make('\n'.join(paragraph)); paragraph=[]
            headings=[h for h in headings if h[0]<6]+[(6,line.strip('*'))]
            table_headers=''
            continue
        if line.startswith('#'):
            if paragraph:
                yield make('\n'.join(paragraph)); paragraph = []
            level = len(line) - len(line.lstrip('#'))
            headings = [h for h in headings if h[0] < level] if headings and isinstance(headings[0], tuple) else []
            # Keep heading hierarchy and reset model scope when the source explicitly names a variant.
            title = line.lstrip('# ').strip()
            explicit = model_mentions(title)
            if explicit:
                scope = set(models) & explicit
            elif level <= 3 and not ('continued' in title.lower()):
                scope = set(models)
            headings.append((level, title))
            table_headers = ''
            continue
        # Convert tuple headings for context only; never interpret diagram labels as procedure order.
        if line.startswith('|'):
            if paragraph:
                yield make('\n'.join(paragraph)); paragraph = []
            if re.match(r'^\|\s*[-:]+\s*\|', line):
                continue
            if not table_headers:
                table_headers = line
                continue
            yield make(table_headers + '\n' + line)
        elif not line.strip():
            if paragraph:
                yield make('\n'.join(paragraph)); paragraph = []
            table_headers = ''
        elif line.strip() != '```' and line.strip() != '```text':
            paragraph.append(line)


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    pages = []
    for row in map(json.loads, (CBR_ROOT / 'rag/chunks.jsonl').read_text(encoding='utf-8').splitlines()):
        md = CBR_ROOT / row['md_path']
        if row['text'] not in md.read_text(encoding='utf-8'):
            raise ValueError('CBR chunk does not match Markdown ' + row['id'])
        n = row['source_pdf_page']
        applicable = MODELS
        if row['section'] == 19:
            applicable = ABS_MODELS
        for lo, hi, family in [(29,46,{'CBR500R','CBR500RA'}),(47,65,{'CB500F','CB500FA'}),(66,84,{'CB500X','CB500XA'})]:
            if lo <= n <= hi:
                applicable = family
        if n in (10,11): applicable = {'CBR500R','CBR500RA'} if n == 10 else MODELS
        pages.append({'id': row['id'], 'dataset':'cbr500-v4', 'models':sorted(applicable),
                      'pdf_page':n, 'printed_page':row['printed_page'], 'chapter':row['section_title'],
                      'path':md.as_posix(), 'anchor':row['anchor'], 'image_path':(CBR_ROOT/row['image_path']).as_posix(),
                      'text':row['text'], 'numeric_allowed':row['definitive_numeric_answer_allowed'],
                      'source_issues':row['source_issues'], 'image_only':29<=n<=84 or 485<=n<=487,
                      'year_verified':False})
    for row in msx_corpus():
        if not row['pdf_page']:
            continue
        filename, _, anchor = row['source_path'].partition('#')
        pages.append({'id':'msx125-'+row['id'], 'dataset':'msx125-k26a-v2', 'models':['MSX125'],
                      'pdf_page':row['pdf_page'], 'printed_page':row.get('printed_page_ocr'),
                      'chapter':row['chapter_title'], 'path':(MSX_ROOT/filename).as_posix(), 'anchor':anchor,
                      'image_path':(MSX_ROOT/row['image']).as_posix(), 'text':row['text'],
                      'numeric_allowed':row.get('numeric_values_verified_against_image',False),
                      'source_issues':[], 'image_only':row['review_status']=='image_reference_only', 'year_verified':False})
    # Attach all source notes to the affected MSX pages, including companion pages of conflicts.
    notes = [r for r in msx_corpus() if r.get('related_pages')]
    for page in pages:
        if page['dataset'].startswith('msx'):
            page['source_issues']=[{'detail':n['text'], 'note_path':(MSX_ROOT/n['source_path']).as_posix()} for n in notes if page['pdf_page'] in n['related_pages']]
    records=[]
    for page in pages:
        # These specification pages continue a model-specific table across page boundaries.
        body=page['text']
        if page['dataset']=='cbr500-v4' and page['pdf_page'] in (11,12,13):
            family={11:'CBR500R/RA',12:'CB500F/FA',13:'CB500X/XA'}[page['pdf_page']]
            body='### '+family+' (continued)\n\n'+body
        for i, seg in enumerate(segments(body, page['models'])):
            if seg['models'] and seg['text'].strip() and not seg['text'].startswith('> เลขหน้า'):
                records.append({**page, **seg, 'id':page['id']+f'-s{i:03}'})
    (OUT/'index.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in records),encoding='utf-8')
    manifest={'engine':'local lexical BM25 + bilingual vocabulary + extractive evidence', 'llm':None,
              'embeddings':None,'pages':len(pages),'segments':len(records),'models':sorted(MODELS|{'MSX125'}),
              'datasets':dict(Counter(p['dataset'] for p in pages)),
              'source_chunks_sha256':hashlib.sha256((CBR_ROOT/'rag/chunks.jsonl').read_bytes()).hexdigest()}
    (OUT/'ingestion.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    return manifest


class RAG:
    def __init__(self):
        if not (OUT/'index.jsonl').is_file():
            raise FileNotFoundError('Index missing. Set MANUAL_RAG_DATA_ROOT to your prepared outputs folder, then run: python app.py --build')
        self.records=[json.loads(s) for s in (OUT/'index.jsonl').read_text(encoding='utf-8').splitlines()]
        self.docs=[features(r['text']+' '+r['context']+' '+self.labels(r['text'])) for r in self.records]
        self.lengths=[sum(d.values()) for d in self.docs]
        self.avg=sum(self.lengths)/len(self.docs)
        df=Counter(t for d in self.docs for t in d)
        self.idf={t:math.log(1+(len(self.docs)-n+.5)/(n+.5)) for t,n in df.items()}

    @staticmethod
    def labels(text):
        # Expand source abbreviations for retrieval only; keep evidence verbatim.
        extra=[]
        if re.search(r'\bIN\s*[:|]', text): extra.append('intake')
        if re.search(r'\bEX\s*[:|]', text): extra.append('exhaust')
        return ' '.join(extra)

    def ask(self, question, model=None, top=5):
        selected, reason=route(question,model)
        lang='th' if re.search('[ก-๙]',question) else 'en'
        if reason:
            msg=('กรุณาระบุรุ่นเดียวให้ชัดเจน รวม ABS/ไม่ ABS; ไม่ใช้คู่มือรุ่นอื่นแทน' if reason.startswith('clarification') else 'ไม่มีคู่มือรุ่นหรือรุ่นย่อยนี้ในคลัง จึงไม่ใช้ข้อมูลรถรุ่นอื่นแทน') if lang=='th' else ('Specify one exact model and its ABS variant; no other model will be substituted.' if reason.startswith('clarification') else 'No matching model/variant manual is indexed; other models will not be substituted.')
            return {'status':reason,'model':None,'answer':msg,'sources':[],'hits':[],'engine':'extractive-no-llm'}
        if re.search(r'ราคา|ค่าแรง|price|cost',question,re.I):
            return {'status':'out_of_scope_topic','model':selected,'answer':'ไม่มีข้อมูลราคาในคู่มือ / Pricing is not covered.','sources':[],'hits':[],'engine':'extractive-no-llm'}
        if selected=='MSX125' and re.search(r'ตาราง.*บำรุง|maintenance schedule|(?:3-2|3-3)',question,re.I):
            return {'status':'missing_source','model':selected,'answer':'ไม่พบหน้าพิมพ์ 3-2 (ตารางบำรุงรักษา) และ 3-3 ใน PDF ชุด MSX125 K26A นี้ / Printed pages 3-2 and 3-3 are missing; no CBR/CB500 schedule is substituted.', 'sources':[{'path':(MSX_ROOT/'SOURCE-GAPS.md').as_posix(),'pdf_page':None,'model':selected}],'hits':[],'engine':'extractive-no-llm'}
        terms=features(expand(question));scores=[]
        for r,d,length in zip(self.records,self.docs,self.lengths):
            if selected not in r['models']:
                continue
            score=sum(self.idf.get(t,0)*d[t]*2.2/(d[t]+1.2*(.25+.75*length/self.avg)) for t in terms if d[t])
            if score>0:
                if not re.search(r'\d',r['text']) and len(features(r['text'])) < 5:
                    score *= .15
                if r['text'].startswith('|'):
                    score *= 1.15
                # Index entries and table-of-contents rows are navigation, not specifications.
                if re.search(r'\bINDEX\b', r['chapter'], re.I) or re.search(r'\b(?:Manual page|PRINTED PAGE|Entry|CONTENTS)\b', r['text'].splitlines()[0], re.I):
                    score *= .12
                numeric_unit = bool(re.search(r'\d[^\n|]{0,22}(?:mm\b|cm[³3]|N[·.]m|rpm\b|kPa\b|Ω|โวลต์|มม\.|ซม\.)', r['text'], re.I))
                if numeric_unit: score *= 1.35
                # A requested field must occur in the evidence body, not just its heading.
                for query_pat, body_pat in [(r'torque|แรงขัน',r'torque|แรงขัน'),
                                            (r'valve clearance|ระยะ.*วาล์ว',r'valve clearance|ระยะห่าง.*วาล์ว'),
                                            (r'fork (?:oil|fluid) level|ระดับ.*โช[๊้]?ค',r'level|ระดับ')]:
                    if re.search(query_pat,question,re.I) and re.search(body_pat,r['text'],re.I) and numeric_unit:
                        score *= 1.8
                if re.search(r'wiring|ผัง.*(?:ไฟ|วงจร)', question,re.I) and r['image_only']:
                    score *= 2
                if re.search(r'ลูกลอย|fuel (?:level|sender)',question,re.I):
                    empty=bool(re.search(r'ว่าง|empty',question,re.I))
                    full=bool(re.search(r'เต็ม|full',question,re.I))
                    if empty != full:
                        wanted=r'ว่าง|empty' if empty else r'เต็ม|full'
                        opposite=r'เต็ม|full' if empty else r'ว่าง|empty'
                        if re.search(wanted,r['text'],re.I): score *= 1.8
                        elif re.search(opposite,r['text'],re.I): score *= .1
                scores.append((score,r))
        scores.sort(key=lambda x:(-x[0],x[1]['id']))
        hits=[dict(r,score=round(s,4)) for s,r in scores[:top]]
        if not hits:
            return {'status':'insufficient','model':selected,'answer':'ไม่พบหลักฐาน / No matching evidence.','sources':[],'hits':[],'engine':'extractive-no-llm'}
        best=hits[0]
        status='evidence_found'
        if best['source_issues']:status='source_conflict'
        elif best['image_only']:status='image_required'
        elif not best['numeric_allowed']:status='verification_required'
        if re.search(r'\b20\d{2}\b',question) and not best['year_verified']:status='year_unverified'
        intro={'th':'ข้อความจากคู่มือ (คงภาษาต้นฉบับ):','en':'Verbatim source evidence (original source language retained):'}[lang]
        answer=intro+'\n'+best['context']+'\n'+best['text']
        if status!='evidence_found':
            answer+='\n\n'+{'source_conflict':'พบหมายเหตุหรือข้อมูลต้นฉบับขัดกัน ต้องตรวจหลักฐานก่อนฟันธง / Source issue: do not choose a definitive value.', 'image_required':'ต้องดูภาพเพื่อยืนยันเส้นทางหรือวงจร / Image required for routing/topology.', 'verification_required':'หน้านี้ยังไม่อยู่ในชุดยืนยันตัวเลขแบบเน้นรายละเอียด / Verify the source image before a definitive repair value.', 'year_unverified':'ยังยืนยันปีรุ่นของเนื้อหาไม่ได้ / Interior model-year applicability is unverified.'}[status]
        if best['source_issues']:
            answer+='\n'+json.dumps(best['source_issues'],ensure_ascii=False)
        sources=[{k:best[k] for k in ('id','dataset','pdf_page','printed_page','chapter','path','anchor','image_path')}|{'model':selected}]
        return {'status':status,'model':selected,'answer':answer,'sources':sources,'hits':hits,'engine':'extractive-no-llm'}


def main():
    p=argparse.ArgumentParser();p.add_argument('question',nargs='?');p.add_argument('--model',choices=sorted(MODELS|{'MSX125'}));p.add_argument('--build',action='store_true');p.add_argument('--top',type=int,default=5)
    a=p.parse_args()
    if a.top < 1:
        p.error('--top must be at least 1')
    if not a.build and not a.question:
        p.print_help()
        return
    try:
        if a.build:print(json.dumps(build(),ensure_ascii=False,indent=2))
        if a.question:print(json.dumps(RAG().ask(a.question,a.model,a.top),ensure_ascii=False,indent=2))
    except FileNotFoundError as exc:
        p.exit(1, f'{exc}\n')


if __name__=='__main__':main()
