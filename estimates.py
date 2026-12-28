"""只查已覆盖的匿名系数。缺失值交给页面明确提示。"""
import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

DATA = json.loads(Path(__file__).with_name("coefficients.json").read_text())
AGES = (56, 66, 76, 86, 96)
HEALTH_OBSERVATIONS = json.loads(Path(__file__).with_name("health_observations.json").read_text())

def observed_health(product,age,sex,term,amount,smoker=False,extra=True):
    key=f"{age}-{term}-{sex}-{amount}-{int(smoker)}-{int(extra)}"
    return HEALTH_OBSERVATIONS.get(product,{}).get(key)


def scale(amount, rate, base, unit):
    return float((Decimal(str(amount)) * Decimal(str(rate)) / base).quantize(
        Decimal(unit), rounding=ROUND_HALF_UP))


def health(product, age, sex, term, amount, smoker=False, extra=True):
    observed = observed_health(product,age,sex,term,amount,smoker,extra)
    if observed is not None:
        return observed[0], list(observed[1])
    data = DATA[product]
    key = f"{age}-{term}"
    rates = data["rates"]
    prefix = f"{key}-{sex}-"
    rate = rates.get(prefix + str(amount))
    premium = None
    if not smoker:
        if rate:
            premium = scale(amount, rate, 1000, '0.01')
        elif term == 20 and 80000 <= amount <= (150000 if product == 'CIP2' else 200000):
            # 只用同龄、同性别的费率。CIM3 的 15 万档已含每千 0.2 美元折减。
            standard = rates.get(prefix + "100000")
            if standard is None and (anchor := rates.get(prefix + "150000")):
                standard = Decimal(str(anchor)) + (Decimal("0.2") if product == "CIM3" else 0)
            if standard:
                cost = Decimal(str(standard)) * amount
                if product == "CIM3":
                    cost -= Decimal("0.6") * max(0, amount - 100000)
                premium = scale(1, cost, 1000, '0.01')
    factors = data["values"].get(key)
    if not factors or smoker or (not rate and not 80000 <= amount <= 200000):
        return premium, [None]*4
    return premium, [int(scale(amount, rate, 100000, '1')) for rate in factors]


def savings(age, annual):
    result = {}
    for target in AGES:
        if target <= age:
            continue
        rate = DATA['TRST'].get(str(target-age))
        result[target] = int(scale(annual, rate, 1, '1')) if rate is not None and 5000 <= annual <= 100000 else None
    return result


# 年度系数分别为每单位名义金额的保证价值和未限幅的保证价值加终期红利。
CURVE = {int(n): pair for n, pair in json.loads(Path(__file__).with_name("withdrawal.json").read_text()).items()}


def project(age, annual, periods, curve=CURVE):
    """保费年初缴，提取在年末。返回末次提取和 101 岁时的演示余额。"""
    if not 1 <= age <= 64 or not 5000 <= annual <= 100000 or not periods:
        return None
    stop = age
    cash = {}
    for start, end, amount in periods:
        if not stop < start <= end <= 101 or start-age < 6 or amount <= 0:
            return None
        cash.update(dict.fromkeys(range(start, end+1), amount))
        stop = end
    nominal = 5*annual
    bonus = limit = 0
    for target in range(age+1, 102):
        n = target-age
        draw = cash.get(target, 0)
        limit = (limit + (annual if n<=5 else 0))*1.065 - draw
        if n < 3:
            continue
        if n not in curve:
            return None
        guaranteed, combined = curve[n]
        bonus = bonus*1.015 + nominal*.015 - draw
        if bonus < 0:
            nominal += bonus/combined
            bonus = 0
        if nominal < 5000 or limit < nominal*guaranteed + bonus:
            return None
        value = min(int(limit), int(nominal*combined + bonus + .5))
        if target == stop:
            remaining = value
    return remaining, value


def level_draw(age, annual, start, end, reserve=0, curve=CURVE, earlier=()):
    """按目标余额反求可演示的整美元年提取额，不代表合同上限。"""
    if reserve < 0 or not age < start <= end <= 101:
        return None
    # 首次提取前的累计现金流是可能领取额的上界。
    low, high = 0, int(5*annual*1.065**(start-age))+1
    while low+1 < high:
        amount = (low+high)//2
        values = project(age,annual,[*earlier,(start,end,amount)],curve)
        if values and values[0] >= reserve:
            low = amount
        else:
            high = amount
    return low or None
