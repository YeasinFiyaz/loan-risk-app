from django.contrib import admin, messages

from .models import Allowance, Purchase


@admin.register(Purchase)
class PurchaseAdmin(admin.ModelAdmin):
    list_display = ['created_at', 'user', 'checks', 'amount_bdt', 'sender_number', 'trx_id', 'status', 'valid_until']
    list_filter = ['status', 'pack', 'method']
    search_fields = ['trx_id', 'sender_number', 'user__username', 'user__email']
    readonly_fields = ['user', 'pack', 'checks', 'price_usd', 'amount_bdt', 'days', 'method', 'sender_number',
                       'trx_id', 'status', 'created_at', 'decided_at', 'decided_by', 'valid_until']
    actions = ['approve', 'reject']
    date_hierarchy = 'created_at'

    def has_add_permission(self, request):
        return False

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
    list_display = ['user', 'free_used', 'credits', 'credits_until', 'unlimited']
    list_filter = ['unlimited']
    search_fields = ['user__username', 'user__email']
    list_editable = ['credits', 'credits_until', 'unlimited']
