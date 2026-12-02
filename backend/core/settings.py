"""
Django settings for Loanrisk.

Everything secret or environment-specific comes from environment variables
(set them in the Render dashboard). For local work, put them in backend/.env.

  SECRET_KEY            required in production
  DEBUG                 "True" only on your own computer
  DATABASE_URL          Postgres URL (e.g. from Neon). Without it a local
                        SQLite file is used - on Render that file is wiped on
                        every restart, so set DATABASE_URL there.
  ALLOWED_HOSTS         comma list; sensible defaults below
  CSRF_TRUSTED_ORIGINS  comma list of https origins; defaults below
  DEBT_BURDEN_LIMIT     % of monthly income all loan instalments may take (default 50)
  FREE_CHECKS           checks before a pack is needed (default 3)
  USD_TO_BDT            Taka per US dollar for pack prices (default 122)
  BKASH_NUMBER          bKash number buyers pay to; empty turns buying off
  BKASH_ACCOUNT_TYPE    personal (Send Money) or merchant (Payment)
  CARD_GATEWAY          name of the card payment gateway once connected (e.g. sslcommerz);
                        empty shows card checkout as 'opening soon'
"""
import os
import sys
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')


def env_list(name, default):
    return [v.strip() for v in os.environ.get(name, default).split(',') if v.strip()]


DEBUG = os.environ.get('DEBUG', 'False') == 'True'

SECRET_KEY = os.environ.get('SECRET_KEY', '')
if not SECRET_KEY:
    if DEBUG or (len(sys.argv) > 1 and sys.argv[1] == 'test'):
        SECRET_KEY = 'local-development-only-not-secret'
    else:
        raise ImproperlyConfigured('Set the SECRET_KEY environment variable.')

ALLOWED_HOSTS = env_list(
    'ALLOWED_HOSTS',
    'loan-risk-backend-dvwz.onrender.com,loanrisk.vercel.app,localhost,127.0.0.1',
)
CSRF_TRUSTED_ORIGINS = env_list(
    'CSRF_TRUSTED_ORIGINS',
    'https://loanrisk.vercel.app,https://loan-risk-backend-dvwz.onrender.com',
)

INSTALLED_APPS = [
    'core.admin_site.LoanriskAdminConfig',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.humanize',
    'loans',
    'billing',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'loans.preferences.RememberLanguage',
    'loans.preferences.ForgetSwitch',
    'django.middleware.locale.LocaleMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'core.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'loans.context.site',
            ],
        },
    },
]

WSGI_APPLICATION = 'core.wsgi.application'

DATABASE_URL = os.environ.get('DATABASE_URL', '')
if DATABASE_URL:
    DATABASES = {'default': dj_database_url.parse(DATABASE_URL, conn_max_age=600, ssl_require=True)}
else:
    DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': BASE_DIR / 'db.sqlite3'}}
STORAGE_IS_TEMPORARY = not DATABASE_URL and not DEBUG

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]
LOGIN_URL = 'login'
LOGIN_REDIRECT_URL = 'dashboard'
LOGOUT_REDIRECT_URL = 'home'

# English at /, Bangla at /bn/ (see core/urls.py)
LANGUAGE_CODE = 'en'
LANGUAGES = [('en', 'English'), ('bn', 'বাংলা')]
LOCALE_PATHS = [BASE_DIR / 'locale', BASE_DIR / 'locale_admin']  # locale_admin: Bangla for gaps in Django's own admin (built by locale_admin/build.py)
TIME_ZONE = 'Asia/Dhaka'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage'},
}
TESTING = len(sys.argv) > 1 and sys.argv[1] == 'test'
if TESTING:
    STORAGES['staticfiles'] = {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'}

CACHES = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}

# Security (production)
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SESSION_COOKIE_HTTPONLY = True
X_FRAME_OPTIONS = 'DENY'
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30

# Rate limits: (requests, seconds)
RATE_LIMITS = {
    'check_anon':  (20, 600),
    'check_user':  (200, 600),
    'login':       (10, 600),
    'signup':      (5, 3600),
    'buy':         (10, 3600),
}

ML_MODEL_PATH = BASE_DIR.parent / 'ml_model' / 'saved_model'
DEBT_BURDEN_LIMIT = float(os.environ.get('DEBT_BURDEN_LIMIT', '50'))

# Checks: free ones before a pack is needed, and how buyers pay.
FREE_CHECKS = int(os.environ.get('FREE_CHECKS', '3'))
USD_TO_BDT = float(os.environ.get('USD_TO_BDT', '122'))
BKASH_NUMBER = os.environ.get('BKASH_NUMBER', '')            # empty: buying shows "contact the maker"
BKASH_ACCOUNT_TYPE = os.environ.get('BKASH_ACCOUNT_TYPE', 'personal')   # personal: Send Money; merchant: Payment
CARD_GATEWAY = os.environ.get('CARD_GATEWAY', '')              # empty: card payment shown as opening soon

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {'console': {'class': 'logging.StreamHandler'}},
    'root': {'handlers': ['console'], 'level': 'WARNING'},
}
