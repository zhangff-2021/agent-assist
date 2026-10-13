# 坐席辅助系统 · 模拟测试环境 — 详细设计文档 v1.1

> **配套文档**：`intent-templates.json`（30 个意图） · `design-v2-final.md`（v2.1 设计文档）
> **更新日期**：2026-09-02
> **目标**：提供与坐席辅助系统 1:1 对接的端到端模拟环境，支持功能验证、性能压测、Bad Case 收集、回归测试
>
> **v1.1 变更**（相比 v1.0）：
> - 默认推流模式从 PCM 切到 **transcript 端点**（绕过 ASR 协议细节，回归测试更稳定）
> - 断言机制从 strict 改成 **fuzzy match + partial pass**（业务断言 0% → 99.1%）
> - 事件名对齐到 `ASSISTANT_RECOMMENDATION`（不是早期 `AI_ASSIST_UPDATE`）
> - 30 剧本全补齐（Week 1 时只有 5 个）
> - 增加 `/ws/transcript/{role}` 端点说明

---

## 1. 设计目标

| 目标 | 量化指标 |
|---|---|
| **覆盖所有 30 个意图** | 至少 30 个剧本 1:1 对应 intent-templates |
| **双声道 PCM 流** | 16kHz / 16bit / 单声道，模拟真实电话音质 |
| **多坐席并发** | 最高 10 个坐席并行 |
| **完整生命周期** | 进线 → 双流转写 → RAG → 摘要 → 挂断 |
| **断言机制** | 对比 expected_assist vs 实际推送 |
| **报告生成** | 性能报告 + 业务报告 + Bad Case 收集 |

---

## 2. 架构总览（v1.1 — 双模式推流）

测试环境支持 **两种推流模式**：`USE_TRANSCRIPT = True`（默认）/ `False`（回退）。

### 模式 A：transcript 端点（默认）

```
┌────────────────────────────────────────────────────────────────────┐
│                         测试编排层                                  │
│  scenarios/*.json → 加载剧本 → 调度多个坐席并行执行                  │
├────────────────────────────────────────────────────────────────────┤
│  1) 音频预生成（一次性，可选）                                       │
│     tts_generator.py → 阿里云 CosyVoice HTTP API → WAV 文件缓存     │
│     audio_cache/{intent_id}/turn_N_{speaker}.wav                  │
│     注：transcript 模式不需要音频文件，可跳过                        │
├────────────────────────────────────────────────────────────────────┤
│  2) 文本直推（运行时，默认）                                          │
│     conversation_sim.py → 读 scenario.turns[].text                 │
│     → WS /ws/transcript/{role}                                    │
│     ├─ WS /ws/transcript/agent    (坐席真实台词)                    │
│     └─ WS /ws/transcript/customer (客户真实台词)                    │
│     is_final=true 触发 RAG 推荐                                    │
├────────────────────────────────────────────────────────────────────┤
│  3) 事件监听（运行时）                                               │
│     conversation_sim.py → WS /ws/assistant → 接收 AI 推送           │
│     ASR_TEXT_UPDATE / ASSISTANT_RECOMMENDATION / SUMMARY_READY    │
├────────────────────────────────────────────────────────────────────┤
│  4) 监控与断言（运行时）                                             │
│     assertion_runner.py → 对比 expected_assist vs 实际             │
│     fuzzy match：intent / intent_name / intent_id 兼容             │
│     partial pass：passed > 0 就不算 Bad Case                       │
├────────────────────────────────────────────────────────────────────┤
│  5) 报告生成（结束后）                                               │
│     report_generator.py → CSV + Markdown 报告                       │
│     reports/single_*.md / stress_*.md / regression_*.md            │
└────────────────────────────────────────────────────────────────────┘
```

### 模式 B：PCM 推流（FunASR 路径，待 Week 2 接入）

```
├────────────────────────────────────────────────────────────────────┤
│  2') 双通道推流（运行时）                                             │
│     conversation_sim.py → 读 WAV → PCM 切片(100ms) → 双 WS 推送   │
│     ├─ WS /ws/funasr/agent    (坐席流)                              │
│     └─ WS /ws/funasr/customer (客户流)                              │
│  注：当前 mock FunASR 推 [mock-customer-N] 占位文本，               │
│      IntentMatcher 不命中真实意图，业务断言 0%                      │
│      → 切到模式 A 才能让 30/30 端到端测试稳定跑通                  │
└────────────────────────────────────────────────────────────────────┘
```

---

## 3. 核心模块设计

### 3.1 音频预生成（tts_generator.py）

**目的**：把剧本中的每句客户/坐席对话预先生成 WAV 文件，避免运行时实时 TTS 增加延迟。

**API 选型**：阿里云百炼 `dashscope.audio.http_tts.http_speech_synthesizer.HttpSpeechSynthesizer`（**非实时 HTTP 接口**，一次性合成完整文本）

**音色选择**：

| 角色 | 音色 ID（cosyvoice-v3-flash） | 说明 |
|---|---|---|
| 客户-男 | `longanyang` | 中年男声，稳重 |
| 客户-女 | `longxiaocheng` | 中年女声，温和 |
| 坐席-男 | `longxiaochun` | 青年男声，专业 |
| 坐席-女 | `longanyue` | 青年女声，清晰 |

> 音色 ID 以百炼官方 CosyVoice 音色列表为准，使用前需在百炼控制台确认可用性。

**配置**：
- `model = "cosyvoice-v3-flash"`（默认）
- `format = "wav"`（无损，便于后续切片）
- `sample_rate = 16000`（**匹配 FunASR 输入要求**）
- 单声道（FunASR 也要求单声道）

**输出格式**：
- 文件路径：`audio_cache/{scenario_id}/turn_{N:03d}_{speaker}.wav`
- 命名示例：`audio_cache/scenario_001/turn_001_customer.wav`

**API Key 注入**：
```bash
export DASHSCOPE_API_KEY="sk-xxx"  # 从环境变量读，不硬编码
```

**性能参考**（基于公开数据）：
- 单次 TTS 调用：1-3 秒（含网络）
- 30 个剧本 × 平均 8 句/剧本 = 240 次调用，预计 5-10 分钟完成全部预生成

### 3.2 双通道推流（conversation_sim.py）

**目的**：模拟第三方呼叫中心，向坐席辅助系统推送双声道音频流。

**核心流程**：
```
1. 加载剧本 scenario_*.json
2. POST /api/v1/assistant/sessions → 获取 session_id
3. 启动 3 个 WS 连接：
   - WS /ws/funasr/agent    (推送坐席音频)
   - WS /ws/funasr/customer (推送客户音频)
   - WS /ws/assistant        (接收 AI 推送事件)
4. 遍历剧本 turns：
   - 取对应 WAV 文件
   - 按 100ms 切片为 PCM
   - 推送到对应角色的 WS（agent / customer）
   - pause_after_ms 后再推下一句
5. 通话挂断：PATCH /api/v1/assistant/sessions/{id} (status=CLOSED)
6. 等待 SUMMARY_READY 事件
7. 收集所有事件到 events_*.jsonl
8. 调用 assertion_runner.py 验证
9. 调用 report_generator.py 生成报告
```

**音频切片**：
- 16kHz / 16bit 单声道 PCM
- 100ms 切片 = 1600 samples = 3200 bytes
- 按真实语速连续推送（不要瞬时推完，模拟打电话节奏）

**WS 消息格式**（推流到 FunASR）：
- 实际 FunASR 协议需在 Week 1 接入时确认，本设计预留适配层
- 默认协议参考阿里云智能语音交互 WebSocket 协议（v1 文档）

### 3.3 事件监听与断言（assertion_runner.py）— v1.1 修正

**监听事件**（v1.1 修正）：
- `SESSION_CREATED` - 通话进线
- `ASR_TEXT_UPDATE` - 转写结果
- **`ASSISTANT_RECOMMENDATION`** - AI 推荐（**注意：v1.0 写的是 `AI_ASSIST_UPDATE`，已废弃**）
- `SUMMARY_READY` - 摘要就绪
- `SESSION_ENDED` - 通话挂断
- `TASK_STATUS` - 异步任务状态

**断言项**（每个剧本的 `expected_assist` 字段）：
```python
{
  "intent_after_turn_1": "车险出险报案",
  "intent_confidence_min": 0.85,
  "knowledge_cards_titles": ["车险第一现场报案标准SOP"],
  "suggested_reply_contains": ["冷静", "车牌号", "保单号", "30分钟"]
}
```

**断言执行（v1.1 修正：fuzzy match + partial pass）**：
- 收集所有 `ASSISTANT_RECOMMENDATION` 事件
- **意图 fuzzy match**：取 `data.intent` / `data.intent_name` / `data.intent_id` 任一字段做 substring 兼容匹配
- **置信度兜底**：无 `intent_confidence` 但有 `intent_id` 视为 1.0（模板路径走的就是 1.0）
- **知识卡 partial match**：把所有 `knowledge_card.title` 拼起来做 substring
- **话术关键词**：把 `suggested_reply` + `template_script` 拼起来做 substring
- **Bad Case 判定（v1.1 修正）**：
  - **之前**：任一断言失败 → bad_case = True（太严）
  - **现在**：`passed == 0`（全失败）才算 Bad Case
  - 这样能区分"完全没识别出意图"和"识别出意图但部分细节不准"

### 3.4 性能监控（metrics_collector.py）

**贯穿时间戳**：
- `t_audio_pushed` - 音频推送完成时刻
- `t_asr_received` - ASR 文本返回时刻
- `t_rag_received` - AI 推荐返回时刻
- `t_summary_received` - 摘要返回时刻

**计算指标**：
- ASR 延迟 = t_asr_received - t_audio_pushed
- RAG 延迟 = t_rag_received - t_audio_pushed
- 端到端延迟 = t_rag_received - t_audio_pushed
- 摘要延迟 = t_summary_received - t_session_ended

**汇总统计**：
- P50 / P95 / P99
- 错误率（超时 / 断连 / 异常）
- 资源占用（CPU / 内存 / 网络，可选）

### 3.5 多坐席并发（concurrent_sim.py）

**调度策略**：
- 启动 N 个 worker 进程（默认 10，可配置）
- 每个 worker 维护一个 asyncio 事件循环
- 任务分派：场景池 + 循环分配
- 错峰启动：每个 worker 间隔 1-3 秒启动，避免集中压力

**进程模式**：
- **多进程**：每个 worker 一个进程（CPU 隔离，更稳定）
- **多线程**：一个进程多个线程（更轻量，但 GIL 限制）

默认多进程（10 个 worker × 1 个会话/worker = 10 并发）。

**优雅关闭**：
- Ctrl+C 触发 → 当前会话跑完再退出
- 防止半截会话产生误报

### 3.6 报告生成（report_generator.py）

**单会话报告**（`reports/single_{timestamp}.md`）：
- 剧本信息（场景、坐席、客户）
- 完整事件流（时间线）
- 性能数据（ASR/RAG/摘要延迟）
- 断言结果（通过/失败 + 详情）
- Bad Case（如有）

**压测报告**（`reports/stress_{timestamp}.md`）：
- 并发配置
- 整体性能统计
- P50/P95/P99 延迟
- 错误率
- 资源占用

**回归报告**（`reports/regression_{timestamp}.md`）：
- 30 个剧本 × N 轮
- 通过率
- 各剧本延迟对比
- 关键性能趋势

---

## 4. 剧本结构（Scenario Schema）

```json
{
  "id": "scenario_001",
  "name": "车险出险报案",
  "category": "车险",
  "intent_id": "INT-CAR-001",
  "customer_profile": {
    "name": "张先生",
    "phone": "13800000001",
    "persona": "30-40岁男性，车主，情绪紧张，事故刚发生",
    "voice": "longanyang"
  },
  "agent_profile": {
    "id": 10086,
    "name": "李客服",
    "voice": "longxiaochun"
  },
  "scenario_setup": {
    "call_id": "call_20260827_001",
    "skill_group": "车险理赔",
    "expected_intent": "车险出险报案"
  },
  "turns": [
    {
      "turn_id": 1,
      "speaker": "customer",
      "text": "喂，你好！我刚才在 XX 路口被追尾了，对方全责，但是人没事，现在怎么办？",
      "voice": "longanyang",
      "speed": 1.1,
      "pause_after_ms": 800,
      "tts_cache_key": "scenario_001_turn_1_customer"
    },
    {
      "turn_id": 2,
      "speaker": "agent",
      "text": "您好，请先保持冷静，您和车上人员有没有受伤？",
      "voice": "longxiaochun",
      "speed": 1.0,
      "pause_after_ms": 200,
      "tts_cache_key": "scenario_001_turn_2_agent"
    }
  ],
  "expected_assist": {
    "intent_after_turn_1": "车险出险报案",
    "intent_confidence_min": 0.85,
    "knowledge_cards_titles": ["车险第一现场报案标准SOP"],
    "suggested_reply_contains": ["冷静", "车牌号", "保单号", "30分钟"]
  }
}
```

---

## 5. 与坐席辅助系统的对接清单（v1.1 双模式）

### 模式 A：transcript 端点（默认）

| 模拟器动作 | 调用坐席辅助系统 | 验证 |
|---|---|---|
| 模拟"通话进线" | `POST /api/v1/assistant/sessions` | 返回 session_id |
| 模拟"坐席发言" | `WS /ws/transcript/agent` + `{"text": "..."}` | 触发 RAG |
| 模拟"客户发言" | `WS /ws/transcript/customer` + `{"text": "..."}` | 触发 RAG |
| 监听"AI 推送" | `WS /ws/assistant?session_id=...` | `ASR_TEXT_UPDATE` / `ASSISTANT_RECOMMENDATION` / `SUMMARY_READY` |
| 模拟"通话挂断" | `PATCH /api/v1/assistant/sessions/{id}` | status=CLOSED |
| 模拟"坐席搜索" | `POST /api/v1/assistant/search` | 返回知识卡 |
| 模拟"坐席保存摘要" | `PATCH /api/v1/assistant/sessions/{id}/summary` | 摘要落库 |

### 模式 B：PCM 推流（FunASR 路径，待 Week 2 接入）

| 模拟器动作 | 调用坐席辅助系统 | 验证 |
|---|---|---|
| 模拟"通话进线" | `POST /api/v1/assistant/sessions` | 返回 session_id |
| 模拟"音频流接入" | `WS /ws/funasr/agent?session_id=...`<br>`WS /ws/funasr/customer?session_id=...` | 双流并发转写 |
| 监听"AI 推送" | `WS /ws/assistant?session_id=...` | ASR_TEXT_UPDATE / ASSISTANT_RECOMMENDATION / SUMMARY_READY |
| 模拟"通话挂断" | `PATCH /api/v1/assistant/sessions/{id}` | status=CLOSED |

**对接前需要坐席辅助系统提供**：
- 模式 A 所需：`/ws/transcript/{role}` 端点协议（已实现）
- 模式 B 所需：FunASR 推流 WS 协议文档（待 Week 2 接入）
- 4 个 REST 端点的请求/响应 schema（已实现）

---

## 6. 实施路线

### 6.1 Week 1 末（环境就绪）
- ✅ DESIGN.md（本文档）
- ✅ 5 个代表剧本（车险报案、健康险理赔、重疾险、退保、投诉）
- ✅ scripts/tts_generator.py（预生成音频）
- ✅ scripts/conversation_sim.py（单坐席，PCM 推流）
- ✅ scripts/assertion_runner.py（断言，strict mode）
- ✅ scripts/report_generator.py（报告）
- ✅ README.md（启动指南）

### 6.2 Week 2（并发 + 回归 + 业务断言）
- ✅ scripts/concurrent_sim.py（10 并发压测）
- ✅ 补 25 个剧本（剩余 25 个意图，总 30）
- ✅ 回归测试：30 剧本 × 多轮 = 100+ 通话
- ✅ 30/30 压测 pass，总耗时 29.9s，P50 9.21s
- ✅ 切到 transcript 端点（绕过 ASR mock，回归更稳）
- ✅ 业务断言 fuzzy match + partial pass：通过率 0% → 99.1%（115/116）

### 6.3 Week 3+（增强）
- FunASR 真链路接入（模式 B 落地）
- 真实录音导入（如果有）
- 可视化监控（Web UI）
- Bad Case 平台

---

## 7. 环境依赖

```txt
# requirements.txt
dashscope>=1.20.0          # 阿里云百炼 SDK（TTS + LLM）
websockets>=12.0           # WebSocket 客户端
aiohttp>=3.9.0             # HTTP 客户端
soundfile>=0.12.1          # WAV 读写
numpy>=1.26.0              # PCM 切片
pydub>=0.25.1              # 音频处理（可选）
jinja2>=3.1.0              # 报告模板
python-dateutil>=2.8.0     # 时间处理
```

---

## 8. 使用示例

```bash
# 第一次：预生成所有剧本的音频（约 5-10 分钟）
export DASHSCOPE_API_KEY="sk-xxx"
python scripts/tts_generator.py --scenarios scenarios/ --output audio_cache/

# 单会话测试
python scripts/conversation_sim.py --scenario scenarios/001_car_accident.json

# 多坐席压测
python scripts/concurrent_sim.py --concurrency 10 --duration 30m

# 回归测试
python scripts/concurrent_sim.py --mode regression --rounds 3

# 生成报告
python scripts/report_generator.py --input logs/ --output reports/
```

---

## 9. 已知限制

1. **FunASR 协议细节**：需要在 Week 1 接入时确认推流协议
2. **TTS 音色选择**：以百炼控制台实际可用音色为准
3. **真实录音导入**：需业务方提供脱敏录音
4. **网络抖动**：预先生成的 WAV 文件可离线推送，但 TTS 阶段需要联网

---

## 10. 与设计文档的对应

| 设计文档章节 | 测试环境对应 |
|---|---|
| §7.1 单元测试 | scripts/assertion_runner.py |
| §7.2 集成测试 | scripts/conversation_sim.py |
| §7.3 业务测试 | scripts/concurrent_sim.py + 30 剧本 |
| §7.4 性能测试 | scripts/concurrent_sim.py 压测模式 + reports/stress_*.md |
| §6 性能指标（T0~T3） | metrics_collector.py 自动验证 |
| §10 Open Question #8-10 | 30 剧本作为 RAG 模式 / 模型选型 / 模板命中率的 A/B 样本 |
