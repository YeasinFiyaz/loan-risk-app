# Loanrisk

Loan default risk check for credit officers at Bangladeshi banks, NBFIs and
microfinance institutions. Written entirely in Python/Django: server-rendered
pages, plain CSS, no JavaScript.

Live: https://loanrisk.vercel.app (passes through to the Render server)

## What it does

- **Check a loan**: plain questions in Taka (amount, rate, months, income,
  current instalments, CIB history). EMI and debt ratios are worked out for you.
- **Result**: estimated chance of default, risk band, how the applicant
  compares with past borrowers, suggested action, debt-burden check.
- **Why this score**: the answers that push risk up or down (SHAP values from
  the model itself).
- **Safer options**: risk with a smaller amount, longer period or less existing
  debt; the largest amount that stays low or medium risk or within the
  debt-burden limit.
- **Try different numbers**: change the key numbers and compare, without saving.
- **Officer accounts**: signed-in officers' checks are saved; they record the
  decision and see only their own assessments. Staff (managers) see all, and
  can export to CSV. Anyone can try a check without signing in; nothing is
  saved for them.

## Folders

| Folder | Contents |
|---|---|
| `backend/` | Django project (`core/` settings, `loans/` app: views, forms, scoring, templates, CSS, tests) |
| `ml_model/` | `train_model.py` and the trained model (`saved_model/model.json`, `meta.json`) |
| `vercel.json` | Makes loanrisk.vercel.app forward every request to the Render server (no build) |
| `.github/workflows/keep-alive.yml` | Pings `/health/` every 5 minutes so the free Render server never sleeps |

## The model

XGBoost trained on 1.34 million finished LendingClub loans (2007–2018). To make
it usable for Bangladeshi borrowers it uses only ratios and credit behaviour,
never absolute dollar/Taka amounts, loan grade or credit score, and leaves out
the number of credit accounts (a thin file is normal in Bangladesh). Monotone
constraints keep it logical (e.g. a smaller loan never raises risk). Test
ROC-AUC 0.68. Details and limits are on the app's "How it works" page.

Retrain: download `accepted_2007_to_2018Q4.csv`
(Hugging Face `codesignal/lending-club-loan-accepted`), then

```
pip install -r ml_model/requirements-train.txt
python ml_model/train_model.py --data path/to/accepted_2007_to_2018Q4.csv
```

## Run on your computer

```
python -m venv .venv
.venv\Scripts\pip install -r backend\requirements.txt
cd backend
echo DEBUG=True> .env
..\.venv\Scripts\python manage.py migrate
..\.venv\Scripts\python manage.py createsuperuser
..\.venv\Scripts\python manage.py runserver
```

Tests: `..\.venv\Scripts\python manage.py test loans`

## Render settings

- Root directory: `backend`
- Build command: `./build.sh`
- Start command: `gunicorn core.wsgi:application`
- Environment variables:
  - `SECRET_KEY`: required (use Render's "Generate")
  - `DATABASE_URL`: Postgres URL, e.g. a free Neon database. Without it,
    saved assessments are lost on every restart.
  - `DJANGO_SUPERUSER_USERNAME`, `DJANGO_SUPERUSER_PASSWORD`,
    `DJANGO_SUPERUSER_EMAIL`: creates the first admin account on deploy
  - `BKASH_NUMBER`, `BKASH_ACCOUNT_TYPE` (`personal` or `merchant`): where
    buyers send money for check packs; empty turns buying off
  - optional `DEBT_BURDEN_LIMIT` (default 50), `FREE_CHECKS` (default 3),
    `USD_TO_BDT` (default 122), `CARD_GATEWAY` (empty: card payment shows
    "opens soon")
- Python version: `backend/.python-version`

Payments for check packs are approved by hand at `/admin/billing/purchase/`
("Payment received: add the checks").

Officer accounts are added by an admin at `/admin/` (Users → Add). Tick
"Staff status" for managers who should see everyone's assessments.
