"""只查已覆盖的匿名系数。缺失值交给页面明确提示。"""
import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

DATA = json.loads(Path(__file__).with_name("coefficients.json").read_text())
AGES = (56, 66, 76, 86, 96)


def scale(amount, rate, base, unit):
    return float((Decimal(str(amount)) * Decimal(str(rate)) / base).quantize(
        Decimal(unit), rounding=ROUND_HALF_UP))


def health(product, age, sex, term, amount, smoker=False):
    data = DATA[product]
    key = f"{age}-{term}"
    rate = data["rates"].get(f"{key}-{sex}-{amount}")
    premium = None
    if not smoker:
        if rate:
            premium = scale(amount, rate, 1000, '0.01')
        elif product == 'CIM3' and term == 20 and 100000 <= amount <= 200000:
            standard = data["rates"].get(f"{key}-{sex}-100000")
            if standard:
                premium = 60 + scale(amount, Decimal(str(standard))-Decimal('0.6'), 1000, '0.01')
    factors = data["values"].get(key)
    if not factors or smoker or not 80000 <= amount <= 200000:
        return premium, [None]*4
    return premium, [int(scale(amount, rate, 100000, '1')) for rate in factors]


def savings(age, annual):
    result = {}
    for target in AGES:
        if target <= age:
            continue
        rate = DATA['TRST'].get(str(target-age))
        result[target] = int(scale(annual, rate, 1, '1')) if rate and 5000 <= annual <= 100000 else None
    return result
