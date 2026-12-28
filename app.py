from pathlib import Path

import streamlit as st

import estimates
import learning
import reports
import poster
import samples
from uploads import read_health, read_savings


def export(key, product, values, people, source, template, stages=(), html=False, uploaded=()):
    if not st.button("生成概览", key=key, type="primary"):
        return
    try:
        doc = reports.word(template, product, values, people, source, stages)
    except Exception:
        st.error("模板与输入不匹配，请核对金额和年龄。未生成文件。")
        return
    if uploaded:
        samples.save(uploaded, product)
    with st.spinner("正在排版…"):
        try:
            pdf = reports.pdf(doc)
        except Exception:
            pdf = None
            st.error("PDF 转换失败，可先下载 Word，稍后重试。")
    cols = st.columns(3)
    for col, (title, data, ext) in zip(cols, [('Word 版', doc, 'docx'), ('PDF 版', pdf, 'pdf'),
                                            ('A4 PNG', None, 'png')]):
        if ext == 'png':
            try:
                data = poster.render(product, people, doc)
            except Exception:
                st.error("图片生成失败，原版文件仍可下载。")
        if data:
            mime = {'png':'image/png', 'pdf':'application/pdf',
                    'docx':'application/vnd.openxmlformats-officedocument.wordprocessingml.document'}[ext]
            col.download_button(title, data, f"{product}概览-{title}.{ext}", mime,
                                key=key+ext+title, on_click="ignore", use_container_width=True)
    if html and 'f' in values and 'i' in values:
        content = reports.expression(Path("pic.html").read_text(), values)
        st.download_button("原有 HTML 版", content, "概览.html", "text/html", on_click="ignore")


def show_health(product, entries, key, source, uploaded=()):
    values, people = {}, []
    for i, (age, sex, smoke, term, amount, premium, points, extra) in enumerate(entries):
        suffix = str(i) if i else ""
        values.update({k+suffix: val for k, val in zip("abcdefgh",
                       [age, amount/10000 if amount%10000 else amount//10000, term, premium, *points])})
        people.append(dict(label=f"{age} 岁  ·  {sex}  ·  {'吸烟' if smoke else '不吸烟'}  ·  {term} 年缴",
                           term=term, extra=extra, metrics=[("初始保额", amount), ("每年保费", premium), ("累计保费", premium*term)],
                           points=list(zip(estimates.AGES[1:], points))))
    filename = ['one', 'two', 'three', 'four'][len(entries)-1] + ('1' if product=='CIP2' else '2')
    export(key, product, values, people, source, filename+'.docx', uploaded=uploaded)


def show_savings(v, key, source, template='savings1.docx', stages=(), html=False, uploaded=()):
    points = [(age, v[k]) for age, k in zip(estimates.AGES, 'ijklm') if age > v['a'] and v[k] is not None]
    person = dict(label=f"{v['a']} 岁  ·  {v['c']} 年缴  ·  美元保单",
                  metrics=[('每年保费', v['b']), ('累计保费', v['b']*v['c']), (f"不提取 · {points[-1][0]} 岁", points[-1][1])],
                  points=points)
    export(key, 'TRST', v, [person], source, template, stages, html, uploaded)


def health(product):
    st.subheader(reports.NAMES[product])
    st.caption("美元 · 中国内地 · 标准新单 · 单人概览 · 年保费不含征费")
    detail = ("20 年缴可试算 8 万至 20 万美元，超过 10 万的部分按分段费率计算。不同缴费期的红利不能套用。"
              if product=='CIM3' else "20 年缴可按比例试算 8 万至 15 万美元。超过 15 万的折扣起点未确认，保单转换不适用。")
    st.warning(detail + " 限已有同龄、同性别费率。其他年期或区间只查已有年费，吸烟者仅查完全一致的已验证历史样本，不作外推。"
               "8 万至 10 万的对照样本较少。保障按同龄、同缴费期折算，含非保证红利，取整可能有尾差，实际金额可能更低。请按正式建议书核对。")
    left, mid, right = st.columns(3)
    age = left.number_input("投保翌年岁（ANB）", 1, 65, 40, key=product+'age')
    sex = mid.selectbox("性别", ["男","女"], key=product+'sex')
    smoke = right.selectbox("吸烟状态", ["不吸烟","吸烟"], key=product+'smoke')=='吸烟'
    left, right = st.columns(2)
    term = left.selectbox("缴费年期", [10,15,20,25], index=2, key=product+'term')
    amount = right.number_input("初始基本保额（美元）", 1, 100000000, 100000, key=product+'amt')
    extra = st.checkbox("演示前 10 年附加 50% 保障（请按建议书核对）", key=product+'extra', value=True)
    premium, points = estimates.health(product, age, sex, term, amount, smoke, extra)
    if age >= 56 and not extra and not estimates.observed_health(product,age,sex,term,amount,smoke,extra):
        points = [None]*4
    prefix = f"{product}-{age}-{sex}-{term}-{amount}-{smoke}-{extra}"
    override = st.checkbox("按正式建议书修改金额", key=product+'manual')
    if premium is not None and not override and None not in points:
        exact = estimates.observed_health(product,age,sex,term,amount,smoke,extra) is not None or f"{age}-{term}-{sex}-{amount}" in estimates.DATA[product]["rates"]
        st.caption("年保费取自相同条件的历史费率。" if exact else "年保费按相同年龄、性别的历史费率折算，非正式报价。")
    if override or premium is None or None in points:
        st.caption("空白表示没有可靠数据，请照正式建议书输入。已有数字可修改，手填金额不会自动核验。")
        premium = st.number_input("年保费（美元）", 0.01, 100000000.0, premium, key=prefix)
        points = [col.number_input(f"{a} 岁保障（美元）", 0, 10**12, value, key=prefix+str(a))
                  for col,a,value in zip(st.columns(4), estimates.AGES[1:], points)]
    if not premium or not all(points):
        st.info("补全年保费及四个年龄的金额后可生成。")
        return
    st.metric("年保费（美元）", reports.fmt(premium))
    for col, a, value in zip(st.columns(4), estimates.AGES[1:], points):
        col.metric(f"{a} 岁演示", reports.fmt(value))
    show_health(product, [(age,sex,smoke,term,amount,premium,points,extra)], product, None)


def savings():
    st.subheader("信守明天")
    st.caption("美元 · 中国内地 · 5 年缴 · 普通年缴，不含预缴优惠")
    st.warning("历史演示试算，非保证收益。限年缴 5,000–100,000 美元、缴费 5 年。第 6 个保单年度末起可试算提取。版本、红利、限额与取整可能改变结果，正式投保请核对建议书。")
    a,b = st.columns(2)
    age = a.number_input("投保翌年岁（ANB）", 1, 64, 40)
    annual = b.number_input("每年保费（美元）", 1, 10000000, 10000)
    v = dict(a=age,b=annual,c=5)
    base = estimates.savings(age,annual)
    prefix = f"trst-{age}-{annual}-"
    st.markdown("#### 不提取时的退保价值")
    override = st.checkbox("按建议书修改退保价值")
    for col, (target, value) in zip(st.columns(len(base)), base.items()):
        if value is None and not override and 5000 <= annual <= 100000:
            col.caption(f"{target} 岁未覆盖")
            v['ijklm'[estimates.AGES.index(target)]] = None
            continue
        if override or value is None:
            value = col.number_input(f"{target} 岁（美元）",0,10**12,value,key=prefix+str(target))
        else:
            col.metric(f"{target} 岁", reports.fmt(value))
        v['ijklm'[estimates.AGES.index(target)]] = value
    stages = []
    mode = st.radio("提取安排", ["不提取","连续提取","分阶段提取"], index=1, horizontal=True)
    source = "不提取金额为历史估算或手填"
    if mode != "不提取":
        st.caption("提取在保单年度末发生，起止年龄都算在内。各项均以美元计。")
        with st.expander("试算依据和适用范围"):
            st.write("模型先从归原红利扣款，不足时减少名义金额。历史样本按每年 1.5% 模拟归原红利，按 6.5% 限制演示现金流，并保留至少 5,000 美元名义金额。名义金额不等于退保价值。")
            st.write("反推按每年相同金额、末次提取后保留指定余额计算。历史主要覆盖第 6–29 年开始的长期提取。它不是官方最高额度，也不保证可以持续领取。分阶段、短期及很晚开始的方案验证较少。")
        continuous = mode == '连续提取'
        periods = []
        auto = False
        if continuous:
            method = st.radio("提取金额", ["自动反推","指定每年金额"], horizontal=True)
            x,y = st.columns(2)
            start = x.number_input("起始年龄", age+1, 101, max(age+6,61))
            end = y.number_input("结束年龄", start, 101, max(start,90))
            auto = method == "自动反推"
            if auto:
                reserve = st.number_input("末次提取后希望至少保留（美元）",0,10**12,0,
                                          help="填 0 仅取消额外的留存要求，仍受模型约束。")
                cash = estimates.level_draw(age,annual,start,end,reserve)
                if not cash:
                    st.warning("在当前范围内无法反推。请检查提取年期、年缴金额和留存要求，或改用指定金额。")
                    return
            else:
                cash = st.number_input("每年提取（美元）",1,10**9,None)
                if cash is None:
                    return
            periods.append((start,end,cash))
            v.update(d=start,e=end,f=cash,s=end)
        else:
            st.warning("分阶段提取为探索性试算，样本少。单次提取填相同的起止年龄。")
            count = st.radio("阶段数", [2,3],horizontal=True)
            auto = st.checkbox("固定前面各阶段，自动反推最后阶段的年提取额")
            if auto:
                reserve = st.number_input("最后阶段结束后希望保留（美元）",0,10**12,0)
            for i in range(count):
                x,y,z = st.columns(3)
                start = x.number_input(f"阶段 {i+1} 开始年龄",age+1,101,None)
                end = y.number_input(f"阶段 {i+1} 结束年龄",age+1,101,None)
                if auto and i==count-1:
                    cash = None
                    if start and end and not any(None in row for row in periods):
                        cash = estimates.level_draw(age,annual,start,end,reserve,earlier=periods)
                        if not cash:
                            st.warning("无法反推，请检查阶段是否重叠，或调整前期提取与留存要求。")
                            return
                        z.metric("末段每年提取", reports.fmt(cash))
                else:
                    cash = z.number_input(f"阶段 {i+1} 每年提取",1,10**9,None)
                periods.append((start,end,cash))
            if any(None in row for row in periods):
                st.info("请填完各阶段的提取安排。")
                return
            if any(a>b or (i and a<=periods[i-1][1]) for i,(a,b,_) in enumerate(periods)):
                st.error("请按时间顺序填写，阶段不能重叠。")
                return
        end = periods[-1][1]
        result = estimates.project(age,annual,periods)
        if periods[0][0]-age>29:
            st.warning("开始年份超过主要样本范围，结果仅供探索。")
        if not result:
            st.warning("超出样本范围或触及余额限制。请减少提取、推迟开始，或按正式建议书填写两个余额。")
        manual = not result or st.checkbox("改用建议书中的提取后余额")
        if manual:
            x,y = st.columns(2)
            ident = f"{prefix}{periods}"
            g = x.number_input(f"{end} 岁提取后余额",0,10**12,None,key=ident+'g')
            h = g if end==101 else y.number_input("101 岁退保价值",0,10**12,None,key=ident+'h')
            if g is None or h is None:
                return
            source = "提取后余额为手填，其他金额为估算或手填"
        else:
            g,h = result
            source = ("等额提取" if continuous else "分阶段提取（样本有限）") + "按历史模型试算，非官方额度"
            if override:
                source += "，不提取金额含手填"
        if auto:
            source = ("末段反推" if not continuous else "自动反推") + "，领取额微调可显著改变余额。" + source
            st.warning("反推结果接近模型边界，不是保证领取额。即使每年只差几美元，远期余额也可能相差数万。")
        total = sum((b-a+1)*n for a,b,n in periods)
        x,y=st.columns(2)
        x.metric("每年提取" if continuous else "提取阶段数", reports.fmt(cash) if continuous else len(periods))
        y.metric("累计提取", reports.fmt(total))
        x,y=st.columns(2)
        x.metric(f"{end} 岁提取后余额",reports.fmt(g))
        y.metric("101 岁退保价值",reports.fmt(h))
        if not manual and cash>10:
            lower = estimates.project(age,annual,[*periods[:-1],(start,end,cash-10)])
            if lower:
                st.info(f"{'每年' if continuous else '最后阶段每年'}少提 10 美元，{end} 岁余额约 {lower[0]:,} 美元，101 岁约 {lower[1]:,} 美元。")
        if continuous:
            v.update(g=g,h=h)
        else:
            stages = reports.stage_lines(periods, end, g, h)
    if None in v.values() and (override or not 5000 <= annual <= 100000):
        st.info("请根据建议书补全空白金额。")
        return
    show_savings(v,'TRST',source,stages=stages)


def upload():
    st.warning("新产品推出后，请立即通知开发者更新计划书解析。生成概览时，仅将已核对的匿名计划书数值录入样本库，不保存原始PDF或身份资料。")
    choice = st.selectbox("原模板", ["储蓄险","储蓄险添加","一人重疾险","二人重疾险","三人重疾险","四人重疾险"])
    source = "由上传文件整理，请核对原件"
    try:
        if "储蓄" in choice:
            st.caption("从正文读取金额和提取年度，无需按固定格式改名。")
            file = st.file_uploader("主计划书 PDF",type="pdf")
            extra = st.file_uploader("分阶段提取 PDF（可选）",type="pdf")
            st.caption("第二份适用于同年龄、同缴费期和同年缴金额的另一套提取方案。")
            if file:
                v, stages = read_savings(file, extra)
                show_savings(v,'upload',source,'savings2.docx' if '添加' in choice else 'savings1.docx',
                             stages, html=True, uploaded=[file]+([extra] if extra else []))
        else:
            product = st.radio("产品",['CIP2','CIM3'],format_func=reports.NAMES.get,horizontal=True)
            files = [st.file_uploader(f"第 {i+1} 份计划书",type="pdf") for i in range("一二三四".index(choice[0])+1)]
            if all(files):
                show_health(product, [read_health(f,product) for f in files], 'upload',source,uploaded=files)
    except Exception:
        st.error("未能核对产品、提取时段或关键金额。请检查是否为匹配的美元建议书，或改用手填。")


st.set_page_config(page_title="保险计划书工具", layout="centered")
st.title("保险计划书工具")
tabs = st.tabs(["上传计划书", "储蓄险", "单次保", "多次保", "顾问学习"])
with tabs[0]:
    upload()
with tabs[1]:
    savings()
for tab, code in zip(tabs[2:4], ("CIP2","CIM3")):
    with tab:
        health(code)
with tabs[4]:
    learning.show()
