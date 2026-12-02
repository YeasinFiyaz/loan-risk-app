from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from .scoring import BAND_LABELS, HOME_STATUSES, PURPOSES


class Assessment(models.Model):
    """One saved risk check made by a loan officer."""

    BAND_CHOICES = list(BAND_LABELS.items())
    DECISION_CHOICES = [
        ('PENDING', _('Pending')),
        ('APPROVED', _('Approved')),
        ('APPROVED_CONDITIONS', _('Approved with conditions')),
        ('DECLINED', _('Declined')),
    ]

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL,
                                   related_name='assessments')
    created_at = models.DateTimeField(auto_now_add=True)

    applicant_name = models.CharField(max_length=120)
    reference = models.CharField(_('file or account no.'), max_length=60, blank=True)

    # Loan
    loan_amount = models.DecimalField(max_digits=14, decimal_places=2)
    interest_rate = models.DecimalField(max_digits=5, decimal_places=2)
    tenure_months = models.PositiveSmallIntegerField()
    purpose = models.CharField(_('purpose'), max_length=30, choices=[(k, l) for k, l, _n in PURPOSES])

    # Income and work
    monthly_income = models.DecimalField(max_digits=14, decimal_places=2)
    existing_emi = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    employment_years = models.DecimalField(max_digits=4, decimal_places=1)
    home_status = models.CharField(max_length=10, choices=[(k, l) for k, l, _ in HOME_STATUSES])

    # Credit history (from the CIB report)
    credit_history_years = models.DecimalField(max_digits=4, decimal_places=1, default=0)
    late_payments_2y = models.PositiveSmallIntegerField(default=0)
    recent_applications_6m = models.PositiveSmallIntegerField(default=0)
    legal_records = models.PositiveSmallIntegerField(default=0)
    bankruptcies = models.PositiveSmallIntegerField(default=0)

    # Results
    emi = models.DecimalField(max_digits=14, decimal_places=2)
    probability = models.FloatField()
    percentile = models.PositiveSmallIntegerField()
    band = models.CharField(_('risk level'), max_length=10, choices=BAND_CHOICES)
    factors = models.JSONField(default=dict)
    warnings = models.JSONField(default=list)
    model_version = models.CharField(max_length=40)

    # Officer decision
    decision = models.CharField(_('decision'), max_length=20, choices=DECISION_CHOICES, default='PENDING')
    decision_note = models.TextField(blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    INPUT_FIELDS = [
        'loan_amount', 'interest_rate', 'tenure_months', 'purpose', 'monthly_income',
        'existing_emi', 'employment_years', 'home_status', 'credit_history_years', 'late_payments_2y',
        'recent_applications_6m', 'legal_records', 'bankruptcies',
    ]

    class Meta:
        ordering = ['-created_at']
        verbose_name = _('assessment')
        verbose_name_plural = _('assessments')
        indexes = [models.Index(fields=['created_by', '-created_at']), models.Index(fields=['band'])]

    def __str__(self):
        return f'{self.applicant_name} - {self.get_band_display()}'

    def inputs(self):
        return {f: getattr(self, f) for f in self.INPUT_FIELDS}

    @property
    def percent(self):
        return round(self.probability * 100, 1)
