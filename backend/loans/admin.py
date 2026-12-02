from django.contrib import admin

from .models import Assessment

admin.site.site_header = 'Loanrisk administration'
admin.site.site_title = 'Loanrisk admin'


@admin.register(Assessment)
class AssessmentAdmin(admin.ModelAdmin):
    list_display = ['created_at', 'applicant_name', 'reference', 'loan_amount', 'band', 'probability',
                    'decision', 'created_by']
    list_filter = ['band', 'decision', 'purpose', 'created_by']
    search_fields = ['applicant_name', 'reference']
    readonly_fields = ['created_at', 'emi', 'probability', 'percentile', 'band', 'factors', 'warnings',
                       'model_version']
    date_hierarchy = 'created_at'
