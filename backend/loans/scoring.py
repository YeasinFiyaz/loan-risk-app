"""
Risk scoring: turns a loan officer's answers into model features, runs the
XGBoost model, explains the result and computes "what if" alternatives.

Pure Python + numpy + xgboost. No database access here. Every sentence shown
to people is translatable (English / Bangla).
"""
import json
import math
from bisect import bisect_right
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np
import xgboost as xgb
from django.conf import settings
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.utils.translation import ngettext

from .templatetags.money import localize_digits, taka

BANDS = ['LOW', 'MEDIUM', 'HIGH', 'VERY_HIGH']
BAND_LABELS = {
    'LOW': gettext_lazy('Low risk'),
    'MEDIUM': gettext_lazy('Medium risk'),
    'HIGH': gettext_lazy('High risk'),
    'VERY_HIGH': gettext_lazy('Very high risk'),
}
BAND_ACTIONS = {
    'LOW': gettext_lazy('Normal approval process.'),
    'MEDIUM': gettext_lazy('Approve with the usual checks. Verify income documents and the CIB report.'),
    'HIGH': gettext_lazy('Senior review needed. Consider a smaller amount, a guarantor or collateral.'),
    'VERY_HIGH': gettext_lazy('Decline or restructure. Risk is well above typical borrowers.'),
}

# Officer-facing choices -> category the model was trained on
PURPOSES = [
    ('small_business',   gettext_lazy('Small business or trade'),       'small_business'),
    ('home_improvement', gettext_lazy('Home repair or renovation'),     'home_improvement'),
    ('house',            gettext_lazy('Buy or build a house'),          'house'),
    ('vehicle',          gettext_lazy('Vehicle (car, motorbike, CNG)'), 'car'),
    ('medical',          gettext_lazy('Medical treatment'),             'medical'),
    ('education',        gettext_lazy('Education'),                     'educational'),
    ('wedding',          gettext_lazy('Wedding or family event'),       'wedding'),
    ('pay_off_loans',    gettext_lazy('Pay off other loans'),           'debt_consolidation'),
    ('credit_card',      gettext_lazy('Clear credit card balance'),     'credit_card'),
    ('household_goods',  gettext_lazy('Household goods or appliances'), 'major_purchase'),
    ('moving',           gettext_lazy('Moving or relocation'),          'moving'),
    ('travel',           gettext_lazy('Travel'),                        'vacation'),
    ('solar',            gettext_lazy('Solar or renewable energy'),     'renewable_energy'),
    ('other',            gettext_lazy('Other'),                         'other'),
]
PURPOSE_TO_MODEL = {k: m for k, _l, m in PURPOSES}
PURPOSE_LABELS = {k: label for k, label, _m in PURPOSES}

# In the US data the "MORTGAGE" group is simply homeowners (most US owners have one);
# owners who have fully paid off are a small, unusual group there. So any Bangladeshi
# homeowner is treated as a homeowner, and a rent-free family house as "OWN".
HOME_STATUSES = [
    ('RENT',     gettext_lazy('Rented'),                        'RENT'),
    ('OWN',      gettext_lazy('Own house, no home loan'),       'MORTGAGE'),
    ('OWN_LOAN', gettext_lazy('Own house, paying a home loan'), 'MORTGAGE'),
    ('FAMILY',   gettext_lazy('Family house, no rent'),         'OWN'),
]
HOME_TO_MODEL = {k: m for k, _l, m in HOME_STATUSES}
HOME_LABELS = {k: label for k, label, _m in HOME_STATUSES}

# (label, side): only the side where an unusual value makes the score less reliable.
# Very low debt is not a concern; a very short credit history is.
RANGE_CHECKED = {
    'payment_to_income': (gettext_lazy('The new instalment as a share of income'), 'high'),
    'loan_to_income': (gettext_lazy('The loan compared with yearly income'), 'high'),
    'dti': (gettext_lazy('Existing instalments as a share of income'), 'high'),
    'credit_history_years': (gettext_lazy('The length of credit history'), 'low'),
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


def _n(value, digits=0):
    """A number in the active language's digits."""
    return localize_digits(f'{value:.{digits}f}' if digits else f'{round(value):d}')


def describe(name, value, inp):
    """Plain-language sentence for one factor, in the active language."""
    v = int(round(value))
    if name == 'payment_to_income':
        return _('The new instalment takes %(pct)s%% of monthly income') % {'pct': _n(value)}
    if name == 'loan_to_income':
        return _('The loan equals %(months)s months of income') % {'months': _n(value * 12, 1)}
    if name == 'dti':
        if value == 0:
            return _('No other loan instalments')
        return _('Existing instalments take %(pct)s%% of income') % {'pct': _n(value)}
    if name == 'term_months':
        return _('Repayment over %(months)s months') % {'months': _n(value)}
    if name == 'emp_length':
        years = float(inp['employment_years'])
        return _('%(years)s years in the current job or business') % {'years': localize_digits(f'{years:g}')}
    if name == 'home_ownership':
        return _('Home: %(home)s') % {'home': HOME_LABELS[inp['home_status']]}
    if name == 'purpose':
        return _('Purpose: %(purpose)s') % {'purpose': PURPOSE_LABELS[inp['purpose']]}
    if name == 'delinq_2yrs':
        if v == 0:
            return _('No late payments in the last 2 years')
        return ngettext('%(n)s late payment in the last 2 years', '%(n)s late payments in the last 2 years',
                        v) % {'n': _n(v)}
    if name == 'pub_rec':
        if v == 0:
            return _('No court cases over debt')
        return ngettext('%(n)s court case over debt', '%(n)s court cases over debt', v) % {'n': _n(v)}
    if name == 'pub_rec_bankruptcies':
        if v == 0:
            return _('No bankruptcy or written-off loan')
        return ngettext('%(n)s bankruptcy or written-off loan', '%(n)s bankruptcies or written-off loans',
                        v) % {'n': _n(v)}
    if name == 'inq_last_6mths':
        if v == 0:
            return _('No other loan applications in 6 months')
        return ngettext('%(n)s loan application in the last 6 months',
                        '%(n)s loan applications in the last 6 months', v) % {'n': _n(v)}
    if name == 'credit_history_years':
        if value == 0:
            return _('First loan or card (no credit history)')
        return _('%(years)s years since the first loan or card') % {'years': localize_digits(f'{value:g}')}
    return name


def _strength(c):
    c = abs(c)
    return 'strong' if c >= 0.25 else 'moderate' if c >= 0.08 else 'slight'


STRENGTH_LABELS = {
    'strong': gettext_lazy('strong'),
    'moderate': gettext_lazy('moderate'),
    'slight': gettext_lazy('slight'),
}


def with_text(items, inp):
    """Add the sentence and strength label (in the active language) to stored factors."""
    out = []
    for i in items:
        i = dict(i)
        if 'feature' in i:
            i['text'] = describe(i['feature'], i['value'], inp)
        i['strength_label'] = STRENGTH_LABELS.get(i.get('strength'), '')
        out.append(i)
    return out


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
        """What is stored in the database: no sentences, so they can be shown in any language."""
        keep = ('feature', 'value', 'weight', 'strength')
        return {k: [{f: i[f] for f in keep} for i in getattr(self, k)] for k in ('raising', 'lowering')}


def warnings_for(inp, feats=None):
    meta = model_meta()
    feats = feats or features(inp, meta)
    out = []
    for name, (label, side) in RANGE_CHECKED.items():
        lo, hi = meta['ranges_p1_p99'][name]
        v = feats[name]
        if (side == 'high' and v > hi) or (side == 'low' and v < lo):
            out.append(_('%(what)s is outside what the model learned from (usually %(range)s). '
                         'Treat the score with extra care.') % {'what': label, 'range': _fmt_range(name, lo, hi)})
    if not 36 <= int(inp['tenure_months']) <= 60:
        out.append(_('The model learned from 3- and 5-year loans. For other periods the score is an approximation.'))
    return out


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
        items.append({'feature': name, 'value': round(float(feats[name]), 4),
                      'weight': round(float(c), 4), 'strength': _strength(c)})
    raising = sorted([i for i in items if i['weight'] > 0], key=lambda i: -i['weight'])[:4]
    lowering = sorted([i for i in items if i['weight'] < 0], key=lambda i: i['weight'])[:3]

    d = derived(inp)
    return Result(probability=p, band=band_for(p, meta), percentile=percentile_for(p, meta),
                  emi=d['emi'], dti=d['dti'], payment_to_income=d['payment_to_income'],
                  loan_to_income=d['loan_to_income'], total_burden=d['total_burden'],
                  raising=with_text(raising, inp), lowering=with_text(lowering, inp),
                  warnings=warnings_for(inp, feats))


def _fmt_range(name, lo, hi):
    if name == 'loan_to_income':
        return _('%(lo)s to %(hi)s months of income') % {'lo': _n(lo * 12, 1), 'hi': _n(hi * 12, 1)}
    if name == 'credit_history_years':
        return _('%(lo)s to %(hi)s years') % {'lo': _n(lo), 'hi': _n(hi)}
    return _('%(lo)s%% to %(hi)s%%') % {'lo': _n(lo), 'hi': _n(hi)}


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
    for _i in range(25):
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
        (_('Loan %(pct)s%% smaller') % {'pct': _n(20)}, {'loan_amount': _round_down(amount * 0.8, 1000) or amount * 0.8}),
        (_('Loan %(pct)s%% smaller') % {'pct': _n(40)}, {'loan_amount': _round_down(amount * 0.6, 1000) or amount * 0.6}),
    ]
    longer = min(int(inp['tenure_months']) + 12, 360)
    if longer != int(inp['tenure_months']):
        options.append((_('Repay over %(months)s months') % {'months': _n(longer)}, {'tenure_months': longer}))
    if float(inp['existing_emi']) > 0:
        options.append((_('Other loans paid down by half'), {'existing_emi': float(inp['existing_emi']) / 2}))
    variants = [{**inp, **changes} for _l, changes in options]
    meta = model_meta()
    out = []
    for (label, changes), v, p in zip(options, variants, probabilities(variants)):
        d = derived(v)
        band = band_for(p, meta)
        out.append({'label': label, 'probability': round(p * 100, 1), 'band': band,
                    'band_label': BAND_LABELS[band], 'emi': d['emi'], 'loan_amount': float(v['loan_amount']),
                    'amount_changed': 'loan_amount' in changes})
    return out
