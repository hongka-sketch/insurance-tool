from pathlib import Path

import streamlit as st

import estimates
import learning
import reports
from uploads import read_health, read_savings


def export(key, product, values, people, source, template, stages=(), html=False):
    if not st.button("生成概览", key=key, type="primary"):
        return
    try:
        doc = reports.word(template, product, values, people, source, stages)
    except Exception:
        st.error("模板与输入不匹配，请核对金额和年龄。未生成文件。")
        return
    with st.spinner("正在排版…"):
        try:
            pdf = reports.pdf(doc)
        except Exception:
            pdf = None
            st.error("PDF 转换失败，可先下载 Word，稍后重试。")
    cols = st.columns(3)
    for col, (title, data, ext) in zip(cols, [('Word 版', doc, 'docx'), ('PDF 版', pdf, 'pdf'),
                                            ('美化版 PDF', None, 'pdf')]):
        if title == '美化版 PDF' and pdf:
            try:
                data = reports.beautiful(product, people, source, pdf)
            except Exception:
                st.error("图表页生成失败，原版文件仍可下载。")
        if data:
            mime = 'application/pdf' if ext == 'pdf' else 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
            col.download_button(title, data, f"{product}概览-{title}.{ext}", mime,
                                key=key+ext+title, on_click="ignore", use_container_width=True)
    if html and 'f' in values and 'i' in values:
        content = reports.expression(Path("pic.html").read_text(), values)
        st.download_button("原有 HTML 版", content, "概览.html", "text/html", on_click="ignore")


def show_health(product, entries, key, source):
    values, people = {}, []
    for i, (age, sex, smoke, term, amount, premium, points, extra) in enumerate(entries):
        suffix = str(i) if i else ""
        values.update({k+suffix: val for k, val in zip("abcdefgh",
                       [age, amount/10000 if amount%10000 else amount//10000, term, premium, *points])})
        people.append(dict(label=f"{age} 岁  ·  {sex}  ·  {'吸烟' if smoke else '不吸烟'}  ·  {term} 年缴",
                           term=term, extra=extra, metrics=[("初始保额", amount), ("每年保费", premium), ("累计保费", premium*term)],
                           points=list(zip(estimates.AGES[1:], points)), heading="保障说明",
                           notes=[f"前 10 个保单年度额外保障 {reports.fmt(amount/2)} 美元。" if extra else "未含额外保障。",
                                  "不同理赔项目的适用条件和赔付次数请查阅条款。"]))
    filename = ['one', 'two', 'three', 'four'][len(entries)-1] + ('1' if product=='CIP2' else '2')
    export(key, product, values, people, source, filename+'.docx')


def show_savings(v, key, source, template='savings1.docx', stages=(), html=False):
    points = [(age, v[k]) for age, k in zip(estimates.AGES, 'ijklm') if age > v['a']]
    person = dict(label=f"{v['a']} 岁  ·  {v['c']} 年缴  ·  美元保单",
                  metrics=[('每年保费', v['b']), ('累计保费', v['b']*v['c']), (f"{points[-1][0]} 岁演示", points[-1][1])],
                  points=points, heading="连续提取方案" if 'f' in v else "不提取方案",
                  notes=reports.cash_lines(v) if 'f' in v else ["各年龄的退保金额包含非保证红利。", "提前退保可能低于累计缴费。"])
    if stages and 'f' not in v:
        person.update(heading="分阶段提取",notes=[stages[-1], "各阶段安排见附页。"])
    export(key, 'TRST', v, [person], source, template, stages, html)


def health(product):
    st.subheader(reports.NAMES[product])
    st.caption("美元 · 中国内地 · 标准新单 · 单人概览 · 年保费不含征费")
    detail = ("20 年供、10 万至 20 万美元之间，部分年费按固定项推算。缴费期会影响演示金额。"
              if product=='CIM3' else "年费只按已覆盖的保额查表，20 万美元附近可能有费率变化。保单转换不适用。")
    st.warning(detail + " 保障金额按同龄、同缴费期比例估算，含非保证红利，可能与最新建议书不同。吸烟、未覆盖组合请手填。")
    left, mid, right = st.columns(3)
    age = left.number_input("投保翌年岁（ANB）", 1, 65, 40, key=product+'age')
    sex = mid.selectbox("性别", ["男","女"], key=product+'sex')
    smoke = right.selectbox("吸烟状态", ["不吸烟","吸烟"], key=product+'smoke')=='吸烟'
    left, right = st.columns(2)
    term = left.selectbox("缴费年期", [10,15,20,25], index=2, key=product+'term')
    amount = right.number_input("初始基本保额（美元）", 1, 100000000, 100000, key=product+'amt')
    extra = st.checkbox("演示前 10 年附加 50% 保障（请按建议书核对）", key=product+'extra', value=True)
    premium, points = estimates.health(product, age, sex, term, amount, smoke)
    if age >= 56 and not extra:
        points = [None]*4
    prefix = f"{product}-{age}-{sex}-{term}-{amount}-{smoke}-{extra}"
    override = st.checkbox("按正式建议书修改金额", key=product+'manual')
    manual = override or premium is None or None in points
    if manual:
        st.caption("空白表示没有可靠数据，请照正式建议书输入。已有数字可修改。")
        premium = st.number_input("年保费（美元）", 0.01, 100000000.0, premium, key=prefix)
        points = [col.number_input(f"{a} 岁保障（美元）", 0, 10**12, value, key=prefix+str(a))
                  for col,a,value in zip(st.columns(4), estimates.AGES[1:], points)]
    if not premium or not all(points):
        st.info("补全年保费及四个年龄的金额后可生成。")
        return
    st.metric("年保费（美元）", reports.fmt(premium))
    for col, a, value in zip(st.columns(4), estimates.AGES[1:], points):
        col.metric(f"{a} 岁演示", reports.fmt(value))
    show_health(product, [(age,sex,smoke,term,amount,premium,points,extra)], product,
                "含手填数据，请核对演示金额" if manual else "历史样本估算，非正式报价")


def savings():
    st.subheader("信守明天")
    st.caption("美元 · 中国内地 · 5 年缴 · 普通年缴，不含预缴优惠")
    st.warning("只估算不提取时的退保价值。年缴 5,000 至 100,000 美元内，部分年度可按历史系数计算。版本、红利和取整均会影响结果。提取后余额须手填，不计算最高可提取额。")
    a,b = st.columns(2)
    age = a.number_input("投保翌年岁（ANB）", 1, 64, 40)
    annual = b.number_input("每年保费（美元）", 1, 10000000, 10000)
    v = dict(a=age,b=annual,c=5)
    base = estimates.savings(age,annual)
    prefix = f"trst-{age}-{annual}-"
    st.markdown("#### 不提取时的退保价值")
    override = st.checkbox("按建议书修改退保价值")
    for col, (target, value) in zip(st.columns(len(base)), base.items()):
        if override or value is None:
            value = col.number_input(f"{target} 岁（美元）",0,10**12,value,key=prefix+str(target))
        else:
            col.metric(f"{target} 岁", reports.fmt(value))
        v['ijklm'[estimates.AGES.index(target)]] = value
    stages = []
    mode = st.radio("提取安排", ["不提取","连续提取","分阶段提取"], horizontal=True)
    if mode == '连续提取':
        st.caption("请按同一份正式提取演示填写，起止年龄均计入。")
        x,y,z = st.columns(3)
        start = x.number_input("起始年龄", age+1, 100, max(age+1,61))
        end = y.number_input("结束年龄", start, 100, max(start,90))
        cash = z.number_input("每年提取（美元）",1,10**9,None)
        x,y = st.columns(2)
        schedule = f"{prefix}{start}-{end}-{cash}"
        v.update(d=start,e=end,f=cash,s=end,
                 g=x.number_input(f"{end} 岁提取后余额",0,10**12,None,key=schedule+'g'),
                 h=y.number_input("101 岁退保价值",0,10**12,None,key=schedule+'h'))
    if mode == '分阶段提取':
        st.caption("按同一份建议书填写 2 至 3 个不重叠的阶段，单次提取填相同的起止年龄。")
        periods = []
        for i in range(st.radio("阶段数", [2,3],horizontal=True)):
            x,y,z = st.columns(3)
            start = x.number_input(f"阶段 {i+1} 开始年龄",age+1,100,None)
            end = y.number_input(f"阶段 {i+1} 结束年龄",age+1,100,None)
            cash = z.number_input(f"阶段 {i+1} 每年提取",1,10**9,None)
            periods.append((start,end,cash))
        if any(None in row for row in periods):
            st.info("请填完各阶段的提取安排。")
            return
        if any(a>b or (i and a<=periods[i-1][1]) for i,(a,b,_) in enumerate(periods)):
            st.error("请按时间顺序填写，阶段不能重叠。")
            return
        end = periods[-1][1]
        x,y = st.columns(2)
        g = x.number_input(f"{end} 岁提取后余额",0,10**12,None,key=f"{prefix}{periods}g")
        h = y.number_input("101 岁退保价值",0,10**12,None,key=f"{prefix}{periods}h")
        if g is None or h is None:
            st.info("请补全两个提取后余额。")
            return
        stages = reports.stage_lines(periods, end, g, h)
    if None in v.values():
        st.info("请根据建议书补全空白金额。")
        return
    source = "不提取金额为历史估算或手填" + ("，提取方案及余额为手填" if 'f' in v or stages else "")
    show_savings(v,'TRST',source,stages=stages)


def upload():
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
                             stages, html=True)
        else:
            product = st.radio("产品",['CIP2','CIM3'],format_func=reports.NAMES.get,horizontal=True)
            files = [st.file_uploader(f"第 {i+1} 份计划书",type="pdf") for i in range("一二三四".index(choice[0])+1)]
            if all(files):
                show_health(product, [read_health(f,product) for f in files], 'upload',source)
    except Exception:
        st.error("未能核对产品、提取时段或关键金额。请检查是否为匹配的美元建议书，或改用手填。")


st.set_page_config(page_title="保险计划书工具", layout="centered")
st.title("保险计划书工具")
tabs = st.tabs(["上传计划书", "TRST", "CIP2", "CIM3", "顾问学习"])
with tabs[0]:
    upload()
with tabs[1]:
    savings()
for tab, code in zip(tabs[2:4], ("CIP2","CIM3")):
    with tab:
        health(code)
with tabs[4]:
    learning.show()
