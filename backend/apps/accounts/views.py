import logging

from django.conf import settings
from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import generics, mixins, status, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from apps.audit.models import log
from apps.core.permissions import ADMIN_ONLY
from apps.core.tenancy import TenantQuerySetMixin

from .models import Invite, User
from .serializers import (
    AcceptInviteSerializer,
    CompanySerializer,
    InviteSerializer,
    LoginSerializer,
    SignupSerializer,
    UserSerializer,
    tokens_for,
)

logger = logging.getLogger("stockflow")


class SignupView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_scope = "auth"

    @extend_schema(request=SignupSerializer, responses={201: UserSerializer})
    def post(self, request):
        s = SignupSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = s.save()
        return Response({**tokens_for(user), "user": UserSerializer(user).data}, status=201)


class LoginView(TokenObtainPairView):
    serializer_class = LoginSerializer
    throttle_scope = "auth"
    permission_classes = [AllowAny]


class RefreshView(TokenRefreshView):
    throttle_scope = "auth"
    permission_classes = [AllowAny]


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request={"application/json": {"type": "object", "properties": {"refresh": {"type": "string"}}}},
        responses={204: None},
    )
    def post(self, request):
        try:
            RefreshToken(request.data.get("refresh", "")).blacklist()
        except TokenError:
            pass
        return Response(status=204)


class MeView(generics.RetrieveAPIView):
    serializer_class = UserSerializer

    def get_object(self):
        return self.request.user


class AcceptInviteView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_scope = "auth"

    @extend_schema(request=AcceptInviteSerializer, responses={201: UserSerializer})
    def post(self, request):
        s = AcceptInviteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = s.save()
        return Response({**tokens_for(user), "user": UserSerializer(user).data}, status=201)


class CompanyView(generics.RetrieveUpdateAPIView):
    serializer_class = CompanySerializer
    http_method_names = ["get", "patch", "head", "options"]
    write_roles = ADMIN_ONLY

    def get_object(self):
        return self.request.user.company

    def perform_update(self, serializer):
        before = {k: getattr(serializer.instance, k) for k in serializer.validated_data}
        company = serializer.save()
        log(
            company=company,
            actor=self.request.user,
            action="company.updated",
            entity_type="company",
            entity_id=company.id,
            changes={"before": before, "after": dict(serializer.validated_data)},
        )


class UserViewSet(
    TenantQuerySetMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    queryset = User.objects.all().order_by("email")
    serializer_class = UserSerializer
    http_method_names = ["get", "patch", "head", "options"]
    read_roles = ADMIN_ONLY
    write_roles = ADMIN_ONLY
    filterset_fields = ["role", "is_active"]
    search_fields = ["email", "first_name", "last_name"]

    def perform_update(self, serializer):
        target = serializer.instance
        new = serializer.validated_data
        if target.pk == self.request.user.pk and (
            new.get("is_active") is False or ("role" in new and new["role"] != target.role)
        ):
            raise ValidationError("You cannot change your own role or deactivate yourself.")
        before = {k: getattr(target, k) for k in new}
        user = serializer.save()
        log(
            company=user.company,
            actor=self.request.user,
            action="user.updated",
            entity_type="user",
            entity_id=user.id,
            changes={"email": user.email, "before": before, "after": dict(new)},
        )


class InviteViewSet(
    TenantQuerySetMixin,
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    queryset = Invite.objects.all().order_by("-created_at")
    serializer_class = InviteSerializer
    read_roles = ADMIN_ONLY
    write_roles = ADMIN_ONLY

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        invite, raw = Invite.issue(
            company=request.user.company,
            invited_by=request.user,
            email=s.validated_data["email"],
            role=s.validated_data["role"],
        )
        link = f"{settings.FRONTEND_URL}/accept-invite?token={raw}"
        logger.info("INVITE LINK for %s: %s", invite.email, link)  # stand-in for real email
        log(
            company=invite.company,
            actor=request.user,
            action="invite.created",
            entity_type="invite",
            entity_id=invite.id,
            changes={"email": invite.email, "role": invite.role},
        )
        # Raw token is only ever returned here, once.
        return Response({**InviteSerializer(invite).data, "invite_link": link}, status=status.HTTP_201_CREATED)

    def perform_destroy(self, instance):
        log(
            company=instance.company,
            actor=self.request.user,
            action="invite.revoked",
            entity_type="invite",
            entity_id=instance.id,
            changes={"email": instance.email},
        )
        instance.delete()
