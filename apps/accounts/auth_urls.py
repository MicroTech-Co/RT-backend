from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from . import views

urlpatterns = [
    path('login/', views.LoginView.as_view(), name='auth-login'),
    path('login/otp/', views.LoginOTPView.as_view(), name='auth-login-otp'),
    path('token/refresh/', TokenRefreshView.as_view(), name='auth-token-refresh'),
    path('logout/', views.LogoutView.as_view(), name='auth-logout'),
    path('me/', views.MeView.as_view(), name='auth-me'),
    path('password/change/', views.PasswordChangeView.as_view(), name='auth-password-change'),
    path('password/reset/', views.PasswordResetRequestView.as_view(), name='auth-password-reset'),
    path('password/reset/confirm/', views.PasswordResetConfirmView.as_view(), name='auth-password-reset-confirm'),
    path('totp/setup/', views.TOTPSetupView.as_view(), name='auth-totp-setup'),
    path('totp/confirm/', views.TOTPConfirmView.as_view(), name='auth-totp-confirm'),
]
