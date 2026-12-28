import streamlit as st

from curriculum import COURSES, ANSWER_INDEX, PRACTICAL, UNIT_OUTCOMES, CAPSTONES

LESSONS = {lesson[0]: (topic, lesson) for topic, group in COURSES.items() for lesson in group}
PATHS = ("家庭与保障", "健康与理赔", "储蓄与投资", "服务与专业")
BREAKS = (0, 2, 5, 9, 12)


def choose(title):
    st.session_state['lesson'] = title
    st.session_state.pop('response', None)


def answer(title, option):
    results = st.session_state['results']
    results[title] = option == LESSONS[title][1][4 + ANSWER_INDEX[title]]
    st.session_state['response'] = option


def index(results):
    query = st.text_input('搜索课程、案例和概念',placeholder='例如　自付额、红利、提取、除外、受益人')
    if query.strip():
        matches = [t for t,(topic,lesson) in LESSONS.items() if query.strip() in topic + ''.join(lesson) + ''.join(PRACTICAL[t])]
        st.caption(f"找到 {len(matches)} 课")
        for title in matches:
            st.button(title,key='find'+title,on_click=choose,args=(title,))
        return
    pending = [t for t in LESSONS if not results.get(t, False)]
    if pending:
        title = pending[0]
        st.button("继续学习 · "+title, key="continue_lesson", on_click=choose, args=(title,), type="primary")
    else:
        st.success("全部课程已答对！可进入综合实战检验能否独立处理完整案例。")
    st.caption("建议按需求分析 → 保险条款 → 现金流与回报 → 方案交付的顺序学习。已有基础可直接搜索主题。")
    for i, col in enumerate(st.columns(2)):
        for unit in range(i,4,2):
            with col.container(border=True):
                topics = list(COURSES)[BREAKS[unit]:BREAKS[unit+1]]
                titles = [l[0] for t in topics for l in COURSES[t]]
                done = sum(results.get(t,False) for t in titles)
                st.caption(f"学习路径  {unit+1:02}    ·    {done} / {len(titles)}")
                st.markdown('#### '+PATHS[unit])
                st.progress(done/len(titles))
                for topic in topics:
                    count = sum(results.get(l[0],False) for l in COURSES[topic])
                    with st.expander(f"{topic}　{count}/{len(COURSES[topic])}"):
                        st.caption(UNIT_OUTCOMES[topic])
                        for title,*_ in COURSES[topic]:
                            tag = '✓' if results.get(title) else '↺' if title in results else '○'
                            st.button(tag+'　'+title,key='start'+title,on_click=choose,args=(title,))


def lesson_page(title):
    topic, (name, body, case, question, first, second, why) = LESSONS[title]
    order = list(LESSONS)
    pos = order.index(title)
    st.button('← 课程目录',on_click=choose,args=(None,))
    st.caption(f"{topic}　/　第 {pos+1} 课")
    st.markdown('### '+name)
    st.caption("学习目标："+UNIT_OUTCOMES[topic])
    st.markdown("**一、原理与判断方法**")
    st.write(body)
    with st.container(border=True):
        st.markdown("**案例推演**")
        st.write(case)
    task, worked = PRACTICAL[title]
    with st.container(border=True):
        st.markdown("**二、实操任务（先自己推演）**")
        st.write(task)
        with st.expander("查看标准做法与演算"):
            st.write(worked)
    st.markdown("**三、知识检验**")
    st.markdown('**'+question+'**')
    for i,option in enumerate((first,second)):
        st.button(('A　','B　')[i]+option,key=f'answer{pos}-{i}',on_click=answer,
                  args=(title,option),use_container_width=True)
    selected = st.session_state.get('response')
    if selected:
        if selected == (first, second)[ANSWER_INDEX[title]]:
            st.success('答对了。'+why)
        else:
            st.warning('再想一步。正确选项：'+(first, second)[ANSWER_INDEX[title]]+'。'+why+' 已加入错题，答对后自动移出。')
    left,right = st.columns(2)
    if pos:
        left.button('上一课',on_click=choose,args=(order[pos-1],))
    if pos+1<len(order):
        right.button('下一课 →',on_click=choose,args=(order[pos+1],))


def practice():
    st.caption("均为虚构情境，金额使用同一单位。修改数字后，观察结果怎样变化。")
    mode=st.selectbox("选择练习",["家庭保障缺口","医疗账单分摊","红利实现比例","提取与结余","汇率变化"])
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
        st.caption("假设债务一次结清，未计通胀与利息。试着把覆盖期增加两年。")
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
        st.caption("练习只比较同一笔非保证金额。实际披露可能按整组保单计算。")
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



def capstones():
    st.subheader("综合实战")
    st.caption("先完整阅读虚构客户情境，逐项判断，然后提交。练习目标是能独立完成顾问交付，而非只记产品卖点。")
    selected = st.selectbox("选择实战情境", [case[0] for case in CAPSTONES], key="learning_case")
    idx = [case[0] for case in CAPSTONES].index(selected)
    _, scenario, questions, objective = CAPSTONES[idx]
    st.write(scenario)
    st.info(objective)
    submissions = st.session_state.setdefault("case_submissions", {})
    with st.form(key=f"case_form_{idx}"):
        choices = [
            st.radio(question, options, index=None, key=f"case_{idx}_{j}")
            for j, (question, options, correct, why) in enumerate(questions)
        ]
        submitted = st.form_submit_button("提交并查看解析")
    if submitted:
        if any(choice is None for choice in choices):
            st.warning("请先完成所有问题。")
        else:
            submissions[idx] = tuple(choices)
    if idx in submissions:
        recorded = submissions[idx]
        score = sum(ans == q[1][q[2]] for ans, q in zip(recorded, questions))
        st.metric("本次实战得分", f"{score} / {len(questions)}")
        for answer, (question, options, correct, why) in zip(recorded, questions):
            if answer == options[correct]:
                st.success("答对："+question+"\n\n"+why)
            else:
                st.warning("待复习："+question+"\n\n正确判断："+options[correct]+"。"+why)
        st.caption("可修改选项并再次提交；只保留本会话最近一次成绩。")
    st.caption(f"已完成 {len(submissions)} / {len(CAPSTONES)} 个综合情境。")


def checklist():
    st.subheader("顾问实务工具箱")
    st.caption("以下是可以照着执行的工作清单。只作学习演练，不在这里填写客户资料。")
    for title, items in CHECKLISTS:
        with st.expander(title):
            for item in items:
                st.markdown("- "+item)


CHECKLISTS = [
    ("初谈及家庭需求", ("确定目标、期限、币种；区分不可延迟与可调整目标。","按事件核对债务、生活费缺口、已有保障与可动用资产，防止重复计算。","检查现金流、未来缴费能力、利率／通胀或收入变化情景；记下未核实事项。","请客户复述核心目标和风险，并约定下一次沟通日期。")),
    ("医疗与重疾说明", ("核对正式条款版本、年龄、性别、吸烟状况、保障期限及基本保额。","按定义、等待／存活／间隔期、组别与上限核查；区分保证与可变保障。","医疗费用逐项核查不合资格费用、项目限额、剩余自付额及共同分担。","明确直付、预授权和最终理赔之间区别；不可把申请等同于获批。")),
    ("储蓄计划及概览检查", ("确认币种、供款人／受保人角色、缴费期及现金流时点。","保证、非保证、可兑现红利与终期权益分开；回报按真实时间计算。","多阶段提款检查年龄口径、次数、相互重叠、提取后结余。","单人／多人方案逐人校对金额与保费年期，核对输出表格及图片完整性。")),
    ("核保、签发与理赔", ("依所问范围完整整理健康时间线，不用猜测代替事实。","核对书面核保回复、除外、加费或其他条件，并独立记录。","签发后对照正式文件与原方案，记录差异及实际确认。","按给付种类准备资料，留存收件证明、补件及下次跟进日期。")),
    ("年度回顾及职业实践", ("复核家庭变化、资金用途、现存保障、受益及授权安排。","换保前评估退保损失、保障中断、重核保和旧权益。","核实资格、培训、利益冲突和活动有效期；拒绝用奖励替代客户利益。","对外分享采用虚构例子，移除身份资料与内部材料；按具体错误复盘。")),
]

def show():
    st.subheader("顾问研习室 · 从知识到交付")
    results = st.session_state.setdefault('results',{})
    mistakes = [t for t,v in results.items() if not v]
    passed = sum(results.values())
    for col,(name,val) in zip(st.columns(3),[("已答对",f"{passed} / {len(LESSONS)}"),("待复习",len(mistakes)),("未练习",len(LESSONS)-len(results))]):
        col.metric(name,val)
    st.progress(passed/len(LESSONS))
    st.caption(f"12 个单元 · {len(LESSONS)} 堂课 · 50 项实操任务 · {len(CAPSTONES)} 个综合情境。学习进度仅保存在当前会话，刷新或断开可能重置。")
    page = st.radio('学习方式',['课程地图','综合实战','错题复习','数字实验室','实务工具箱'],horizontal=True,
                    on_change=choose,args=(None,))
    current = st.session_state.get('lesson')
    if current:
        lesson_page(current)
    elif page=='综合实战':
        capstones()
    elif page=='实务工具箱':
        checklist()
    elif page=='数字实验室':
        practice()
    elif page=='错题复习':
        if not mistakes:
            st.info('暂无错题。可在课程地图中选择一课作答。')
        for title in mistakes:
            st.button('重练 · '+title,on_click=choose,args=(title,))
    else:
        index(results)
    st.caption("仅供学习。案例均为虚构或重写，不提供个案诊断、核保、理赔、法律或税务结论。")
