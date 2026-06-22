from decimal import Decimal, ROUND_HALF_UP, InvalidOperation


TWO_PLACES = Decimal('0.01')


def to_decimal(value):
    if isinstance(value, Decimal):
        return value
    if value is None:
        return Decimal('0')
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return Decimal('0')


def round_money(value):
    return to_decimal(value).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def to_float(value):
    return float(round_money(value))


def format_money(value):
    return f'{round_money(value):.2f}'


def format_money_with_symbol(value, symbol='¥'):
    return f'{symbol}{format_money(value)}'


def sum_money(values):
    total = Decimal('0')
    for v in values:
        total += to_decimal(v)
    return round_money(total)


def add_money(a, b):
    return round_money(to_decimal(a) + to_decimal(b))


def subtract_money(a, b):
    return round_money(to_decimal(a) - to_decimal(b))


def multiply_money(a, b):
    return round_money(to_decimal(a) * to_decimal(b))


def divide_money(a, b):
    b_dec = to_decimal(b)
    if b_dec == 0:
        return Decimal('0')
    return round_money(to_decimal(a) / b_dec)


def is_positive(value):
    return to_decimal(value) > 0


def is_negative(value):
    return to_decimal(value) < 0


def is_zero(value):
    return to_decimal(value) == 0


def greater_than(a, b):
    return to_decimal(a) > to_decimal(b)


def less_than(a, b):
    return to_decimal(a) < to_decimal(b)


def money_percentage(part, whole):
    whole_dec = to_decimal(whole)
    if whole_dec == 0:
        return Decimal('0')
    return round_money(to_decimal(part) / whole_dec * Decimal('100'))
