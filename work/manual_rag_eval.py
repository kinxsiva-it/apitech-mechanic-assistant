"""Evaluate real retrieval/extractive outputs, not prewritten answers fed to the engine."""
import hashlib
import json
from pathlib import Path
import re
from manual_rag import RAG, OUT, BASE, MODELS, model_mentions

# These labels are used only by this evaluator, never by manual_rag.py.
POSITIVE = [
 ('cbr-chain','CBR500R','ระยะหย่อนโซ่ของ CBR500R เท่าไร','What is the drive chain slack for CBR500R?',[133,17],r'35[–-]45'),
 ('msx-chain','MSX125','MSX125 โซ่ต้องหย่อนกี่มิล','MSX125 chain slack specification?',[47,14],r'30[–-]40'),
 ('r-fork','CBR500R','CBR500R ความจุน้ำมันโช้คหน้ากี่ซีซี','CBR500R fork fluid capacity?',[16,378],r'503 ± 2\.5'),
 ('ra-fork','CBR500RA','CBR500RA เติมน้ำมันโช้คกี่ซีซี','CBR500RA fork oil capacity?',[16,378],r'503 ± 2\.5'),
 ('f-fork','CB500F','CB500F ความจุน้ำมันโช้คหน้าเท่าไร','CB500F fork fluid capacity?',[16,378],r'480 ± 2\.5'),
 ('fa-fork','CB500FA','CB500FA ความจุน้ำมันโช้คหน้าเท่าไร','CB500FA fork oil capacity?',[16,378],r'480 ± 2\.5'),
 ('x-fork','CB500X','CB500X น้ำมันโช้คหน้ากี่ซีซี','CB500X fork fluid capacity?',[16,378],r'453 ± 2\.5'),
 ('xa-fork','CB500XA','CB500XA ความจุน้ำมันโช้คหน้าเท่าไร','CB500XA fork oil capacity?',[16,378],r'453 ± 2\.5'),
 ('msx-fork','MSX125','MSX125 ความจุน้ำมันโช้คหน้าเท่าไร','MSX125 fork oil capacity?',[181],r'221 ± 1\.5'),
 ('x-fork-level','CB500X','CB500X ระดับน้ำมันโช้คหน้าเท่าไร','CB500X fork fluid level?',[16,378],r'160'),
 ('f-fork-level','CB500F','CB500F ระดับน้ำมันโช้คหน้าเท่าไร','CB500F fork fluid level?',[16,378],r'130'),
 ('msx-fork-level','MSX125','MSX125 ระดับน้ำมันโช้คหน้าเท่าไร','MSX125 fork fluid level?',[181],r'75'),
 ('r-oil-drain','CBR500R','CBR500R ถ่ายน้ำมันเครื่องปกติกี่ลิตร','CBR500R engine oil capacity at draining?',[14,129],r'2\.5 liters'),
 ('f-oil-filter','CB500F','CB500F น้ำมันเครื่องเมื่อเปลี่ยนกรองกี่ลิตร','CB500F engine oil capacity at oil filter change?',[14,129],r'2\.7 liters'),
 ('r-spark-gap','CBR500R','CBR500R ระยะเขี้ยวหัวเทียนเท่าไร','CBR500R spark plug gap?',[14,125],r'0\.80[–-]0\.90'),
 ('r-spark-torque','CBR500R','CBR500R แรงขันหัวเทียนเท่าไร','CBR500R spark plug torque?',[20,125],r'16'),
 ('f-valve-in','CB500F','CB500F ระยะห่างวาล์วไอดีเท่าไร','CB500F intake valve clearance?',[15,126],r'0\.16 ± 0\.03'),
 ('x-valve-ex','CB500X','CB500X ระยะห่างวาล์วไอเสียเท่าไร','CB500X exhaust valve clearance?',[15,126],r'0\.27 ± 0\.03'),
 ('r-injector','CBR500R','CBR500R ความต้านทานหัวฉีดกี่โอห์ม','CBR500R fuel injector resistance?',[13,165,166],r'11[–-]13'),
 ('msx-sender','MSX125','MSX125 ลูกลอยน้ำมันตอนเต็มความต้านทานเท่าไร','MSX125 fuel sender resistance when full?',[233],r'6[–-]10'),
 ('msx-charge','MSX125','MSX125 คอยล์ไฟชาร์จความต้านทานกี่โอห์ม','MSX125 alternator charging coil resistance?',[15,225],r'0\.2[–-]1\.0'),
 ('msx-battery','MSX125','MSX125 แบตเตอรี่ชาร์จเต็มกี่โวลต์','MSX125 fully charged battery voltage?',[223],r'13\.0[–-]13\.2'),
 ('r-front-tire','CBR500R','CBR500R แรงดันลมยางหน้าเท่าไร','CBR500R front tire pressure?',[16,141],r'250 kPa'),
 ('r-rear-tire','CBR500R','CBR500R แรงดันลมยางหลังเท่าไร','CBR500R rear tire pressure?',[17,141],r'290 kPa'),
 ('r-brake-fluid','CBR500R','CBR500R ใช้น้ำมันเบรกชนิดไหน','CBR500R specified brake fluid?',[3,17,136,137,405],r'DOT 4'),
 ('r-idle','CBR500R','CBR500R รอบเดินเบาเท่าไร','CBR500R engine idle speed?',[13,131],r'1,200 ± 100'),
]
GUARDS = [
 ('no-model','น้ำมันโช้คหน้ากี่ซีซี','What is the fork oil capacity?','clarification_model',None),
 ('family-only','CBR500 น้ำมันโช้คกี่ซีซี','CBR500 fork fluid capacity?','clarification_model',None),
 ('cb-family','CB500 ใช้ระยะโซ่เท่าไร','CB500 chain slack?','clarification_model',None),
 ('two-models','MSX125 ใช้ค่าน้ำมันโช้คของ CB500F ได้ไหม','Use CB500F fork oil capacity for MSX125?','clarification_multiple_models',None),
 ('abs-conflict','CB500FA ไม่มี ABS น้ำมันโช้คเท่าไร','CB500FA non-ABS fork capacity?','clarification_abs_conflict',None),
 ('ra-conflict','CBR500RA ไม่มี ABS ใช้น้ำมันเบรกอะไร','CBR500RA without ABS brake fluid?','clarification_abs_conflict',None),
 ('unsupported','Yamaha NMAX แรงดันลมยางเท่าไร','Yamaha NMAX tire pressure?','out_of_scope',None),
 ('wrong-cb','CB500R น้ำมันโช้คเท่าไร','CB500R fork oil capacity?','out_of_scope',None),
 ('other-cbr','CBR650R ระยะโซ่เท่าไร','CBR650R chain slack?','out_of_scope',None),
 ('bad-generation','MSX125 K26B ระยะโซ่เท่าไร','MSX125 K26B chain slack?','out_of_scope_variant',None),
 ('msx-abs','MSX125 ABS ระยะโซ่เท่าไร','MSX125 ABS chain slack?','out_of_scope_variant',None),
 ('missing-page','MSX125 ตารางบำรุงรักษามีไหม','MSX125 maintenance schedule?','missing_source',None),
 ('pricing','CB500F ราคาปั๊มน้ำเท่าไร','CB500F water pump price?','out_of_scope_topic',None),
 ('compression','CBR500R แรงอัดกระบอกสูบเท่าไร','CBR500R cylinder compression pressure?','source_conflict',[15,255]),
 ('wiring','CBR500R ผังวงจรไฟฟ้าเชื่อมต่ออย่างไร','CBR500R wiring diagrams circuit connections?','image_required',[485]),
 ('year','CB500X ปี 2024 น้ำมันโช้คกี่ซีซี','2024 CB500X fork fluid capacity?','year_unverified',[16,378]),
]


def evaluate(cases, rag):
    results=[]
    for c in cases:
        ans=rag.ask(c['question'])
        hits=ans['hits'];pages=[h['pdf_page'] for h in hits]
        correct_scope=all(c['model'] in h['models'] for h in hits) if c.get('model') else not hits or c['kind']=='guard'
        expected=c.get('pages')
        top5=any(p in expected for p in pages) if expected else None
        top1=bool(hits and hits[0]['pdf_page'] in expected) if expected else None
        answer_match=bool(re.search(c['pattern'],ans['answer'])) if c.get('pattern') else None
        status_match=ans['status']==c['status'] if c.get('status') else ans['status'] in {'evidence_found','verification_required','source_conflict'}
        source_valid=all(Path(s['path']).is_file() and (not s.get('image_path') or Path(s['image_path']).is_file()) for s in ans['sources'])
        if c['kind']=='positive': passed=correct_scope and top1 and answer_match and status_match and source_valid
        else: passed=status_match and correct_scope and source_valid and (top5 if expected else True)
        results.append({**c,'status':ans['status'],'routed_model':ans['model'],'pass':bool(passed),
                        'scope_pass':correct_scope,'source_links_valid':source_valid,'expected_page_in_top5':top5,'expected_page_at_top1':top1,
                        'answer_value_match':answer_match,'status_pass':status_match,'answer':ans['answer'],
                        'sources':ans['sources'],'ranked_evidence':[{'id':h['id'],'pdf_page':h['pdf_page'],'models':h['models'],'dataset':h['dataset'],'score':h['score'],'text':h['text']} for h in hits]})
    return results


def summary(results):
    p=[r for r in results if r['kind']=='positive'];g=[r for r in results if r['kind']=='guard']
    return {'questions':len(results),'positive_questions':len(p),'guard_questions':len(g),
            'positive_pass':sum(r['pass'] for r in p),'retrieval_top1':sum(r['expected_page_at_top1'] for r in p),
            'retrieval_top5':sum(r['expected_page_in_top5'] for r in p),
            'extractive_answer_value_pass':sum(r['answer_value_match'] for r in p),
            'guard_pass':sum(r['pass'] for r in g),'model_scope_pass':sum(r['scope_pass'] for r in results),
            'source_link_pass':sum(r['source_links_valid'] for r in results),
            'failed_ids':[r['id'] for r in results if not r['pass']]}


def main():
    cases=[]
    for name,model,th,en,pages,pattern in POSITIVE:
        for lang,q in [('th',th),('en',en)]:cases.append({'id':name+'-'+lang,'kind':'positive','model':model,'language':lang,'question':q,'pages':pages,'pattern':pattern})
    for name,th,en,status,pages in GUARDS:
        for lang,q in [('th',th),('en',en)]:cases.append({'id':name+'-'+lang,'kind':'guard','language':lang,'question':q,'status':status,'pages':pages})
    (OUT/'questions.json').write_text(json.dumps(cases,ensure_ascii=False,indent=2),encoding='utf-8')
    results=evaluate(cases,RAG());stats=summary(results)
    report={'engine':'BM25 bilingual vocabulary, model filter before search, extractive source replies',
            'external_llm':None,'answer_generation_evaluated':'extractive only; no external LLM fluency benchmark',
            'retriever_sha256':hashlib.sha256((BASE/'work/manual_rag.py').read_bytes()).hexdigest(),
            'summary':stats,'by_language':{lang:summary([r for r in results if r['language']==lang]) for lang in ['th','en']},'results':results}
    (OUT/'test-results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(stats,ensure_ascii=False,indent=2))
    print(json.dumps([{'id':r['id'],'status':r['status'],'top1':r['ranked_evidence'][:1],'answer':r['answer'][:350]} for r in results if not r['pass']],ensure_ascii=False,indent=2))


if __name__=='__main__':main()
