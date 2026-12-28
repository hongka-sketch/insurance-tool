from pathlib import Path

import streamlit as st

import estimates
import advisor_access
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


UI_PRODUCT_NAMES = {'TRST': '储蓄险', 'CIP2': '单次保', 'CIM3': '多次保'}


def health(product, count=1):
    st.subheader(UI_PRODUCT_NAMES[product])
    st.caption(f"美元 · 中国内地 · 标准新单 · {count} 人概览 · 年保费不含征费")
    detail = ("20 年缴可试算 8 万至 20 万美元，超过 10 万的部分按分段费率计算。不同缴费期的红利不能套用。"
              if product=='CIM3' else "20 年缴可按比例试算 8 万至 15 万美元。超过 15 万的折扣起点未确认，保单转换不适用。")
    st.warning(detail + " 目前试算算法尚未完善，仅支持已经核实的条件，今后会逐步完善。以下范围是本工具的试算范围，不是保险公司的投保限制。保障含非保证红利，实际金额可能更低，请按正式建议书核对。")
    st.caption("每项旁的问号说明填写方法和用途。可输入范围不等于可自动试算范围；超出有效范围时，请按正式建议书手填。")
    entries = []
    for i in range(count):
        with st.container(border=True):
            st.markdown(f"**第 {i+1} 人 · 受保人条件**")
            person_key = product if i == 0 else f"{product}-person{i+1}-"
            entries.append(health_entry(product, person_key))
    if any(entry is None for entry in entries):
        st.info("请补齐每位受保人的有效金额后生成多人概览。")
        return
    if count > 1:
        st.caption("各人保单独立试算，概览汇总用于对照；年龄与保障金额分别列示。")
        x, y = st.columns(2)
        x.metric("合计每年保费（美元）", reports.fmt(sum(entry[5] for entry in entries)))
        y.metric("合计累计保费（美元）", reports.fmt(sum(entry[5]*entry[3] for entry in entries)))
    show_health(product, entries, product, None)


def health_entry(product, person_key):
    left, mid, right = st.columns(3)
    age = left.number_input("投保翌年岁（ANB）", 1, 65, 40, key=person_key+'age', help="填写计划书的 ANB（下一次生日年龄），用于确定保费和保障演示。可输入 1–65 岁；当前自动试算只支持下方列出的年龄与其他条件组合。")
    sex = mid.selectbox("性别", ["男","女"], key=person_key+'sex', help="按受保人在计划书中的性别选择男或女；同年龄保费可能不同，不能套用另一性别的费率。")
    smoke = right.selectbox("吸烟状态", ["不吸烟","吸烟"], key=person_key+'smoke', help="按正式建议书中的吸烟分类选择。吸烟会影响保费，当前仅支持少数已核实的完整条件；其余组合须手填，今后会逐步完善。")=='吸烟'
    left, right = st.columns(2)
    term = left.selectbox("缴费年期", [10,15,20,25], index=2, key=person_key+'term', help="选择实际缴费年数（10、15、20 或 25 年），不是保障年期。年期影响年保费和保障演示；20 年缴支持范围较广，其他年期须符合下方有效条件。")
    amount = right.number_input("初始基本保额（美元）", 1, 100000000, 100000, key=person_key+'amt', help=f"填写正式建议书的基本保额（美元，而非万或连同附加保障），用于计算保费、保障金额。界面可输入 1–100,000,000；目前 20 年缴非吸烟一般试算区间是 80,000–{150000 if product=='CIP2' else 200000:,} 美元，仍需同龄同性别条件，其他仅限下方可用组合。")
    extra = st.checkbox("演示前 10 年附加 50% 保障（请按建议书核对）", key=person_key+'extra', value=True, help="正式建议书确有前 10 年额外 50% 保障才勾选；影响早期保障演示，不是基本保额或额外收费。56 岁及以上取消勾选须按实际建议书核对，未覆盖时请手填。")
    premium, points = estimates.health(product, age, sex, term, amount, smoke, extra)
    if age >= 56 and not extra and not estimates.observed_health(product,age,sex,term,amount,smoke,extra):
        points = [None]*4
    prefix = f"{person_key}-{age}-{sex}-{term}-{amount}-{smoke}-{extra}"
    # Show live coverage from the same calculator used above; not a promise of insurer eligibility.
    with st.expander("当前有效条件（按所选性别、吸烟状态和缴费年期）", expanded=True):
        rate_ages = set()
        if not smoke:
            rate_ages = {int(k.split('-')[0]) for k in estimates.DATA[product]['rates'] if k.split('-')[1:3]==[str(term),sex]}
        exact_options = []
        for k in estimates.HEALTH_OBSERVATIONS.get(product,{}):
            aa,tt,ss,bb,sm,ex=k.split('-')
            if (tt,ss,sm,ex)==(str(term),sex,str(int(smoke)),str(int(extra))):
                exact_options.append((int(aa),int(bb)))
        if rate_ages:
            st.write('可查年保费的年龄：'+'、'.join(map(str,sorted(rate_ages)))+' 岁。')
            exact_amounts = sorted(int(k.split('-')[3]) for k in estimates.DATA[product]['rates'] if k.startswith(f'{age}-{term}-{sex}-'))
            auto_range = term==20 and any(estimates.DATA[product]['rates'].get(f'{age}-{term}-{sex}-{n}') for n in (100000,150000))
            if auto_range:
                st.write(f'所选年龄的年保费一般试算范围：80,000–{150000 if product=="CIP2" else 200000:,} 美元。')
            if exact_amounts:
                st.write('所选年龄另可查询的保额：'+'、'.join(f'{n:,}' for n in exact_amounts)+' 美元。')
        if exact_options:
            st.write('其他已支持的完整组合：'+'；'.join(f'{aa} 岁、{bb:,} 美元' for aa,bb in sorted(exact_options))+'。')
        if not rate_ages and not exact_options:
            st.write('所选性别、吸烟状态与年期暂无可自动试算的条件。')
        st.write('当前填写组合：'+('年保费与四个年龄的保障金额均可自动试算。' if premium is not None and None not in points else '仍有金额无法可靠试算，请按正式建议书补填。') )
    override = st.checkbox("按正式建议书修改金额", key=person_key+'manual', help="勾选后可直接填写或修正下方年保费与四个年龄保障金额；用于未覆盖的情况或纠正试算误差，不会改变原试算算法。")
    if premium is not None and not override and None not in points:
        exact = estimates.observed_health(product,age,sex,term,amount,smoke,extra) is not None or f"{age}-{term}-{sex}-{amount}" in estimates.DATA[product]["rates"]
        st.caption("年保费取自相同条件的历史费率。" if exact else "年保费按相同年龄、性别的历史费率折算，非正式报价。")
    if override or premium is None or None in points:
        st.caption("空白表示没有可靠数据，请照正式建议书输入。已有数字可修改，手填金额不会自动核验。")
        premium = st.number_input("年保费（美元）", 0.01, 100000000.0, premium, key=prefix, help="填写正式建议书每年应缴保费（不含征费，不填累计保费），用于概览和累计保费计算。手填范围 0.01–100,000,000 美元，不代表自动试算范围。")
        points = [col.number_input(f"{a} 岁保障（美元）", 0, 10**12, value, key=prefix+str(a), help=f"照正式建议书填 {a} 岁对应的保障演示金额（美元），不要填累计保费或其他岁数。用于概览对应年龄。手填范围 0–1,000,000,000,000；当前概览需四项金额均大于 0 才能生成。")
                  for col,a,value in zip(st.columns(4), estimates.AGES[1:], points)]
    if not premium or not all(points):
        st.info("补全年保费及四个年龄的金额后可生成。")
        return
    st.metric("年保费（美元）", reports.fmt(premium))
    for col, a, value in zip(st.columns(4), estimates.AGES[1:], points):
        col.metric(f"{a} 岁演示", reports.fmt(value))
    return age,sex,smoke,term,amount,premium,points,extra


def savings(prefer_staged=False):
    st.subheader(UI_PRODUCT_NAMES["TRST"])
    st.caption("美元 · 中国内地 · 5 年缴 · 普通年缴，不含预缴优惠")
    st.warning("目前试算算法尚未完善，今后会逐步完善。当前自动试算有效范围：投保翌年岁 1–64 岁、年缴 5,000–100,000 美元、缴费 5 年；提取从第 6 个保单年度末起、最迟至 101 岁。这是工具的试算限制，不是保险公司的投保限制。演示含非保证收益，正式投保请核对建议书。")
    st.caption("每项旁的问号说明填写方法、用途与范围。可输入范围大于可自动试算范围时，可按正式建议书手填。")
    a,b = st.columns(2)
    age = a.number_input("投保翌年岁（ANB）", 1, 64, 40, help="填写计划书的 ANB（下一次生日年龄），用于确定保单年度和各年龄的演示价值。当前支持 1–64 岁，不是保险公司投保年龄限制。")
    annual = b.number_input("每年保费（美元）", 1, 10000000, 10000, help="填每年应缴金额而不是五年总保费，单位美元。可输入 1–10,000,000 美元；目前自动试算仅 5,000–100,000 美元、5 年缴，范围外须手填。")
    v = dict(a=age,b=annual,c=5)
    base = estimates.savings(age,annual)
    prefix = f"trst-{age}-{annual}-"
    st.markdown("#### 不提取时的退保价值")
    override = st.checkbox("按建议书修改退保价值", help="勾选后可将不提取情况下的各年龄退保价值改为正式建议书金额，适用于算法尚未覆盖或需要核对的情况。")
    for col, (target, value) in zip(st.columns(len(base)), base.items()):
        if value is None and not override and 5000 <= annual <= 100000:
            col.caption(f"{target} 岁未覆盖")
            v['ijklm'[estimates.AGES.index(target)]] = None
            continue
        if override or value is None:
            value = col.number_input(f"{target} 岁（美元）",0,10**12,value,key=prefix+str(target), help=f"填正式建议书不提取方案中 {target} 岁的总退保价值（美元，含保证及非保证部分），用于概览该年龄余额。手填范围 0–1,000,000,000,000，须核对原件。")
        else:
            col.metric(f"{target} 岁", reports.fmt(value))
        v['ijklm'[estimates.AGES.index(target)]] = value
    stages = []
    mode = st.radio("提取安排", ["不提取","连续提取","分阶段提取"], index=2 if prefer_staged else 1, key="estimate_draw_mode_staged" if prefer_staged else "estimate_draw_mode", horizontal=True, help="不提取：只看保单价值；连续提取：每年领取相同金额；分阶段：2 或 3 个不重叠阶段，各段领取金额可不同。不同安排直接影响剩余价值。")
    source = "不提取金额为历史估算或手填"
    if mode != "不提取":
        st.caption("提取在保单年度末发生，起止年龄都算在内。各项均以美元计。")
        with st.expander("试算依据和适用范围"):
            st.write("提取会影响归原红利、名义金额和后续退保价值，名义金额不等于退保价值。当前试算受余额限制，不是官方领取额度。")
            st.write("反推按每年相同金额、末次提取后保留指定余额计算。目前主要适用第 6–29 个保单年度开始的长期提取。它不是官方最高额度，也不保证可以持续领取。分阶段、短期及很晚开始的方案验证较少。")
        continuous = mode == '连续提取'
        periods = []
        auto = False
        if continuous:
            method = st.radio("提取金额", ["自动反推","指定每年金额"], horizontal=True, help="自动反推：根据起止年龄和希望保留的余额推算每年金额；指定每年金额：自己填目标领取额。反推为当前算法演示，不是官方最高可领取额。")
            x,y = st.columns(2)
            start = x.number_input("起始年龄", age+1, 101, max(age+6,61), help=f"填首次领取的年龄，领取发生于保单年度末。界面可输入 {age+1}–101 岁；当前自动试算最早 {age+6} 岁（第 6 个保单年度末），该年龄后才可试算。")
            end = y.number_input("结束年龄", start, 101, max(start,90), help="填最后一次领取的年龄，必须不早于起始年龄且不超过 101 岁。起止年龄均计入领取年数；相同年龄表示只领取一次。")
            auto = method == "自动反推"
            if auto:
                reserve = st.number_input("末次提取后希望至少保留（美元）",0,10**12,0,
                                          help="填末次领取后至少要保留的演示退保价值（美元），用于反推领取额。可填 0–1,000,000,000,000；填 0 仅取消额外留存要求，仍受试算约束。")
                cash = estimates.level_draw(age,annual,start,end,reserve)
                if not cash:
                    st.warning("在当前范围内无法反推。请检查提取年期、年缴金额和留存要求，或改用指定金额。")
                    return
            else:
                cash = st.number_input("每年提取（美元）",1,10**9,None, help="填写每年希望领取的美元金额，不是累计金额。界面范围 1–1,000,000,000；实际能否试算取决于保费、年龄、领取时长及剩余价值，并非固定额度。")
                if cash is None:
                    return
            periods.append((start,end,cash))
            v.update(d=start,e=end,f=cash,s=end)
        else:
            st.warning("目前分阶段提取的验证范围有限，仅供探索。单次提取填相同的起止年龄。")
            count = st.radio("阶段数", [2,3],horizontal=True, help="选择两个或三个不同领取阶段，分别填写起止年龄和每年金额。每段金额固定，阶段不得重叠。")
            auto = st.checkbox("固定前面各阶段，自动反推最后阶段的年提取额", help="勾选后，前面阶段按你填写的金额领取，最后阶段按目标保留余额自动计算每年领取额；不保证实际可领取。")
            if auto:
                reserve = st.number_input("最后阶段结束后希望保留（美元）",0,10**12,0, help="填最后一次领取后至少保留的退保价值（美元），用于反推末段每年金额。可填 0–1,000,000,000,000；0 仅取消额外保留要求，仍受试算约束。")
            for i in range(count):
                x,y,z = st.columns(3)
                start = x.number_input(f"阶段 {i+1} 开始年龄",age+1,101,None, help=f"填本阶段首次领取年龄；界面 {age+1}–101 岁，自动试算最早 {age+6} 岁，后续阶段须晚于前段结束年龄。")
                end = y.number_input(f"阶段 {i+1} 结束年龄",age+1,101,None, help=f"填本阶段最后一次领取年龄，界面 {age+1}–101 岁；不可早于本段开始年龄，也不可和下一阶段重叠。起止年龄相同表示单次领取。")
                if auto and i==count-1:
                    cash = None
                    if start and end and not any(None in row for row in periods):
                        cash = estimates.level_draw(age,annual,start,end,reserve,earlier=periods)
                        if not cash:
                            st.warning("无法反推，请检查阶段是否重叠，或调整前期提取与留存要求。")
                            return
                        z.metric("末段每年提取", reports.fmt(cash))
                else:
                    cash = z.number_input(f"阶段 {i+1} 每年提取",1,10**9,None, help="填这一阶段每年相同的领取金额（美元），不是该段领取总额。界面 1–1,000,000,000；有效领取额取决于此前及本段领取安排和剩余价值。")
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
            st.warning("开始年份超过当前主要验证范围，结果仅供探索。")
        if not result:
            st.warning("超出当前试算范围或触及余额限制。请减少提取、推迟开始，或按正式建议书填写两个余额。")
        manual = not result or st.checkbox("改用建议书中的提取后余额", help="需要改用正式建议书的末次领取后及 101 岁余额时勾选；超出现有试算范围会自动进入手填。")
        if manual:
            x,y = st.columns(2)
            ident = f"{prefix}{periods}"
            g = x.number_input(f"{end} 岁提取后余额",0,10**12,None,key=ident+'g', help=f"填正式建议书 {end} 岁最后一次领取后剩余的总退保价值（美元），不是当年领取额。手填范围 0–1,000,000,000,000。")
            h = g if end==101 else y.number_input("101 岁退保价值",0,10**12,None,key=ident+'h', help="填写正式建议书在全部领取完成后、101 岁时的总退保价值（美元），用于长期余额概览。手填范围 0–1,000,000,000,000。")
            if g is None or h is None:
                return
            source = "提取后余额为手填，其他金额为估算或手填"
        else:
            g,h = result
            source = ("等额提取" if continuous else "分阶段提取（验证范围有限）") + "按现有算法试算，非官方额度"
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


TEMPLATE_CHOICES = ["储蓄险", "储蓄险添加", "一人重疾险", "二人重疾险", "三人重疾险", "四人重疾险"]


# 命名建议用于归档与识别，不影响 PDF 正文解析。
SAVINGS_CONTINUOUS_NAME = "4岁人士存20000美金存5年_19到85岁提取12000"
SAVINGS_STAGED_NAME = "6岁人士存10000美金存5年_19到22岁提取8000_31岁提取20000_61到85岁提取31000"
HEALTH_NAMES = {
    "CIP2": "1岁男孩 15万美金起始保额 基础单次保25年供",
    "CIM3": "4岁男孩 10万美金起始保额 新加倍保20年供",
}


def filename_guide():
    st.divider()
    st.markdown("### 📝 文件命名规则说明")
    st.caption("以下是方便识别及归档的文件名参考示例。无需强制改名，系统直接读取 PDF 正文。")
    st.markdown(f"""
**一、文件命名格式举例：**

1. **储蓄险：**
   - **连续提取：** `{SAVINGS_CONTINUOUS_NAME}`
   - **分阶段提取：** `{SAVINGS_STAGED_NAME}`
2. **单次保：**
   - `{HEALTH_NAMES['CIP2']}`
3. **多次保（加倍保）：**
   - `{HEALTH_NAMES['CIM3']}`

**二、命名格式注意两个关键：**

1. 核心是**数字的顺序**不要错。
2. **储蓄险**的金额不以万计，而**重疾险**则以万计。
""")


def upload():
    st.warning("新产品推出后，请立即通知开发者更新计划书解析。")
    choice = st.selectbox("原模板", ["储蓄险","储蓄险添加","一人重疾险","二人重疾险","三人重疾险","四人重疾险"])
    source = "由上传文件整理，请核对原件"
    try:
        if "储蓄" in choice:
            st.caption("从正文读取金额和提取年度，无需按固定格式改名。")
            file = st.file_uploader("主计划书 PDF",type="pdf")
            st.caption(f"连续提取文件命名参考：`{SAVINGS_CONTINUOUS_NAME}`")
            extra = st.file_uploader("分阶段提取 PDF（可选）",type="pdf")
            st.caption(f"分阶段提取文件命名参考：`{SAVINGS_STAGED_NAME}`")
            st.caption("第二份适用于同年龄、同缴费期和同年缴金额的另一套提取方案。")
            if file:
                v, stages = read_savings(file, extra)
                show_savings(v,'upload',source,'savings2.docx' if '添加' in choice else 'savings1.docx',
                             stages, html=True, uploaded=[file]+([extra] if extra else []))
        else:
            product = st.radio("产品",['CIP2','CIM3'],format_func=UI_PRODUCT_NAMES.get,horizontal=True)
            files = []
            for i in range("一二三四".index(choice[0])+1):
                files.append(st.file_uploader(f"第 {i+1} 份计划书",type="pdf"))
                st.caption(f"{'单次保' if product=='CIP2' else '多次保'}文件命名参考：`{HEALTH_NAMES[product]}`")
            if all(files):
                show_health(product, [read_health(f,product) for f in files], 'upload',source,uploaded=files)
    except Exception:
        st.error("未能核对产品、提取时段或关键金额。请检查是否为匹配的美元建议书，或改用手填。")
    filename_guide()


st.set_page_config(page_title="保险计划书工具", layout="centered")

def main_page():
    st.title("保险计划书工具")
    tabs = st.tabs(["上传计划书", "免上传计划书", "保险企业家成长中心"])
    with tabs[0]:
        upload()
    with tabs[1]:
        st.caption("选择计划书类型，填入试算条件即可生成 Word、PDF 和 A4 图片；未覆盖金额可按正式建议书手填。")
        choice = st.selectbox("原模板", TEMPLATE_CHOICES, key="estimate_type",
                             help="与上传计划书的模板选择一致。储蓄险支持不提取及连续、分阶段提取；重疾险支持一至四人，每人独立填写。")
        if "储蓄" in choice:
            savings(prefer_staged="添加" in choice)
        else:
            product = st.radio("产品", ["CIP2","CIM3"], format_func=UI_PRODUCT_NAMES.get, horizontal=True,
                               key="estimate_health_product", help="按计划书上的保障类型选择单次保或多次保。不同类型适用不同试算条件，不能混用。")
            health(product, "一二三四".index(choice[0])+1)
    with tabs[2]:
        advisor_access.show()

def private_admin_page():
    st.title("保险企业家成长中心 · 管理")
    st.caption("仅限管理员。实际登录与激活码管理均由独立后台处理。")
    st.link_button("进入后台登录", advisor_access.URL + "/admin", type="primary")

st.navigation([
    st.Page(main_page, title="保险计划书工具", default=True),
    st.Page(private_admin_page, title="保险企业家成长中心 · 管理", url_path="admin", visibility="hidden"),
], position="hidden").run()
