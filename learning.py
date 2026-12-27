import streamlit as st

from curriculum import COURSES

LESSONS = {lesson[0]: (topic, lesson) for topic, group in COURSES.items() for lesson in group}
PATHS = ("家庭与保障", "健康与理赔", "储蓄与投资", "服务与专业")
BREAKS = (0, 2, 5, 9, 12)


def choose(title):
    st.session_state['lesson'] = title
    st.session_state.pop('response', None)


def answer(title, option):
    results = st.session_state['results']
    results[title] = option == LESSONS[title][1][4]
    st.session_state['response'] = option


def index(results):
    query = st.text_input('搜索课程、案例和概念',placeholder='例如　自付额、红利、提取、除外、受益人')
    if query.strip():
        matches = [t for t,(topic,lesson) in LESSONS.items() if query.strip() in topic + ''.join(lesson)]
        st.caption(f"找到 {len(matches)} 课")
        for title in matches:
            st.button(title,key='find'+title,on_click=choose,args=(title,))
        return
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
    st.write(body)
    with st.container(border=True):
        st.markdown("**案例推演**")
        st.write(case)
    st.markdown('**'+question+'**')
    for i,option in enumerate((first,second)):
        st.button(('A　','B　')[i]+option,key=f'answer{pos}-{i}',on_click=answer,
                  args=(title,option),use_container_width=True)
    selected = st.session_state.get('response')
    if selected:
        if selected==first:
            st.success('答对了。'+why)
        else:
            st.warning('再想一步。'+why+' 已加入错题，答对后自动移出。')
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


def show():
    st.subheader("顾问研习室")
    results = st.session_state.setdefault('results',{})
    mistakes = [t for t,v in results.items() if not v]
    passed = sum(results.values())
    for col,(name,val) in zip(st.columns(3),[("已答对",f"{passed} / {len(LESSONS)}"),("待复习",len(mistakes)),("未练习",len(LESSONS)-len(results))]):
        col.metric(name,val)
    st.progress(passed/len(LESSONS))
    st.caption("12 个单元 · 每课含案例、练习与解析。进度保存在当前会话，刷新或断开可能重置。")
    page = st.radio('学习方式',['课程地图','错题复习','数字实验室'],horizontal=True,
                    on_change=choose,args=(None,))
    current = st.session_state.get('lesson')
    if current:
        lesson_page(current)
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
