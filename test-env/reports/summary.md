# 测试汇总报告

**生成时间**：2026-09-02 13:48:17

**总剧本数**：12
**通过**：0
**失败（Bad Case）**：12
**通过率**：0.0%

## 明细

| 剧本 | 意图 | 通过项 | 失败项 | 状态 |
|---|---|---|---|---|
| scenario_001 车险出险报案（第一现场） | INT-CAR-001 | 3 | 4 | ❌ |
| scenario_001 车险出险报案（第一现场） | INT-CAR-001 | 0 | 1 | ❌ |
| scenario_002 健康险理赔咨询（微创手术） | INT-HEALTH-006 | 1 | 6 | ❌ |
| scenario_002 健康险理赔咨询（微创手术） | INT-HEALTH-006 | 0 | 1 | ❌ |
| scenario_003 退保挽留（分红险） | INT-LIFE-018 | 1 | 7 | ❌ |
| scenario_003 退保挽留（分红险） | INT-LIFE-018 | 0 | 1 | ❌ |
| scenario_004 重疾险理赔咨询（甲状腺癌） | INT-HEALTH-009 | 1 | 8 | ❌ |
| scenario_004 重疾险理赔咨询（甲状腺癌） | INT-HEALTH-009 | 0 | 1 | ❌ |
| scenario_005 投诉处理（理赔延迟） | INT-GEN-022 | 0 | 9 | ❌ |
| scenario_005 投诉处理（理赔延迟） | INT-GEN-022 | 0 | 1 | ❌ |
| scenario_006 车险理赔进度查询 | INT-CAR-002 | 1 | 6 | ❌ |
| scenario_010 医疗险报销范围/比例 | INT-HEALTH-007 | 1 | 6 | ❌ |

## Bad Case 详情

### scenario_001 - 车险出险报案（第一现场）

**意图**：INT-CAR-001

**失败项**：
- intent_mismatch: expected=车险出险报案, actual=car_accident_followup
- reply_keyword_missing: '车牌号'
- reply_keyword_missing: '保单号'
- reply_keyword_missing: '30分钟'

### scenario_001 - 车险出险报案（第一现场）

**意图**：INT-CAR-001

**失败项**：
- no_ai_assist_event

### scenario_002 - 健康险理赔咨询（微创手术）

**意图**：INT-HEALTH-006

**失败项**：
- intent_mismatch: expected=医疗险理赔咨询, actual=car_accident_followup
- knowledge_card_missing: XX 百万医疗险理赔材料清单及免责条款
- reply_keyword_missing: '出院小结'
- reply_keyword_missing: '病理报告'
- reply_keyword_missing: '发票'
- reply_keyword_missing: '5个工作日'

### scenario_002 - 健康险理赔咨询（微创手术）

**意图**：INT-HEALTH-006

**失败项**：
- no_ai_assist_event

### scenario_003 - 退保挽留（分红险）

**意图**：INT-LIFE-018

**失败项**：
- intent_mismatch: expected=保单退保申请, actual=car_accident_followup
- knowledge_card_missing: 保单退保规则与挽留话术指引
- reply_keyword_missing: '理解'
- reply_keyword_missing: '现金价值'
- reply_keyword_missing: '犹豫期'
- reply_keyword_missing: '减额'
- reply_keyword_missing: '保单贷款'

### scenario_003 - 退保挽留（分红险）

**意图**：INT-LIFE-018

**失败项**：
- no_ai_assist_event

### scenario_004 - 重疾险理赔咨询（甲状腺癌）

**意图**：INT-HEALTH-009

**失败项**：
- intent_mismatch: expected=重疾险理赔咨询, actual=car_accident_followup
- knowledge_card_missing: XX 重疾险条款要点
- knowledge_card_missing: 重大疾病定义规范
- reply_keyword_missing: '甲状腺癌'
- reply_keyword_missing: '恶性肿瘤'
- reply_keyword_missing: '30万'
- reply_keyword_missing: '30天'
- reply_keyword_missing: '豁免'

### scenario_004 - 重疾险理赔咨询（甲状腺癌）

**意图**：INT-HEALTH-009

**失败项**：
- no_ai_assist_event

### scenario_005 - 投诉处理（理赔延迟）

**意图**：INT-GEN-022

**失败项**：
- intent_mismatch: expected=投诉处理, actual=car_accident_followup
- intent_confidence_low: max=0.92 < 0.95
- knowledge_card_missing: 投诉处理流程与话术
- knowledge_card_missing: 银保监投诉渠道
- reply_keyword_missing: '抱歉'
- reply_keyword_missing: '升级'
- reply_keyword_missing: '3个工作日'
- reply_keyword_missing: '专人跟进'
- reply_keyword_missing: '12378'

### scenario_005 - 投诉处理（理赔延迟）

**意图**：INT-GEN-022

**失败项**：
- no_ai_assist_event

### scenario_006 - 车险理赔进度查询

**意图**：INT-CAR-002

**失败项**：
- intent_mismatch: expected=车险理赔进度查询, actual=car_accident_followup
- knowledge_card_missing: 车险理赔时效说明
- reply_keyword_missing: '请问您的'
- reply_keyword_missing: '报案号或'
- reply_keyword_missing: '保单号是'
- reply_keyword_missing: '一般情况'

### scenario_010 - 医疗险报销范围/比例

**意图**：INT-HEALTH-007

**失败项**：
- intent_mismatch: expected=医疗险报销范围, actual=car_accident_followup
- knowledge_card_missing: 百万医疗险报销规则
- reply_keyword_missing: '百万医疗'
- reply_keyword_missing: '险通常有'
- reply_keyword_missing: '万元免赔'
- reply_keyword_missing: '超过免赔'

