# 云服务用量看板：重发事件会让看板多记多少用量

- 学号：2410311208
- 姓名：李天乐
- 项目号：99
- 课程：云计算与大数据处理

## 1. 要解决的问题

平台按服务统计请求数和 input token 用量。上游投递是"至少一次"，同一条事件可能被重发两次；
如果看板按到达条数直接累加，就会把重发的那份也算成真实调用。

我想量出两件事：

1. 100 条重发会让看板多记多少请求和 token，各服务差多少；
2. 用增量消费 + 按 `event_id` 幂等去重，能否把这个差额归零，且查询仍然够快。

## 2. 我做了什么（新增实现）

| 文件 | 作用 | 关键点 |
|---|---|---|
| `src/consumer.py` | 增量消费：按批次读日志，写入 SQLite 状态库 | 主键 `event_id` 冲突即忽略；数据行与读取偏移在同一事务提交，失败整体回滚；`--naive` 走不去重口径；`--fail-after N` 注入中断 |
| `src/batch_reference.py` | 批处理基准：一次全表扫描算真实用量 | 纯 Python 字典去重，不经过 SQLite 聚合，作为独立核对口径 |
| `src/compare.py` | 同一批日志跑"不去重 / 去重"两条路径 | 逐服务与批处理基准三方比对 |
| `src/recovery.py` | 中断 → 续跑 → 重放三段对照 | 检查回滚、checkpoint、幂等 |
| `src/dashboard.py` | 用量看板查询接口 | FastAPI，`/usage`、`/usage/{service}`、`/health` |
| `src/http_demo.py` | 量接口代价并与全量重扫对比 | 本地起 HTTP 服务，200 次请求取 p50 / p95 |

数据用课程附件 `生成样例日志.py` 生成：`--rows 20000 --retries 100 --seed 99`，
得到 `normal.jsonl`（20000 条）和 `replay.jsonl`（相同事件 + 末尾 100 条原样重发，共 20100 条）。

与实验 04 的区别：实验 04 验证的是"事件重放后聚合表不重复累加"，落点是状态表和 checkpoint；
本项目把同一件事放到"用量看板"这个对外查询场景上，新增了独立基准口径、查询接口和查询代价对照，
回答的是"重发到底让看板多记多少、去重后代价如何"。

## 3. 怎么运行

以下命令在 `BDP-99` 目录下执行，`$py` 指向课程虚拟环境的解释器。

```powershell
$env:PYTHONUTF8 = '1'
$py = 'e:\Desktop\云计算课程\BDP-main\.venv\Scripts\python.exe'
$root = 'e:\Desktop\云计算课程\BDP-99'

# 0. 登记身份
& $py -m coursekit identity --student-id 2410311208 --lab 99 --stage start

# 1. 生成日志（20000 条 + 100 条重发）
& $py .\99. 课程大作业\附件\生成样例日志.py --out .\usage-dashboard\work\logs

# 2. 批处理基准
& $py .\usage-dashboard\src\batch_reference.py `
    --normal .\usage-dashboard\work\logs\normal.jsonl `
    --replay .\usage-dashboard\work\logs\replay.jsonl `
    --out .\usage-dashboard\work\reference.json

# 3. 不去重 vs 去重
& $py .\usage-dashboard\src\compare.py `
    --replay .\usage-dashboard\work\logs\replay.jsonl `
    --dedup-db .\usage-dashboard\work\db\dedup.db `
    --naive-db .\usage-dashboard\work\db\naive.db `
    --out .\usage-dashboard\work\comparison.json

# 4. 中断与恢复
& $py .\usage-dashboard\src\recovery.py `
    --replay .\usage-dashboard\work\logs\replay.jsonl `
    --work .\usage-dashboard\work `
    --out .\usage-dashboard\work\recovery.json

# 5. 查询接口代价
& $py .\usage-dashboard\src\http_demo.py `
    --replay .\usage-dashboard\work\logs\replay.jsonl `
    --db .\usage-dashboard\work\db\dedup.db `
    --out .\usage-dashboard\work\http.json

# 6. 起正式服务（可选）
$env:DASHBOARD_DB = '.\usage-dashboard\work\db\dedup.db'
& $py -m uvicorn dashboard:app --port 8099 --app-dir .\usage-dashboard\src
```

依赖：Python 3.12、`fastapi`、`uvicorn`，其余为标准库（`sqlite3`、`http.server`、`urllib`）。

## 4. 结果

### 4.1 去重与不去重的差

| 服务 | 不去重 requests | 去重 requests | 虚增 | 去重 tokens | 不去重 tokens | 批处理基准 |
|---|---:|---:|---:|---:|---:|---:|
| assistant | 14075 | 14005 | 70 | 12661020 | 12726986 | 一致 |
| batch | 2066 | 2051 | 15 | 1854018 | 1868751 | 一致 |
| search | 3959 | 3944 | 15 | 3586065 | 3602227 | 一致 |
| 合计 | 20100 | 20000 | 100 | 18101103 | 18197964 | 一致 |

100 条重发让看板多记 100 次请求、96861 个 input token，虚增率 0.5%；
assistant 占 70 条，因为它的调用量本来就最大（14005 次），重发按服务均匀抽取。

去重后的三行与纯 Python 全表扫描的基准逐服务一致，说明增量路径没有算错，也没有漏掉事件。

### 4.2 中断与恢复

| 步骤 | 结果 |
|---|---|
| 在第 8000 条注入故障 | 读到 8360 条时中断，已提交 7895 行，checkpoint 停在 1115342 字节（未越过失败批次） |
| 原地续跑 | 20000 行，checkpoint 2839807 字节，各服务用量与基准库完全一致 |
| 把 100 条重发单独再喂一遍 | 新增 0 行，忽略计数 100 → 200，checkpoint 直接到文件末尾 |

七项检查全部通过：回滚生效、checkpoint 不前进、续跑结果一致、重放零新增。

### 4.3 查询代价

| 取数方式 | 耗时 |
|---|---|
| 全量重扫 2.8 MB 日志（三次中位数） | 132.3 ms |
| 查询接口 `/usage` p50 | 22.79 ms |
| 查询接口 `/usage` p95 | 25.63 ms |
| 查询接口单次最慢 | 94.80 ms |

接口 p95 比全量重扫快约 5.2 倍。原因是重扫要重新解析 20100 行 JSON 并重新去重，
而接口只读已经去重好的状态表；代价是状态表要持续维护去重主键和偏移。

## 5. 我的判断与局限

1. 重发对看板的影响是线性的：0.5% 的重发带来 0.5% 的请求虚增和 0.535% 的 token 虚增
   （96861 / 18101103）。真实环境重发比例不同，可直接按比例推算。
2. 去重的收益不是免费的：每条事件多一次主键冲突判断，状态库要长期保存
   `event_id`。事件量上亿时这张表本身会成为负担，需要按时间分区或加保留期。
3. 幂等的前提是 `event_id` 由上游生成且不变。如果上游每次重发都换新 id，本方案失效，
   只能靠业务侧的幂等键（订单号、请求指纹）补救。
4. 中断恢复依赖"数据与偏移同事务"，这是本项目最关键的一行设计；
   如果把偏移单独提交，续跑就会丢批或重复消费。
5. 接口 22–25 ms 是 20000 条事件、单机 SQLite、无并发下的结果；
   没做并发压测，也没验证多进程同时写的表现，不能直接外推到生产规模。
6. 本机模拟，没有用真实消息队列；重发的触发方式是"末尾追加 100 条相同事件"，属于简化模型。

## 6. 目录与证据

```text
BDP-99/
├── usage-dashboard/
│   ├── README.md              # 本文件
│   ├── src/                   # 六个脚本，见第 2 节
│   └── work/                  # 日志、状态库、JSON 结果（不随包提交）
└── outputs/lab99/evidence/    # 每次 capture 的 JSON + 同名 HTML
```

`evidence/` 中每次运行一份 JSON 与同名 HTML，页面顶部原生显示学号、项目号 99 与 run_id：

| 文件前缀 | stage | 说明 |
|---|---|---|
| `d55882cf…` | start | 身份登记 |
| `83e1cb18…` | generate | 生成 20000 条 + 100 条重发 |
| `e3121c51…` | batch-reference | 批处理基准 |
| `51141f78…` | naive-vs-dedup | 去重与不去重对照 |
| `0217efa9…` | recovery | 中断、续跑、重放 |
| `51d16fe2…` | http-query | 查询接口延迟与全量重扫对比 |

对应截图（浏览器打开上述 HTML 后直接截取，未做任何后期处理）：

| 截图 | 对应 stage | 图上能看到 |
|---|---|---|
| `99-01-start.png` | start | 学号、项目号 99、run_id 与身份登记结果 |
| `99-02-generate.png` | generate | 生成命令与 20000 / 100 条两行输出 |
| `99-03-batch-reference.png` | batch-reference | 三服务去重与不去重的 requests、tokens 对照表 |
| `99-04-naive-vs-dedup.png` | naive-vs-dedup | 虚增 100 请求 / 96861 tokens、与基准一致 |
| `99-05-recovery.png` | recovery | 注入故障、续跑、重放三段记录与七项 PASS |
| `99-06-http-query.png` | http-query | 全量重扫 132.3 ms 与接口 p50 / p95 |

