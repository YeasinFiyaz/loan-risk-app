from django.contrib import admin
from django.contrib.humanize.templatetags.humanize import naturaltime
from django.utils.html import format_html
from django.utils.translation import gettext as _, gettext_lazy


from .models import Assessment
from .templatetags.money import local_date, localize_digits, taka


@admin.register(Assessment)
class AssessmentAdmin(admin.ModelAdmin):
    list_display = ['applicant', 'loan', 'risk', 'decision_pill', 'officer', 'when']
    list_display_links = ['applicant']
    list_filter = ['band', 'decision', 'purpose', 'created_by']
    search_fields = ['applicant_name', 'reference']
    readonly_fields = ['created_at', 'emi', 'probability', 'percentile', 'band', 'factors', 'warnings',
                       'model_version']
    date_hierarchy = 'created_at'
    list_per_page = 50

    def changelist_view(self, request, extra_context=None):
        return super().changelist_view(request, {'title': _('Assessments'), **(extra_context or {})})

    @admin.display(description=gettext_lazy('Applicant'), ordering='applicant_name')
    def applicant(self, a):
        if a.reference:
            return format_html('{} <span class="lr-muted">· {}</span>', a.applicant_name, a.reference)
        return a.applicant_name

    @admin.display(description=gettext_lazy('Loan'), ordering='loan_amount')
    def loan(self, a):
        return format_html('<span class="lr-money">{}</span> <span class="lr-muted">· {}</span>',
                           taka(a.loan_amount), _('%(n)s mo') % {'n': localize_digits(a.tenure_months)})

    @admin.display(description=gettext_lazy('Risk'), ordering='probability')
    def risk(self, a):
        pct = round(a.probability * 100)
        return format_html('<span class="lr-band band-{}">{} · {}%</span>'
                           '<span class="lr-meter" aria-hidden="true"><i class="band-{}" style="width:{}%"></i></span>',
                           a.band.lower(), a.get_band_display(), localize_digits(pct), a.band.lower(), max(pct, 2))

    @admin.display(description=gettext_lazy('Decision'), ordering='decision')
    def decision_pill(self, a):
        return format_html('<span class="lr-pill lr-dec-{}">{}</span>', a.decision.lower(), a.get_decision_display())

    @admin.display(description=gettext_lazy('Officer'), ordering='created_by__username')
    def officer(self, a):
        return a.created_by or format_html('<span class="lr-muted">{}</span>', _('Visitor'))

    @admin.display(description=gettext_lazy('When'), ordering='created_at')
    def when(self, a):
        return format_html('<span title="{}">{}</span>', local_date(a.created_at, 'j M Y, H:i'),
                           localize_digits(naturaltime(a.created_at)))
