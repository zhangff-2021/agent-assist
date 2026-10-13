# 坐席辅助系统 · 高频意图模板库

> **配套文件**：`intent-templates.json`（程序可加载） · **更新日期**：2026-08-27
> **来源**：v2.1 设计文档 §10 Open Question #10 的落地产出
> **作用**：Week 1 Day 1 直接可用的素材库，覆盖**预生成缓存、意图识别标注、测试样本**三个用途

---

## 1. 库概览

| 维度 | 数据 |
|---|---|
| 意图总数 | **30 个**（MVP P0 阶段目标覆盖率 80%+） |
| 类别 | 车险（7）、医疗险（7）、寿险（6）、通用（10） |
| 优先级分布 | P0: 16 / P1: 12 / P2: 2 |
| 高优模板（客户情绪敏感） | INT-CAR-001（车险报案）、INT-LIFE-011（身故理赔）、INT-LIFE-018（退保挽留）、INT-GEN-022（投诉处理） |
| v2 设计文档对应测试 | INT-HEALTH-006（BT-02）、INT-LIFE-018（BT-03）、INT-CAR-001（BT-01） |

## 2. 意图索引（按类别）

### 车险（7）

| ID | 名称 | 优先级 | 关键词 |
|---|---|---|---|
| INT-CAR-001 | 车险出险报案（第一现场） | P0 | 出险、事故、撞了、追尾、报案 |
| INT-CAR-002 | 车险理赔进度查询 | P0 | 理赔进度、赔款、到账、审核 |
| INT-CAR-003 | 车险条款解释 | P0 | 不计免赔、玻璃险、涉水险、条款 |
| INT-CAR-004 | 车险续保咨询 | P0 | 续保、到期、保费、折扣 |
| INT-CAR-005 | 车险退保 | P1 | 退保、不保了、退钱 |
| INT-CAR-030 | 车辆过户保单变更 | P1 | 过户、车辆转让、保单变更 |
| INT-CAR-031 | 车险出险后流程咨询 | P1 | 出险后、出险流程、事故后 |

### 医疗险（7）

| ID | 名称 | 优先级 | 关键词 |
|---|---|---|---|
| INT-HEALTH-006 | 医疗险理赔材料清单 | P0 | 理赔材料、出院、住院、报销材料 |
| INT-HEALTH-007 | 医疗险报销范围/比例 | P0 | 报销比例、免赔额、进口药 |
| INT-HEALTH-008 | 医疗险既往症认定 | P0 | 既往症、以前得过、病史 |
| INT-HEALTH-009 | 重疾险理赔条件 | P0 | 重疾理赔、重大疾病、确诊即赔 |
| INT-HEALTH-010 | 医疗险续保 | P0 | 续保、保证续保、健康告知 |
| INT-HEALTH-033 | 医疗险外购药报销 | P0 | 外购药、院外购药、特药、靶向药 |
| INT-HEALTH-032 | 医疗险垫付服务 | P1 | 垫付、住院垫付、医疗垫付 |

### 寿险（5）

| ID | 名称 | 优先级 | 关键词 |
|---|---|---|---|
| INT-LIFE-011 | 寿险理赔（身故） | P0 | 身故、去世、过世、寿险理赔 |
| INT-LIFE-012 | 保单贷款 | P1 | 保单贷款、现金价值贷款 |
| INT-LIFE-013 | 受益人变更 | P1 | 受益人、变更受益人 |
| INT-LIFE-014 | 寿险减额/减保 | P1 | 减保、减额、降低保额 |
| INT-LIFE-018 | 寿险/分红险退保 | P0 | 退保、不想要了、退钱、分红 |
| INT-LIFE-029 | 犹豫期退保（寿险/分红险） | P1 | 犹豫期、刚买的寿险、分红险退保 |

### 通用（11）

| ID | 名称 | 优先级 | 关键词 |
|---|---|---|---|
| INT-GEN-019 | 保单信息查询 | P0 | 保单查询、我的保单、保单号 |
| INT-GEN-020 | 保单信息变更（地址/电话/邮箱） | P1 | 改地址、改电话、变更联系信息 |
| INT-GEN-021 | 犹豫期退保 | P1 | 犹豫期、刚买的、后悔了 |
| INT-GEN-022 | 投诉处理 | P0 | 投诉、找你们领导、12378 |
| INT-GEN-023 | 发票/收据补发 | P2 | 发票、收据、补发票 |
| INT-GEN-024 | 续期缴费提醒/失败 | P1 | 续费、扣款失败、自动续费 |
| INT-GEN-025 | 保全业务咨询（综合） | P1 | 保全、变更、加保、减保 |
| INT-GEN-026 | VIP 增值服务咨询 | P2 | VIP、增值服务、健康咨询 |
| INT-GEN-027 | 新投保咨询（产品介绍） | P0 | 买保险、投保、想买、推荐产品 |
| INT-GEN-028 | 紧急救援服务 | P1 | 救援、SOS、拖车 |

## 3. JSON 文件结构说明

每个意图包含以下字段（程序可直接读取）：

```json
{
  "id": "INT-CAR-001",                  // 意图唯一 ID
  "category": "车险",                    // 类别
  "name": "车险出险报案",                // 意图名称
  "priority": "P0",                      // 优先级
  "trigger_keywords": [...],             // 触发关键词数组
  "trigger_mode": "hybrid",              // keyword | semantic | hybrid
  "sample_utterances": [...],            // 客户典型话语样本（用于意图识别训练/测试）
  "knowledge_base_required": [...],      // 需要的知识库文档
  "template_script": {                   // 模板话术（{先生/女士} 是占位符，运行时替换）
    "opening": "...",
    "main": "...",
    "closing": "..."
  },
  "knowledge_card": {                    // 知识卡内容（独立渲染，不进 LLM 输出）
    "title": "...",
    "key_points": [...]
  },
  "follow_up_intents": [...],            // 可能的追问意图 ID
  "test_scenario": {                     // 完整测试样本（直接用于单测/集成测试）
    "scenario": "...",
    "customer_lines": [...],
    "agent_lines_ref": [...],
    "expected_assist": {
      "intent": "...",
      "intent_confidence": 0.95,
      "knowledge_title": "...",
      "suggested_reply": "..."
    }
  },
  "notes": "..."                          // 备注（高优标记、注意点等）
}
```

## 4. 程序加载示例（Python）

```python
import json
from pathlib import Path

templates = json.loads(Path("intent-templates.json").read_text(encoding="utf-8"))

# 1. 预生成缓存：按 intent_id 索引模板话术
cache = {it["id"]: it["template_script"] for it in templates["intents"]}
opening = cache["INT-CAR-001"]["opening"].format(先生="先生")  # 客户是先生

# 2. 意图识别训练数据
training_data = [
    {"text": utt, "intent": it["id"]}
    for it in templates["intents"]
    for utt in it["sample_utterances"]
]

# 3. 测试样本
test_scenarios = [it["test_scenario"] for it in templates["intents"] if it.get("test_scenario")]

# 4. 关键词快速索引
keyword_index = {
    kw: it["id"]
    for it in templates["intents"]
    for kw in it["trigger_keywords"]
}
```

## 5. 模板使用场景对照

| 场景 | 用的字段 | 说明 |
|---|---|---|
| **意图识别** | `trigger_keywords` + `sample_utterances` | keyword 模式 + 语义模式双通道 |
| **预生成缓存** | `template_script` + `knowledge_card` | 命中意图后 < 100ms 直出 |
| **LLM 提示词构造** | `template_script` + `sample_utterances` | 作为 few-shot 样本 |
| **单元测试** | `test_scenario` | 每个意图都有完整客户/坐席/AI 预期 |
| **集成测试** | `follow_up_intents` + 多意图串联 | 模拟多轮对话 |
| **知识库建设** | `knowledge_base_required` | Week 1 列出所有需要的知识库文档清单 |

## 6. 关键设计点

### 6.1 长内容与话术分离

每个意图的 `template_script` 控制 **< 200 tokens**（开场+主体+收尾），长内容放 `knowledge_card.key_points`，前端分两栏渲染。

### 6.2 占位符约定

模板中 `{先生/女士}` 是运行时替换占位符（基于客户性别识别），程序要预解析：

```python
import re
def render_template(text: str, ctx: dict) -> str:
    return re.sub(r"\{(\w+/?\w*)\}", lambda m: ctx.get(m.group(1), m.group(0)), text)

# 例：
render_template("您好，{先生/女士}，请问您的保单号是？", {"先生/女士": "先生"})
# => "您好，先生，请问您的保单号是？"
```

### 6.3 测试场景的"AI 预期"是 ground truth

`test_scenario.expected_assist` 字段是**带置信度的预期输出**，可直接用于：
- 自动化测试断言（`assert ai.intent == "车险出险报案"`，`assert ai.confidence >= 0.85`）
- 准确率评估（对照 30 个测试场景的命中率）
- 回归测试（每次 Prompt/模型升级后跑一遍）

## 7. 后续维护

| 触发 | 动作 |
|---|---|
| 新增意图 | 在 JSON `intents` 数组追加，ID 按类别递增 |
| 模板话术优化 | 修改 `template_script`，保留 `notes` 字段记录原因 |
| 新增业务场景 | 新建 `test_scenario` 字段，补充更多对话样本 |
| 知识库更新 | 修改 `knowledge_base_required` 数组 |

## 8. 已知缺口（待 Week 1 末梳理时补）

- [ ] INT-CAR-031（出险流程）需要补充"轻微事故走保险是否划算"的量化判断
- [ ] INT-HEALTH-008（既往症）需要补充"具体疾病列表"对照表
- [ ] INT-GEN-025（保全业务）拆分为更细的子意图（加保/减保/转换）
- [ ] 所有意图的 `test_scenario.customer_lines` 还可补充多轮对话样本

---

**这套模板库是 v2.1 §6 "T0~T3 分层" 的关键支撑**：
- 命中 P0 意图 → 预生成缓存 < 100ms（覆盖 80% 场景）
- 未命中 → 走 LLM 流式（兜底）
- 30 个意图可作为 Week 2 百炼 RAG 接入后的 A/B 测试样本
