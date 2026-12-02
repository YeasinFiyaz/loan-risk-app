"""Who may run a risk check right now, and spending one.

Visitors who are not signed in get settings.FREE_CHECKS checks, counted in a signed
cookie (it cannot be edited, but clearing cookies resets it). Accounts keep their own
count in the database, plus any checks they bought, which stay valid until a date
(see Purchase.approve). Staff and accounts marked 'no limit' are never counted."""
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import Allowance

COOKIE = 'lr_checks'
SALT = 'loanrisk.free-checks'


@dataclass
class Status:
    unlimited: bool = False
    free_left: int = 0
    paid_left: int = 0
    paid_until: datetime | None = None
    expired: int = 0                      # bought checks whose date passed unused
    expired_on: datetime | None = None

    WARN_DAYS = 7

    @property
    def expiring_soon(self):
        return bool(self.paid_left and self.paid_until
                    and self.paid_until - timezone.now() <= timedelta(days=self.WARN_DAYS))

    @property
    def left(self):
        return None if self.unlimited else self.free_left + self.paid_left

    @property
    def can_check(self):
        return self.unlimited or self.left > 0


def anon_used(request):
    try:
        return max(0, int(request.get_signed_cookie(COOKIE, default=0, salt=SALT)))
    except (TypeError, ValueError):
        return 0


def status(request):
    free = settings.FREE_CHECKS
    user = request.user
    if not user.is_authenticated:
        used = anon_used(request) + getattr(request, 'anon_checks_spent', 0)
        return Status(free_left=max(0, free - used))
    if user.is_staff:
        return Status(unlimited=True)
    a, _ = Allowance.objects.get_or_create(user=user)
    if a.unlimited:
        return Status(unlimited=True)
    live = a.live_credits()
    st = Status(free_left=max(0, free - a.free_used), paid_left=live)
    if live:
        st.paid_until = a.credits_until
    elif a.credits:
        st.expired, st.expired_on = a.credits, a.credits_until
    return st


def spend(request):
    """Use one check for a signed-in account. Returns False if none were left.
    (Visitors not signed in are counted with remember_anon on the response.)"""
    user = request.user
    if user.is_staff:
        return True
    with transaction.atomic():
        a, _ = Allowance.objects.select_for_update().get_or_create(user=user)
        if a.unlimited:
            return True
        if a.free_used < settings.FREE_CHECKS:
            Allowance.objects.filter(pk=a.pk).update(free_used=F('free_used') + 1)
            return True
        if a.live_credits() > 0:
            Allowance.objects.filter(pk=a.pk).update(credits=F('credits') - 1)
            return True
    return False


def remember_anon(request, response):
    response.set_signed_cookie(COOKIE, anon_used(request) + 1, salt=SALT, max_age=60 * 60 * 24 * 365,
                               samesite='Lax', httponly=True, secure=not settings.DEBUG)
    return response


def carry_over(request, user):
    """A new account starts with the free checks this browser already used."""
    a, _ = Allowance.objects.get_or_create(user=user)
    a.free_used = min(settings.FREE_CHECKS, anon_used(request))
    a.save(update_fields=['free_used'])
