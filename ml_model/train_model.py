"""
Train the Loanrisk default-risk model.

Data: LendingClub accepted loans 2007-2018Q4 (public; mirrored on Hugging Face as
codesignal/lending-club-loan-accepted). Only finished loans are used:
"Fully Paid" = 0, "Charged Off" = 1.

Design choices (so the model can be used for Bangladeshi borrowers):
  * No "loan grade" and no FICO score - a Bangladeshi applicant has neither.
  * No absolute money amounts (USD). Money only enters as ratios
    (payment-to-income, loan-to-income, debt-to-income), which do not depend
    on currency or price level.
  * Monotone constraints so the model behaves logically: e.g. a smaller loan,
    fewer late payments or a longer credit history can never raise the risk.
  * No counts of credit accounts (open, total, mortgage). In the US data a thin
    credit file is a warning sign; in Bangladesh it is normal, so these would
    unfairly push every Bangladeshi applicant towards "high risk".
  * No class re-weighting, so the output is a real default probability.

Usage:
    python train_model.py --data E:/Projects/Loanrisk_dataset/accepted_2007_to_2018Q4.csv
Writes saved_model/model.json and saved_model/meta.json.
"""
import argparse
import json
import os
from datetime import date

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split
from xgboost import XGBClassifier

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, 'saved_model')

HOME_CATEGORIES = ['MORTGAGE', 'OTHER', 'OWN', 'RENT']
PURPOSE_CATEGORIES = sorted([
    'car', 'credit_card', 'debt_consolidation', 'educational', 'home_improvement',
    'house', 'major_purchase', 'medical', 'moving', 'other', 'renewable_energy',
    'small_business', 'vacation', 'wedding',
])

# feature name -> monotone direction (+1 raises risk, -1 lowers risk, 0 free)
FEATURES = {
    'term_months':            +1,
    'emp_length':              0,
    'home_ownership':          0,
    'purpose':                 0,
    'dti':                    +1,
    'payment_to_income':      +1,
    'loan_to_income':         +1,
    'delinq_2yrs':            +1,
    'pub_rec':                +1,
    'pub_rec_bankruptcies':   +1,
    'inq_last_6mths':         +1,
    'credit_history_years':   -1,
}
FEATURE_NAMES = list(FEATURES)

# Risk bands by percentile of the historical borrower population.
BAND_PERCENTILES = {'LOW': 40, 'MEDIUM': 70, 'HIGH': 90}   # VERY_HIGH = above 90th


def load(path):
    cols = ['loan_status', 'loan_amnt', 'term', 'installment', 'emp_length',
            'home_ownership', 'annual_inc', 'purpose', 'dti', 'delinq_2yrs',
            'earliest_cr_line', 'issue_d', 'inq_last_6mths',
            'pub_rec', 'pub_rec_bankruptcies']
    print('Reading CSV (about 2 minutes)...')
    df = pd.read_csv(path, usecols=cols, low_memory=False)
    df = df[df['loan_status'].isin(['Fully Paid', 'Charged Off'])].copy()
    df['TARGET'] = (df['loan_status'] == 'Charged Off').astype(int)
    print(f'{len(df):,} finished loans, default rate {df.TARGET.mean():.2%}')
    return df


def build_features(df):
    out = pd.DataFrame(index=df.index)
    out['term_months'] = df['term'].str.extract(r'(\d+)')[0].astype(float)
    emp = (df['emp_length'].astype(str)
           .str.replace('< 1 year', '0', regex=False)
           .str.replace('10+ years', '10', regex=False)
           .str.extract(r'(\d+)')[0].astype(float))
    out['emp_length'] = emp
    home = df['home_ownership'].where(df['home_ownership'].isin(['MORTGAGE', 'OWN', 'RENT']), 'OTHER')
    out['home_ownership'] = home.map({c: i for i, c in enumerate(HOME_CATEGORIES)})
    out['purpose'] = df['purpose'].map({c: i for i, c in enumerate(PURPOSE_CATEGORIES)})
    monthly_inc = df['annual_inc'] / 12
    out['dti'] = df['dti']
    out['payment_to_income'] = 100 * df['installment'] / monthly_inc
    out['loan_to_income'] = df['loan_amnt'] / df['annual_inc']
    for c in ['delinq_2yrs', 'pub_rec', 'pub_rec_bankruptcies', 'inq_last_6mths']:
        out[c] = df[c]
    first = pd.to_datetime(df['earliest_cr_line'], format='%b-%Y', errors='coerce')
    issued = pd.to_datetime(df['issue_d'], format='%b-%Y', errors='coerce')
    out['credit_history_years'] = (issued - first).dt.days / 365.25

    # drop impossible rows (zero/negative income, negative dti)
    ok = (df['annual_inc'] > 0) & (out['dti'].isna() | (out['dti'] >= 0))
    out, target = out[ok], df.loc[ok, 'TARGET']
    medians = out.median(numeric_only=True)
    out = out.fillna(medians)
    return out[FEATURE_NAMES].astype(float), target, medians


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    args = ap.parse_args()

    df = load(args.data)
    X, y, medians = build_features(df)
    del df

    X_trval, X_test, y_trval, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
    X_train, X_val, y_train, y_val = train_test_split(X_trval, y_trval, test_size=0.1, random_state=42, stratify=y_trval)
    print(f'train {len(X_train):,}  validation {len(X_val):,}  test {len(X_test):,}')

    model = XGBClassifier(
        n_estimators=3000, learning_rate=0.05, max_depth=6, min_child_weight=50,
        subsample=0.8, colsample_bytree=0.8, reg_lambda=2.0, tree_method='hist',
        monotone_constraints=tuple(FEATURES.values()), eval_metric='logloss',
        early_stopping_rounds=50, random_state=42, n_jobs=-1,
    )
    model.fit(X_train, y_train, eval_set=[(X_val, y_val)], verbose=200)
    print(f'best iteration {model.best_iteration}')

    p_test = model.predict_proba(X_test)[:, 1]
    auc = roc_auc_score(y_test, p_test)
    print(f'Test ROC-AUC: {auc:.4f}')

    pct_grid = np.percentile(p_test, np.arange(0, 101))
    cutoffs = {b: float(np.percentile(p_test, q)) for b, q in BAND_PERCENTILES.items()}
    edges = [0.0, cutoffs['LOW'], cutoffs['MEDIUM'], cutoffs['HIGH'], 1.0001]
    bands = {}
    for name, lo, hi in zip(['LOW', 'MEDIUM', 'HIGH', 'VERY_HIGH'], edges[:-1], edges[1:]):
        m = (p_test >= lo) & (p_test < hi)
        bands[name] = {'share': float(m.mean()), 'observed_default_rate': float(y_test[m].mean())}
        print(f'{name:<10} share {m.mean():6.1%}  defaulted {y_test[m].mean():6.1%}')

    # value ranges seen in training, used to warn about unusual inputs
    ranges = {f: [float(X_train[f].quantile(0.01)), float(X_train[f].quantile(0.99))] for f in FEATURE_NAMES}

    os.makedirs(OUT_DIR, exist_ok=True)
    model.get_booster().save_model(os.path.join(OUT_DIR, 'model.json'))
    meta = {
        'version': f'lc-ratio-{date.today().isoformat()}',
        'trained_on': 'LendingClub accepted loans 2007-2018Q4, finished loans only',
        'rows': {'train': len(X_train), 'validation': len(X_val), 'test': len(X_test)},
        'base_default_rate': float(y.mean()),
        'test_auc': float(auc),
        'best_iteration': int(model.best_iteration),
        'features': FEATURE_NAMES,
        'monotone': FEATURES,
        'home_categories': HOME_CATEGORIES,
        'purpose_categories': PURPOSE_CATEGORIES,
        'medians': {f: float(medians[f]) for f in FEATURE_NAMES},
        'ranges_p1_p99': ranges,
        'band_percentiles': BAND_PERCENTILES,
        'band_cutoffs': cutoffs,
        'bands': bands,
        'percentile_grid': [float(v) for v in pct_grid],
    }
    with open(os.path.join(OUT_DIR, 'meta.json'), 'w') as f:
        json.dump(meta, f, indent=1)
    print('Saved saved_model/model.json and saved_model/meta.json')


if __name__ == '__main__':
    main()
