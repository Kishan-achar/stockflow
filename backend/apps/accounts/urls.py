from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("users", views.UserViewSet, basename="user")
router.register("invites", views.InviteViewSet, basename="invite")

urlpatterns = [
    path("auth/signup/", views.SignupView.as_view()),
    path("auth/login/", views.LoginView.as_view()),
    path("auth/refresh/", views.RefreshView.as_view()),
    path("auth/logout/", views.LogoutView.as_view()),
    path("auth/me/", views.MeView.as_view()),
    path("auth/accept-invite/", views.AcceptInviteView.as_view()),
    path("company/", views.CompanyView.as_view()),
    *router.urls,
]
