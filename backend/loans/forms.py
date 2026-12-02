from decimal import Decimal

from django import forms
from django.core import validators
from django.utils.translation import gettext_lazy as _, pgettext_lazy

from .models import Assessment
from .templatetags.money import to_ascii_digits

HELP = {
    'loan_amount': _('Amount requested, in Taka.'),
    'interest_rate': _('Yearly rate, for example 12.5'),
    'tenure_months': _('How many months to repay, for example 36'),
    'monthly_income': _('Take-home income from all sources, in Taka.'),
    'existing_emi': _('All current loan instalments per month. 0 if none.'),
    'employment_years': _('Years in the current job or business.'),
    'credit_history_years': _('Years since the first loan or card. 0 if this is the first.'),
    'late_payments_2y': _('Times a payment was 30 or more days late.'),
    'recent_applications_6m': _('Other loan applications made recently.'),
    'legal_records': _('Court cases or legal judgments over debt.'),
    'bankruptcies': _('Bankruptcy, or loans classified Bad/Loss or written off.'),
}

LABELS = {
    'applicant_name': _('Applicant name'),
    'reference': _('File or account no. (optional)'),
    'loan_amount': _('Loan amount (৳)'),
    'interest_rate': _('Interest rate (% per year)'),
    'tenure_months': _('Repayment period (months)'),
    'purpose': _('Purpose of the loan'),
    'monthly_income': _('Monthly income (৳)'),
    'existing_emi': _('Current instalments per month (৳)'),
    'employment_years': _('Years in job or business'),
    'home_status': pgettext_lazy('where the applicant lives', 'Home'),
    'credit_history_years': _('Years of credit history'),
    'late_payments_2y': _('Late payments, last 2 years'),
    'recent_applications_6m': _('Loan applications, last 6 months'),
    'legal_records': _('Court cases over debt'),
    'bankruptcies': _('Bankruptcy or written-off loans'),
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
    (_('The loan'), _('What the applicant is asking for.'),
     ['loan_amount', 'interest_rate', 'tenure_months', 'purpose']),
    (_('Income and work'), _('From salary slips, bank statements or trade records.'),
     ['monthly_income', 'existing_emi', 'employment_years', 'home_status']),
    (_('Credit history'), _('From the applicant\'s CIB report.'),
     ['credit_history_years', 'late_payments_2y', 'recent_applications_6m', 'legal_records', 'bankruptcies']),
]

# Fields shown in the "try different numbers" form
WHATIF_FIELDS = ['loan_amount', 'interest_rate', 'tenure_months', 'monthly_income', 'existing_emi']
NUMERIC_FIELDS = list(LIMITS)


class AssessmentForm(forms.ModelForm):
    class Meta:
        model = Assessment
        fields = ['applicant_name', 'reference'] + Assessment.INPUT_FIELDS
        labels = LABELS
        help_texts = HELP

    def __init__(self, data=None, *args, require_name=True, **kwargs):
        if data is not None:
            # Accept Bangla digits and thousands commas typed by the officer.
            data = data.copy()
            for key in list(data.keys()):
                base = key.split('-', 1)[-1]
                if base in NUMERIC_FIELDS:
                    data[key] = to_ascii_digits(data[key]).replace(',', '').strip()
        super().__init__(data, *args, **kwargs)
        self.fields['applicant_name'].required = require_name
        for name, (lo, hi) in LIMITS.items():
            f = self.fields[name]
            f.min_value, f.max_value = lo, hi
            f.validators += [validators.MinValueValidator(lo), validators.MaxValueValidator(hi)]
            f.required = True
            # Text boxes (not type=number) so Bangla digits can be typed; the phone keypad stays numeric.
            decimal = name in ('interest_rate', 'employment_years', 'credit_history_years')
            f.widget = forms.TextInput(attrs={'inputmode': 'decimal' if decimal else 'numeric',
                                              'autocomplete': 'off', 'spellcheck': 'false'})
            f.widget.is_required = True
            f.localize = False
        self.fields['purpose'].choices = [('', _('Choose a purpose'))] + list(self.fields['purpose'].choices)[1:]
        self.fields['home_status'].choices = [('', _('Choose one'))] + list(self.fields['home_status'].choices)[1:]
        self.fields['applicant_name'].widget.attrs.update({'autocomplete': 'off'})

    def sections(self):
        return [(title, note, [self[n] for n in names]) for title, note, names in SECTIONS]

    def clean(self):
        data = super().clean()
        income, emi_now = data.get('monthly_income'), data.get('existing_emi')
        if income and emi_now is not None and emi_now >= income:
            self.add_error('existing_emi', _('Current instalments cannot be equal to or more than monthly income.'))
        hist = data.get('credit_history_years')
        if hist == 0 and (data.get('late_payments_2y') or data.get('bankruptcies')):
            self.add_error('credit_history_years',
                           _('Late payments or write-offs mean the applicant has had a loan before, '
                             'so the history is more than 0 years.'))
        return data

    def inputs(self):
        return {f: self.cleaned_data[f] for f in Assessment.INPUT_FIELDS}


class DecisionForm(forms.ModelForm):
    class Meta:
        model = Assessment
        fields = ['decision', 'decision_note']
        labels = {'decision': _('Decision'), 'decision_note': _('Note (optional)')}
        widgets = {'decision_note': forms.Textarea(attrs={'rows': 3})}
