from django.contrib import admin, messages
from django.contrib.humanize.templatetags.humanize import naturaltime
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext as _, gettext_lazy, ngettext

from loans.templatetags.money import local_date, localize_digits, taka

from . import packs
from .models import Allowance, Purchase


def pack_name(code):
    return next((p['name'] for p in packs.PACKS if p['code'] == code), code.capitalize())


@admin.register(Purchase)
class PurchaseAdmin(admin.ModelAdmin):
    list_display = ['sent', 'buyer', 'amount', 'trx', 'status_pill', 'decide']
    list_display_links = ['trx']
    list_filter = ['status', 'pack', 'method']
    search_fields = ['trx_id', 'sender_number', 'user__username', 'user__email']
    readonly_fields = ['user', 'pack', 'checks', 'price_usd', 'amount_bdt', 'days', 'method', 'sender_number',
                       'trx_id', 'status', 'created_at', 'decided_at', 'decided_by', 'valid_until']
    actions = ['approve', 'reject']
    date_hierarchy = 'created_at'
    list_per_page = 50

    def has_add_permission(self, request):
        return False

    def changelist_view(self, request, extra_context=None):
        return super().changelist_view(request, {'title': _('Payments'), **(extra_context or {})})

    def change_view(self, request, object_id, form_url='', extra_context=None):
        return super().change_view(request, object_id, form_url, {'title': _('Payment'), **(extra_context or {})})

    @admin.display(description=gettext_lazy('Sent'), ordering='created_at')
    def sent(self, p):
        return format_html('<span title="{}">{}</span>', local_date(p.created_at, 'j M Y, H:i'),
                           localize_digits(naturaltime(p.created_at)))

    @admin.display(description=gettext_lazy('Buyer'), ordering='user__username')
    def buyer(self, p):
        checks = ngettext('%(n)s check', '%(n)s checks', p.checks) % {'n': localize_digits(p.checks)}
        return format_html('<span class="lr-who"><span class="lr-avatar" aria-hidden="true">{}</span>'
                           '<span>{}<small>{} · {}</small></span></span>',
                           p.user.get_username()[:1].upper(), p.user.get_username(), pack_name(p.pack), checks)

    @admin.display(description=gettext_lazy('Amount'), ordering='amount_bdt')
    def amount(self, p):
        return format_html('<span class="lr-money">{}</span>', taka(p.amount_bdt))

    @admin.display(description=gettext_lazy('Transaction ID'), ordering='trx_id')
    def trx(self, p):
        return format_html('<span class="lr-mono">{}</span><small class="lr-sub">{}</small>', p.trx_id,
                           _('from %(number)s') % {'number': localize_digits(p.sender_number)})

    @admin.display(description=gettext_lazy('Status'), ordering='status')
    def status_pill(self, p):
        extra = ''
        if p.status == Purchase.APPROVED and p.valid_until:
            extra = format_html('<small class="lr-sub">{}</small>',
                                _('valid to %(date)s') % {'date': local_date(p.valid_until)})
        short = {Purchase.PENDING: _('Waiting'), Purchase.APPROVED: _('Checks added'), Purchase.REJECTED: _('Not found')}
        return format_html('<span class="lr-pill lr-st-{}" title="{}">{}</span>{}', p.status, p.get_status_display(),
                           short.get(p.status, p.get_status_display()), extra)

    @admin.display(description='')
    def decide(self, p):
        if p.status != Purchase.PENDING:
            return ''
        url = lambda v: reverse('admin:decide_payment', args=[p.pk, v])
        return format_html(
            '<span class="lr-row-do">'
            '<button class="lr-btn lr-btn-ok lr-btn-sm" type="submit" formaction="{}" title="{}">{}</button>'
            '<button class="lr-btn lr-btn-ghost lr-btn-sm" type="submit" formaction="{}" title="{}">{}</button>'
            '</span>',
            url('approve'), _('Payment found in bKash: add the checks'), _('Received'),
            url('reject'), _('Payment not in bKash: reject'), _('Not found'))

    @admin.action(description=gettext_lazy('Payment received: add the checks'))
    def approve(self, request, queryset):
        done = sum(Purchase.approve(p.pk, request.user) for p in queryset)
        self.message_user(request, _('%(n)s payment(s) approved; checks added.') % {'n': localize_digits(done)},
                          messages.SUCCESS)

    @admin.action(description=gettext_lazy('Payment not found: reject'))
    def reject(self, request, queryset):
        done = sum(Purchase.reject(p.pk, request.user) for p in queryset)
        self.message_user(request, _('%(n)s payment(s) rejected.') % {'n': localize_digits(done)}, messages.WARNING)


@admin.register(Allowance)
class AllowanceAdmin(admin.ModelAdmin):
    def changelist_view(self, request, extra_context=None):
        return super().changelist_view(request, {'title': _('Check balances'), **(extra_context or {})})

    list_display = ['user', 'free_used', 'credits', 'credits_until', 'unlimited']
    list_filter = ['unlimited']
    search_fields = ['user__username', 'user__email']
    list_editable = ['credits', 'credits_until', 'unlimited']
