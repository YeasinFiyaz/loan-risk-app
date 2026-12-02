"""The Loanrisk admin: Django's admin with a dashboard and one-click payment decisions.

The dashboard answers one question first: is anyone waiting for their checks?
Everything else on it (money in, checks run, risk mix) is read straight from
the database, so every figure on the page adds up to the rows behind it.
"""
from datetime import timedelta
from urllib.parse import urlsplit

from django.contrib import admin, messages
from django.contrib.admin.apps import AdminConfig
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q, Sum
from django.http import Http404, HttpResponseNotAllowed
from django.shortcuts import redirect
from django.urls import path, reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _, gettext_lazy

CHART_DAYS = 14
BANDS = ['LOW', 'MEDIUM', 'HIGH', 'VERY_HIGH']
MAIN_LIST = ('Purchase', 'Assessment', 'User')   # the list each section opens on


class LoanriskAdminSite(admin.AdminSite):
    site_header = 'Loanrisk'
    site_title = gettext_lazy('Loanrisk admin')
    index_title = gettext_lazy('Overview')

    def get_urls(self):
        return [
            path('payments/<int:pk>/<str:verdict>/', self.admin_view(self.decide_payment),
                 name='decide_payment'),
        ] + super().get_urls()

    def decide_payment(self, request, pk, verdict):
        """One click from the dashboard or the payments list: approve or reject one payment."""
        from billing.models import Purchase
        from loans.templatetags.money import local_date, localize_digits
        if request.method != 'POST' or verdict not in ('approve', 'reject'):
            return HttpResponseNotAllowed(['POST'])
        if not request.user.has_perm('billing.change_purchase'):
            raise PermissionDenied
        p = Purchase.objects.select_related('user').filter(pk=pk).first()
        if p is None:
            messages.error(request, _('That payment no longer exists.'))
        elif verdict == 'approve':
            if Purchase.approve(pk, request.user):
                p.refresh_from_db()
                messages.success(request, _('%(n)s checks added to %(user)s. Valid until %(date)s.') % {
                    'n': localize_digits(p.checks), 'user': p.user, 'date': local_date(p.valid_until)})
            else:
                messages.warning(request, _('Payment %(trx)s was already decided; nothing changed.') % {'trx': p.trx_id})
        elif Purchase.reject(pk, request.user):
            messages.warning(request, _('Payment %(trx)s marked as not found. No checks added.') % {'trx': p.trx_id})
        else:
            messages.warning(request, _('Payment %(trx)s was already decided; nothing changed.') % {'trx': p.trx_id})
        # Back to the page the button was on (the dashboard or the payments list).
        # Only its path is kept, so the redirect never leaves this site.
        back = urlsplit(request.META.get('HTTP_REFERER', ''))
        home = reverse('admin:index')
        if back.path.startswith(home) and url_has_allowed_host_and_scheme(back.path, None):
            return redirect(back.path + (f'?{back.query}' if back.query else ''))
        return redirect(home)

    def get_app_list(self, request, app_label=None):
        order = {'billing': 0, 'loans': 1, 'auth': 2}
        apps = super().get_app_list(request, app_label)
        apps.sort(key=lambda a: order.get(a['app_label'], 9))
        for a in apps:
            if a['app_label'] == 'billing':
                a['models'].sort(key=lambda m: m['object_name'] != 'Purchase')
        return apps

    def app_index(self, request, app_label, extra_context=None):
        """A section link in the breadcrumbs (for example /admin/billing/) opens that section's main list.

        Django's section page is built on the admin home template, which is now the dashboard,
        so it would have nothing to show; the main list is what people want there anyway.
        """
        apps = self.get_app_list(request, app_label)
        if not apps:
            raise Http404
        models = [m for m in apps[0]['models'] if m.get('admin_url')]
        main = next((m for m in models if m['object_name'] in MAIN_LIST), models[0] if models else None)
        return redirect(main['admin_url'] if main else reverse('admin:index'))

    def each_context(self, request):
        ctx = super().each_context(request)
        if request.user.is_active and request.user.is_staff:
            from billing.models import Purchase
            ctx['lr_pending'] = Purchase.objects.filter(status=Purchase.PENDING).count()
        return ctx

    def index(self, request, extra_context=None):
        return super().index(request, {**dashboard(), **(extra_context or {})})


def dashboard():
    from billing.models import Allowance, Purchase
    from loans.models import Assessment
    from loans.scoring import BAND_LABELS

    now = timezone.localtime()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = today.replace(day=1)
    week_ago = today - timedelta(days=6)
    chart_start = today - timedelta(days=CHART_DAYS - 1)

    pending = list(Purchase.objects.filter(status=Purchase.PENDING).select_related('user')
                   .order_by('created_at')[:8])
    pending_total = Purchase.objects.filter(status=Purchase.PENDING).aggregate(
        n=Count('id'), bdt=Sum('amount_bdt'))

    month = Purchase.objects.filter(status=Purchase.APPROVED, decided_at__gte=month_start).aggregate(
        n=Count('id'), bdt=Sum('amount_bdt'), checks=Sum('checks'))
    all_time = Purchase.objects.filter(status=Purchase.APPROVED).aggregate(bdt=Sum('amount_bdt'))

    # Checks run per day, counted in Dhaka time
    days = [chart_start + timedelta(days=i) for i in range(CHART_DAYS)]
    counts = {d.date(): 0 for d in days}
    for t in Assessment.objects.filter(created_at__gte=chart_start).values_list('created_at', flat=True):
        counts[timezone.localtime(t).date()] = counts.get(timezone.localtime(t).date(), 0) + 1
    peak = max(counts.values()) or 1
    chart = [{'day': d, 'n': counts[d.date()], 'pct': round(counts[d.date()] * 100 / peak),
              'today': d.date() == today.date()} for d in days]
    week_checks = sum(c['n'] for c in chart[-7:])

    # Risk mix over the same 14 days
    mix_rows = dict(Assessment.objects.filter(created_at__gte=chart_start)
                    .values_list('band').annotate(n=Count('id')))
    mix_total = sum(mix_rows.values())
    mix = [{'key': k.lower(), 'code': k, 'label': BAND_LABELS[k], 'n': mix_rows.get(k, 0),
            'pct': round(mix_rows.get(k, 0) * 100 / mix_total) if mix_total else 0} for k in BANDS]

    User = get_user_model()
    live = Q(credits_until__isnull=True) | Q(credits_until__gt=now)
    return {
        'lr_now': now,
        'lr_month_start': month_start,
        'lr_pending_list': pending,
        'lr_pending_n': pending_total['n'] or 0,
        'lr_pending_bdt': pending_total['bdt'] or 0,
        'lr_month_bdt': month['bdt'] or 0,
        'lr_month_n': month['n'] or 0,
        'lr_month_checks': month['checks'] or 0,
        'lr_all_bdt': all_time['bdt'] or 0,
        'lr_chart': chart,
        'lr_chart_total': sum(c['n'] for c in chart),
        'lr_week_checks': week_checks,
        'lr_today_checks': chart[-1]['n'],
        'lr_mix': mix,
        'lr_mix_total': mix_total,
        'lr_users': User.objects.filter(is_active=True).count(),
        'lr_users_week': User.objects.filter(date_joined__gte=week_ago).count(),
        'lr_live_credits': Allowance.objects.filter(live).aggregate(n=Sum('credits'))['n'] or 0,
        'lr_undecided': Assessment.objects.filter(decision='PENDING').count(),
        'lr_recent': Assessment.objects.select_related('created_by').order_by('-created_at')[:6],
    }


class LoanriskAdminConfig(AdminConfig):
    default_site = 'core.admin_site.LoanriskAdminSite'
