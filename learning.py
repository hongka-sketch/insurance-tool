import re
from html import escape

import streamlit as st

from curriculum import KNOWLEDGE, SCENARIOS, OBJECTIONS, PRODUCT_REFERENCE
from growth_resources import RESOURCES, GROWTH, WORKFLOWS
from enterprise_plans import PLANS, T121_TABLE, U165_TABLE, PROMOTION, PROMOTION_DETAIL, METRIC_GUIDE

MODES = ("成长中心首页", "新人实用资源", "客户场景与话术", "常见客户疑问", "产品速查", "业务办理流程", "职业成长与团队", "财务计划与晋升", "保险知识", "服务与交付清单", "参考计算器")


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
               "怎么晋升": "晋升", "如何晋升": "晋升", "怎么做保险": "新人", "招募计划": "财务计划", "怎样晋升": "晋升", "如何招募": "招募",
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
            item = flatten(item)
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
        ("财务计划", PLANS, plan_card),
        ("晋升实务", PROMOTION_DETAIL, promotion_detail_card),
        ("业务指标词典", METRIC_GUIDE, metric_card),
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


def badge(text, kind=""):
    return f'<span class="el-tag {kind}">{escape(text)}</span>'


ENTERPRISE_CSS = """
<style>
.el-hero {border-radius:20px; padding:1.35rem 1.45rem; color:#fff;
background:linear-gradient(135deg,#0b2538 0%,#174a57 58%,#126c62 100%);
box-shadow:0 12px 30px rgba(14,46,62,.17); margin:0.25rem 0 1rem; }
.el-hero h2 {margin:0.35rem 0 .4rem; color:#fff !important;font-size:1.8rem;font-weight:800;line-height:1.25;}
.el-hero p {margin:.25rem 0; color:#e0f2ee;font-size:.92rem;line-height:1.55;}
.el-overline {font-size:.7rem;letter-spacing:.12em;font-weight:750;color:#a9d9ce;}
.el-tag {display:inline-block;border-radius:999px;padding:3px 10px;background:#e7f4f0;color:#145e54;font-size:.72rem;font-weight:700;margin:.1rem .2rem .35rem 0;}
.el-tag.amber {background:#fff2d6;color:#835009;}
.el-strip {display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:.65rem 0 .1rem;}
.el-strip > div {background:rgba(255,255,255,.12);padding:.55rem .7rem;border-radius:12px;border:1px solid rgba(255,255,255,.15);}
.el-strip strong {display:block;color:#fff;font-size:1.14rem;line-height:1.15;}
.el-strip small {display:block;font-size:.72rem;color:#e0f2ee;margin-top:3px;}
.el-card {margin:.15rem 0 .4rem;line-height:1.55;}
.el-card h3 {font-size:1.12rem;line-height:1.45;margin:.1rem 0 .3rem;font-weight:750;}
.el-card p {font-size:.93rem;line-height:1.6;margin:.25rem 0 .5rem;}
.el-route {display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:5px;margin:.55rem 0 .1rem;}
.el-route>div {display:flex;align-items:center;gap:5px;background:rgba(229,255,247,.12);border-radius:9px;padding:.36rem .4rem;min-width:0;border:1px solid rgba(255,255,255,.12);}
.el-route b {font-size:.72rem;line-height:1.1;color:#a1dfd4;display:inline-flex;flex-shrink:0;align-items:center;justify-content:center;border-radius:50%;width:1.12rem;height:1.12rem;background:rgba(0,0,0,.18);}
.el-route span{font-size:.76rem;line-height:1.15;color:#fff;font-weight:700;word-break:break-word}
.el-kpi {display:grid;grid-template-columns:repeat(auto-fit,minmax(104px,1fr));gap:8px;margin:.35rem 0 .8rem;}
.el-kpi > div {border:1px solid #badbd5;border-radius:12px;padding:.7rem;background:#edf8f4;color:#144d46;min-width:0;}
.el-kpi strong {display:block;font-size:1.06rem;line-height:1.35;word-break:break-word;}
.el-kpi small {display:block;margin-top:4px;font-size:.74rem;line-height:1.3;color:#396e64;}
.el-timeline {border-left:2px solid #67a69a;margin:.7rem 0 .7rem .5rem;padding-left:1rem;}
.el-step {position:relative;margin:.4rem 0 .95rem;line-height:1.55;font-size:.88rem;}
.el-step:before {content:'';position:absolute;left:-1.35rem;top:.35rem;width:9px;height:9px;border-radius:50%;background:#1a8875;border:2px solid #eaf7f3;}
.el-step strong {display:block;color:#1b8271;margin-bottom:3px;font-size:.95rem;}
.el-next {border-left:3px solid #2b9b85;background:#e9f7f2;padding:.5rem .7rem;color:#184e45;border-radius:0 9px 9px 0;font-size:.84rem;line-height:1.6;margin:.5rem 0;}
.el-nav {border-radius:12px;padding:.4rem .1rem 0;}
.el-nav h4 {font-size:1rem;margin:.1rem 0 .35rem;line-height:1.4;}
.el-nav p {font-size:.82rem;margin:0;line-height:1.5;}
@media(max-width:600px){.el-route{grid-template-columns:repeat(2,minmax(0,1fr));gap:4px;margin:.45rem 0 .1rem}.el-route>div{padding:.27rem .34rem}.el-route span{font-size:.69rem}.el-route b{width:.98rem;height:.98rem;font-size:.66rem}.el-hero{padding:.85rem .95rem;margin:0 0 .5rem}.el-hero h2{font-size:1.44rem;}.el-strip{gap:5px}.el-strip>div{padding:.38rem .45rem}.el-strip strong{font-size:.98rem}.el-strip small{font-size:.68rem}.el-kpi{gap:5px}.el-kpi strong{font-size:.94rem}.el-kpi>div{padding:.55rem}}
</style>
"""


def hero():
    total = len(RESOURCES)+len(WORKFLOWS)+len(PLANS)+len(GROWTH)+len(SCENARIOS)+len(OBJECTIONS)+len(PRODUCT_REFERENCE)+sum(map(len, KNOWLEDGE.values()))+len(PROMOTION_DETAIL)+len(METRIC_GUIDE)
    st.html(ENTERPRISE_CSS + f"""
    <div class="el-hero">
      <div class="el-overline">保险企业家成长中心 · 顾问专属</div>
      <h2>从保险创业者到保险企业家</h2>
      <p>用能力与服务创造机会，按阶段自由成长。</p>
      <div class="el-route" aria-label="四阶段成长路线"><div><b>1</b><span>个人专业</span></div><div><b>2</b><span>可重复展业</span></div><div><b>3</b><span>带教伙伴</span></div><div><b>4</b><span>建立团队</span></div></div>
      <div class="el-strip"><div><strong>{total}+</strong><small>可随时查询的知识</small></div><div><strong>{len(PLANS)}</strong><small>财务发展计划</small></div><div><strong>{len(PROMOTION)}</strong><small>管理晋升阶段</small></div></div>
    </div>
    """)


def kpis(metrics):
    body = "".join(f'<div><strong>{escape(a)}</strong><small>{escape(b)}</small></div>' for a,b in metrics)
    st.html(f'<div class="el-kpi">{body}</div>')


def timeline(stages):
    body = "".join(f'<div class="el-step"><strong>{escape(title)}</strong>{escape(detail)}</div>' for title,detail in stages)
    st.html(f'<div class="el-timeline">{body}</div>')


def next_box(text):
    st.html(f'<div class="el-next"><strong>下一步：</strong>{escape(text)}</div>')


def card_head(kind,title,description):
    st.html(f'<div class="el-card">{badge(kind)}<h3>{escape(title)}</h3><p>{escape(description)}</p></div>')


def plan_details(entry):
    title,tags,source,suitable,metrics,stages,conditions,risks,verify=entry
    kpis(metrics)
    st.caption("依据："+source)
    st.markdown("**如何推进**")
    timeline(stages)
    st.markdown("**关键门槛与发放逻辑**")
    bullets(conditions)
    if "T121" in title:
        st.caption("2026-04条文两个对数期均为下表；净销售额、H&P、花红单位：万港元。")
        st.table([{"级别":level,"净销售额":sales,"H&P":hp,"净保单":no,"花红基数":amount} for level,sales,hp,no,amount in T121_TABLE])
    elif "U165" in title:
        st.caption("2026-04启用版本手册对数例；金额为港元。以下为条件达到的计划数值，并非确定收入。")
        st.table([{"月预支":mf,"18月预支":total,"1–12月NSC":a,"13–18月NSC":b,"1–24月NSC":c,"PB":pb,"合计":grand} for mf,total,a,b,c,pb,grand in U165_TABLE])
    st.markdown("**财务责任与不能忽略的条件**")
    bullets(risks)
    next_box(verify)


def plan_card(entry):
    with st.expander(entry[0]):
        st.caption(entry[1])
        st.write(entry[3])
        plan_details(entry)


def promotion_detail_card(entry):
    title, focus, detail, risk=entry
    with st.expander(title):
        st.caption(focus)
        paragraphs("2026版条文中需要核对", detail)
        paragraphs("风险与如何落实", risk)


def metric_card(entry):
    title, detail=entry
    with st.expander(title):
        st.write(detail)


def enterprise_page():
    st.markdown("### 找到适合自己的发展计划")
    st.caption("下列为已核对版本的内部参考；财务款项及花红存在适用条件及可能返还责任，不代表固定薪酬。实际以当前签署条文与书面审核为准。")
    for i in range(0,len(PLANS),2):
        cols=st.columns(2)
        for col,entry in zip(cols,PLANS[i:i+2]):
            with col.container(border=True):
                card_head("财务计划",entry[0],entry[3])
                # Two concise metrics and one expandable detail keep the comparison scan-friendly.
                kpis(entry[4][:2])
                plan_card(entry)
    st.markdown("### 管理晋升路线")
    st.caption("据2026年5月所阅代理条款第二部分（H1.4及F2.2）；数字为港元净销售额，正式期间、维持职级、培训及资格需以实际适用条文复核。")
    for title, sales, people, persistency in PROMOTION:
        with st.container(border=True):
            card_head("管理职级",title,sales)
            kpis(((people,"合资格人数／个人净保单要求"),(persistency,"续保条件")))
    for entry in PROMOTION_DETAIL:
        promotion_detail_card(entry)
    st.markdown("### 对数指标辞典")
    for entry in METRIC_GUIDE:
        metric_card(entry)


FEED_GROUPS = (
 ("职业与计划", PLANS, plan_card),
 ("公司资源", RESOURCES, resource_card),
 ("实际业务", WORKFLOWS, workflow_card),
 ("成长与团队", GROWTH, growth_card),
 ("客户沟通", SCENARIOS, scenario_card),
 ("常见异议", OBJECTIONS, objection_card),
 ("产品知识", PRODUCT_REFERENCE, product_card),
 ("晋升细则", PROMOTION_DETAIL, promotion_detail_card),
 ("业务指标", METRIC_GUIDE, metric_card),
)


def feed_entries(topic="全部主题"):
    # Interleave themes in all-topic mode, then append deeper insurance knowledge.
    groups=[(cat,entries,renderer) for cat,entries,renderer in FEED_GROUPS if topic in ("全部主题",cat)]
    if topic in ("全部主题","基础保险知识"):
        groups.append(("基础保险知识", [entry for group in KNOWLEDGE.values() for entry in group], concept_card))
    ordered=[]
    for i in range(max((len(entries) for _,entries,_ in groups),default=0)):
        ordered.extend((cat,entries[i],renderer) for cat,entries,renderer in groups if i<len(entries))
    return ordered


def feed_summary(category, entry):
    if category=="职业与计划": return entry[3], entry[8], entry[4][:2]
    if category=="公司资源": return entry[2], entry[5], ()
    if category=="实际业务": return entry[2][0], entry[3], ()
    if category=="成长与团队": return entry[2][0], entry[4], ()
    if category=="客户沟通": return entry[2], entry[5], ()
    if category=="常见异议": return entry[2], entry[3], ()
    if category=="产品知识": return entry[2], entry[4][0], ()
    if category=="晋升细则": return entry[2], entry[3], ()
    if category=="业务指标": return entry[1], "涉及实际对数时查看当前正式报表与适用条文。", ()
    return entry[1], entry[3], ()


def change_topic():
    st.session_state["advisor_feed_count"]=8


def more_cards(total):
    st.session_state["advisor_feed_count"]=min(total,st.session_state.get("advisor_feed_count",8)+8)


def knowledge_feed():
    st.markdown("### 每次读懂一个真实问题")
    st.caption("下滑查阅 · 可筛选主题 · 不考试、不打卡")
    topic=st.selectbox("知识卡主题",("全部主题",)+tuple(c for c,_,_ in FEED_GROUPS)+("基础保险知识",),key="advisor_feed_topic",on_change=change_topic,label_visibility="collapsed")
    entries=feed_entries(topic)
    shown=min(len(entries),st.session_state.get("advisor_feed_count",8))
    st.caption(f"已展示 {shown} / {len(entries)} 张；读完本批可主动加载更多。")
    for i,(category,entry,renderer) in enumerate(entries[:shown]):
        summary,following,metrics=feed_summary(category,entry)
        with st.container(border=True):
            card_head(f"{i+1:02d} · {category}",entry[0],summary)
            if metrics: kpis(metrics)
            next_box(following)
            renderer(entry)
    if shown<len(entries):
        st.button("继续加载下一批知识",key="advisor_feed_more",on_click=more_cards,args=(len(entries),),use_container_width=True)
    else:
        st.caption("本主题已展示完毕。可切换主题、搜索或回到其他入口。")


def home():
    knowledge_feed()
    st.markdown("### 快捷入口")
    entries=[
        ("新人快速上手","会议室、名片、证明与获授权资源。","新人实用资源"),
        ("产品与客户沟通","三款产品、其他产品和真实客户异议。","产品速查"),
        ("从面谈到售后","需求、投保、核保、签发、理赔。","业务办理流程"),
        ("团队和晋升","顾问成长、合资格人数、带教、管理。","财务计划与晋升"),
    ]
    cols=st.columns(2)
    for i,(title,detail,mode) in enumerate(entries):
        with cols[i%2].container(border=True):
            st.html(f'<div class="el-nav"><h4>{escape(title)}</h4><p>{escape(detail)}</p></div>')
            # Preserve the prior shortcut key for each feature.
            st.button("打开 "+title,key=f"advisor_home_{i}",on_click=go_to,args=(mode,),use_container_width=True)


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
    hero()
    query = st.text_input("全库搜索", placeholder="例如：会议室怎么预约、公司信、晋升、分红、直付", key="advisor_search")
    if query.strip():
        search_index(query.strip())
    else:
        mode = st.selectbox("选择想查询的资料", MODES, key="advisor_mode",label_visibility="collapsed")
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
        elif mode == "财务计划与晋升":
            enterprise_page()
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
