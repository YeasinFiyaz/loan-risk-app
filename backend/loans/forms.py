from decimal import Decimal

from django import forms
from django.core import validators

from .models import Assessment

HELP = {
    'loan_amount': 'Amount requested, in Taka.',
    'interest_rate': 'Yearly rate, e.g. 12.5',
    'tenure_months': 'How many months to repay, e.g. 36',
    'monthly_income': 'Take-home income from all sources, in Taka.',
    'existing_emi': 'Total of all current loan instalments per month. 0 if none.',
    'employment_years': 'Years in current job or business.',
    'credit_history_years': 'Years since the first loan or card. 0 if this is the first.',
    'late_payments_2y': 'Times a payment was 30+ days late, last 2 years.',
    'recent_applications_6m': 'Other loan applications in the last 6 months.',
    'legal_records': 'Court cases or legal judgments over debt.',
    'bankruptcies': 'Bankruptcy, or loans classified Bad/Loss or written off.',
}

LABELS = {
    'applicant_name': 'Applicant name',
    'reference': 'File or account no. (optional)',
    'loan_amount': 'Loan amount (৳)',
    'interest_rate': 'Interest rate (% per year)',
    'tenure_months': 'Repayment period (months)',
    'purpose': 'Purpose of the loan',
    'monthly_income': 'Monthly income (৳)',
    'existing_emi': 'Current loan instalments per month (৳)',
    'employment_years': 'Years in job or business',
    'home_status': 'Home',
    'credit_history_years': 'Years of credit history',
    'late_payments_2y': 'Late payments (last 2 years)',
    'recent_applications_6m': 'Loan applications (last 6 months)',
    'legal_records': 'Court cases over debt',
    'bankruptcies': 'Bankruptcy or written-off loans',
}

LIMITS = {
    'loan_amount': (Decimal('1000'), Decimal('100000000')),
    'interest_rate': (Decimal('0'), Decimal('40')),
    'tenure_months': (3, 360),
    'monthly_income': (Decimal('1000'), Decimal('100000000')),
    'existing_emi': (Decimal('0'), Decimal('100000000')),
    'employment_years': (Decimal('0'), Decimal('60')),
    'credit_history_years': (Decimal('0'), Decimal('70')),
    'late_payments_2y': (0, 50),
    'recent_applications_6m': (0, 50),
    'legal_records': (0, 20),
    'bankruptcies': (0, 20),
}

SECTIONS = [
    ('The loan', ['loan_amount', 'interest_rate', 'tenure_months', 'purpose']),
    ('Income and work', ['monthly_income', 'existing_emi', 'employment_years', 'home_status']),
    ('Credit history (CIB report)', ['credit_history_years', 'late_payments_2y', 'recent_applications_6m',
                                     'legal_records', 'bankruptcies']),
]

# Fields shown in the "try different numbers" form
WHATIF_FIELDS = ['loan_amount', 'interest_rate', 'tenure_months', 'monthly_income', 'existing_emi']


class AssessmentForm(forms.ModelForm):
    class Meta:
        model = Assessment
        fields = ['applicant_name', 'reference'] + Assessment.INPUT_FIELDS
        labels = LABELS
        help_texts = HELP

    def __init__(self, *args, require_name=True, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['applicant_name'].required = require_name
        for name, (lo, hi) in LIMITS.items():
            f = self.fields[name]
            f.min_value, f.max_value = lo, hi
            f.validators += [validators.MinValueValidator(lo), validators.MaxValueValidator(hi)]
            f.widget.attrs.update({'min': lo, 'max': hi})
            f.required = True
        for name in ['loan_amount', 'monthly_income', 'existing_emi']:
            self.fields[name].widget.attrs.update({'step': '1', 'inputmode': 'numeric'})
        for name in ['interest_rate', 'employment_years', 'credit_history_years']:
            self.fields[name].widget.attrs.update({'step': '0.1', 'inputmode': 'decimal'})
        self.fields['purpose'].choices = [('', 'Choose a purpose')] + list(self.fields['purpose'].choices)[1:]
        self.fields['home_status'].choices = [('', 'Choose one')] + list(self.fields['home_status'].choices)[1:]

    def sections(self):
        return [(title, [self[n] for n in names]) for title, names in SECTIONS]

    def clean(self):
        data = super().clean()
        income, emi_now = data.get('monthly_income'), data.get('existing_emi')
        if income and emi_now is not None and emi_now >= income:
            self.add_error('existing_emi', 'Current instalments cannot be equal to or more than monthly income.')
        hist = data.get('credit_history_years')
        if hist == 0 and (data.get('late_payments_2y') or data.get('bankruptcies')):
            self.add_error('credit_history_years',
                           'Late payments or write-offs mean the applicant has had a loan before, so history is more than 0.')
        return data

    def inputs(self):
        return {f: self.cleaned_data[f] for f in Assessment.INPUT_FIELDS}


class DecisionForm(forms.ModelForm):
    class Meta:
        model = Assessment
        fields = ['decision', 'decision_note']
        labels = {'decision': 'Decision', 'decision_note': 'Note (optional)'}
        widgets = {'decision_note': forms.Textarea(attrs={'rows': 3})}
