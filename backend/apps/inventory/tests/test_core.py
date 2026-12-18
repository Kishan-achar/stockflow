from decimal import Decimal
from unittest import mock

import pytest
from rest_framework.test import APIClient

from apps.audit.models import AuditLog
from apps.inventory.models import StockLevel, StockMovement
from conftest import move

pytestmark = pytest.mark.django_db


def qty(product, wh):
    lvl = StockLevel.objects.filter(product=product, warehouse=wh).first()
    return lvl.quantity if lvl else Decimal("0")


def purchase(t, q=100, cost="10", client=None):
    return move(
        client or t.manager,
        type="PURCHASE_IN",
        product=t.product.id,
        to_warehouse=t.wh1.id,
        quantity=str(q),
        unit_cost=cost,
    )


# ------------------------- tenant isolation -------------------------
class TestTenantIsolation:
    def test_unauthenticated_rejected(self, db):
        assert APIClient().get("/api/v1/products/").status_code == 401

    def test_cannot_read_other_tenants_objects(self, a, b):
        assert a.admin.get(f"/api/v1/products/{b.product.id}/").status_code == 404
        assert a.admin.get(f"/api/v1/warehouses/{b.wh1.id}/").status_code == 404
        assert a.admin.get(f"/api/v1/users/{b.users['ADMIN'].id}/").status_code == 404

    def test_lists_only_contain_own_rows(self, a, b):
        ids = [p["id"] for p in a.admin.get("/api/v1/products/").json()["results"]]
        assert ids == [a.product.id]

    def test_cannot_modify_other_tenants_objects(self, a, b):
        assert a.admin.patch(f"/api/v1/products/{b.product.id}/", {"name": "x"}, format="json").status_code == 404
        assert (
            a.admin.patch(f"/api/v1/users/{b.users['STAFF'].id}/", {"role": "ADMIN"}, format="json").status_code == 404
        )

    def test_cannot_reference_other_tenants_fk_in_movement(self, a, b):
        r = move(
            a.manager, type="PURCHASE_IN", product=b.product.id, to_warehouse=a.wh1.id, quantity="5", unit_cost="1"
        )
        assert r.status_code == 400
        r = move(
            a.manager, type="PURCHASE_IN", product=a.product.id, to_warehouse=b.wh1.id, quantity="5", unit_cost="1"
        )
        assert r.status_code == 400
        assert StockMovement.objects.count() == 0

    def test_same_sku_allowed_in_different_tenants_but_not_within_one(self, a, b):
        ok = a.admin.post("/api/v1/products/", {"sku": "NEW", "name": "n"}, format="json")
        ok2 = b.admin.post("/api/v1/products/", {"sku": "NEW", "name": "n"}, format="json")
        dup = a.admin.post("/api/v1/products/", {"sku": "new", "name": "n"}, format="json")
        assert (ok.status_code, ok2.status_code, dup.status_code) == (201, 201, 400)

    def test_reports_and_audit_are_scoped(self, a, b):
        purchase(a)
        purchase(b)
        assert len(a.admin.get("/api/v1/reports/valuation/").json()["items"]) == 1
        assert a.admin.get("/api/v1/movements/").json()["count"] == 1
        assert a.admin.get("/api/v1/audit-logs/").json()["count"] == 1
        assert all(x["entity_type"] for x in a.admin.get("/api/v1/audit-logs/").json()["results"])


# ------------------------- stock logic -------------------------
class TestStockLogic:
    def test_purchase_then_sale_updates_levels(self, a):
        assert purchase(a, 50).status_code == 201
        r = move(a.staff, type="SALE_OUT", product=a.product.id, from_warehouse=a.wh1.id, quantity="20")
        assert r.status_code == 201
        assert qty(a.product, a.wh1) == Decimal("30")

    def test_transfer_moves_stock(self, a):
        purchase(a, 50)
        r = move(
            a.manager,
            type="TRANSFER",
            product=a.product.id,
            from_warehouse=a.wh1.id,
            to_warehouse=a.wh2.id,
            quantity="15",
        )
        assert r.status_code == 201
        assert (qty(a.product, a.wh1), qty(a.product, a.wh2)) == (Decimal("35"), Decimal("15"))

    def test_transfer_is_atomic_on_insufficient_stock(self, a):
        purchase(a, 10)
        r = move(
            a.manager,
            type="TRANSFER",
            product=a.product.id,
            from_warehouse=a.wh1.id,
            to_warehouse=a.wh2.id,
            quantity="11",
        )
        assert r.status_code == 400
        assert (qty(a.product, a.wh1), qty(a.product, a.wh2)) == (Decimal("10"), Decimal("0"))
        assert StockMovement.objects.count() == 1

    def test_transfer_rolls_back_if_failure_happens_after_both_levels_updated(self, a):
        purchase(a, 10)
        with mock.patch("apps.inventory.services.StockMovement.objects.create", side_effect=RuntimeError("boom")):
            with pytest.raises(RuntimeError):
                move(
                    a.manager,
                    type="TRANSFER",
                    product=a.product.id,
                    from_warehouse=a.wh1.id,
                    to_warehouse=a.wh2.id,
                    quantity="4",
                )
        # source deduction and destination credit both rolled back
        assert (qty(a.product, a.wh1), qty(a.product, a.wh2)) == (Decimal("10"), Decimal("0"))
        assert StockMovement.objects.count() == 1

    def test_negative_stock_rejected_by_default(self, a):
        purchase(a, 5)
        r = move(a.manager, type="SALE_OUT", product=a.product.id, from_warehouse=a.wh1.id, quantity="6")
        assert r.status_code == 400
        assert r.json()["error"]["details"]["quantity"]
        assert qty(a.product, a.wh1) == Decimal("5")

    def test_negative_stock_allowed_when_tenant_enables_it(self, a):
        assert a.admin.patch("/api/v1/company/", {"allow_negative_stock": True}, format="json").status_code == 200
        r = move(a.manager, type="SALE_OUT", product=a.product.id, from_warehouse=a.wh1.id, quantity="6")
        assert r.status_code == 201
        assert qty(a.product, a.wh1) == Decimal("-6")

    def test_zero_or_negative_quantity_rejected(self, a):
        for q in ("0", "-3"):
            assert purchase(a, q).status_code == 400

    def test_type_specific_validation(self, a):
        base = dict(product=a.product.id, quantity="1")
        assert move(a.manager, type="SALE_OUT", **base).status_code == 400  # needs from
        assert move(a.manager, type="PURCHASE_IN", to_warehouse=a.wh1.id, **base).status_code == 400  # needs cost
        assert (
            move(a.manager, type="TRANSFER", from_warehouse=a.wh1.id, to_warehouse=a.wh1.id, **base).status_code == 400
        )
        assert (
            move(a.manager, type="ADJUSTMENT", from_warehouse=a.wh1.id, to_warehouse=a.wh2.id, **base).status_code
            == 400
        )

    def test_weighted_average_cost_and_valuation(self, a):
        purchase(a, 10, "10")
        purchase(a, 30, "20")  # (10*10 + 30*20)/40 = 17.5
        a.product.refresh_from_db()
        assert a.product.avg_cost == Decimal("17.5000")
        move(a.manager, type="SALE_OUT", product=a.product.id, from_warehouse=a.wh1.id, quantity="10")
        a.product.refresh_from_db()
        assert a.product.avg_cost == Decimal("17.5000")  # sales don't change average
        v = a.manager.get("/api/v1/reports/valuation/").json()
        assert Decimal(v["total_value"]) == Decimal("525.0000")  # 30 * 17.5

    def test_low_stock_uses_total_across_warehouses_and_lte(self, a):
        # reorder level = 10
        purchase(a, 6)
        move(a.manager, type="PURCHASE_IN", product=a.product.id, to_warehouse=a.wh2.id, quantity="4", unit_cost="1")
        assert a.manager.get("/api/v1/reports/low-stock/").json()["count"] == 1  # 6+4 == 10 -> low
        move(a.manager, type="PURCHASE_IN", product=a.product.id, to_warehouse=a.wh2.id, quantity="1", unit_cost="1")
        assert a.manager.get("/api/v1/reports/low-stock/").json()["count"] == 0
        assert a.manager.get("/api/v1/products/?low_stock=true").json()["count"] == 0

    def test_ledger_is_immutable(self, a):
        purchase(a)
        m = StockMovement.objects.get()
        assert a.admin.patch(f"/api/v1/movements/{m.id}/", {"quantity": "1"}, format="json").status_code == 405
        assert a.admin.delete(f"/api/v1/movements/{m.id}/").status_code == 405
        with pytest.raises(RuntimeError):
            m.save()
        with pytest.raises(RuntimeError):
            m.delete()

    def test_movement_history_filters(self, a):
        purchase(a)
        move(a.manager, type="SALE_OUT", product=a.product.id, from_warehouse=a.wh1.id, quantity="1")
        r = a.manager.get("/api/v1/reports/movements/?type=SALE_OUT&date_from=2000-01-01&date_to=2999-01-01")
        assert r.json()["count"] == 1
        assert a.manager.get("/api/v1/reports/movements/?date_from=2999-01-01").json()["count"] == 0

    def test_movements_write_audit_log(self, a):
        purchase(a)
        log = AuditLog.objects.get(action="movement.purchase_in")
        assert log.actor == a.users["MANAGER"] and log.company == a.company


# ------------------------- roles -------------------------
class TestRoles:
    def test_staff_cannot_write_products_or_warehouses(self, a):
        assert a.staff.get("/api/v1/products/").status_code == 200
        assert a.staff.post("/api/v1/products/", {"sku": "Z", "name": "z"}, format="json").status_code == 403
        assert a.staff.patch(f"/api/v1/products/{a.product.id}/", {"name": "z"}, format="json").status_code == 403
        assert a.staff.post("/api/v1/warehouses/", {"name": "z"}, format="json").status_code == 403

    def test_staff_can_record_in_out_but_not_transfer_or_adjust(self, a):
        assert purchase(a, 10, client=a.staff).status_code == 201
        assert (
            move(a.staff, type="SALE_OUT", product=a.product.id, from_warehouse=a.wh1.id, quantity="1").status_code
            == 201
        )
        assert (
            move(
                a.staff,
                type="TRANSFER",
                product=a.product.id,
                from_warehouse=a.wh1.id,
                to_warehouse=a.wh2.id,
                quantity="1",
            ).status_code
            == 403
        )
        assert (
            move(a.staff, type="ADJUSTMENT", product=a.product.id, to_warehouse=a.wh1.id, quantity="1").status_code
            == 403
        )

    def test_staff_cannot_see_reports_or_cost_value(self, a):
        assert a.staff.get("/api/v1/reports/valuation/").status_code == 403
        assert a.staff.get("/api/v1/reports/low-stock/").status_code == 403
        assert a.staff.get("/api/v1/dashboard/").json()["total_stock_value"] is None

    def test_manager_manages_catalog_but_not_users_or_settings(self, a):
        assert a.manager.post("/api/v1/products/", {"sku": "Z", "name": "z"}, format="json").status_code == 201
        assert a.manager.post("/api/v1/warehouses/", {"name": "WZ"}, format="json").status_code == 201
        assert a.manager.get("/api/v1/users/").status_code == 403
        assert (
            a.manager.post("/api/v1/invites/", {"email": "x@y.test", "role": "STAFF"}, format="json").status_code == 403
        )
        assert a.manager.patch("/api/v1/company/", {"name": "hax"}, format="json").status_code == 403
        assert a.manager.get("/api/v1/audit-logs/").status_code == 403

    def test_admin_can_do_everything(self, a):
        assert a.admin.get("/api/v1/users/").status_code == 200
        assert a.admin.get("/api/v1/audit-logs/").status_code == 200
        assert a.admin.get("/api/v1/reports/stock-summary/").status_code == 200

    def test_deactivated_user_is_locked_out_immediately(self, a):
        staff = a.users["STAFF"]
        assert a.staff.get("/api/v1/products/").status_code == 200
        assert a.admin.patch(f"/api/v1/users/{staff.id}/", {"is_active": False}, format="json").status_code == 200
        from conftest import client_for

        staff.refresh_from_db()
        assert client_for(staff).get("/api/v1/products/").status_code in (401, 403)

    def test_role_change_is_effective_immediately_and_audited(self, a):
        staff = a.users["STAFF"]
        a.admin.patch(f"/api/v1/users/{staff.id}/", {"role": "MANAGER"}, format="json")
        staff.refresh_from_db()
        from conftest import client_for

        assert client_for(staff).post("/api/v1/warehouses/", {"name": "NewWH"}, format="json").status_code == 201
        assert AuditLog.objects.filter(action="user.updated", entity_id=str(staff.id)).exists()

    def test_admin_cannot_demote_or_deactivate_self(self, a):
        me = a.users["ADMIN"].id
        assert a.admin.patch(f"/api/v1/users/{me}/", {"role": "STAFF"}, format="json").status_code == 400
        assert a.admin.patch(f"/api/v1/users/{me}/", {"is_active": False}, format="json").status_code == 400
