from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('check/', views.check, name='check'),
    path('check/what-if/', views.whatif, name='whatif'),
    path('assessments/', views.dashboard, name='dashboard'),
    path('assessments/<int:pk>/', views.assessment, name='assessment'),
    path('how-it-works/', views.about, name='about'),
    path('health/', views.health, name='health'),
    path('login/', views.LoginView.as_view(), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
]
