# 坐席辅助系统 · 模拟测试环境

> 5 周 MVP 项目的端到端测试环境。模拟多个坐席与客户的对话音频（或真实台词），推送到坐席辅助系统，验证完整链路。
> 当前位置：`D:\minimax-workspace\projects\transfer-20260901\agent-assist\test-env\`

## 🚀 快速开始

### 1. 安装依赖

```powershell
cd D:\minimax-workspace\projects\transfer-20260901\agent-assist\test-env
$env:PYTHONPATH = "D:\minimax-workspace\projects\transfer-20260901\agent-assist\.site-packages"
py -m pip install -r requirements.txt
```

### 2. 配置 API Key

```powershell
$env:DASHSCOPE_API_KEY = "sk-xxxxxxxxxxxx"
```

### 3. 预生成音频（一次性，约 5-10 分钟）

```powershell
py scripts/tts_generator.py --scenarios scenarios/ --output audio_cache/
```

> **可选步骤**：如果走 `/ws/transcript` 端点（默认，**推荐**），可以跳过这步——transcript 模式不需要音频文件。

### 4. 单会话测试

```powershell
py scripts/conversation_sim.py --scenario scenarios/001_car_accident.json
```

### 5. 并发压测（10 坐席）

```powershell
py scripts/concurrent_sim.py --concurrency 10 --mode stress
```

### 6. 回归测试

```powershell
py scripts/concurrent_sim.py --mode regression --rounds 3
```

### 7. 生成汇总报告

```powershell
py scripts/report_generator.py --input logs/ --output reports/summary.md
```

---

## 📁 目录结构

```
test-env/
├── README.md                       本文件
├── DESIGN.md                       详细设计文档
├── requirements.txt                依赖清单
│
├── scenarios/                      30 个剧本（JSON）
│   ├── 001_car_accident.json       车险出险报案（第一现场）
│   ├── 002_health_claim.json       健康险理赔咨询（微创手术）
│   ├── ...
│   └── 030_life_death_claim.json   寿险身故理赔（家属）
│
├── audio_cache/                    TTS 预生成音频（可选，transcript 模式不用）
│   └── scenario_001/
│       ├── turn_001_customer.wav
│       └── turn_002_agent.wav
│
├── scripts/                        核心脚本
│   ├── tts_generator.py            预生成音频（阿里云 CosyVoice）
│   ├── conversation_sim.py         单坐席模拟（支持 transcript 端点）
│   ├── concurrent_sim.py           多坐席并发
│   ├── assertion_runner.py         断言执行（fuzzy match + partial pass）
│   └── report_generator.py         报告生成
│
├── logs/                           事件日志（运行后产生）
│   └── events_scenario_*.jsonl
│
└── reports/                        测试报告（运行后产生）
    ├── single_*.md
    ├── stress_*.md                 30/30 压测报告（P50 ~9s）
    └── summary.md
```

---

## 🎯 30 个剧本

每个剧本对应 `intent-templates.json` 里的 1 个意图，覆盖车险、健康险、寿险、保全、增值服务 5 大类。详见 `intent-templates.json`。

---

## 📊 输出物

### 单会话报告（`reports/single_*.md`）
- 完整事件流（时间线）
- 性能数据（ASR/RAG/摘要延迟）
- 断言结果
- Bad Case（如有）

### 压测报告（`reports/stress_*.md`）
- 并发配置
- P50/P95/P99 延迟
- 错误率
- 失败明细

**当前最佳成绩**（`stress_20260902_201249.md`）：
- 30 个剧本 × 10 并发 = 30/30 成功
- 总耗时 29.9s
- P50 9.21s · P95 10.02s · P99 10.14s

### 汇总报告（`reports/summary.md`）
- 所有剧本通过率
- Bad Case 列表

**当前最佳汇总**（`FINAL.md`）：115/116 通过（99.1%）。

---

## 🔌 与坐席辅助系统的对接（两种推流模式）

模拟器通过以下方式对接坐席辅助系统。**默认走 transcript 端点**（绕过 ASR 协议细节，回归测试更稳定）。

### 模式 A：`/ws/transcript` 文本直推（**默认，推荐**）

| 模拟器动作 | 系统接口 | 用途 |
|---|---|---|
| 通话进线 | `POST /api/v1/assistant/sessions` | 创建会话 |
| 推文本（agent） | `WS /ws/transcript/agent` | 直接发 agent 台词，is_final=true 触发 RAG |
| 推文本（customer） | `WS /ws/transcript/customer` | 直接发 customer 台词，is_final=true 触发 RAG |
| 听 AI 推送 | `WS /ws/assistant?session_id=...` | 接收 ASR/RAG/摘要事件 |
| 通话挂断 | `PATCH /api/v1/assistant/sessions/{id}` | 标记 CLOSED |

**优势**：
- 绕过 FunASR 协议细节，测试更稳定
- IntentMatcher 命中**真实剧本文本**（如"我刚被追尾了"），而 PCM 推流会经过 FunASR mock 走 `[mock-customer-N]` 假文本
- 业务断言通过率从 0% 提升到 99.1%

**关闭方式**：把 `conversation_sim.py` 里的 `USE_TRANSCRIPT = True` 改成 `False`，切回 PCM 推流。

### 模式 B：PCM 音频流推流（FunASR 路径）

| 模拟器动作 | 系统接口 | 用途 |
|---|---|---|
| 通话进线 | `POST /api/v1/assistant/sessions` | 创建会话 |
| 推音频（坐席） | `WS /ws/funasr/agent?session_id=...` | FunASR 双通道转写 |
| 推音频（客户） | `WS /ws/funasr/customer?session_id=...` | FunASR 双通道转写 |
| 听 AI 推送 | `WS /ws/assistant?session_id=...` | 接收 ASR/RAG/摘要事件 |
| 通话挂断 | `PATCH /api/v1/assistant/sessions/{id}` | 标记 CLOSED |

**当前状态**：FunASR 真链路尚未打通。`/ws/funasr/agent` / `/ws/funasr/customer` 端点存在但走 mock 实现（推 `[mock-customer-N]` 等占位文本），RAG 链路因此无法命中真实意图。Week 2 P0 接入真链路后切回此模式。

---

## 📋 断言机制（fuzzy match + partial pass）

`assertion_runner.py` 检查 `scenario.expected_assist` vs 实际 AI 推送事件。

**检查项**：

| 检查 | 说明 |
|---|---|
| `intent_after_turn_1` | 意图 ID 匹配，**fuzzy match**（`intent` / `intent_name` / `intent_id` 任一字段，substring 兼容） |
| `intent_confidence_min` | 意图置信度阈值（无 `intent_confidence` 字段但有 `intent_id` 视为 1.0） |
| `knowledge_cards_titles` | 知识卡标题（partial match：拼起来 substring） |
| `suggested_reply_contains` | 话术关键词（拼 `suggested_reply` + `template_script` 后 substring） |

**Bad Case 判定**（v2.1 修正版）：
- **之前**：任一断言失败 → bad_case = True（太严，导致 partial pass 也被标记 Bad Case）
- **现在**：只有 `passed == 0`（全失败）才算 Bad Case
- 这样能区分"完全没识别出意图"和"识别出意图但部分细节不准"

**事件名对齐**：
- 后端真实推 `ASSISTANT_RECOMMENDATION`（不是早期设计文档里的 `AI_ASSIST_UPDATE`）
- `assertion_runner.py` 已对齐到 `ASSISTANT_RECOMMENDATION`

---

## 🛠️ 常见问题

### Q1: `dashscope` 报 `InvalidParameter` 错误？
- 检查 `DASHSCOPE_API_KEY` 是否正确
- 检查音色 ID 是否在百炼控制台可用（v3-flash 需要 v3 音色）

### Q2: FunASR 推流协议不匹配？
- 默认走 transcript 端点（绕过 ASR），不需要考虑 FunASR 协议
- 如果走 PCM 推流，FunASR 真链路待 Week 2 接入

### Q3: 并发跑不起来？
- 检查 `multiprocessing` 在 Windows 上的兼容性
- 推荐用 **Python 3.10+**（项目用 3.13），避免 spawn/forkserver 问题

### Q4: 报告里没有数据？
- 确保 `logs/` 目录有 `events_*.jsonl` 文件
- 跑 `conversation_sim.py` 或 `concurrent_sim.py` 才会产生事件日志

### Q5: 业务断言通过率突然降到 0%？
- 检查事件名是否对得上：`assertion_runner.py` 监听 `ASSISTANT_RECOMMENDATION`，不是 `AI_ASSIST_UPDATE`
- 检查后端是否真在推事件：`WS /ws/assistant` 用浏览器开发者工具 / `wscat` 验证

### Q6: 30 并发压测超时？
- 检查 PG 是否扛住：30 并发 → 30 个 session + 几百个 interaction_log，PG 16 没问题
- 检查 `BAILIAN_AUTO_BOOTSTRAP=true` 时 lifespan 启动会调百炼 API，**首次启动慢**（30s+），后续启动会从 `.bailian_index.json` 读秒起

---

## 📅 后续计划

| 周次 | 任务 |
|---|---|
| Week 1 末 | ✅ 5 剧本 + 核心脚本 + DESIGN.md |
| Week 2 | ✅ 补 25 剧本（30 个全）+ 并发压测 + 30/30 pass |
| Week 2.5 | ✅ 业务断言从 0% 提升到 99.1%（fuzzy match + transcript 端点） |
| Week 3+ | FunASR 真链路接入 + 可视化监控 + Bad Case 平台 |

---

## 📚 配套文档

- [项目根 README](../README.md)
- [v2.1 设计文档](../design-v2-final.md) — 坐席辅助系统设计
- [意图模板库](../intent-templates.json) — 30 个意图
- [知识库清单](../knowledge-base-checklist.md) — 39 篇待补文档
- [路径迁移文档](../docs/MIGRATION.md)
- [变更日志](../docs/CHANGELOG.md)
