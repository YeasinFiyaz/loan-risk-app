"""The check packs on sale. Prices are in US dollars; the Taka amount a buyer sends by bKash
is worked out from settings.USD_TO_BDT and rounded up to the next ৳10. 'days' is how long the
checks stay valid, counted from when the payment is confirmed."""
import math

from django.conf import settings
from django.utils.translation import gettext_lazy as _

PACKS = [
    {'code': 'starter', 'name': _('Starter'), 'checks': 10, 'usd': 2, 'days': 30,
     'for': _('For trying it on a few real files.')},
    {'code': 'desk', 'name': _('Desk'), 'checks': 30, 'usd': 5, 'days': 90,
     'for': _('For one officer’s files over a season.')},
    {'code': 'branch', 'name': _('Branch'), 'checks': 100, 'usd': 20, 'days': 180,
     'for': _('For a branch that checks every application.'), 'featured': True},
]


def bdt(usd):
    return int(math.ceil(usd * settings.USD_TO_BDT / 10.0) * 10)


def all_packs():
    return [{**p, 'bdt': bdt(p['usd'])} for p in PACKS]


def days_for(code, default=180):
    return next((p['days'] for p in PACKS if p['code'] == code), default)


def get(code):
    for p in all_packs():
        if p['code'] == code:
            return p
    return None
