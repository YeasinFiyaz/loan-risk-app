from django.conf.urls.i18n import i18n_patterns
from django.contrib import admin
from django.urls import include, path

from loans.preferences import set_language, set_theme
from loans.views import health

urlpatterns = [
    path('health/', health, name='health'),
    path('language/<str:code>/', set_language, name='set_language'),
    path('theme/<str:mode>/', set_theme, name='set_theme'),
] + i18n_patterns(
    path('admin/', admin.site.urls),
    path('', include('billing.urls')),
    path('', include('loans.urls')),
    prefix_default_language=False,
)
