"""增量消费：分批读取日志，按 event_id 幂等写入 SQLite，并维护字节级读取偏移。

重发事件（同一 event_id 再次到达）在去重模式下被忽略并计数；
--naive 模式不做去重，用来复现"看板因重发多记"的偏差。
每批数据与读取偏移在同一个事务里提交，失败则整体回滚，checkpoint 不前进。
"""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS events(
    event_id TEXT PRIMARY KEY,
    service TEXT NOT NULL,
    input_tokens INTEGER NOT NULL,
    event_time TEXT,
    status TEXT
);
CREATE TABLE IF NOT EXISTS events_naive(
    row_no INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT,
    service TEXT,
    input_tokens INTEGER
);
CREATE TABLE IF NOT EXISTS offsets(
    source TEXT PRIMARY KEY,
    bytes_read INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS meta(
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def connect(db_path):
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    return conn


def read_offset(conn, source):
    row = conn.execute("SELECT bytes_read FROM offsets WHERE source=?", (str(source),)).fetchone()
    return row[0] if row else 0


def bump(conn, key, delta):
    conn.execute(
        "INSERT INTO meta(key,value) VALUES(?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=CAST(CAST(value AS INTEGER)+? AS TEXT)",
        (key, str(delta), delta),
    )


def read_count(conn, key):
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return int(row[0]) if row else 0


def batches(path, offset, batch_bytes):
    """按字节切批：以完整行为单位累积，凑够 batch_bytes 才交付一批。"""
    with path.open("rb") as handle:
        handle.seek(offset)
        pos = offset
        rows, size = [], 0
        for raw in handle:
            rows.append(json.loads(raw.decode("utf-8")))
            size += len(raw)
            pos += len(raw)
            if size >= batch_bytes:
                yield rows, pos
                rows, size = [], 0
        if rows:
            yield rows, pos


def consume(log, db, batch_bytes, naive, fail_after):
    conn = connect(db)
    source = log.name
    offset = read_offset(conn, source)
    inserted = duplicates = seen = 0
    for rows, next_offset in batches(log, offset, batch_bytes):
        try:
            conn.execute("BEGIN")
            for event in rows:
                seen += 1
                if naive:
                    conn.execute(
                        "INSERT INTO events_naive(event_id,service,input_tokens) VALUES(?,?,?)",
                        (event["event_id"], event["service"], event["input_tokens"]),
                    )
                    inserted += 1
                else:
                    cur = conn.execute(
                        "INSERT OR IGNORE INTO events(event_id,service,input_tokens,event_time,status) "
                        "VALUES(?,?,?,?,?)",
                        (event["event_id"], event["service"], event["input_tokens"],
                         event.get("event_time"), event.get("status")),
                    )
                    if cur.rowcount:
                        inserted += 1
                    else:
                        duplicates += 1
                        bump(conn, "duplicates_ignored", 1)
            if fail_after and seen >= fail_after:
                raise RuntimeError(f"注入故障：处理到第 {seen} 条时中断，本批不提交")
            conn.execute(
                "INSERT INTO offsets(source,bytes_read) VALUES(?,?) "
                "ON CONFLICT(source) DO UPDATE SET bytes_read=?",
                (source, next_offset, next_offset),
            )
            conn.commit()
        except Exception as exc:  # noqa: BLE001 - 失败要整体回滚并如实退出
            conn.rollback()
            print(f"FAILED after {seen} rows: {exc}", file=sys.stderr)
            return 1, {"stage_failed": True, "seen": seen, "inserted": inserted,
                       "checkpoint_bytes": read_offset(conn, source)}
    checkpoint = read_offset(conn, source)
    summary = {
        "log": str(log),
        "db": str(db),
        "mode": "naive" if naive else "dedup",
        "rows_read": seen,
        "rows_inserted": inserted,
        "duplicates_ignored": duplicates if not naive else 0,
        "duplicates_ignored_total": read_count(conn, "duplicates_ignored"),
        "checkpoint_bytes": checkpoint,
        "log_bytes": log.stat().st_size,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    conn.close()
    return 0, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--batch-bytes", type=int, default=64 * 1024)
    parser.add_argument("--naive", action="store_true", help="不去重，复现多记")
    parser.add_argument("--fail-after", type=int, default=0, help="处理到第 N 条时注入故障")
    parser.add_argument("--reset", action="store_true", help="先删除状态库，从零开始")
    args = parser.parse_args()
    if args.reset:
        for suffix in ("", "-wal", "-shm"):
            Path(str(args.db) + suffix).unlink(missing_ok=True)
    code, _ = consume(args.log, args.db, args.batch_bytes, args.naive, args.fail_after)
    return code


if __name__ == "__main__":
    sys.exit(main())
