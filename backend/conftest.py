from decimal import Decimal

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.accounts.models import Company, Role, User
from apps.inventory.models import Product, Warehouse


@pytest.fixture(autouse=True)
def _clear_throttle_cache():
    cache.clear()


def make_tenant(name):
    company = Company.objects.create(name=name)
    slug = name.lower()
    users = {
        r: User.objects.create_user(f"{r.lower()}@{slug}.test", "Pass@12345", company=company, role=r)
        for r in (Role.ADMIN, Role.MANAGER, Role.STAFF)
    }
    wh1 = Warehouse.objects.create(company=company, name="W1")
    wh2 = Warehouse.objects.create(company=company, name="W2")
    product = Product.objects.create(company=company, sku="SKU1", name="Widget", reorder_level=Decimal("10"))
    return company, users, wh1, wh2, product


def client_for(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


@pytest.fixture
def a(db):
    company, users, wh1, wh2, product = make_tenant("Alpha")
    return type(
        "T",
        (),
        dict(
            company=company,
            users=users,
            wh1=wh1,
            wh2=wh2,
            product=product,
            admin=client_for(users[Role.ADMIN]),
            manager=client_for(users[Role.MANAGER]),
            staff=client_for(users[Role.STAFF]),
        ),
    )


@pytest.fixture
def b(db):
    company, users, wh1, wh2, product = make_tenant("Bravo")
    return type(
        "T",
        (),
        dict(
            company=company,
            users=users,
            wh1=wh1,
            wh2=wh2,
            product=product,
            admin=client_for(users[Role.ADMIN]),
            manager=client_for(users[Role.MANAGER]),
            staff=client_for(users[Role.STAFF]),
        ),
    )


def move(client, **payload):
    return client.post("/api/v1/movements/", payload, format="json")
