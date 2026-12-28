import streamlit as st

from curriculum import KNOWLEDGE, SCENARIOS, OBJECTIONS, PRODUCT_REFERENCE

MODES = ("客户场景与话术", "常见客户疑问", "产品速查", "保险知识", "服务与交付清单", "参考计算器")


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


def match(entry, query):
    haystack = flatten(entry).casefold()
    return all(term.casefold() in haystack for term in query.split())


def preview(entry, query):
    # Display a short, meaningful excerpt near the first matching text; no raw HTML.
    terms = query.casefold().split()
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
    ]
    groups += [(topic, entries, concept_card) for topic, entries in KNOWLEDGE.items()]
    groups += [("服务与交付清单", CHECKLISTS, checklist_card)]
    found = [(title, [e for e in entries if match((title,e), query)], card) for title,entries,card in groups]
    count = sum(len(entries) for _, entries, _ in found)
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
        st.info("没有命中。可以试试较短的关键词，例如：红利、自付、病房、提取、赔付、受益人。")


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
    st.subheader("顾问随手查")
    st.caption("客户问什么就查什么：查产品、找沟通说法、核对条款与服务流程。内容今后会逐步完善。")
    query = st.text_input("全库搜索", placeholder="例如：自付额、分红实现率、换保、理赔", key="advisor_search")
    if query.strip():
        search_index(query.strip())
    else:
        mode = st.selectbox("选择想查询的资料", MODES, key="advisor_mode")
        if mode == MODES[0]:
            st.info("按客户的实际情况选择，展开查看开场、追问、解释及下一步。")
            for entry in SCENARIOS:
                scenario_card(entry)
        elif mode == MODES[1]:
            st.caption("客户常问的问题及参考答法。请先理解客户真实需求，再用自己的话说明。")
            for entry in OBJECTIONS:
                objection_card(entry)
        elif mode == MODES[2]:
            st.warning("这里帮助定位关键功能与查阅方向；所列版本示例并非当前正式报价或理赔承诺。销售前须核对最新正式文件。")
            for entry in PRODUCT_REFERENCE:
                product_card(entry)
        elif mode == MODES[3]:
            topic = st.selectbox("知识主题", tuple(KNOWLEDGE), key="advisor_topic")
            for entry in KNOWLEDGE[topic]:
                concept_card(entry)
        elif mode == MODES[4]:
            for entry in CHECKLISTS:
                checklist_card(entry)
        else:
            practice()
    st.caption("仅供顾问理解、沟通与查阅。具体保障、费用、条件及办理结果以适用正式文件或专业书面答复为准。")
