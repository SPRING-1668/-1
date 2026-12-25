"""用量看板 HTTP 接口：从增量消费维护的状态库读取每服务用量。

启动：python -m uvicorn dashboard:app --port 8099
"""
import os
import sqlite3
from pathlib import Path

from fastapi import FastAPI, HTTPException

DB = Path(os.environ.get("DASHBOARD_DB", "work/db/dashboard.db"))
app = FastAPI(title="云服务用量看板 99")


def snapshot():
    if not DB.exists():
        raise HTTPException(status_code=503, detail=f"状态库不存在：{DB}")
    conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        services = [
            {"service": name, "requests": count, "tokens": tokens or 0}
            for name, count, tokens in conn.execute(
                "SELECT service, COUNT(*), SUM(input_tokens) FROM events GROUP BY service ORDER BY service")
        ]
        total = conn.execute("SELECT COUNT(*), COALESCE(SUM(input_tokens),0) FROM events").fetchone()
        checkpoint = conn.execute("SELECT COALESCE(MAX(bytes_read),0) FROM offsets").fetchone()[0]
        ignored = conn.execute("SELECT COALESCE(MAX(CAST(value AS INTEGER)),0) FROM meta "
                               "WHERE key='duplicates_ignored'").fetchone()[0]
    finally:
        conn.close()
    return {
        "total_requests": total[0],
        "total_tokens": total[1],
        "duplicates_ignored": ignored,
        "checkpoint_bytes": checkpoint,
        "services": services,
    }


@app.get("/health")
def health():
    return {"ok": True, "db": str(DB)}


@app.get("/usage")
def usage():
    return snapshot()


@app.get("/usage/{service}")
def usage_one(service: str):
    data = snapshot()
    for row in data["services"]:
        if row["service"] == service:
            return row
    raise HTTPException(status_code=404, detail=f"未知服务：{service}")
