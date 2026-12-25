"""批处理基准：一次全表扫描，用纯 Python 计算每个服务的真实用量，作为独立核算口径。

与 consumer.py 走不同代码路径（不经过 SQLite 聚合），用于交叉验证增量结果。
"""
import argparse
import json
from collections import defaultdict
from pathlib import Path


def scan(path):
    rows = 0
    unique = {}
    raw_by_service = defaultdict(lambda: [0, 0])
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        rows += 1
        bucket = raw_by_service[event["service"]]
        bucket[0] += 1
        bucket[1] += event["input_tokens"]
        unique.setdefault(event["event_id"], event)
    dedup_by_service = defaultdict(lambda: [0, 0])
    for event in unique.values():
        bucket = dedup_by_service[event["service"]]
        bucket[0] += 1
        bucket[1] += event["input_tokens"]
    return {
        "path": str(path),
        "rows": rows,
        "unique_events": len(unique),
        "duplicates": rows - len(unique),
        "raw_by_service": {k: {"requests": v[0], "tokens": v[1]}
                           for k, v in sorted(raw_by_service.items())},
        "dedup_by_service": {k: {"requests": v[0], "tokens": v[1]}
                             for k, v in sorted(dedup_by_service.items())},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--normal", type=Path, required=True)
    parser.add_argument("--replay", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sample", type=int, default=5)
    args = parser.parse_args()

    normal = scan(args.normal)
    replay = scan(args.replay)
    report = {"normal": normal, "replay": replay,
              "delta": {
                  "requests": replay["rows"] - replay["unique_events"],
                  "tokens": sum(v["tokens"] for v in replay["raw_by_service"].values())
                  - sum(v["tokens"] for v in replay["dedup_by_service"].values()),
              }}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("== 批处理基准（纯 Python 全表扫描）==")
    print(f"normal.jsonl: {normal['rows']} 条，去重后 {normal['unique_events']} 个事件")
    print(f"replay.jsonl: {replay['rows']} 条，去重后 {replay['unique_events']} 个事件，"
          f"重发 {replay['duplicates']} 条")
    print()
    print("服务        去重 requests   去重 tokens   不去重 requests   不去重 tokens   重发条数")
    for service in sorted(replay["dedup_by_service"]):
        dedup = replay["dedup_by_service"][service]
        raw = replay["raw_by_service"][service]
        print(f"{service:<10} {dedup['requests']:>12} {dedup['tokens']:>13} "
              f"{raw['requests']:>15} {raw['tokens']:>14} {raw['requests'] - dedup['requests']:>11}")
    print()
    print(f"不去重比去重多记 {report['delta']['requests']} 次请求、"
          f"{report['delta']['tokens']} 个 input token")
    print()
    print(f"== 前 {args.sample} 条逐行核对（replay.jsonl）==")
    lines = [json.loads(x) for x in args.replay.read_text(encoding="utf-8").splitlines() if x.strip()]
    running = 0
    for index, event in enumerate(lines[: args.sample], start=1):
        running += event["input_tokens"]
        print(f"  {index:>2}. {event['event_id']}  {event['service']:<10} "
              f"{event['input_tokens']:>5} tokens  累计 {running}")
    print(f"写入 {args.out}")


if __name__ == "__main__":
    main()
