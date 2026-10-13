#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
generate_remaining_scenarios.py - 从 intent-templates.json 自动生成剩余剧本
跳过已有 5 个剧本对应的意图，给剩余 25 个意图各生成一个 6 轮对话剧本
"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

INTENT_TEMPLATES = Path(r"C:\Users\yuqih\.minimax-agent-cn\projects\agent-assist\intent-templates.json")
SCENARIOS_DIR = Path(r"C:\Users\yuqih\.minimax-agent-cn\projects\agent-assist\test-env\scenarios")

# 已有的 5 个剧本
EXISTING_INTENT_IDS = {
    "INT-CAR-001",   # 001_car_accident
    "INT-HEALTH-006",  # 002_health_claim
    "INT-LIFE-018",   # 003_surrender
    "INT-HEALTH-009",  # 004_critical_illness
    "INT-GEN-022",   # 005_complaint
}

# 角色姓名模板
CUSTOMER_NAMES = [
    "陈先生", "林女士", "黄先生", "周女士", "吴先生",
    "徐女士", "孙先生", "马女士", "朱先生", "胡女士",
    "郭先生", "何女士", "高先生", "罗女士", "梁先生",
    "宋女士", "郑先生", "谢女士", "韩先生", "唐女士",
    "冯先生", "邓女士", "曹先生", "彭女士", "曾先生",
]

# 按意图分类的对话模板
DIALOG_TEMPLATES = {
    # 车险类
    "INT-CAR-002": {  # 车险理赔进度查询
        "agent_skill": "车险理赔",
        "customer_intro": "我上周报案的车险，想问一下赔款到账进度",
        "dialog": [
            ("customer", "我上周三出的险，报案号是 2026-00088，请问赔款到账了吗？"),
            ("agent", "您好，请稍等，我帮您查询一下。请问您的车牌号是？"),
            ("customer", "京 B12345。我 5 天前已经把材料交上去了。"),
            ("agent", "我帮您查到，目前案件在审核阶段，一般材料齐全后 10 个工作日内打款到您账户。"),
            ("customer", "我能在哪里实时查询进度？"),
            ("agent", "您可以通过官方 APP 或微信公众号的『我的理赔』实时查询，我会持续为您跟进。"),
        ],
    },
    "INT-CAR-003": {  # 车险条款解释
        "agent_skill": "车险咨询",
        "customer_intro": "想咨询车险附加险条款",
        "dialog": [
            ("customer", "你好，不计免赔险是什么意思？我有必要买吗？"),
            ("agent", "您好，简单来说，不计免赔是车险的附加险：发生事故时，原本由您承担的免赔额部分（约 5%-20%），转由保险公司承担。"),
            ("customer", "那玻璃单独破碎险呢？只保玻璃吗？"),
            ("agent", "是的，玻璃单独破碎险只保挡风玻璃或车窗单独破碎的情况，不含车身其他部位。建议您结合用车情况选择。"),
            ("customer", "好的，我明白了，谢谢。"),
            ("agent", "不客气，请问还有其他问题吗？"),
        ],
    },
    "INT-CAR-004": {  # 车险续保
        "agent_skill": "车险续保",
        "customer_intro": "车险快到期，咨询续保",
        "dialog": [
            ("customer", "我的车险下个月就到期了，今年续保保费会比去年贵吗？"),
            ("agent", "您好，续保保费与您去年的出险次数、驾龄、车辆使用性质等因素相关。请问您去年出了几次险？"),
            ("customer", "去年出过一次剐蹭，小事故。"),
            ("agent", "1 次出险通常不影响保费系数。建议您提前 30-60 天办理续保，可以提供车牌号我帮您查询具体保费。"),
            ("customer", "好的，我的车牌是京 C67890。"),
            ("agent", "好的，我帮您查询后给您回电，请保持电话畅通。"),
        ],
    },
    "INT-CAR-005": {  # 车险退保
        "agent_skill": "车险退保",
        "customer_intro": "车险想退保",
        "dialog": [
            ("customer", "我车卖了，车险还有半年才到期，能退多少钱？"),
            ("agent", "您好，如果是车辆过户，可以提供二手车交易发票或过户证明，按未到期天数比例退保费。"),
            ("customer", "那退保后会不会影响我下次买保险？"),
            ("agent", "退保本身不会影响，但您下次投保时保费系数会重新计算。请问您方便先完成过户手续吗？"),
            ("customer", "好的，我先去办过户。"),
            ("agent", "好的，过户完成后再联系我们办理退保。"),
        ],
    },
    "INT-CAR-030": {  # 车辆过户
        "agent_skill": "车险保全",
        "customer_intro": "车辆过户后保险处理",
        "dialog": [
            ("customer", "我车卖了，买家问保险怎么处理？"),
            ("agent", "您好，可以选两种方式：1. 您退保，按未到期天数比例退保费；2. 保单转让给新车主，需双方身份证和过户证明。"),
            ("customer", "哪种比较简单？"),
            ("agent", "通常建议退保，比较简单。3-5 个工作日办完。请您先完成二手车交易过户。"),
            ("customer", "退保大概能退多少？"),
            ("agent", "我帮您查询一下您的保单信息，需要提供您的车牌号。"),
            ("customer", "京 D99999。"),
            ("agent", "好的，查询后我给您回电告知具体退保金额。"),
        ],
    },
    "INT-CAR-031": {  # 车险出险后流程
        "agent_skill": "车险咨询",
        "customer_intro": "轻微事故咨询是否走保险",
        "dialog": [
            ("customer", "我刚发生轻微剐蹭，要走保险吗？"),
            ("agent", "您好，剐蹭损失在 1000 元以内通常不建议走保险（会影响明年保费）。请问损失大概多少？"),
            ("customer", "目测 800 左右。"),
            ("agent", "建议您先拍照留证，不走保险，明年保费能省一些。如果损失较大，请 48 小时内报案。"),
            ("customer", "那报案流程是怎样的？"),
            ("agent", "1. 拍照留证；2. 48 小时内报案（APP/客服/柜台）；3. 查勘员 30 分钟内联系；4. 修车提交材料；5. 赔款 10 个工作日内到账。"),
            ("customer", "好的，我先自己处理，谢谢。"),
            ("agent", "不客气，注意安全。"),
        ],
    },
    # 医疗险类
    "INT-HEALTH-007": {  # 报销范围
        "agent_skill": "医疗险咨询",
        "customer_intro": "医疗险报销范围咨询",
        "dialog": [
            ("customer", "百万医疗险是超过 1 万就全报吗？"),
            ("agent", "您好，百万医疗险通常有 1 万元免赔额，超过部分按 100% 比例报销（限条款约定范围内）。"),
            ("customer", "进口药能报销吗？"),
            ("agent", "进口药要看是否在您保单的药品目录内，目录内可报，目录外需自费。"),
            ("customer", "保额 100 万够用吗？"),
            ("agent", "100 万保额对于一般住院和特殊门诊是够用的，但对于重大疾病（如癌症靶向药长期治疗）建议更高保额。"),
            ("customer", "好的，明白了。"),
            ("agent", "不客气，请问还有其他问题吗？"),
        ],
    },
    "INT-HEALTH-008": {  # 既往症
        "agent_skill": "医疗险核保",
        "customer_intro": "咨询既往高血压是否影响理赔",
        "dialog": [
            ("customer", "我投保前有高血压，投保后因高血压住院能赔吗？"),
            ("agent", "您好，投保前已确诊的疾病通常属于既往症，投保后因此疾病产生的医疗费用不在理赔范围内。"),
            ("customer", "那如果是投保后新发生的疾病呢？"),
            ("agent", "投保后新发生的疾病，与既往症无关，可以正常理赔。"),
            ("customer", "我当时没告知，会不会影响？"),
            ("agent", "投保时未如实告知可能影响理赔，建议您查看保单的健康告知条款。"),
            ("customer", "好的，谢谢提醒。"),
            ("agent", "不客气，建议您日后投保时务必如实告知，避免理赔纠纷。"),
        ],
    },
    "INT-HEALTH-010": {  # 医疗险续保
        "agent_skill": "医疗险续保",
        "customer_intro": "咨询医疗险续保",
        "dialog": [
            ("customer", "今年理赔过几次，明年还能续保百万医疗吗？"),
            ("agent", "您好，如果您购买的是保证续保期内产品（如 15 年或 20 年保证续保），即使理赔过也无需健康告知，可以正常续保。"),
            ("customer", "怎么看是不是保证续保？"),
            ("agent", "您可以查看保单条款中『保证续保』相关条款，或者告诉我您的产品名称，我帮您查询。"),
            ("customer", "是 XX 百万医疗险。"),
            ("agent", "请稍等，我帮您查询。"),
            ("customer", "好的。"),
            ("agent", "您好，我帮您查询了，您这款是 20 年保证续保，续保没有问题。"),
        ],
    },
    "INT-HEALTH-032": {  # 垫付服务
        "agent_skill": "医疗险服务",
        "customer_intro": "咨询住院费用垫付",
        "dialog": [
            ("customer", "我父亲住院押金要 5 万，能申请垫付吗？"),
            ("agent", "您好，百万医疗险通常包含住院费用垫付服务。请问您父亲是哪个医院、什么疾病？"),
            ("customer", "北京协和医院，肺癌手术。"),
            ("agent", "好的，符合垫付条件。请提供：保单号、住院医院、入院诊断，我们会在 1-3 个工作日内审批垫付额度。"),
            ("customer", "垫付额度有多少？"),
            ("agent", "垫付额度根据病情和治疗方案评估，通常可覆盖押金和部分住院费用。"),
            ("customer", "好的，我马上准备材料。"),
            ("agent", "好的，请尽快提交，我们尽快处理。"),
        ],
    },
    "INT-HEALTH-033": {  # 外购药
        "agent_skill": "医疗险特药",
        "customer_intro": "咨询外购靶向药",
        "dialog": [
            ("customer", "医生说我需要吃靶向药，医院没货要去外面药房买，百万医疗险能报吗？"),
            ("agent", "您好，外购药报销需要符合：1. 药品在您保单的特药目录内；2. 有医院开具的外购处方；3. 在指定药房购买。"),
            ("customer", "请问特药目录怎么查？"),
            ("agent", "您可以拨打客服电话或登录 APP 查询。我这边可以帮您查询具体药品是否在目录内。请问是什么药？"),
            ("customer", "奥希替尼。"),
            ("agent", "请稍等……您好，奥希替尼在您保单的特药目录内，可以报销。请医生开具外购处方。"),
            ("customer", "好的，谢谢！"),
            ("agent", "不客气，后续购药后请保留发票和处方。"),
        ],
    },
    # 寿险类
    "INT-LIFE-011": {  # 寿险身故理赔
        "agent_skill": "寿险理赔",
        "customer_intro": "家属咨询身故理赔",
        "dialog": [
            ("customer", "我父亲上周过世了，他有一份寿险，能理赔吗？需要什么材料？"),
            ("agent", "您好，{先生/女士}，非常理解您的心情，请节哀。身故理赔需要提供死亡证明、火化证、户籍注销证明、受益人身份证明、关系证明。"),
            ("customer", "我父亲是交通事故身故的，需要额外的证明吗？"),
            ("agent", "需要交通事故认定书或法院判决书。请您准备好材料后联系我，我会协助您办理理赔。"),
            ("customer", "赔款多久能到？"),
            ("agent", "材料齐全后我们会在 5 个工作日内核定，赔款打入受益人您指定的银行账户。"),
            ("customer", "好的，我马上去准备材料。"),
            ("agent", "好的，如需要可以申请预付赔款，请随时联系。"),
            ("customer", "谢谢。"),
            ("agent", "节哀顺变，保重身体。"),
        ],
    },
    "INT-LIFE-012": {  # 保单贷款
        "agent_skill": "寿险保全",
        "customer_intro": "咨询保单贷款",
        "dialog": [
            ("customer", "我的寿险交了 5 年了，现金价值有 20 万，能贷款吗？"),
            ("agent", "您好，可以办理保单贷款。贷款额度通常为现金价值的 70-80%，利率按公司规定。"),
            ("customer", "贷款会影响保险效力吗？"),
            ("agent", "贷款期间保单效力不受影响，但需按期付息。若未还本息超过现金价值，保单会失效。"),
            ("customer", "那我能贷多少？"),
            ("agent", "请提供您的保单号，我帮您查询具体可贷额度。"),
            ("customer", "保单号是 L88888。"),
            ("agent", "好的，查询后给您回电告知具体金额。"),
        ],
    },
    "INT-LIFE-013": {  # 受益人变更
        "agent_skill": "寿险保全",
        "customer_intro": "咨询变更受益人",
        "dialog": [
            ("customer", "我想把寿险受益人改成我儿子，怎么操作？"),
            ("agent", "您好，变更受益人需要投保人您本人申请，提供身份证、新受益人（您儿子）的身份信息、关系证明。"),
            ("customer", "需要去柜台吗？"),
            ("agent", "您可以通过官方 APP 在线办理或到柜面办理，都很方便。"),
            ("customer", "那变更后多久生效？"),
            ("agent", "保险公司审核通过后即时生效，一般 3-5 个工作日。"),
            ("customer", "好的，我回去在 APP 上操作。"),
            ("agent", "好的，如有问题随时联系。"),
        ],
    },
    "INT-LIFE-014": {  # 寿险减保
        "agent_skill": "寿险保全",
        "customer_intro": "咨询减保",
        "dialog": [
            ("customer", "现在经济紧张，能把寿险的保额降一点吗？"),
            ("agent", "您好，您可以选择减额交清或部分减保。减额交清是用现有现金价值一次性交清，剩余保额按比例降低。"),
            ("customer", "减保后还能恢复原保额吗？"),
            ("agent", "通常不能恢复。建议您先做减保，等经济好转再考虑加保。"),
            ("customer", "那减保有损失吗？"),
            ("agent", "减保本身没有损失，只是保额降低，现金价值按比例减少。"),
            ("customer", "好的，我先考虑下。"),
            ("agent", "好的，请提供保单号我帮您做方案对比。"),
        ],
    },
    "INT-LIFE-029": {  # 犹豫期退保（寿险）
        "agent_skill": "寿险保全",
        "customer_intro": "咨询犹豫期退保",
        "dialog": [
            ("customer", "我上周买的分红险，今天就后悔了，能拿回本金吗？"),
            ("agent", "您好，您还在犹豫期内，可以全额退还保费（可能扣 10 元工本费）。"),
            ("customer", "那怎么退？"),
            ("agent", "您可以通过 APP 在线办理或到柜面办理。建议尽快办理，超过犹豫期就只能退现金价值了。"),
            ("customer", "好，我马上去办。"),
            ("agent", "好的，犹豫期一般是签收保单后 10-15 天，您还有时间。"),
            ("customer", "明白了，谢谢。"),
            ("agent", "不客气，请尽快办理。"),
        ],
    },
    # 通用类
    "INT-GEN-019": {  # 保单查询
        "agent_skill": "保单查询",
        "customer_intro": "查询名下保单",
        "dialog": [
            ("customer", "帮我查一下我名下有几份保单？"),
            ("agent", "您好，请您提供身份证号或投保时使用的手机号，我帮您查询。"),
            ("customer", "身份证号 110101199001011234。"),
            ("agent", "请稍等……您好，我帮您查到了，您名下有 3 份保单：1 份车险、1 份医疗险、1 份寿险。"),
            ("customer", "寿险是哪家公司的？"),
            ("agent", "是 XX 寿险公司的，保单号 L12345，保障期至 2060 年。"),
            ("customer", "好的，谢谢。"),
            ("agent", "不客气，请保持电话畅通。"),
        ],
    },
    "INT-GEN-020": {  # 信息变更
        "agent_skill": "保单变更",
        "customer_intro": "咨询变更手机号",
        "dialog": [
            ("customer", "我换号了，怎么更新保险预留手机号？"),
            ("agent", "您好，您可以通过官方 APP『保单管理』在线修改手机号，或携带身份证到柜面办理。"),
            ("customer", "APP 上怎么操作？"),
            ("agent", "打开 APP → 我的 → 保单管理 → 选择保单 → 修改联系信息。"),
            ("customer", "好的，我去试试。"),
            ("agent", "建议您及时更新，避免影响通知接收和电子保单推送。"),
            ("customer", "明白了，谢谢。"),
            ("agent", "不客气。"),
        ],
    },
    "INT-GEN-021": {  # 犹豫期退保
        "agent_skill": "保单保全",
        "customer_intro": "咨询犹豫期退保",
        "dialog": [
            ("customer", "我昨天刚买的重疾险，今天就不想要了，能退吗？"),
            ("agent", "您好，您还在犹豫期内（签收后 10-15 天），可以全额退还保费（可能扣 10 元工本费）。"),
            ("customer", "那怎么操作？"),
            ("agent", "请提供您的保单号，我帮您确认犹豫期状态，并指导您办理。"),
            ("customer", "保单号 H99999。"),
            ("agent", "请稍等……好的，您还在犹豫期内，可以通过 APP 在线办理。"),
            ("customer", "好的，我去办。"),
            ("agent", "好的，请尽快办理。"),
        ],
    },
    "INT-GEN-023": {  # 发票补发
        "agent_skill": "保单服务",
        "customer_intro": "咨询补开发票",
        "dialog": [
            ("customer", "我去年买的保险，现在公司需要发票，能补开吗？"),
            ("agent", "您好，电子发票可以通过 APP 直接下载，纸质发票需要申请补发（5-7 个工作日寄出）。"),
            ("customer", "电子发票怎么下载？"),
            ("agent", "打开 APP → 我的 → 我的保单 → 选择保单 → 电子发票。"),
            ("customer", "好，我去下载。"),
            ("agent", "如果需要纸质发票，告诉我您的保单号，我帮您申请。"),
            ("customer", "暂时不用，谢谢。"),
            ("agent", "不客气。"),
        ],
    },
    "INT-GEN-024": {  # 续期缴费
        "agent_skill": "保单服务",
        "customer_intro": "咨询续期保费",
        "dialog": [
            ("customer", "我的保费怎么没扣成功？"),
            ("agent", "您好，请问您的保单是即将到期还是已经过了扣款日？"),
            ("customer", "上周通知我说要续费了，但账户里钱够啊。"),
            ("agent", "续期保费通常在保单周年日前 60 天开始扣款，扣款失败会在 60 天宽限期内重扣。"),
            ("customer", "那需要做什么？"),
            ("agent", "建议您保持账户余额充足，或通过 APP 开通自动续费。"),
            ("customer", "好，我去 APP 开通。"),
            ("agent", "好的，有问题随时联系。"),
        ],
    },
    "INT-GEN-025": {  # 保全业务
        "agent_skill": "保单保全",
        "customer_intro": "咨询加保",
        "dialog": [
            ("customer", "我的重疾险保额 30 万太低了，能加到 50 万吗？"),
            ("agent", "您好，您可以申请加保，但需要重新进行健康告知，并按新保额补缴保费差额。"),
            ("customer", "加保需要体检吗？"),
            ("agent", "看您的年龄和健康状况，一般超过一定保额需要体检。请提供您的保单号。"),
            ("customer", "保单号 H77777。"),
            ("agent", "好的，我帮您查询加保规则和体检要求。"),
            ("customer", "麻烦尽快。"),
            ("agent", "好的，今天给您回电。"),
        ],
    },
    "INT-GEN-026": {  # VIP 服务
        "agent_skill": "VIP 服务",
        "customer_intro": "咨询 VIP 服务",
        "dialog": [
            ("customer", "我买了重疾险，听说能预约专家门诊，怎么用？"),
            ("agent", "您好，重疾险通常包含专家门诊预约服务。您可以通过 APP『VIP 服务』或拨打 VIP 专线预约。"),
            ("customer", "每年能用几次？"),
            ("agent", "通常每保单年度有 2-3 次专家门诊预约，具体看您的产品条款。"),
            ("customer", "能预约三甲医院的专家吗？"),
            ("agent", "可以的，我们覆盖全国主要三甲医院的专家。请问您需要什么科室？"),
            ("customer", "肿瘤科。"),
            ("agent", "好的，请提供您的保单号和就诊需求，我帮您预约。"),
        ],
    },
    "INT-GEN-027": {  # 新投保咨询
        "agent_skill": "产品咨询",
        "customer_intro": "咨询新产品",
        "dialog": [
            ("customer", "我想买一份重疾险，30 岁女性，预算 1 万，有什么推荐？"),
            ("agent", "您好，30 岁女性 1 万预算可以考虑 50 万保额的重疾险（保障终身，含身故责任）。"),
            ("customer", "需要体检吗？"),
            ("agent", "30 岁女性 50 万保额一般不需要体检，但健康告知是必须的。"),
            ("customer", "是单次赔付还是多次赔付好？"),
            ("agent", "看您预算。多次赔付保障更全但保费高 20-30%。您 1 万预算建议先做单次 + 恶性肿瘤二次赔付。"),
            ("customer", "好的，我先了解下。"),
            ("agent", "好的，我给您发一份产品对比表。"),
        ],
    },
    "INT-GEN-028": {  # 紧急救援
        "agent_skill": "车险服务",
        "customer_intro": "高速抛锚请求救援",
        "dialog": [
            ("customer", "我在高速上抛锚了，能拖车吗？救援电话多少？"),
            ("agent", "您好，车险通常包含 100 公里内免费道路救援。请您先撤离到安全位置，然后拨打救援电话。"),
            ("customer", "救援电话多少？"),
            ("agent", "车险保单背面或 APP 内『我的服务』可以查到。您也可以告诉我保单号我帮您查。"),
            ("customer", "保单号 C11111。"),
            ("agent", "好的，您拨打 955XX 转 9 即可。您当前在哪个高速？"),
            ("customer", "京港澳高速出京方向。"),
            ("agent", "好的，已经为您登记，救援 30 分钟内到。请注意安全。"),
        ],
    },
}


def get_category(intent_id: str) -> str:
    if intent_id.startswith("INT-CAR"):
        return "车险"
    elif intent_id.startswith("INT-HEALTH"):
        return "医疗险"
    elif intent_id.startswith("INT-LIFE"):
        return "寿险"
    else:
        return "通用"


def get_voices(category: str) -> tuple[str, str]:
    """返回 (customer_voice, agent_voice)"""
    if category == "医疗险" or category == "寿险":
        # 用女声做客户
        return ("longxiaocheng", "longanyue")
    else:
        return ("longanyang", "longxiaochun")


def build_scenario(intent: dict, idx: int) -> dict:
    """从意图模板构造剧本"""
    intent_id = intent["id"]
    category = get_category(intent_id)
    customer_voice, agent_voice = get_voices(category)

    template = DIALOG_TEMPLATES.get(intent_id)
    if not template:
        # fallback：基本骨架
        return None

    customer_name = CUSTOMER_NAMES[idx % len(CUSTOMER_NAMES)]
    customer_profile = intent["customer_profile"] if isinstance(intent.get("customer_profile"), dict) else {}
    persona = customer_profile.get("persona", f"{category}客户")

    # 转换 dialog 为 turn
    turns = []
    for turn_idx, (speaker, text) in enumerate(template["dialog"], 1):
        turns.append({
            "turn_id": turn_idx,
            "speaker": speaker,
            "text": text,
            "pause_after_ms": 600 if speaker == "customer" else 400,
        })

    # 构造 expected_assist
    expected = intent.get("test_scenario", {}).get("expected_assist", {})
    expected_assist = {
        "intent_after_turn_1": expected.get("intent", intent["name"]),
        "intent_confidence_min": expected.get("intent_confidence", 0.85),
        "knowledge_cards_titles": [doc for doc in intent.get("knowledge_base_required", [])][:1],
        "suggested_reply_contains": extract_keywords(intent),
        "tone_expected": intent.get("notes", "专业清晰") or "专业清晰",
    }

    return {
        "id": f"scenario_{idx:03d}",
        "name": intent["name"],
        "category": category,
        "intent_id": intent_id,
        "customer_profile": {
            "name": customer_name,
            "phone": f"139{idx:08d}",
            "persona": persona,
            "voice": customer_voice,
            "speech_rate": 1.0,
        },
        "agent_profile": {
            "id": 10000 + idx,
            "name": "客服",
            "voice": agent_voice,
            "speech_rate": 1.0,
        },
        "scenario_setup": {
            "call_id": f"call_20260827_{idx:03d}",
            "skill_group": template["agent_skill"],
            "expected_intent": intent["name"],
            "expected_priority": intent.get("priority", "P0"),
        },
        "tts_config": {
            "model": "cosyvoice-v3-flash",
            "format": "wav",
            "sample_rate": 16000,
            "channels": 1,
        },
        "turns": turns,
        "expected_assist": expected_assist,
        "performance_targets": {
            "asr_first_token_ms": 800,
            "asr_full_text_ms": 1500,
            "rag_knowledge_card_ms": 500,
            "rag_suggested_reply_first_token_ms": 1500,
        },
        "notes": intent.get("notes", ""),
    }


def extract_keywords(intent: dict) -> list[str]:
    """从意图提取关键词"""
    name = intent.get("name", "")
    template = intent.get("template_script", {})
    main_body = template.get("main", "")
    # 简单提取：取模板话术里 2-4 字的关键名词
    import re
    text = main_body + name
    candidates = re.findall(r'[\u4e00-\u9fff]{2,4}', text)
    # 过滤常见停用词
    stopwords = {"您好", "请问", "可以", "我们", "什么", "怎么", "为什么", "如果", "需要", "或者"}
    keywords = [c for c in candidates if c not in stopwords and not c.isdigit()][:4]
    return keywords if keywords else ["保单", "咨询"]


def main():
    data = json.loads(INTENT_TEMPLATES.read_text(encoding="utf-8"))
    intents = data["intents"]

    # 排除已生成的 5 个
    remaining = [it for it in intents if it["id"] not in EXISTING_INTENT_IDS]
    print(f"Total intents: {len(intents)}")
    print(f"Existing scenarios: {len(EXISTING_INTENT_IDS)}")
    print(f"Remaining to generate: {len(remaining)}")
    print()

    # 找出下一个 scenario 编号
    existing_files = list(SCENARIOS_DIR.glob("*.json"))
    existing_nums = []
    for f in existing_files:
        try:
            num = int(f.stem.split("_")[0])
            existing_nums.append(num)
        except (ValueError, IndexError):
            continue
    next_num = max(existing_nums) + 1 if existing_nums else 1

    generated = 0
    for it in remaining:
        scenario = build_scenario(it, next_num)
        if not scenario:
            print(f"  SKIP {it['id']} (no template)")
            continue

        out_path = SCENARIOS_DIR / f"{next_num:03d}_{slugify(it['id'])}.json"
        out_path.write_text(json.dumps(scenario, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  OK {out_path.name} ({len(scenario['turns'])} turns)")
        generated += 1
        next_num += 1

    print(f"\nGenerated: {generated} scenarios")
    print(f"Total scenarios now: {len(list(SCENARIOS_DIR.glob('*.json')))}")


def slugify(s: str) -> str:
    """INT-CAR-002 → car_002"""
    return s.replace("INT-", "").lower().replace("-", "_")


if __name__ == "__main__":
    main()
