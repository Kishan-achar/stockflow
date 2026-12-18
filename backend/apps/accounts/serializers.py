from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from apps.audit.models import log

from .models import Company, Invite, Role, User, hash_token


class CompanySerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = ["id", "name", "allow_negative_stock", "created_at"]
        read_only_fields = ["id", "created_at"]


class UserSerializer(serializers.ModelSerializer):
    company_name = serializers.CharField(source="company.name", read_only=True)

    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name", "role", "is_active", "company", "company_name"]
        read_only_fields = ["id", "email", "first_name", "last_name", "company", "company_name"]


def tokens_for(user):
    refresh = RefreshToken.for_user(user)
    return {"access": str(refresh.access_token), "refresh": str(refresh)}


class SignupSerializer(serializers.Serializer):
    company_name = serializers.CharField(max_length=200)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True)

    def validate_email(self, value):
        value = value.lower()
        if User.objects.filter(email=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value

    def validate_password(self, value):
        validate_password(value)
        return value

    @transaction.atomic
    def create(self, data):
        company = Company.objects.create(name=data["company_name"])
        user = User.objects.create_user(
            email=data["email"],
            password=data["password"],
            first_name=data.get("first_name", ""),
            last_name=data.get("last_name", ""),
            company=company,
            role=Role.ADMIN,
        )
        log(company=company, actor=user, action="company.signup", entity_type="company", entity_id=company.id)
        return user


class LoginSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        data = super().validate(attrs)
        if not self.user.company_id:
            raise serializers.ValidationError("User is not attached to a company.")
        data["user"] = UserSerializer(self.user).data
        return data


class InviteSerializer(serializers.ModelSerializer):
    status = serializers.SerializerMethodField()

    class Meta:
        model = Invite
        fields = ["id", "email", "role", "expires_at", "accepted_at", "created_at", "status"]
        read_only_fields = ["id", "expires_at", "accepted_at", "created_at", "status"]

    def get_status(self, obj) -> str:
        if obj.accepted_at:
            return "accepted"
        return "pending" if obj.expires_at > timezone.now() else "expired"

    def validate_email(self, value):
        value = value.lower()
        if User.objects.filter(email=value).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return value


class AcceptInviteSerializer(serializers.Serializer):
    token = serializers.CharField()
    password = serializers.CharField(write_only=True)
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True)

    def validate_password(self, value):
        validate_password(value)
        return value

    def validate(self, attrs):
        try:
            invite = Invite.objects.select_related("company").get(token_hash=hash_token(attrs["token"]))
        except Invite.DoesNotExist:
            raise serializers.ValidationError({"token": "Invalid invite token."})
        if not invite.is_usable:
            raise serializers.ValidationError({"token": "Invite expired or already used."})
        if User.objects.filter(email=invite.email).exists():
            raise serializers.ValidationError({"token": "This email is already registered."})
        attrs["invite"] = invite
        return attrs

    @transaction.atomic
    def create(self, data):
        invite = data["invite"]
        user = User.objects.create_user(
            email=invite.email,
            password=data["password"],
            first_name=data.get("first_name", ""),
            last_name=data.get("last_name", ""),
            company=invite.company,
            role=invite.role,
        )
        invite.accepted_at = timezone.now()
        invite.save(update_fields=["accepted_at"])
        log(
            company=invite.company,
            actor=user,
            action="invite.accepted",
            entity_type="user",
            entity_id=user.id,
            changes={"email": user.email, "role": user.role},
        )
        return user
