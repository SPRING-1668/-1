import sys; sys.path.insert(0, '.')
from coursekit.intelligence import answer

q = '调用接口最大返回量是多少'
for t in [0.06, 0.07, 0.08]:
    r = answer(q, role='public', generator='extractive', threshold=t)
    h = r['hits']
    top_doc = h[0]['doc_id'] if h else 'N/A'
    top_cos = h[0]['lexical_cosine'] if h else 0
    print(f't={t}: refused={r["refused"]} reason={r["refusal_reason"]} top_doc={top_doc} top_cos={top_cos:.4f}')
