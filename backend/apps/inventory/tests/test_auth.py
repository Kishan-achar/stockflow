import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Company, Invite, User

pytestmark = pytest.mark.django_db
SIGNUP = {"company_name": "Zed Co", "email": "boss@zed.test", "password": "Str0ng!Pass99", "first_name": "Z"}


def test_signup_creates_company_and_admin_and_returns_tokens():
    r = APIClient().post("/api/v1/auth/signup/", SIGNUP, format="json")
    assert r.status_code == 201
    assert {"access", "refresh", "user"} <= set(r.json())
    u = User.objects.get(email="boss@zed.test")
    assert u.role == "ADMIN" and u.company.name == "Zed Co"


def test_login_refresh_and_me():
    c = APIClient()
    c.post("/api/v1/auth/signup/", SIGNUP, format="json")
    tokens = c.post(
        "/api/v1/auth/login/", {"email": "boss@zed.test", "password": SIGNUP["password"]}, format="json"
    ).json()
    new = c.post("/api/v1/auth/refresh/", {"refresh": tokens["refresh"]}, format="json")
    assert new.status_code == 200 and "access" in new.json()
    # rotation + blacklist: old refresh token can't be reused
    assert c.post("/api/v1/auth/refresh/", {"refresh": tokens["refresh"]}, format="json").status_code == 401
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {new.json()['access']}")
    assert c.get("/api/v1/auth/me/").json()["email"] == "boss@zed.test"


def test_wrong_password_uses_consistent_error_format():
    r = APIClient().post("/api/v1/auth/login/", {"email": "no@one.test", "password": "x"}, format="json")
    assert r.status_code == 401
    assert set(r.json()["error"]) == {"code", "message", "details"}


def test_auth_endpoints_are_rate_limited():
    c = APIClient()
    codes = [
        c.post("/api/v1/auth/login/", {"email": "a@b.test", "password": "x"}, format="json").status_code
        for _ in range(12)
    ]
    assert codes[-1] == 429


def test_invite_flow_end_to_end(db):
    c = APIClient()
    c.post("/api/v1/auth/signup/", SIGNUP, format="json")
    admin = User.objects.get(email="boss@zed.test")
    c.force_authenticate(admin)
    r = c.post("/api/v1/invites/", {"email": "new@zed.test", "role": "MANAGER"}, format="json")
    assert r.status_code == 201
    token = r.json()["invite_link"].split("token=")[1]
    assert token not in Invite.objects.get().token_hash  # only a hash is stored
    anon = APIClient()
    ok = anon.post("/api/v1/auth/accept-invite/", {"token": token, "password": "Str0ng!Pass99"}, format="json")
    assert ok.status_code == 201
    u = User.objects.get(email="new@zed.test")
    assert (u.role, u.company_id) == ("MANAGER", admin.company_id)
    # single use
    assert (
        anon.post(
            "/api/v1/auth/accept-invite/", {"token": token, "password": "Str0ng!Pass99"}, format="json"
        ).status_code
        == 400
    )


def test_invite_into_one_company_does_not_leak_to_another(db):
    for i in (1, 2):
        APIClient().post(
            "/api/v1/auth/signup/", {**SIGNUP, "company_name": f"C{i}", "email": f"a{i}@x.test"}, format="json"
        )
    c1 = APIClient()
    c1.force_authenticate(User.objects.get(email="a1@x.test"))
    c1.post("/api/v1/invites/", {"email": "n@x.test", "role": "STAFF"}, format="json")
    c2 = APIClient()
    c2.force_authenticate(User.objects.get(email="a2@x.test"))
    assert c2.get("/api/v1/invites/").json()["count"] == 0
    assert Company.objects.count() == 2
