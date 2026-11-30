"""Additional questions after freezing the development retriever; failures are retained."""
import hashlib
import json
from manual_rag import RAG, OUT, BASE
from manual_rag_eval import evaluate, summary


def main():
    rag=RAG(); cases=[]
    # Independent cross-model value checks do not trust only model metadata.
    values={'CBR500R':'503','CBR500RA':'503','CB500F':'480','CB500FA':'480',
            'CB500X':'453','CB500XA':'453','MSX125':'221'}
    matrix=[]
    for model,value in values.items():
        for lang,question in [('th',f'ขอสเปกความจุน้ำมันโช้คสำหรับ {model}'),
                              ('en',f'For my {model}, how much fork oil is needed?')]:
            a=rag.ask(question)
            wrong=[v for v in set(values.values())-{value} if v in a['answer']]
            matrix.append({'question':question,'language':lang,'model':model,'expected_capacity':value,
                           'pass':value in a['answer'] and not wrong and a['model']==model,
                           'other_model_values_found':wrong,'answer':a['answer'],'sources':a['sources']})
    facts=[
        ('leak','CB500FA','CB500FA กระแสไฟรั่วสูงสุดเท่าไร','CB500FA maximum battery current leakage?',[17,448,451],r'0\.3 mA'),
        ('abs-gap','CB500XA','CB500XA ระยะห่างเซ็นเซอร์ความเร็วล้อเท่าไร','CB500XA wheel speed sensor air gap?',[441],r'0\.4[–-]1\.2'),
        ('empty-sender','MSX125','MSX125 ลูกลอยน้ำมันตอนว่างกี่โอห์ม','MSX125 fuel level sensor resistance when empty?',[233],r'266[–-]274'),
    ]
    for name,model,th,en,pages,pattern in facts:
        for lang,q in [('th',th),('en',en)]:cases.append({'id':name+'-'+lang,'kind':'positive','model':model,'language':lang,'question':q,'pages':pages,'pattern':pattern})
    results=evaluate(cases,rag)
    contexts=[]
    for question,context,expected in [
        ('MSX125 chain slack?','CB500F','MSX125'),
        ('CB500F fork fluid capacity?','MSX125','CB500F'),
        ('CBR500R ABS fork fluid capacity?','MSX125','CBR500RA'),
        ('ระยะหย่อนโซ่เท่าไร','MSX125','MSX125'),
        ('fork fluid capacity?','CB500X','CB500X'),
        ('CBR650R chain slack?','CB500F',None),
    ]:
        a=rag.ask(question,context)
        contexts.append({'question':question,'context_model':context,'expected_model':expected,
                         'pass':a['model']==expected,'routed_model':a['model'],'status':a['status']})
    non_abs=[]
    for model in ['CBR500R','CB500F','CB500X','MSX125']:
        a=rag.ask(model+' non-ABS wheel speed sensor air gap?')
        bad=[h['id'] for h in a['hits'] if h['dataset']=='cbr500-v4' and 420<=h['pdf_page']<=445]
        non_abs.append({'model':model,'pass':not bad,'abs_chapter_hits':bad,
                        'status':a['status'],'answer':a['answer']})
    report={'retriever_sha256':hashlib.sha256((BASE/'work/manual_rag.py').read_bytes()).hexdigest(),
            'policy':'Round 1 was held out, then used to refine vocabulary/condition handling. Final run is regression, not an independent holdout. Round 1 is preserved in holdout-round1.json. Leakage page labels corrected after checking actual supporting text (17/448/451).',
            'cross_model_capacity':matrix,'new_fact_summary':summary(results),'new_fact_results':results,
            'context_routing':contexts,'non_abs_exclusion':non_abs}
    (OUT/'holdout-results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'capacity':f"{sum(r['pass'] for r in matrix)}/{len(matrix)}",'new_facts':summary(results),
                      'context':f"{sum(r['pass'] for r in contexts)}/{len(contexts)}",
                      'non_abs':f"{sum(r['pass'] for r in non_abs)}/{len(non_abs)}"},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
