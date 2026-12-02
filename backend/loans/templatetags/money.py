"""Number formatting for English and Bangla pages.

In Bangla the digits are shown as Bangla numerals (১২,৫০,০০০); grouping is the
Bangladeshi lakh/crore style in both languages.
"""
from decimal import Decimal, InvalidOperation

from django import template
from django.utils import translation

register = template.Library()

BN_DIGITS = str.maketrans('0123456789', '০১২৩৪৫৬৭৮৯')
TO_ASCII = str.maketrans('০১২৩৪৫৬৭৮৯', '0123456789')


def localize_digits(text):
    text = str(text)
    return text.translate(BN_DIGITS) if (translation.get_language() or '').startswith('bn') else text


def local_date(dt, fmt='j M Y'):
    """A date in the page's language and time zone, with Bangla digits on Bangla pages."""
    from django.utils import timezone
    from django.utils.formats import date_format
    return localize_digits(date_format(timezone.localtime(dt), fmt)) if dt else ''


def to_ascii_digits(text):
    return str(text).translate(TO_ASCII)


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
    """Format a number as Taka: ৳1,25,000 (Bangla digits on Bangla pages)."""
    if value in (None, ''):
        return ''
    try:
        n = int(Decimal(str(value)).quantize(Decimal('1')))
    except (InvalidOperation, ValueError):
        return value
    return '৳' + localize_digits(_group_bd(n))


@register.filter
def num(value, digits=0):
    """A plain number with lakh grouping for whole numbers: num:1 gives one decimal."""
    if value in (None, ''):
        return ''
    try:
        d = int(digits)
        f = float(value)
    except (TypeError, ValueError):
        return value
    if d == 0:
        text = _group_bd(int(round(f)))
    else:
        text = f'{f:.{d}f}'
    return localize_digits(text)


@register.filter
def plain(value):
    """300000.00 -> 300000, 12.50 -> 12.5, in the active language's digits."""
    try:
        d = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return localize_digits(value)
    text = str(int(d)) if d == d.to_integral_value() else format(d.normalize(), 'f')
    return localize_digits(text)


@register.filter
def pct(value, digits=0):
    try:
        return localize_digits(f'{float(value):.{int(digits)}f}') + '%'
    except (TypeError, ValueError):
        return ''


@register.filter
def times100(value):
    try:
        return float(value) * 100
    except (TypeError, ValueError):
        return ''


@register.filter
def digits(value):
    """Any text, with its digits in the active language."""
    return localize_digits(value)


@register.filter
def band_class(band):
    return {'LOW': 'low', 'MEDIUM': 'medium', 'HIGH': 'high', 'VERY_HIGH': 'very-high'}.get(band, '')
