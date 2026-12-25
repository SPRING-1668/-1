"""对照三：查询接口的响应代价。

在同一份状态库上，对比"从头重扫全量日志"和"读增量状态库的查询接口"两种取数方式的耗时，
并统计接口 200 次请求的 p50 / p95 延迟。

为了在一次运行里完成测量，这里用 ThreadingHTTPServer 提供与 dashboard.py 相同的三个路由，
数据逻辑直接复用 dashboard.snapshot()；生产启动方式见 README（uvicorn + dashboard:app）。
"""
import argparse
import json
import os
import statistics
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import batch_reference  # noqa: E402

PORT = 8099


def make_handler(snapshot):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # 静默访问日志
            pass

        def do_GET(self):  # noqa: N802 - 标准库命名
            path = self.path.split("?")[0]
            try:
                data = snapshot()
                if path == "/health":
                    body = {"ok": True}
                elif path == "/usage":
                    body = data
                elif path.startswith("/usage/"):
                    service = path.rsplit("/", 1)[-1]
                    body = next((row for row in data["services"] if row["service"] == service), None)
                    if body is None:
                        self.send_response(404)
                        self.end_headers()
                        self.wfile.write(b'{"detail":"unknown service"}')
                        return
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
            except Exception as exc:  # noqa: BLE001 - 状态库缺失等
                self.send_response(503)
                self.end_headers()
                self.wfile.write(json.dumps({"detail": str(exc)}, ensure_ascii=False).encode("utf-8"))
                return
            payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    return Handler


def get(path):
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}{path}", timeout=5) as resp:
        return json.loads(resp.read().decode("utf-8"))


def percentile(values, q):
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(round(q * (len(ordered) - 1))))
    return ordered[index]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path, required=True)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--rounds", type=int, default=200)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    os.environ["DASHBOARD_DB"] = str(args.db.resolve())
    import dashboard  # noqa: E402 - 依赖上面的环境变量

    server = ThreadingHTTPServer(("127.0.0.1", PORT), make_handler(dashboard.snapshot))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        print("== 1. 全量重扫日志（批处理口径）==")
        scans = []
        for _ in range(3):
            start = time.perf_counter()
            batch_reference.scan(args.replay)
            scans.append((time.perf_counter() - start) * 1000)
        scan_ms = statistics.median(scans)
        print(f"三次全表扫描中位数 {scan_ms:.1f} ms（日志 {args.replay.stat().st_size / 1024:.0f} KB）")

        print(f"\n== 2. 查询接口 /usage 连续 {args.rounds} 次 ==")
        latencies, payload = [], None
        for _ in range(args.rounds):
            start = time.perf_counter()
            payload = get("/usage")
            latencies.append((time.perf_counter() - start) * 1000)
        p50, p95 = percentile(latencies, 0.50), percentile(latencies, 0.95)
        print(f"p50 {p50:.2f} ms，p95 {p95:.2f} ms，最大 {max(latencies):.2f} ms")

        print("\n== 3. 接口返回的看板数据 ==")
        print(f"总请求 {payload['total_requests']}，总 tokens {payload['total_tokens']}，"
              f"忽略重发 {payload['duplicates_ignored']}，checkpoint {payload['checkpoint_bytes']} 字节")
        for row in payload["services"]:
            print(f"  {row['service']:<10} requests={row['requests']:<6} tokens={row['tokens']}")

        report = {
            "full_scan_ms_median": round(scan_ms, 2),
            "query_p50_ms": round(p50, 2),
            "query_p95_ms": round(p95, 2),
            "query_max_ms": round(max(latencies), 2),
            "rounds": args.rounds,
            "speedup_vs_full_scan": round(scan_ms / p95, 1),
            "dashboard": payload,
        }
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n查询接口 p95 比全量重扫快 {report['speedup_vs_full_scan']} 倍")
        return 0
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    sys.exit(main())
