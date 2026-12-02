from urllib.parse import quote

from django.conf import settings
from django.urls import reverse
from django.utils import translation
from django.utils.functional import SimpleLazyObject
from django.utils.translation import gettext as _

from billing import allowance

from .preferences import MOVED, MOVED_COOKIE, THEME_COOKIE, THEMES, switch_url


# The person who made Loanrisk, and how an institution reaches him to license or buy it.
MAKER = {'name': 'Yeasin Fiyaz', 'url': 'https://yeasinfiyaz.netlify.app/', 'email': 'yeasinfiyaz@gmail.com'}


def _owner_mailto():
    subject = _('Owning Loanrisk for our institution')
    lines = [_('Institution name:'), _('Type (bank, NBFI or microfinance):'), _('Number of branches:'), _('What we would like:')]
    body = '\n'.join(lines) + '\n'
    return f"mailto:{MAKER['email']}?subject={quote(subject)}&body={quote(body)}"


def site(request):
    lang = translation.get_language() or settings.LANGUAGE_CODE
    other = 'en' if lang == 'bn' else 'bn'
    here = quote(request.get_full_path(), safe='/')
    theme = request.COOKIES.get(THEME_COOKIE)
    return {
        'storage_is_temporary': settings.STORAGE_IS_TEMPORARY,
        'debt_burden_limit': settings.DEBT_BURDEN_LIMIT,
        'lang': lang,
        'other_lang': other,
        'other_lang_name': dict(settings.LANGUAGES)[other],
        'other_lang_page': switch_url(request.get_full_path(), other),
        'other_lang_url': reverse('set_language', args=[other]) + '?next=' + here,
        'lang_urls': {code: reverse('set_language', args=[code]) + '?next=' + here for code, _n in settings.LANGUAGES},
        'theme': theme if theme in THEMES else 'auto',
        'moved': request.COOKIES.get(MOVED_COOKIE) if request.COOKIES.get(MOVED_COOKIE) in MOVED else '',
        'checks': SimpleLazyObject(lambda: allowance.status(request)),
        'maker': MAKER,
        'owner_mailto': _owner_mailto(),
        'theme_urls': {mode: reverse('set_theme', args=[mode]) + '?next=' + here for mode in THEMES},
    }
