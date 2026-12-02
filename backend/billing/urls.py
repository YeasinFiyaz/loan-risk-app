from django.urls import path

from . import views

urlpatterns = [
    path('plans/', views.plans, name='plans'),
    path('plans/<slug:code>/', views.buy, name='buy'),
    path('account/', views.account, name='account'),
    path('signup/', views.signup, name='signup'),
]
