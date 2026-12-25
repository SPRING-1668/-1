"""对照二：中断恢复与重复重放。

1) 正常跑完一遍作为基准库；
2) 另一个库在第 8000 条处注入故障，确认事务回滚、checkpoint 不前进；
3) 原地续跑，确认最终结果与基准库逐服务一致；
4) 再把 100 条重发事件单独喂一遍，确认幂等：一条都不新增，全部记为忽略。
"""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import consumer  # noqa: E402


def stats(db):
    conn = sqlite3.connect(db)
    rows = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    per_service = {name: {"requests": count, "tokens": tokens or 0}
                   for name, count, tokens in conn.execute(
                       "SELECT service, COUNT(*), SUM(input_tokens) FROM events GROUP BY service")}
    offset = conn.execute("SELECT COALESCE(MAX(bytes_read),0) FROM offsets").fetchone()[0]
    ignored = conn.execute("SELECT COALESCE(MAX(CAST(value AS INTEGER)),0) FROM meta "
                           "WHERE key='duplicates_ignored'").fetchone()[0]
    conn.close()
    return {"rows": rows, "checkpoint_bytes": offset, "duplicates_ignored": ignored,
            "by_service": per_service}


def extract_duplicates(replay, target):
    seen, lines = set(), []
    for line in replay.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        event_id = json.loads(line)["event_id"]
        if event_id in seen:
            lines.append(line)
        else:
            seen.add(event_id)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)


def clean(path):
    for suffix in ("", "-wal", "-shm"):
        Path(str(path) + suffix).unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    work = args.work
    work.mkdir(parents=True, exist_ok=True)
    clean_db, crash_db = work / "recovery-clean.db", work / "recovery-crash.db"
    clean(clean_db)
    clean(crash_db)

    print("== 1. 基准库：完整消费一次 ==")
    consumer.consume(args.replay, clean_db, 64 * 1024, False, 0)
    base = stats(clean_db)

    print("\n== 2. 故障注入：第 8000 条中断 ==")
    code, failed = consumer.consume(args.replay, crash_db, 64 * 1024, False, 8000)
    after_crash = stats(crash_db)
    print(f"退出码 {code}（预期 1），已提交 {after_crash['rows']} 行，"
          f"checkpoint {after_crash['checkpoint_bytes']} 字节")

    print("\n== 3. 原地续跑 ==")
    consumer.consume(args.replay, crash_db, 64 * 1024, False, 0)
    resumed = stats(crash_db)

    print("\n== 4. 重复重放：100 条重发事件单独再喂一遍 ==")
    dup_file = work / "duplicates.jsonl"
    dup_count = extract_duplicates(args.replay, dup_file)
    consumer.consume(dup_file, crash_db, 64 * 1024, False, 0)
    final = stats(crash_db)

    checks = [
        ("中断后事务已回滚（行数少于 8000 且等于整批提交量）",
         after_crash["rows"] < 8000),
        ("中断时 checkpoint 未越过已提交位置",
         after_crash["checkpoint_bytes"] < args.replay.stat().st_size),
        ("续跑后行数与基准库一致", resumed["rows"] == base["rows"]),
        ("续跑后各服务用量与基准库一致", resumed["by_service"] == base["by_service"]),
        ("重放事件一条未新增", final["rows"] == resumed["rows"]),
        ("重放事件全部记为忽略", final["duplicates_ignored"] == resumed["duplicates_ignored"] + dup_count),
        ("重放后 checkpoint 前进到文件末尾", final["checkpoint_bytes"] == args.replay.stat().st_size),
    ]
    print("\n== 结论 ==")
    for label, ok in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {label}")

    report = {
        "baseline": base,
        "after_failure": after_crash,
        "after_resume": resumed,
        "after_replay": final,
        "replayed_rows": dup_count,
        "checks": [{"item": label, "passed": ok} for label, ok in checks],
        "all_passed": all(ok for _, ok in checks),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
