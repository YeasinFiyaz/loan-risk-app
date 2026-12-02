"""Example applicants for the home page. They are illustrations, not real people:
the page labels them as examples, and every score is computed by the real model."""
from django.utils.translation import gettext_lazy as _

BASE = {
    'interest_rate': 12, 'tenure_months': 36, 'existing_emi': 0, 'employment_years': 6,
    'home_status': 'RENT', 'credit_history_years': 8, 'late_payments_2y': 0,
    'recent_applications_6m': 0, 'legal_records': 0, 'bankruptcies': 0,
}


def _row(name, place, **inputs):
    return {'name': name, 'place': place, 'inputs': {**BASE, **inputs}}


RAHIMA = _('Rahima Begum')

BOARD = [
    _row(_('Nasrin Akter'), _('Rajshahi'), loan_amount=150000, purpose='home_improvement', monthly_income=60000,
         employment_years=10, credit_history_years=15, home_status='OWN'),
    _row(_('Abdul Kader'), _('Bogura'), loan_amount=250000, purpose='solar', monthly_income=70000,
         credit_history_years=12, home_status='FAMILY', tenure_months=48),
    _row(_('Shirin Sultana'), _('Dhaka'), loan_amount=500000, purpose='vehicle', monthly_income=100000,
         tenure_months=60, home_status='FAMILY'),
    _row(RAHIMA, _('Narayanganj'), loan_amount=250000, purpose='small_business', monthly_income=60000,
         employment_years=8, credit_history_years=12, home_status='OWN'),
    _row(_('Mizanur Rahman'), _('Chattogram'), loan_amount=400000, purpose='pay_off_loans', monthly_income=80000,
         existing_emi=12000, recent_applications_6m=2),
    _row(_('Karim Uddin'), _('Cumilla'), loan_amount=800000, purpose='small_business', monthly_income=60000,
         existing_emi=5000, late_payments_2y=2, recent_applications_6m=3),
    _row(_('Jamal Hossain'), _('Khulna'), loan_amount=1500000, purpose='small_business', monthly_income=60000,
         existing_emi=20000, bankruptcies=1, tenure_months=60),
]
OPEN_ROW = 3   # Rahima's row is shown open, with her reasons

WALKTHROUGH = {
    'name': RAHIMA,
    'inputs': BOARD[OPEN_ROW]['inputs'],
}
