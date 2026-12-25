from coursekit.common import read_json, OUT
r = read_json(OUT / "lab06" / "evaluation_dev_extractive.json")
for x in r["details"]:
    h = x["result"]["hits"]
    top_cos = h[0]["lexical_cosine"] if h else 0
    got_ids = [hh["doc_id"] for hh in h]
    print(f"{x['qid']} answerable={x['answerable']} refused={x['result']['refused']} recall={x['recall_at_k']} top_cosine={top_cos:.4f} relevant={x['relevant_doc_ids']} got={got_ids}")
