from urllib.parse import quote

from django.conf import settings
from django.urls import reverse
from django.utils import translation

from .preferences import THEME_COOKIE, THEMES, switch_url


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
        'theme_urls': {mode: reverse('set_theme', args=[mode]) + '?next=' + here for mode in THEMES},
    }
