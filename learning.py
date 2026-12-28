import re

import streamlit as st

from curriculum import KNOWLEDGE, SCENARIOS, OBJECTIONS, PRODUCT_REFERENCE
from growth_resources import RESOURCES, GROWTH, WORKFLOWS

MODES = ("成长中心首页", "新人实用资源", "客户场景与话术", "常见客户疑问", "产品速查", "业务办理流程", "职业成长与团队", "保险知识", "服务与交付清单", "参考计算器")


def paragraphs(label, text):
    st.markdown("**"+label+"**")
    st.write(text)


def bullets(items):
    st.markdown("\n".join("- "+item for item in items))


def scenario_card(entry):
    title, tags, opening, prompts, detail, next_step = entry
    with st.expander(title):
        st.caption(tags)
        paragraphs("建议开场", opening)
        st.markdown("**可继续追问**")
        bullets(prompts)
        paragraphs("怎样解释与分析", detail)
        paragraphs("下一步及注意事项", next_step)


def objection_card(entry):
    title, tags, reply, follow, boundary = entry
    with st.expander(title):
        st.caption(tags)
        paragraphs("建议回应", reply)
        paragraphs("进一步问清楚", follow)
        paragraphs("注意边界", boundary)


def product_card(entry):
    title, tags, summary, detail, checks = entry
    with st.expander(title):
        st.caption(tags)
        paragraphs("核心功能及特点", summary)
        paragraphs("怎样向客户说明", detail)
        st.markdown("**具体去哪核对**")
        bullets(checks)


def concept_card(entry):
    title, body, case, why = entry
    with st.expander(title):
        paragraphs("概念与做法", body)
        paragraphs("数字或情境示例", case)
        paragraphs("判断要点", why)


def flatten(value):
    if isinstance(value, str):
        return value
    return " ".join(flatten(item) for item in value)


def search_terms(query):
    aliases = {"怎么预约会议室": "会议室 预约", "会议室怎么预约": "会议室 预约", "在哪预约会议室": "会议室 预约",
               "会议室在哪里": "会议室", "如何预约会议室": "会议室 预约",
               "怎么晋升": "晋升", "如何晋升": "晋升", "如何招募": "招募",
               "怎么申请在职证明": "在职证明", "怎么申请公司信": "公司信",
               "如何理赔": "理赔", "如何报销": "索偿", "怎么理赔": "理赔",
               "怎么投保": "投保", "怎么找客户": "获客", "怎么带新人": "带教",
               "医疗直付": "直付", "怎么学": "新人", "危疾守护宝": "CIP2"}
    normal = query.strip().casefold().rstrip("？?！!")
    normal = aliases.get(normal, normal).casefold()
    return tuple(t for t in re.split(r"[\s，、,；;/]+", normal) if t)


def match(entry, query):
    haystack = flatten(entry).casefold()
    return all(term in haystack for term in search_terms(query))


def preview(entry, query):
    # Display a short, meaningful excerpt near the first matching text; no raw HTML.
    terms = search_terms(query)
    if not terms:
        return ""
    for field in entry[1:]:
        for item in (field if isinstance(field, (tuple, list)) else [field]):
            i = item.casefold().find(terms[0])
            if i >= 0:
                snippet = item[max(0,i-16):i+70]
                return ("…" if i>16 else "")+snippet+("…" if i+70<len(item) else "")
    return ""


def search_index(query):
    groups = [
        ("客户场景与话术", SCENARIOS, scenario_card),
        ("常见客户疑问", OBJECTIONS, objection_card),
        ("产品速查", PRODUCT_REFERENCE, product_card),
        ("新人实用资源", RESOURCES, resource_card),
        ("业务办理流程", WORKFLOWS, workflow_card),
        ("职业成长与团队", GROWTH, growth_card),
    ]
    groups += [(topic, entries, concept_card) for topic, entries in KNOWLEDGE.items()]
    groups += [("服务与交付清单", CHECKLISTS, checklist_card)]
    found = [(title, [e for e in entries if match((title,e), query)], card) for title,entries,card in groups]
    count = sum(len(entries) for _, entries, _ in found)
    terms = search_terms(query)
    found.sort(key=lambda group: max((sum(term in e[0].casefold() for term in terms) for e in group[1]), default=0), reverse=True)
    st.caption(f"找到 {count} 项相关资料；点击标题展开详细内容。")
    for title, entries, card in found:
        if entries:
            st.markdown("#### "+title)
            for entry in entries:
                excerpt = preview(entry,query)
                if excerpt:
                    st.caption(excerpt)
                card(entry)
    if not count:
        st.info("没有命中。可试短关键词，例如：会议室、名片、公司信、晋升、招募、红利、自付、提取、赔付。")



def numbered(items):
    for i, item in enumerate(items, 1):
        st.markdown(f"**{i}.** {item}")


def resource_card(entry):
    title, tags, purpose, steps, check, following = entry
    with st.expander(title):
        st.caption(tags)
        paragraphs("何时需要", purpose)
        st.markdown("**具体怎么做**")
        numbered(steps)
        paragraphs("核实范围与注意事项", check)
        paragraphs("接下来", following)


def workflow_card(entry):
    title, tags, steps, output, risk = entry
    with st.expander(title):
        st.caption(tags)
        st.markdown("**业务步骤**")
        numbered(steps)
        paragraphs("应当留下什么", output)
        paragraphs("注意事项", risk)


def growth_card(entry):
    title, tags, steps, check, following = entry
    with st.expander(title):
        st.caption(tags)
        st.markdown("**怎么开展**")
        numbered(steps)
        paragraphs("如何判断已经可以继续", check)
        paragraphs("下一步", following)


def go_to(mode):
    st.session_state["advisor_mode"] = mode
    st.session_state["advisor_search"] = ""


def home():
    st.markdown("### 今天想解决什么？")
    st.caption("按遇到的实际问题选资源，随时查阅，不要求考试或打卡。")
    entries = [
        ("新人快速上手", "找公司资源、会议室、名片、证明与服务入口。", "新人实用资源"),
        ("产品与销售沟通", "三款产品看什么，客户问什么怎么解释。", "产品速查"),
        ("客户面谈到售后", "需求、申请、核保、签发、理赔、年度回访。", "业务办理流程"),
        ("职业成长与团队", "新人、成熟顾问、招募、带教、晋升与管理责任。", "职业成长与团队"),
    ]
    cols = st.columns(2)
    for i,(title,detail,mode) in enumerate(entries):
        with cols[i%2].container(border=True):
            st.markdown("#### "+title)
            st.write(detail)
            st.button("打开 "+title, key=f"advisor_home_{i}", on_click=go_to, args=(mode,), use_container_width=True)
    st.markdown("### 最常查的入口")
    st.caption("直接展开步骤，不用先翻完整手册。")
    resource_card(RESOURCES[0])
    # Core useful reference cards are selected by title, not fragile numeric links.
    for title in ("电子版理财顾问服务报告（FCSR）", "职业发展和财务计划：找对当前规则"):
        item = next(e for e in RESOURCES if e[0] == title)
        resource_card(item)
    st.markdown("### 建议路线")
    st.write("入职／资格 → 公司资源与产品 → 第一次面谈 → 正式投保与售后 → 客户长期服务 → 带教与团队发展。")
    st.caption("这是按实际工作顺序整理的查阅路线；已经会的内容可以直接跳过。")

def checklist_card(entry):
    title, items = entry
    with st.expander(title):
        bullets(items)


def practice():
    st.caption("用于沟通时的简化参考计算，金额使用同一单位，不代替正式计划书或条款。")
    mode=st.selectbox("选择参考计算",["家庭保障缺口","医疗账单分摊","红利实现比例","提取与结余","汇率变化"])
    def amount(label, default):
        return st.number_input(label,min_value=0,value=default,step=100,key=mode+label)
    if mode=="家庭保障缺口":
        debt=amount("待偿还债务",600000)
        gap=amount("每年生活费缺口（不含已计入的债务）",80000)
        years=st.slider("需要覆盖几年",1,40,5)
        goal=amount("额外教育支出",200000)
        funds=amount("可动用资产及同一事件下的有效保障",450000)
        total=debt+gap*years+goal
        st.metric("估算缺口",f"{max(0,total-funds):,}")
        st.progress(min(funds/max(total,1),1.0),text=f"现有资源 {funds:,}  /  简化需求 {total:,}")
        st.caption("假设债务一次结清，未计通胀与利息。结果可随供款条件调整。")
    elif mode=="医疗账单分摊":
        bill=amount("账单总额",60000)
        outside=amount("不合资格及超限部分",8000)
        deductible=amount("剩余自付额",10000)
        rate=st.slider("个人分担比例（%）",0,100,20)
        if outside>bill:
            st.error("不合资格部分不能超过账单总额。")
            return
        eligible=max(0,bill-outside-deductible)
        paid=eligible*(100-rate)/100
        st.metric("示例赔付",f"{paid:,.2f}")
        st.progress(paid/max(1,bill),text=f"自行承担 {bill-paid:,.2f}")
        st.caption(f"按示例顺序扣减后，参与分摊的金额为 {eligible:,}。其他限额暂不考虑。")
    elif mode=="红利实现比例":
        original=amount("演示非保证金额",20000)
        actual=amount("同一时点实际金额",16000)
        if original:
            st.metric("简化实现比例",f"{actual/original:.1%}")
        else:
            st.info("分母为零，比例无定义。")
        st.caption("计算只比较同一笔非保证金额。实际披露可能按整组保单计算。")
    elif mode=="提取与结余":
        start,end=st.slider("提取年龄区间（含首尾）",1,100,(61,85))
        draw=amount("每年领取",12000)
        balance=amount("最后一次领取后同日退保的净额",50000)
        n=end-start+1
        st.metric(f"{n} 次累计领取",f"{n*draw:,}")
        st.write(f"假设最后一次领取后立即退保，累计名义收款为 {n*draw+balance:,}。未扣缴费，也没折算时间价值。")
    else:
        cash=amount("外币金额",20000)
        initial=st.number_input("原假设汇率",0.01,1000.0,7.0)
        later=st.number_input("新假设汇率",0.01,1000.0,6.5)
        st.metric("折合本币",f"{cash*later:,.2f}",delta=f"{cash*(later-initial):+,.2f}")
        st.caption("每单位外币可兑换的本币金额。未计买卖差价及手续费。")



CHECKLISTS = [
    ("初谈及家庭需求", ("确定目标、期限、币种；区分不可延迟与可调整目标。","按事件核对债务、生活费缺口、已有保障与可动用资产，防止重复计算。","检查现金流、未来缴费能力、利率／通胀或收入变化情景；记下未核实事项。","请客户复述核心目标和风险，并约定下一次沟通日期。")),
    ("医疗与重疾说明", ("核对正式条款版本、年龄、性别、吸烟状况、保障期限及基本保额。","按定义、等待／存活／间隔期、组别与上限核查；区分保证与可变保障。","医疗费用逐项核查不合资格费用、项目限额、剩余自付额及共同分担。","明确直付、预授权和最终理赔之间区别；不可把申请等同于获批。")),
    ("储蓄计划及概览检查", ("确认币种、供款人／受保人角色、缴费期及现金流时点。","保证、非保证、可兑现红利与终期权益分开；回报按真实时间计算。","多阶段提款检查年龄口径、次数、相互重叠、提取后结余。","单人／多人方案逐人校对金额与保费年期，核对输出表格及图片完整性。")),
    ("核保、签发与理赔", ("依所问范围完整整理健康时间线，不用猜测代替事实。","核对书面核保回复、除外、加费或其他条件，并独立记录。","签发后对照正式文件与原方案，记录差异及实际确认。","按给付种类准备资料，留存收件证明、补件及下次跟进日期。")),
    ("年度回顾及职业实践", ("复核家庭变化、资金用途、现存保障、受益及授权安排。","换保前评估退保损失、保障中断、重核保和旧权益。","核实资格、培训、利益冲突和活动有效期；拒绝用奖励替代客户利益。","对外分享采用虚构例子，移除身份资料与内部材料；按具体错误复盘。")),
]


def show():
    st.subheader("保险企业家成长中心")
    st.caption("从新人到独立顾问，再到团队带教：查公司资源、产品、实务沟通和办理路径。内容今后会逐步完善。")
    query = st.text_input("全库搜索", placeholder="例如：会议室怎么预约、公司信、晋升、分红、直付", key="advisor_search")
    if query.strip():
        search_index(query.strip())
    else:
        mode = st.selectbox("选择想查询的资料", MODES, key="advisor_mode")
        if mode == "成长中心首页":
            home()
        elif mode == "新人实用资源":
            st.info("具体事项按已核对的 PIL 资料库栏目指引查阅；未实际核实的操作与限制也会标明，避免误导。")
            for entry in RESOURCES:
                resource_card(entry)
        elif mode == "客户场景与话术":
            st.info("按客户的实际情况选择，展开查看开场、追问、解释及下一步。")
            for entry in SCENARIOS:
                scenario_card(entry)
        elif mode == "常见客户疑问":
            st.caption("客户常问的问题及参考答法。请先理解客户真实需求，再用自己的话说明。")
            for entry in OBJECTIONS:
                objection_card(entry)
        elif mode == "产品速查":
            st.warning("这里帮助定位关键功能与查阅方向；所列版本示例并非当前正式报价或理赔承诺。销售前须核对最新正式文件。")
            for entry in PRODUCT_REFERENCE:
                product_card(entry)
        elif mode == "业务办理流程":
            st.caption("按具体业务一步步做；不是强制任务或考核。每一步都以客户同意、实际权限、正式确认和安全渠道为前提。")
            for entry in WORKFLOWS:
                workflow_card(entry)
        elif mode == "职业成长与团队":
            st.caption("可按自己当前阶段自由阅读；路线仅供建议，职业资格、晋升及财务计划以当前正式规则为准。")
            for entry in GROWTH:
                growth_card(entry)
        elif mode == "保险知识":
            topic = st.selectbox("知识主题", tuple(KNOWLEDGE), key="advisor_topic")
            for entry in KNOWLEDGE[topic]:
                concept_card(entry)
        elif mode == "服务与交付清单":
            for entry in CHECKLISTS:
                checklist_card(entry)
        else:
            practice()
    st.caption("供获准的顾问日常理解、沟通与查阅，具体保障、费用、条件及办理结果以适用正式文件或专业书面答复为准。请勿在本中心输入客户身份或健康资料。")
