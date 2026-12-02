"""Language and theme chosen on the website itself (never from the browser's settings).

Both are kept in a cookie for a year:
- language: English pages live at /..., Bangla pages at /bn/...; the switch saves the choice,
  and RememberLanguage sends a Bangla reader who opens an English address to the Bangla page.
- theme: 'light' or 'dark'; until someone chooses, the page follows the device.

Right after a switch, a one-minute cookie tells the next page which switch was used, so that
switch plays its movement once (the knob stretches, the bar slides). ForgetSwitch removes it.
"""
from django.conf import settings
from django.http import HttpResponseRedirect
from django.urls import translate_url
from django.utils import translation
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET

YEAR = 365 * 24 * 60 * 60
THEMES = ('light', 'dark')
THEME_COOKIE = 'theme'
MOVED_COOKIE = 'switched'
MOVED = ('theme', 'lang')
UNPREFIXED_ONLY = ('/static/', '/health/', '/language/', '/theme/', '/favicon')


def switch_url(path, code):
    """The same page in another language. The path is read in its own language first."""
    with translation.override(translation.get_language_from_path(path) or settings.LANGUAGE_CODE):
        return translate_url(path, code)


def _safe_next(request):
    nxt = request.GET.get('next', '/')
    if not url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()},
                                           require_https=request.is_secure()):
        nxt = '/'
    return nxt


def _remember(response, name, value, moved):
    response.set_cookie(name, value, max_age=YEAR, samesite='Lax', secure=not settings.DEBUG, httponly=True)
    response.set_cookie(MOVED_COOKIE, moved, max_age=60, samesite='Lax', secure=not settings.DEBUG, httponly=True)
    return response


@require_GET
def set_language(request, code):
    nxt = _safe_next(request)
    if code not in dict(settings.LANGUAGES):
        return HttpResponseRedirect(nxt)
    return _remember(HttpResponseRedirect(switch_url(nxt, code)), settings.LANGUAGE_COOKIE_NAME, code, 'lang')


@require_GET
def set_theme(request, mode):
    nxt = _safe_next(request)
    if mode not in THEMES:
        return HttpResponseRedirect(nxt)
    return _remember(HttpResponseRedirect(nxt), THEME_COOKIE, mode, 'theme')


class RememberLanguage:
    """Someone who chose Bangla and opens an English address gets the Bangla page."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path_info
        if (request.method in ('GET', 'HEAD')
                and request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME) == 'bn'
                and not path.startswith('/bn/') and path != '/bn'
                and not path.startswith(UNPREFIXED_ONLY)):
            target = switch_url(request.get_full_path(), 'bn')
            if target != request.get_full_path():
                return HttpResponseRedirect(target)
        return self.get_response(request)


class ForgetSwitch:
    """The switch movement plays on one page only: the first page shown after the switch."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if (MOVED_COOKIE in request.COOKIES and response.status_code == 200
                and response.get('Content-Type', '').startswith('text/html')):
            response.delete_cookie(MOVED_COOKIE, samesite='Lax')
        return response
