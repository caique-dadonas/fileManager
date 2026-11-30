from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("entrar/", views.LoginView.as_view(), name="login"),
    path("sair/", LogoutView.as_view(), name="logout"),
    path("senha/", views.PasswordChangeView.as_view(), name="password_change"),
]
