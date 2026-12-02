"""
Risk scoring: turns a loan officer's answers into model features, runs the
XGBoost model, explains the result and computes "what if" alternatives.

Pure Python + numpy + xgboost. No database access here.
"""
import json
import math
from bisect import bisect_right
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np
import xgboost as xgb
from django.conf import settings

BANDS = ['LOW', 'MEDIUM', 'HIGH', 'VERY_HIGH']
BAND_LABELS = {'LOW': 'Low risk', 'MEDIUM': 'Medium risk', 'HIGH': 'High risk', 'VERY_HIGH': 'Very high risk'}
BAND_ACTIONS = {
    'LOW': 'Normal approval process.',
    'MEDIUM': 'Approve with the usual checks. Verify income documents and CIB report.',
    'HIGH': 'Senior review needed. Consider a smaller amount, a guarantor or collateral.',
    'VERY_HIGH': 'Decline or restructure. Risk is well above typical borrowers.',
}

# Officer-facing choices -> category the model was trained on
PURPOSES = [
    ('small_business',     'Small business or trade',        'small_business'),
    ('home_improvement',   'Home repair or renovation',      'home_improvement'),
    ('house',              'Buy or build a house',           'house'),
    ('vehicle',            'Vehicle (car, motorbike, CNG)',  'car'),
    ('medical',            'Medical treatment',              'medical'),
    ('education',          'Education',                      'educational'),
    ('wedding',            'Wedding or family event',        'wedding'),
    ('pay_off_loans',      'Pay off other loans',            'debt_consolidation'),
    ('credit_card',        'Clear credit card balance',      'credit_card'),
    ('household_goods',    'Household goods or appliances',  'major_purchase'),
    ('moving',             'Moving or relocation',           'moving'),
    ('travel',             'Travel',                         'vacation'),
    ('solar',              'Solar or renewable energy',      'renewable_energy'),
    ('other',              'Other',                          'other'),
]
PURPOSE_TO_MODEL = {k: m for k, _, m in PURPOSES}
PURPOSE_LABELS = {k: label for k, label, _ in PURPOSES}

# In the US data the "MORTGAGE" group is simply homeowners (most US owners have one);
# owners who have fully paid off are a small, unusual group there. So any Bangladeshi
# homeowner is treated as a homeowner, and a rent-free family house as "OWN".
HOME_STATUSES = [
    ('RENT',     'Rented',                         'RENT'),
    ('OWN',      'Own house, no home loan',        'MORTGAGE'),
    ('OWN_LOAN', 'Own house, paying a home loan',  'MORTGAGE'),
    ('FAMILY',   'Family house, no rent',          'OWN'),
]
HOME_TO_MODEL = {k: m for k, _, m in HOME_STATUSES}
HOME_LABELS = {k: label for k, label, _ in HOME_STATUSES}

# Ratio features where values outside the training range make the result less reliable
# (label, side): only the side where an unusual value makes the score less reliable.
# Very low debt is not a concern; a very short credit history is.
RANGE_CHECKED = {
    'payment_to_income': ('New instalment as % of income', 'high'),
    'loan_to_income': ('Loan compared with yearly income', 'high'),
    'dti': ('Existing instalments as % of income', 'high'),
    'credit_history_years': ('Years of credit history', 'low'),
}


@lru_cache(maxsize=1)
def _load():
    path = settings.ML_MODEL_PATH
    booster = xgb.Booster()
    booster.load_model(str(path / 'model.json'))
    with open(path / 'meta.json') as f:
        meta = json.load(f)
    return booster, meta


def model_meta():
    return _load()[1]


def emi(principal, annual_rate, months):
    """Monthly instalment for a reducing-balance loan."""
    principal, months = float(principal), int(months)
    r = float(annual_rate) / 12 / 100
    if r == 0:
        return principal / months
    f = (1 + r) ** months
    return principal * r * f / (f - 1)


def principal_for_emi(payment, annual_rate, months):
    """Largest principal that a monthly payment can repay."""
    r = float(annual_rate) / 12 / 100
    if payment <= 0:
        return 0.0
    if r == 0:
        return payment * months
    f = (1 + r) ** months
    return payment * (f - 1) / (r * f)


def derived(inp):
    """Ratios a banker cares about, from the raw answers."""
    income = float(inp['monthly_income'])
    instalment = emi(inp['loan_amount'], inp['interest_rate'], inp['tenure_months'])
    return {
        'emi': instalment,
        'dti': 100 * float(inp['existing_emi']) / income,
        'payment_to_income': 100 * instalment / income,
        'loan_to_income': float(inp['loan_amount']) / (income * 12),
        'total_burden': 100 * (float(inp['existing_emi']) + instalment) / income,
    }


def features(inp, meta):
    d = derived(inp)
    return {
        'term_months': float(inp['tenure_months']),
        'emp_length': min(float(inp['employment_years']), 10.0),
        'home_ownership': float(meta['home_categories'].index(HOME_TO_MODEL[inp['home_status']])),
        'purpose': float(meta['purpose_categories'].index(PURPOSE_TO_MODEL[inp['purpose']])),
        'dti': d['dti'],
        'payment_to_income': d['payment_to_income'],
        'loan_to_income': d['loan_to_income'],
        'delinq_2yrs': float(inp['late_payments_2y']),
        'pub_rec': float(inp['legal_records']),
        'pub_rec_bankruptcies': float(inp['bankruptcies']),
        'inq_last_6mths': float(inp['recent_applications_6m']),
        'credit_history_years': float(inp['credit_history_years']),
    }


def _matrix(rows, meta):
    arr = np.array([[r[f] for f in meta['features']] for r in rows], dtype=float)
    return xgb.DMatrix(arr, feature_names=meta['features'])


def _iters(meta):
    return (0, meta['best_iteration'] + 1)


def probabilities(inputs_list):
    booster, meta = _load()
    rows = [features(i, meta) for i in inputs_list]
    return [float(p) for p in booster.predict(_matrix(rows, meta), iteration_range=_iters(meta))]


def band_for(p, meta):
    c = meta['band_cutoffs']
    if p < c['LOW']:
        return 'LOW'
    if p < c['MEDIUM']:
        return 'MEDIUM'
    if p < c['HIGH']:
        return 'HIGH'
    return 'VERY_HIGH'


def percentile_for(p, meta):
    """Share (0-100) of past borrowers who had a LOWER predicted risk."""
    return max(0, min(100, bisect_right(meta['percentile_grid'], p) - 1))


def _plural(n, word):
    n = int(round(n))
    return f'{n} {word}' + ('' if n == 1 else 's')


def describe(name, value, inp):
    """Plain-language sentence for one factor."""
    if name == 'payment_to_income':
        return f'New instalment takes {value:.0f}% of monthly income'
    if name == 'loan_to_income':
        return f'Loan equals {value * 12:.1f} months of income'
    if name == 'dti':
        return ('No other loan instalments' if value == 0
                else f'Existing instalments take {value:.0f}% of income')
    if name == 'term_months':
        return f'Repayment period of {int(value)} months'
    if name == 'emp_length':
        return f'{float(inp["employment_years"]):g} years in current job or business'
    if name == 'home_ownership':
        return f'Home: {HOME_LABELS[inp["home_status"]].lower()}'
    if name == 'purpose':
        return f'Purpose: {PURPOSE_LABELS[inp["purpose"]].lower()}'
    if name == 'delinq_2yrs':
        return 'No late payments in the last 2 years' if value == 0 else f'{_plural(value, "late payment")} in the last 2 years'
    if name == 'pub_rec':
        return 'No court cases over debt' if value == 0 else f'{_plural(value, "court case")} over debt'
    if name == 'pub_rec_bankruptcies':
        return 'No bankruptcy or written-off loan' if value == 0 else f'{_plural(value, "bankruptcy or written-off loan")}'
    if name == 'inq_last_6mths':
        return 'No other loan applications in 6 months' if value == 0 else f'{_plural(value, "loan application")} in the last 6 months'
    if name == 'credit_history_years':
        return ('First loan or card (no credit history)' if value == 0
                else f'{value:g} years since first loan or card')
    return name


def _strength(c):
    c = abs(c)
    return 'strong' if c >= 0.25 else 'moderate' if c >= 0.08 else 'slight'


@dataclass
class Result:
    probability: float
    band: str
    percentile: int
    emi: float
    dti: float
    payment_to_income: float
    loan_to_income: float
    total_burden: float
    raising: list = field(default_factory=list)
    lowering: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def band_label(self):
        return BAND_LABELS[self.band]

    @property
    def action(self):
        return BAND_ACTIONS[self.band]

    @property
    def percent(self):
        return round(self.probability * 100, 1)

    @property
    def factors(self):
        return {'raising': self.raising, 'lowering': self.lowering}


def assess(inp):
    booster, meta = _load()
    feats = features(inp, meta)
    dm = _matrix([feats], meta)
    p = float(booster.predict(dm, iteration_range=_iters(meta))[0])
    contribs = booster.predict(dm, pred_contribs=True, iteration_range=_iters(meta))[0]

    items = []
    for name, c in zip(meta['features'], contribs[:-1]):
        if abs(c) < 0.02:
            continue
        items.append({'text': describe(name, feats[name], inp), 'strength': _strength(c), 'weight': round(float(c), 4)})
    raising = sorted([i for i in items if i['weight'] > 0], key=lambda i: -i['weight'])[:4]
    lowering = sorted([i for i in items if i['weight'] < 0], key=lambda i: i['weight'])[:3]

    warnings = []
    for name, (label, side) in RANGE_CHECKED.items():
        lo, hi = meta['ranges_p1_p99'][name]
        v = feats[name]
        if (side == 'high' and v > hi) or (side == 'low' and v < lo):
            warnings.append(f'{label} is outside what the model learned from '
                            f'(typical range {_fmt_range(name, lo, hi)}). Treat the score with extra care.')
    if not 36 <= int(inp['tenure_months']) <= 60:
        warnings.append('The model learned from 3- and 5-year loans. For other periods the score is an approximation.')

    d = derived(inp)
    return Result(probability=p, band=band_for(p, meta), percentile=percentile_for(p, meta),
                  emi=d['emi'], dti=d['dti'], payment_to_income=d['payment_to_income'],
                  loan_to_income=d['loan_to_income'], total_burden=d['total_burden'],
                  raising=raising, lowering=lowering, warnings=warnings)


def _fmt_range(name, lo, hi):
    if name == 'loan_to_income':
        return f'{lo * 12:.1f} to {hi * 12:.1f} months of income'
    if name == 'credit_history_years':
        return f'{lo:.0f} to {hi:.0f} years'
    return f'{lo:.0f}% to {hi:.0f}%'


def _round_down(x, step):
    return math.floor(x / step) * step


def max_amount_for_band(inp, band='LOW', upper=None):
    """Largest loan amount (same rate and period) that stays inside `band` or better.
    Returns None if even a small loan is outside it."""
    meta = model_meta()
    limit = meta['band_cutoffs'][band]
    hi = float(upper or inp['loan_amount']) * 4
    lo = 1000.0
    if probabilities([{**inp, 'loan_amount': lo}])[0] >= limit:
        return None
    if probabilities([{**inp, 'loan_amount': hi}])[0] < limit:
        return _round_down(hi, 1000)
    for _ in range(25):
        mid = (lo + hi) / 2
        if probabilities([{**inp, 'loan_amount': mid}])[0] < limit:
            lo = mid
        else:
            hi = mid
    return _round_down(lo, 1000)


def max_amount_for_burden(inp, limit_pct=None):
    """Largest loan amount that keeps all instalments within the debt-burden limit."""
    limit_pct = settings.DEBT_BURDEN_LIMIT if limit_pct is None else limit_pct
    room = float(inp['monthly_income']) * limit_pct / 100 - float(inp['existing_emi'])
    return _round_down(max(0.0, principal_for_emi(room, inp['interest_rate'], inp['tenure_months'])), 1000)


def scenarios(inp):
    """A few common restructuring options, each re-scored."""
    amount = float(inp['loan_amount'])
    options = [
        ('Loan amount 20% smaller', {'loan_amount': _round_down(amount * 0.8, 1000) or amount * 0.8}),
        ('Loan amount 40% smaller', {'loan_amount': _round_down(amount * 0.6, 1000) or amount * 0.6}),
    ]
    longer = min(int(inp['tenure_months']) + 12, 360)
    if longer != int(inp['tenure_months']):
        options.append((f'Repay over {longer} months', {'tenure_months': longer}))
    if float(inp['existing_emi']) > 0:
        options.append(('Other loans paid down by half', {'existing_emi': float(inp['existing_emi']) / 2}))
    variants = [{**inp, **changes} for _, changes in options]
    meta = model_meta()
    out = []
    for (label, changes), v, p in zip(options, variants, probabilities(variants)):
        d = derived(v)
        out.append({'label': label, 'probability': round(p * 100, 1), 'band': band_for(p, meta),
                    'band_label': BAND_LABELS[band_for(p, meta)], 'emi': d['emi'],
                    'loan_amount': float(v['loan_amount'])})
    return out
