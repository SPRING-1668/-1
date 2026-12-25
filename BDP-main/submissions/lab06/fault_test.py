import sys; sys.path.insert(0, '.')
import json
from coursekit.intelligence import answer

variants = [
    ("用户每周计算量上限是多少分钟？", "public"),
    ("每周用户能推理计算多少分钟？", "public"),
    ("CPU推理的每周上限是多长时间？", "public"),
    ("每周配额多少分钟", "public"),
    ("推理配额分钟数", "public"),
    ("每周推理能跑几分钟", "public"),
    ("每周CPU时长限制多少", "public"),
]

results = []
for q, role in variants:
    r = answer(q, role=role, generator="extractive")
    h = r["hits"]
    top_cos = h[0]["lexical_cosine"] if h else 0
    top_doc = h[0]["doc_id"] if h else "N/A"
    row = {"question": q, "role": role, "refused": r["refused"],
           "refusal_reason": r["refusal_reason"], "top_cosine": round(top_cos, 4),
           "top_doc": top_doc}
    results.append(row)
    print(json.dumps(row, ensure_ascii=False))

from pathlib import Path
Path("outputs/lab06/fault_variants.json").parent.mkdir(parents=True, exist_ok=True)
Path("outputs/lab06/fault_variants.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
