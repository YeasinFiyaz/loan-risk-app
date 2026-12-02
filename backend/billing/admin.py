from django.contrib import admin, messages
from django.contrib.humanize.templatetags.humanize import naturaltime
from django.urls import reverse
from django.utils.html import format_html

from loans.templatetags.money import taka

from .models import Allowance, Purchase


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
        return super().changelist_view(request, {'title': 'Payments', **(extra_context or {})})

    def change_view(self, request, object_id, form_url='', extra_context=None):
        return super().change_view(request, object_id, form_url, {'title': 'Payment', **(extra_context or {})})

    @admin.display(description='Sent', ordering='created_at')
    def sent(self, p):
        return format_html('<span title="{}">{}</span>', p.created_at.strftime('%d %b %Y, %H:%M'),
                           naturaltime(p.created_at))

    @admin.display(description='Buyer', ordering='user__username')
    def buyer(self, p):
        return format_html('<span class="lr-who"><span class="lr-avatar" aria-hidden="true">{}</span>'
                           '<span>{}<small>{} · {} checks</small></span></span>',
                           p.user.get_username()[:1].upper(), p.user.get_username(), p.pack.capitalize(), p.checks)

    @admin.display(description='Amount', ordering='amount_bdt')
    def amount(self, p):
        return format_html('<span class="lr-money">{}</span>', taka(p.amount_bdt))

    @admin.display(description='Transaction ID', ordering='trx_id')
    def trx(self, p):
        return format_html('<span class="lr-mono">{}</span><small class="lr-sub">from {}</small>', p.trx_id, p.sender_number)

    @admin.display(description='Status', ordering='status')
    def status_pill(self, p):
        extra = ''
        if p.status == Purchase.APPROVED and p.valid_until:
            extra = format_html('<small class="lr-sub">valid to {}</small>', p.valid_until.strftime('%d %b %Y'))
        short = {Purchase.PENDING: 'Waiting', Purchase.APPROVED: 'Checks added', Purchase.REJECTED: 'Not found'}
        return format_html('<span class="lr-pill lr-st-{}" title="{}">{}</span>{}', p.status, p.get_status_display(),
                           short.get(p.status, p.get_status_display()), extra)

    @admin.display(description='')
    def decide(self, p):
        if p.status != Purchase.PENDING:
            return ''
        url = lambda v: reverse('admin:decide_payment', args=[p.pk, v])
        return format_html(
            '<span class="lr-row-do">'
            '<button class="lr-btn lr-btn-ok lr-btn-sm" type="submit" formaction="{}" title="Payment found in bKash: add the checks">Received</button>'
            '<button class="lr-btn lr-btn-ghost lr-btn-sm" type="submit" formaction="{}" title="Payment not in bKash: reject">Not found</button>'
            '</span>', url('approve'), url('reject'))

    @admin.action(description='Payment received: add the checks')
    def approve(self, request, queryset):
        done = sum(Purchase.approve(p.pk, request.user) for p in queryset)
        self.message_user(request, f'{done} purchase(s) approved; checks added.', messages.SUCCESS)

    @admin.action(description='Payment not found: reject')
    def reject(self, request, queryset):
        done = sum(Purchase.reject(p.pk, request.user) for p in queryset)
        self.message_user(request, f'{done} purchase(s) rejected.', messages.WARNING)


@admin.register(Allowance)
class AllowanceAdmin(admin.ModelAdmin):
    def changelist_view(self, request, extra_context=None):
        return super().changelist_view(request, {'title': 'Check balances', **(extra_context or {})})

    list_display = ['user', 'free_used', 'credits', 'credits_until', 'unlimited']
    list_filter = ['unlimited']
    search_fields = ['user__username', 'user__email']
    list_editable = ['credits', 'credits_until', 'unlimited']
