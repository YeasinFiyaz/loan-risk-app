from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods

from loans.throttle import allowed

from . import allowance, packs
from .forms import BkashPaymentForm, SignupForm
from .models import Purchase


PAY_METHODS = ('bkash', 'visa', 'mastercard')


def _too_many(request):
    return render(request, 'loans/too_many.html', status=429)


def paywall_context(request):
    """What the 'out of checks' window needs."""
    user = request.user
    bought = user.is_authenticated and user.purchases.filter(status=Purchase.APPROVED).exists()
    pending = user.purchases.filter(status=Purchase.PENDING).first() if user.is_authenticated else None
    return {'paywall': True, 'packs': packs.all_packs(), 'free_checks': settings.FREE_CHECKS,
            'bought_before': bought, 'pending': pending,
            'free_range': range(settings.FREE_CHECKS)}


def plans(request):
    pending = (request.user.purchases.filter(status=Purchase.PENDING).first()
               if request.user.is_authenticated else None)
    return render(request, 'billing/plans.html', {
        'packs': packs.all_packs(), 'free_checks': settings.FREE_CHECKS, 'pending': pending,
        'bkash_ready': bool(settings.BKASH_NUMBER)})


@login_required
@require_http_methods(['GET', 'POST'])
def buy(request, code):
    pack = packs.get(code)
    if pack is None:
        raise Http404
    ready = bool(settings.BKASH_NUMBER)
    pay = request.GET.get('pay', 'bkash')
    if request.method == 'POST' or pay not in PAY_METHODS:
        pay = 'bkash'
    # The date the checks would be valid until if the payment is confirmed today. Checks
    # still left from an earlier pack move to this date too (never to an earlier one).
    st = allowance.status(request)
    until = timezone.now() + timedelta(days=pack['days'])
    if st.paid_left and st.paid_until and st.paid_until > until:
        until = st.paid_until
    form = BkashPaymentForm(request.POST or None)
    if request.method == 'POST':
        if not ready:
            raise Http404
        if not allowed(request, 'buy'):
            return _too_many(request)
        if form.is_valid():
            Purchase.objects.create(
                user=request.user, pack=pack['code'], checks=pack['checks'], price_usd=pack['usd'],
                amount_bdt=pack['bdt'], days=pack['days'], method='bkash', **form.cleaned_data)
            messages.success(request, _('Payment details received. Your %(n)s checks are added as soon as the '
                                        'payment is confirmed.') % {'n': pack['checks']})
            return redirect('account')
    return render(request, 'billing/buy.html', {
        'pack': pack, 'form': form, 'bkash_ready': ready, 'bkash_number': settings.BKASH_NUMBER,
        'bkash_type': settings.BKASH_ACCOUNT_TYPE, 'pay': pay, 'card': pay != 'bkash',
        'valid_until': until, 'carry': st.paid_left, 'card_ready': bool(settings.CARD_GATEWAY)},
        status=400 if form.errors else 200)


@login_required
def account(request):
    return render(request, 'billing/account.html', {
        'status': allowance.status(request), 'purchases': request.user.purchases.all()[:50],
        'free_checks': settings.FREE_CHECKS})


@require_http_methods(['GET', 'POST'])
def signup(request):
    nxt = request.POST.get('next') or request.GET.get('next') or ''
    if not url_has_allowed_host_and_scheme(nxt, {request.get_host()}, require_https=request.is_secure()):
        nxt = ''
    if request.user.is_authenticated:
        return redirect(nxt or 'plans')
    form = SignupForm(request.POST or None)
    if request.method == 'POST':
        if not allowed(request, 'signup'):
            return _too_many(request)
        if form.is_valid():
            user = form.save()
            allowance.carry_over(request, user)
            login(request, user, backend='django.contrib.auth.backends.ModelBackend')
            messages.success(request, _('Your account is ready.'))
            return redirect(nxt or 'plans')
    return render(request, 'billing/signup.html', {'form': form, 'next': nxt},
                  status=400 if form.errors else 200)
