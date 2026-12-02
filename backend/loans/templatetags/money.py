from decimal import Decimal, InvalidOperation

from django import template

register = template.Library()


def _group_bd(n: int) -> str:
    """12500000 -> 1,25,00,000 (Bangladeshi lakh/crore grouping)."""
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ','.join(parts) + ',' + tail
    return ('-' if n < 0 else '') + s


@register.filter
def taka(value):
    """Format a number as Taka: ৳1,25,000"""
    if value in (None, ''):
        return ''
    try:
        n = int(Decimal(str(value)).quantize(Decimal('1')))
    except (InvalidOperation, ValueError):
        return value
    return '৳' + _group_bd(n)


@register.filter
def pct(value, digits=0):
    try:
        return f'{float(value):.{int(digits)}f}%'
    except (TypeError, ValueError):
        return ''


@register.filter
def times100(value):
    try:
        return float(value) * 100
    except (TypeError, ValueError):
        return ''


@register.filter
def band_class(band):
    return {'LOW': 'low', 'MEDIUM': 'medium', 'HIGH': 'high', 'VERY_HIGH': 'very-high'}.get(band, '')
