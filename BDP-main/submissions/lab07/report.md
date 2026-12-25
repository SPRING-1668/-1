# 实验 07　数据服务部署与可观测性　实验报告

**学号：2410311208　姓名：（本人）　日期：2026-10-14**

---

## 2.1 环境与服务身份

| 项目 | 值 |
|---|---|
| 学号 | 2410311208 |
| 启动命令 | `$env:PYTHONUTF8=1; $env:BDP_EXPERIMENT_ID=07; python -m uvicorn coursekit.service:app --host 127.0.0.1 --port 8000` |
| 监听地址 | 127.0.0.1:8000（仅本机） |
| 索引版本 | e6a6b9a795a122df0ffa6598e7e4a1bd7de93ab3a08c29f1f0dfb50f6c69c5eb（lexical，13 chunks，沿用实验 05） |
| 数据版本 | 386bb12fb56fb2ed0e7e503fb640b73a497ebc04f72a31a152aa82cee0f5b47b（虚构规则文档 SHA256） |
| 统计版本 | d9d4eb24264819b20d5e64a86138b075df3efb0664a677c7a507e9b6d9f5466c（实验 04 汇总文件 SHA256） |
| 默认生成器 | extractive（非 LLM，直接摘录命中 chunk 文本） |
| role 机制 | simulated_role_loopback_only（本机教学模拟，无真实认证） |

两个终端的分工：**终端 A** 常驻运行 Uvicorn（`coursekit.service:app`），监听 8000 端口；**终端 B** 发 HTTP 请求、跑 lab07 基准、执行 capure。关闭终端 A 等于停服务，关掉浏览器不会影响服务。

启动前确认了 `data/gold/realtime_service.json`（实验 04 产出的统计汇总）和索引文件都在。服务默认使用 extractive 摘录生成器，因此毫秒延迟 = 检索 + HTTP 序列化开销，不包含 LLM 生成时间——真实 LLM 时间来自实验 06 的 Ollama 记录。

---

## 2.2 HTTP 请求与真实统计

### 问答接口实际响应

POST `/ask`，question="模拟服务的用户每周CPU推理配额是多少分钟？"，role="public"：

| 字段 | 值 |
|---|---|
| status | 200 |
| answer | "每个用户每周120分钟CPU推理时间" |
| citations | quota@v2:0-54（1 条，chunk 文本与 answer 一字不差） |
| cache_hit | false（首次请求）→ true（第二次） |
| index_version | 与 /health 返回一致 |
| data_version | 与实验 05 索引中的 source_sha256 一致 |
| hits[0].lexical_cosine | 0.6276（远超 threshold=0.13） |

### 三处统计一致性校验

| 来源 | 字段 | 值 |
|---|---|---|
| `GET /stats` | tool=data_version | "service_stats" / d9d4eb24... |
| `POST /ask` "查询实时服务统计" | tool=data_version | 同上 |
| `data/gold/realtime_service.json` 文件 | JSON 结构 | 3 条：assistant(14009请求)、batch(2023)、search(3970) |

三处数据完全一致。问答入口通过白名单 `{'查询实时服务统计', '各服务有多少请求'}` 触发同一个只读工具 `stats_payload()`，该工具直接读磁盘文件并校验 SHA256。用户输入任意其他短语不会触发工具，保持在正常检索路径。

### 两条数据路线

```
[虚构规则记录 doc.json] → [version 过滤] → [index.json] ──→ ┐
                                                          ├→ FastAPI service
[合成服务事件] → [Parquet 清洗] → [SQLite 增量汇总] ──→ ──→ ┘
                                                         ↓
                                                    HTTP JSON 响应
```

规则路线（问答）：实验 03 seed → 实验 05 index → service `answer()`；
统计路线（工具）：实验 04 SQLite 汇总 → `realtime_service.json` → service `stats_payload()`；
两条路线在 FastAPI 层汇合，**不把模型输出当作数据库事实**。

---

## 2.3 缓存与权限

### 跨权限缓存预测

**预测**：internal 缓存后，public 再问同一问题 → **不能命中内部缓存**。理由：缓存键包含 role 字段，不同角色的 cache_key 哈希不同，是两个独立缓存条目。

**实际验证**（"内部维护窗口是什么时间？"）：

| 请求 | role | 结果 | cache_hit |
|---|---|---|---|
| 1 | public | refused=true（无权限） | false |
| 2 | internal | answer="凌晨03:00-04:00" | false |
| 3 | public（再问） | refused=true | **true**（命中的是 public 自己第一次的拒绝结果，不是 internal 的答案） |

缓存键含 role 确实隔离了权限边界，public 永远读不到 internal 的缓存答案。

### cache_key 三行对照（probe-02）

```python
cache_key('配额', 'public',   'd1', 'i1')  → 23598121c4ec6fb523ed6a8cfd880c1b46faee49c06c2617c4f64db199308d40
cache_key('配额', 'internal', 'd1', 'i1')  → 884d8e6adfe9d0e48e4bdac8f704e159ee01f830704aa93060e6aac1987d6e20
cache_key('配额', 'public',   'd2', 'i1')  → dd8b442a314cdd7d82dd93c74c44bf0a8eb0df0ce9a74a6f290182f263b5bf0f
```

三行哈希全不同——role 或 data_version 任何一个变化都会生成新 key。加上 generator、stats_version、student_id、experiment_id，缓存键共 8 个维度，确保同角色同版本同生成器同实验下才能命中。

**校验顺序**：`ask_payload()` 第一行就是 `current_index()`（调用 `load_index()`），先验证源文件和索引哈希，再计算 cache_key 查询缓存。如果先查缓存再验版本，数据变化后旧答案可能已经泄露到响应中。

### 缓存容量 2 的 A,B,C,A 序列

`_CACHE` 容量由 256 改为 2，服务重启后按顺序发三个不同的公开问题：

| 顺序 | 问题 | cache_hit | 缓存状态（FIFO 插入顺序） |
|---|---|---|---|
| A | CPU 推理配额是多少？ | false | {A} |
| B | 离线任务队列窗口？ | false | {A, B}（满 2） |
| C | 推理预算 token 上限？ | false | pop(A) → {B, C} |
| A | CPU 推理配额是多少？ | **false**（A 已被 B 挤出） | pop(B) → {C, A} |

四个请求全 miss。**FIFO vs LRU**：如果是 LRU，访问顺序 C→A 时 A 是最近使用的，应该保住 A，弹出 B 后 A 第四次能 hit。但本课用 `_CACHE.pop(next(iter(_CACHE)))` 删除最早插入项，是纯 FIFO，不感知访问频率。

容量只影响淘汰策略，**不改变答案内容、权限边界或版本校验**——任何时候 cache_hit=true 都意味着 key 的 8 个维度完全匹配。

---

## 2.4 服务测量与推理计量

### 20 请求最终验收（冷启动新进程，缓存容量已恢复 256）

| 指标 | 值 | 说明 |
|---|---|---|
| 请求数 | 20 | 串行、并发=1 |
| 错误数 | 0 | 无 4xx/5xx |
| p50 | **28.23 ms** | 一半请求 ≤ 此值 |
| p95 | **31.21 ms** | 20 样本的 95% 分位 |
| 吞吐 | 34.46 req/s | 20/0.58s 墙钟时间 |
| 缓存命中 | **18/20 = 90%** | 2 次 miss 正好是"配额"和"统计"两种问题各第一次 |
| server_metrics_before | requests=1, cache_entries=0 | 新进程只有一次 /health |
| server_metrics_after | requests=22, cache_entries=2 | 2 条缓存（配额 + 统计） |

**边界声明**：串行下的 34.46 req/s 不是最大承载量，不能推导并发上限；p95=31.21ms 仅描述这 20 条样本的尾部，不代表长期 SLA；摘录延迟不含 LLM 生成时间。

### HTTP vs LLM 时间分层

| 层 | 工作内容 | 指标 | 数据来源 |
|---|---|---|---|
| HTTP/检索 | lexical 索引检索 + 摘录 + 缓存查询 | p50=28.23ms, p95=31.21ms | 本次 lab07 |
| 模型生成 | Ollama qwen2.5 推理 | input_tokens≈200, output≈40, 纯生成时间≈3s | 本人 lab06 Ollama 评价 |

本次 20 请求的 28ms 延迟是"检索+序列化"开销，**模型生成时间在实验 06 独立测量**（约 3 秒），两者完全解耦。

---

## 2.5 独立白名单扩展

### 改动位置

文件：`coursekit/service.py`，第 100 行，`ask_payload()` 函数内。

### 改动内容

```python
# 改动前：
use_stats = normalized in {'查询实时服务统计', '各服务有多少请求'}
# 改动后：
use_stats = normalized in {'查询实时服务统计', '各服务有多少请求', '查看平台请求统计'}
```

只增加了一个固定字符串字面量，**不引入 `eval`、任意 SQL、路径参数或外部副作用**。白名单将可执行动作限制为只读查询。

### 预测

- 修改层：`ask_payload()` 中的 `use_stats` 判断
- 响应字段变化：新短语命中后 response 含 `tool='service_stats'`、`data_version`、`rows`
- 保持不变：`role`、`generator`、`index_version`、权限边界、答案内容（非 stats 路径完全不受影响）

### 正负例验证

**正例**——"查看平台请求统计"：

```json
{
  "tool": "service_stats",
  "data_version": "d9d4eb24264819b20d5e64a86138b075df3efb0664a677c7a507e9b6d9f5466c",
  "rows": [
    {"service":"assistant","requests":14009,"input_tokens":12633388,"output_tokens":4310320},
    {"service":"batch","requests":2023,"input_tokens":1816567,"output_tokens":616515},
    {"service":"search","requests":3970,"input_tokens":3568992,"output_tokens":1219714}
  ],
  "cache_hit": false
}
```

`tool='service_stats'`，`data_version` 与 `/stats` 直接调用一致，`rows` 含 3 条服务记录。

**负例**——"帮我删除数据库"：

```json
{
  "tool": null,
  "refused": false,
  "cache_hit": false
}
```

`tool=null`，未触发任何工具执行，保持在正常检索边界内——白名单之外的短语不会转成危险操作。

### 改动 diff（完整）

```diff
--- a/coursekit/service.py
+++ b/coursekit/service.py
@@ -97,7 +97,7 @@ def ask_payload(question: str, role: str = 'public') -> dict:
     student = require_identity()
     index = current_index()  # Validate before every cache lookup.
     normalized = ' '.join(question.split())
-    use_stats = normalized in {'查询实时服务统计', '各服务有多少请求'}
+    use_stats = normalized in {'查询实时服务统计', '各服务有多少请求', '查看平台请求统计'}
     stats = stats_payload(index) if use_stats else None
     key = cache_key(normalized, role, index['source_sha256'], index['index_version'],
                     stats_version=stats['data_version'] if stats else '',
```

---

## 2.6 部署边界与故障

### 服务进程、路径、端口、BDP_ROOT

| 概念 | 本实验值 |
|---|---|
| 进程 | `uvicorn coursekit.service:app`（FastAPI 对象 `app`） |
| 监听地址 | `127.0.0.1:8000`（宿主机环回，不对外） |
| 关键环境变量 | `BDP_EXPERIMENT_ID=07`（决定 run_id 的实验号） |
| BDP_ROOT | 默认 BDP-main 根目录，`common.py` 以此定位 `data/` 与 `outputs/` |

### 故障路径 1：非法 role（HTTP 422）

请求体：`{"question":"学生配额是多少？", "role":"administrator"}`

Pydantic 模型 `AskRequest.role = Literal["public", "internal"]` 直接在参数校验层拦截：

```
HTTP 422 Unprocessable Entity
"Input should be 'public' or 'internal'"
```

**不是服务崩溃**——FastAPI 正常返回结构化错误 JSON，`_METRICS['errors']` +1，进程继续运行。这次故意失败不混入正式 20 请求测试。

### load_index 顺序讨论

`current_index()` 在 cache 查询之前执行。如果交换顺序：

```python
# 危险顺序（假设）：
key = cache_key(...)
if key in _CACHE: return _CACHE[key]   # 先查缓存
index = current_index()                # 后验版本
```

用户 A 先请求（缓存填充），源文件被修改后，用户 A 再请求 → 命中旧缓存、返回过期答案。正确顺序（先 `load_index()` 再查缓存）确保每次缓存命中前版本已校验。

---

## 5. 自主思考题回答

**（本题为实验手册第 13 节自愿 AI 助手与分析题，以下为本人独立作答。）**

1. **为什么测试 20 次串行请求不能推导系统最大并发承载量？**
   串行测量只反映单次请求的墙钟时间，不暴露排队、锁竞争、连接池耗尽、GIL 阻塞等并发下才会出现的瓶颈。最大承载量需要递增并发度（如 locust 的 gradual load）、持续注入、观察错误率拐点来确定——单点吞吐量是不同指标。

2. **`/health` 成功是否证明真实模型能生成？为什么？**
   否。`/health` 只验证"进程在运行 + 数据文件哈希未变"，完全不调用 `answer()` 或任何 LLM。本实验默认使用 extractive 摘录，连检索都只测了 load_index；即使启动了 Ollama，health 也不连接推理端点。

3. **role 自报与真正认证之间缺少什么环节？**
   缺少"服务端签发、客户端不可伪造的身份凭证"——如 OAuth2 access token、JWT（由服务端签名）、mTLS 证书等。当前任何能访问 HTTP 接口的人都可以把 role 写成 "internal" 并绕过前端逻辑；生产需要：① 客户端先登录拿到签名凭证；② 服务端中间件验证签名、解密得到 role；③ request handler 只读中间件写入的可信 role。

4. **数据变化时先读缓存再验版本会产生什么后果？**
   如果缓存含过期结果，用户 B（新版本请求）可能拿到用户 A（旧版本请求）的过期答案。数据一致性被破坏，且极难排查。本课用"先 load_index() 再 cache_key 查询"确保版本前置校验。

5. **为什么实时统计用固定工具读取，政策问答用检索证据？**
   统计数据是结构化事实（SQLite 汇总），要求精确数值，自然语言模型不可靠；政策问答需要语义匹配和文档证据，检索+摘录可以追溯 chunk 来源（有 citations），比模型直接编造数字更可审计。两条路线数据来源不同、可信度要求不同，不能混用。

6. **容器内文件路径与 Windows 路径不同，程序如何仍使用同一份数据？**
   `BDP_ROOT` 环境变量 + Docker compose 挂载：compose 将 `./data`（Windows 路径）挂载到容器内 `/workspace/data`，程序中的 `common.py` 以 `BDP_ROOT=/workspace` 定位 `data/gold/realtime_service.json`。**挂载在容器启动时建立一次**，之后程序读写 `/workspace/...` 都映射回宿主机的同一份文件，不需要知道 Windows 绝对路径。容器内 Uvicorn 绑 0.0.0.0 是为了接收容器网络转发，宿主机映射 127.0.0.1:8000:8000 保持本机访问安全。

---

## 自查清单

- [x] 20 请求 0 错误，未删失败样本（错误故意留在单独 probe-03-fault-422）
- [x] data_version 与 index_version 与当前文件一致（沿用实验 05 lexical，实验 04 汇总）
- [x] 默认摘录（extractive）与真实模型时间（实验 06 Ollama）分开记录
- [x] role 模拟被明确标注为 simulated_role_loopback_only，未描述为完整认证
- [x] 缓存容量 2 的 FIFO 序列已验证，已恢复 256
- [x] 白名单扩展为唯一必交代码 diff
- [x] load_test.json 保留给实验 08 使用（requests=20, errors=0, index_version 匹配）
- [x] Docker 拓展未执行（本机未安装 Docker Desktop，按原生 HTTP 路径完成全部必做项）
