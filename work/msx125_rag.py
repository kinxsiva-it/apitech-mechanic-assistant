import argparse
from collections import Counter
import json
import math
import os
from pathlib import Path
import re
import unicodedata


ROOT = Path(os.environ.get('MANUAL_RAG_DATA_ROOT', str(Path(__file__).resolve().parents[1] / 'outputs'))).expanduser().resolve() / 'MSX125-Knowledge-Base-v2'
ALIASES = {
    "โช้ค": "โช๊ค", "โชค": "โช๊ค", "ทอร์ค": "แรงขัน", "น็อต": "น๊อต",
    "ลูกลอยน้ำมัน": "ตัวตรวจจับระดับน้ำมันเชื้อเพลิง ลูกลอย",
    "แบตเต็ม": "แบตเตอรี่ หลังชาร์จเต็ม",
}
STOP = re.compile(r"เท่าไหร่|เท่าไร|อย่างไร|กี่|ครับ|ค่ะ|อะไร|อย่างไหน|หน่อย")
TOOL_CODE = re.compile(r"\b[0-9a-z]{5}-[0-9a-z]{7}\b", re.I)
OTHER_MAKE = re.compile(r"\b(?:yamaha|kawasaki|suzuki|vespa|ktm|ducati|triumph|bmw)\b|ยามาฮ่า|คาวาซากิ|ซูซูกิ", re.I)
OTHER_MODEL = re.compile(
    r"(?<![a-z])(?:wave|pcx|click|forza|adv|monkey|dax)(?=\b|\d)|เวฟ|พีซีเอ็กซ์|คลิก|ฟอร์ซ่า",
    re.I,
)
PRICE_REQUEST = re.compile(r"ราคา|ค่าแรง(?:เปลี่ยน|ซ่อม)|ค่าซ่อม|กี่บาท|ประเมินงบ|ขายเท่า")
QUERY_EXPANSIONS = {
    r"ขดชาร์จ|ขดลวดชาร์จ|คอยล์ชาร์จ": "คอยล์ไฟชาร์จ อัลเตอร์เนเตอร์ ความต้านทาน",
    r"เซนเซอร์อุณหภูมิน้ำมันเครื่อง|เซ็นเซอร์อุณหภูมิน้ำมันเครื่อง": "ตัวตรวจจับอุณหภูมิน้ำมันเครื่อง EOT",
    r"เหลือง\s*น้ำเงิน.*เขียว\s*ส้ม|เขียว\s*ส้ม.*เหลือง\s*น้ำเงิน": "Y/Bu G/O",
    r"สตัด.*สเตอร์หลัง": "โบ๊ลท์สตัด หน้าแปลนสเตอร์หลัง",
    r"นิปเปิล": "สกรูไล่ลม",
    r"ลูกปืน(?:ดุมหน้า|ล้อหน้า)": "ลูกปืนล้อหน้า",
    r"ลูกปืน(?:จานสเตอร์หลัง|หน้าแปลนสเตอร์หลัง)": "ลูกปืนหน้าแปลนสเตอร์หลัง",
}
BEARING_CONCEPTS = {
    "ลูกปืนล้อหน้า": ("ล้อหน้า", "การเปลี่ยนลูกปืน"),
    "ลูกปืนหน้าแปลนสเตอร์หลัง": ("ล้อหลัง", "ลูกปืนหน้าแปลนสเตอร์หลัง"),
}


def scope_reason(query):
    if OTHER_MAKE.search(query) or OTHER_MODEL.search(query):
        return "different_model"
    if re.search(r"\b(?:msx|grom)\s*-?\s*\d{2,3}\b", query, re.I) and not re.search(
        r"\b(?:msx|grom)\s*-?\s*125\b", query, re.I
    ):
        return "different_model"
    if PRICE_REQUEST.search(query):
        return "pricing_not_covered"
    return None


def expand_query(query):
    expansions = [value for pattern, value in QUERY_EXPANSIONS.items() if re.search(pattern, query, re.I)]
    return " ".join([query, *expansions])


def normalize(value):
    value = unicodedata.normalize("NFC", value.casefold()).replace("–", "-")
    for alias, canonical in ALIASES.items():
        value = value.replace(alias, canonical)
    return STOP.sub(" ", value)


def features(value):
    tokens = re.findall(r"[a-z0-9]+(?:[-/][a-z0-9]+)*|[\u0e00-\u0e7f]+", normalize(value))
    terms = []
    for word in tokens:
        if word.isascii() or len(word) < 3:
            terms.append(word)
        else:
            terms.extend(word[i:i+3] for i in range(len(word)-2))
    return Counter(terms)


def evidence_text(text):
    text = re.sub(r"(?m)^.*\]\(\.\./raw/.*$|^!\[.*$|^> ฉบับตรวจแก้.*$|^---$", "", text)
    return re.sub(r"\[([^\]\n]+)\]\([^)]+\)", r"\1", text).strip()


def corpus():
    metadata = json.loads((ROOT / "page-index.json").read_text(encoding="utf-8"))
    records = []
    for name in dict.fromkeys(row["markdown"] for row in metadata):
        text = (ROOT / name).read_text(encoding="utf-8")
        pieces = re.split(r"(?m)^## PDF Page (\d+)\s*$", text)[1:]
        for number, body in zip(pieces[::2], pieces[1::2], strict=True):
            page = int(number)
            row = metadata[page-1]
            assert row["pdf_page"] == page and row["markdown"] == name
            records.append({
                **row, "id": f"pdf-{page:03}", "model": "Honda MSX125 K26A",
                "source_path": f"{name}#pdf-page-{page}",
                "text": evidence_text(body),
            })
    assert sorted(row["pdf_page"] for row in records) == list(range(1,244))
    for name in ("SOURCE-GAPS.md", "SOURCE-ISSUES.md"):
        reference = (ROOT / name).read_text(encoding="utf-8")
        for number, section in enumerate(re.split(r"(?m)(?=^## )", reference)[1:], 1):
            if name == "SOURCE-ISSUES.md" and "ข้อสังเกตเพิ่มเติม" in section:
                sections = [line for line in section.splitlines() if re.match(r"^\| \d", line)]
            else:
                sections = [section]
            for item, body in enumerate(sections, 1):
                page_list = re.match(r"^\| ([\d, ]+) \|", body)
                page_refs = re.findall(r"\d+", page_list[1]) if page_list else []
                for pdf_ref, page_ref in re.findall(r"PDF Page (\d+)|หน้า (\d{2,3})(?=[ ,แ])", body):
                    page_refs.append(pdf_ref or page_ref)
                records.append({
                    "id": f"{Path(name).stem}-{number}-{item}", "pdf_page": None,
                    "model": "Honda MSX125 K26A",
                    "chapter_title": "ข้อจำกัดของต้นฉบับ", "source_path": name,
                    "review_status": "source_note", "text": evidence_text(body),
                    "related_pages": sorted({int(ref) for ref in page_refs}),
                })
    return records


class Index:
    def __init__(self, records):
        self.records = records
        self.documents = [features(row["text"] + "\n" + row["chapter_title"]) for row in records]
        counts = Counter(term for doc in self.documents for term in doc)
        self.idf = {term: math.log(1 + len(records) / freq) for term, freq in counts.items()}
        self.lengths = [sum(doc.values()) for doc in self.documents]
        self.avg = sum(self.lengths)/len(self.lengths)
        self.pages = {row["pdf_page"]: row for row in records if row["pdf_page"]}
        self.notes = [row for row in records if row.get("related_pages")]

    def search(self, query, limit):
        if scope_reason(query):
            return []
        expanded = expand_query(query)
        hits = self.rank(expanded)
        is_bearing_query = re.search(r"ลูกปืน|\b(?:6\d{3}[a-z]?)\b", expanded, re.I)
        concepts = [key for key in BEARING_CONCEPTS if key in expanded or (
            is_bearing_query and key.removeprefix("ลูกปืน") in expanded
        )]
        if len(concepts) > 1:
            # Preserve evidence for both components when one side dominates the combined query.
            selected = []
            for concept in concepts:
                chapter_term, required = BEARING_CONCEPTS[concept]
                side = next((row for row in self.rank(concept)
                             if chapter_term in row["chapter_title"] and required in row["text"]), None)
                if side:
                    selected.append(side)
            hits = list({row["id"]: row for row in [*selected, *hits]}.values())
        return hits[:limit]

    def rank(self, query):
        terms = features(query)
        codes = set(TOOL_CODE.findall(normalize(query)))
        scores = []
        for row, doc, length in zip(self.records, self.documents, self.lengths, strict=True):
            norm = 1.2 * (0.55 + 0.45 * length / self.avg)
            score = sum(self.idf[t] * doc[t]/(doc[t] + norm) for t in terms if doc[t])
            if codes & doc.keys():
                score += 50
            if row["id"].startswith("SOURCE-GAPS-"):
                title = re.search(r"หน้าพิมพ์ (\d+-\d+) — ไม่พบ", row["text"])
                topic = re.search(r"\*\*([^*]+)\*\*", row["text"])
                if title and (
                    re.search(rf"(?<![\d-]){title[1]}(?![\d-])", normalize(query))
                    or (topic and normalize(topic[1]) in normalize(query))
                ):
                    score += 20
            if score:
                scores.append((score, row))
        scores.sort(key=lambda pair: pair[0], reverse=True)
        return [dict(row, score=round(score, 3)) for score, row in scores]

    def evidence(self, hits):
        """Retrieve source notes and companion pages for ranked evidence."""
        if not hits:
            return []
        likely_pages = {row["pdf_page"] for row in hits}
        notes = {row["id"]: row for row in hits if row.get("related_pages")}
        notes.update({row["id"]: row for row in self.notes if likely_pages.intersection(row["related_pages"])})
        related_pages = {page for row in notes.values() for page in row["related_pages"]}
        additions = [*notes.values(), *(self.pages[page] for page in sorted(related_pages) if page in self.pages)]
        return list({row["id"]: row for row in [*hits, *additions]}.values())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("question", nargs="?")
    parser.add_argument("--top", type=int, default=5)
    parser.add_argument("--export", type=Path)
    parser.add_argument("--eval", type=Path)
    args = parser.parse_args()
    records = corpus()
    if args.export:
        args.export.write_text("".join(json.dumps(r, ensure_ascii=False)+"\n" for r in records), encoding="utf-8")
    index = Index(records)
    if args.eval:
        cases = json.loads(args.eval.read_text(encoding="utf-8"))
        results = []
        for case in cases:
            hits = index.search(case["question"], args.top)
            keys = [hit["pdf_page"] or hit["source_path"] for hit in hits]
            evidence = [hit["pdf_page"] or hit["source_path"] for hit in index.evidence(hits)]
            results.append({
                "question": case["question"], "expected_sources": case["sources"],
                "retrieved_sources": keys, "first_source_hit": bool(keys and keys[0] in case["sources"]),
                "any_source_hit": bool(set(keys) & set(case["sources"])),
                "evidence_sources": evidence,
                "all_evidence_present": set(case["sources"]) <= set(evidence) if case["sources"] else not evidence,
            })
        print(json.dumps({"indexed_records": len(records), "top": args.top, "cases": results}, ensure_ascii=False, indent=2))
    if args.question:
        print(json.dumps(index.evidence(index.search(args.question, args.top)), ensure_ascii=False, indent=2))
    if not (args.eval or args.question or args.export):
        parser.error("supply a question, --export or --eval")


if __name__ == "__main__":
    main()
