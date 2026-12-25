"""对照一：同一批日志（含 100 条重发）分别用"不去重"和"按 event_id 去重"两条路径统计，
并把手写增量结果与批处理基准逐服务比对，确认口径一致。
"""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import batch_reference  # noqa: E402
import consumer  # noqa: E402


def service_rows(conn, table):
    rows = conn.execute(
        f"SELECT service, COUNT(*), SUM(input_tokens) FROM {table} GROUP BY service ORDER BY service"
    ).fetchall()
    return {name: {"requests": count, "tokens": tokens or 0} for name, count, tokens in rows}


def load(db, table):
    conn = sqlite3.connect(db)
    data = service_rows(conn, table)
    conn.close()
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path, required=True)
    parser.add_argument("--dedup-db", type=Path, required=True)
    parser.add_argument("--naive-db", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    for path in (args.dedup_db, args.naive_db):
        for suffix in ("", "-wal", "-shm"):
            Path(str(path) + suffix).unlink(missing_ok=True)

    consumer.consume(args.replay, args.dedup_db, 64 * 1024, False, 0)
    consumer.consume(args.replay, args.naive_db, 64 * 1024, True, 0)

    dedup = load(args.dedup_db, "events")
    naive = load(args.naive_db, "events_naive")
    reference = batch_reference.scan(args.replay)["dedup_by_service"]

    print("\n== 服务用量对照 ==")
    print("服务       不去重 requests  去重 requests  虚增   批处理基准  一致")
    problems = []
    for service in sorted(reference):
        raw = naive.get(service, {"requests": 0, "tokens": 0})
        clean = dedup.get(service, {"requests": 0, "tokens": 0})
        base = reference[service]
        same = clean["requests"] == base["requests"] and clean["tokens"] == base["tokens"]
        if not same:
            problems.append(service)
        print(f"{service:<10} {raw['requests']:>14} {clean['requests']:>14} "
              f"{raw['requests'] - clean['requests']:>6} {base['requests']:>11} "
              f"{'是' if same else '否'}")

    total_raw = sum(row["requests"] for row in naive.values())
    total_clean = sum(row["requests"] for row in dedup.values())
    tokens_raw = sum(row["tokens"] for row in naive.values())
    tokens_clean = sum(row["tokens"] for row in dedup.values())

    verdict = {
        "requests_naive": total_raw,
        "requests_dedup": total_clean,
        "requests_overcounted": total_raw - total_clean,
        "tokens_naive": tokens_raw,
        "tokens_dedup": tokens_clean,
        "tokens_overcounted": tokens_raw - tokens_clean,
        "overcount_rate": round((total_raw - total_clean) / total_clean, 6),
        "matches_batch_reference": not problems,
        "mismatched_services": problems,
    }
    print(f"\n合计：不去重 {total_raw} 请求 / {tokens_raw} tokens；"
          f"去重 {total_clean} 请求 / {tokens_clean} tokens")
    print(f"虚增：{verdict['requests_overcounted']} 请求 / {verdict['tokens_overcounted']} tokens，"
          f"虚增率 {verdict['overcount_rate']:.4%}")
    print(f"与批处理基准逐服务一致：{'是' if verdict['matches_batch_reference'] else '否 ' + str(problems)}")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(verdict, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if verdict["matches_batch_reference"] else 1


if __name__ == "__main__":
    sys.exit(main())
